"""报告签名（桌面端，纯 Python，无第三方依赖）

与网页 core/sign.js 同一口径：
  · 算法 ECDSA P-256（SHA-256），签名 64 字节 r||s，公钥 65 字节 0x04||X||Y
  · 签的是数据段的规范化串（core/canonical.py 的 canonical）
  · 签名段里的 pub 随文件走，谁拿到报告都能验完整性

为什么不用 cryptography：桌面要 PyInstaller 打包，纯 Python 少一个会出事的依赖；
P-256 验签只要一次模幂，签名再加一次随机 k，自己写就够了。

密钥存在数据目录下的 report_key.json。私钥落盘前过 Windows DPAPI 加密（绑定当前
用户账户），文件里只有密文和公钥，换个账户或换台机器都解不开。旧版本留下的明文
文件在第一次读取时自动迁移成密文：先写临时文件、回读校验通过才替换，校验不过旧
文件原样保留，所以老密钥不会因为这一步丢掉。

桌面端的边界仍是「报告离开这台机器之后别被人改」，不是防本机被翻。
"""

import base64
import ctypes
import hashlib
import json
import os
import secrets
from ctypes import wintypes

ALG = "ECDSA-P256-SHA256"
CANON = "JCS"
KEY_FILE = "report_key.json"

_P = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFF
_A = -3 % _P
_B = 0x5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B
_N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
_G = (
    0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296,
    0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5,
)


class SignError(Exception):
    """签名/验签的错，消息里写清楚是哪一步出的问题。"""


# ---------------------------------------------------------------- 椭圆曲线算术

def _add(p, q):
    if p is None:
        return q
    if q is None:
        return p
    x1, y1 = p
    x2, y2 = q
    if x1 == x2 and (y1 + y2) % _P == 0:
        return None
    if p == q:
        lam = (3 * x1 * x1 + _A) * pow(2 * y1, -1, _P) % _P
    else:
        lam = (y2 - y1) * pow(x2 - x1, -1, _P) % _P
    x3 = (lam * lam - x1 - x2) % _P
    y3 = (lam * (x1 - x3) - y1) % _P
    return (x3, y3)


def _mul(k, p):
    k %= _N
    r = None
    while k:
        if k & 1:
            r = _add(r, p)
        p = _add(p, p)
        k >>= 1
    return r


# ---------------------------------------------------------------- 编解码

def b64u(raw):
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def unb64u(text):
    s = str(text or "").strip()
    if not s:
        raise SignError("空串没法解码")
    pad = "=" * (-len(s) % 4)
    return base64.urlsafe_b64decode(s + pad)


def _pub_bytes(d):
    if not (1 <= d < _N):
        raise SignError("私钥不在 1..n-1 之间")
    pt = _mul(d, _G)
    return b"\x04" + pt[0].to_bytes(32, "big") + pt[1].to_bytes(32, "big")


def fingerprint(pub_raw):
    """签名机指纹：公钥的 SHA-256 前 16 位十六进制，人眼比对用，不当安全边界。"""
    return hashlib.sha256(pub_raw).hexdigest()[:16]


# ---------------------------------------------------------------- 密钥

def key_path(data_dir):
    return os.path.join(str(data_dir), KEY_FILE)


CRYPTPROTECT_UI_FORBIDDEN = 0x1
KEY_VERSION = 2


class _BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _dpapi_ok():
    """DPAPI 只有 Windows 有；别的平台降级写明文，保证程序还能跑起来。"""
    try:
        return bool(ctypes.windll.crypt32)
    except Exception:
        return False


def _blob_of(data):
    buf = ctypes.create_string_buffer(bytes(data), len(data))
    return _BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf


def _protect(data):
    """用当前 Windows 用户账户加密一段字节，返回密文。"""
    b, _keep = _blob_of(data)
    out = _BLOB()
    if not ctypes.windll.crypt32.CryptProtectData(
            ctypes.byref(b), None, None, None, None,
            CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(out)):
        raise SignError("DPAPI 加密失败，密钥没有写盘")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.cast(out.pbData, ctypes.c_void_p))


def _unprotect(blob):
    """解 DPAPI 密文。换账户、换机器、重装系统都会在这里失败。"""
    if not blob:
        raise SignError("密钥文件里的密文是空的")
    b, _keep = _blob_of(blob)
    out = _BLOB()
    if not ctypes.windll.crypt32.CryptUnprotectData(
            ctypes.byref(b), None, None, None, None,
            CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(out)):
        raise SignError("私钥解不开：当前账户或这台机器不是当初加密它的那一个")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.cast(out.pbData, ctypes.c_void_p))


def _read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        raise SignError("密钥文件读不出来：%s（%s）" % (path, e))


def _d_from_rec(rec, path):
    """取私钥整数，返回 (d, 是否旧明文)。旧明文交给调用方迁移。"""
    enc = str(rec.get("d_enc") or "").strip()
    if enc:
        raw = _unprotect(unb64u(enc))
        try:
            return int(raw.decode("ascii"), 16), False
        except Exception:
            raise SignError("密钥文件里的密文不是十六进制私钥：%s" % path)
    plain = str(rec.get("d") or "").strip()
    if plain:
        try:
            return int(plain, 16), True
        except Exception:
            raise SignError("密钥文件里的私钥不是十六进制：%s" % path)
    raise SignError("密钥文件里既没有密文也没有私钥：%s" % path)


def load_key(data_dir):
    p = key_path(data_dir)
    if not os.path.exists(p):
        return None
    rec = _read_json(p)
    d, legacy = _d_from_rec(rec, p)
    pub = _pub_bytes(d)
    if rec.get("pub") and unb64u(rec["pub"]) != pub:
        raise SignError("密钥文件里的公钥和私钥对不上，可能被改过")
    return {"d": d, "pub": pub, "legacy": legacy}


def _write_key(data_dir, d):
    """把私钥加密后写盘；先写 .tmp 回读校验，通过了才替换正式文件。"""
    pub = _pub_bytes(d)
    use_dpapi = _dpapi_ok()
    body = {
        "v": KEY_VERSION if use_dpapi else 1,
        "alg": ALG,
        "enc": "dpapi" if use_dpapi else "plain",
        "pub": b64u(pub),
        "fp": fingerprint(pub),
        "madeAt": __import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    if use_dpapi:
        body["d_enc"] = b64u(_protect(("%064x" % d).encode("ascii")))
    else:
        body["d"] = "%064x" % d
    path = key_path(data_dir)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(body, f, ensure_ascii=False, indent=2)
    rec2 = _read_json(tmp)
    d2, _legacy = _d_from_rec(rec2, tmp)
    if d2 != d:
        try:
            os.remove(tmp)
        except Exception:
            pass
        raise SignError("密钥写入后校验不一致，已放弃覆盖，旧文件保留")
    os.replace(tmp, path)
    return {"d": d, "pub": pub}


def load_or_create_key(data_dir):
    rec = load_key(data_dir)
    if rec:
        if rec.get("legacy"):
            # 旧明文就地迁移成密文；迁移失败不拦导出，先照旧用这把钥匙
            try:
                rec = _write_key(data_dir, rec["d"])
            except SignError:
                pass
        return {"d": rec["d"], "pub": rec["pub"]}
    d = secrets.randbelow(_N - 1) + 1
    return _write_key(data_dir, d)


def identity(data_dir):
    rec = load_or_create_key(data_dir)
    pub = rec["pub"]
    return {"pub": b64u(pub), "fp": fingerprint(pub), "ephemeral": False, "mode": "file"}


# ---------------------------------------------------------------- 签 / 验

def sign_text(text, data_dir):
    """签一段规范化串，返回与网页端同形状的签名段（dict）。"""
    if not isinstance(text, str):
        raise SignError("签名对象必须是规范化后的字符串")
    rec = load_or_create_key(data_dir)
    msg = text.encode("utf-8")
    e = int.from_bytes(hashlib.sha256(msg).digest(), "big")
    while True:
        k = secrets.randbelow(_N - 1) + 1
        pt = _mul(k, _G)
        r = pt[0] % _N
        if r == 0:
            continue
        s = (pow(k, -1, _N) * (e + r * rec["d"])) % _N
        if s:
            break
    sig = r.to_bytes(32, "big") + s.to_bytes(32, "big")
    pub = rec["pub"]
    return {
        "v": 1,
        "alg": ALG,
        "canon": CANON,
        "sig": b64u(sig),
        "pub": b64u(pub),
        "fp": fingerprint(pub),
        "signedAt": __import__("datetime").datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        "signer": "desktop",
        "ephemeral": False,
    }


def verify_text(text, sig_b64u, pub_b64u):
    """验一段规范化串。签名/公钥格式不对抛 SignError，数学上不通过返回 False。"""
    if not isinstance(text, str):
        raise SignError("验签对象必须是规范化后的字符串")
    try:
        sig = unb64u(sig_b64u)
        pub = unb64u(pub_b64u)
    except SignError:
        raise
    except Exception as e:
        raise SignError("签名或公钥不是合法的 base64url：%s" % e)
    if len(sig) != 64:
        raise SignError("签名长度是 %d 字节，P-256 应是 64 字节 r||s" % len(sig))
    if len(pub) != 65 or pub[0] != 0x04:
        raise SignError("公钥长度或前缀不对（应是 65 字节、以 0x04 开头）")
    q = (int.from_bytes(pub[1:33], "big"), int.from_bytes(pub[33:], "big"))
    if not (0 <= q[0] < _P and 0 <= q[1] < _P) or (q[0] ** 3 + _A * q[0] + _B - q[1] * q[1]) % _P != 0:
        raise SignError("公钥不在 P-256 曲线上")
    r = int.from_bytes(sig[:32], "big")
    s = int.from_bytes(sig[32:], "big")
    if not (1 <= r < _N and 1 <= s < _N):
        raise SignError("r 或 s 不在 1..n-1 之间，签名格式不合法")
    e = int.from_bytes(hashlib.sha256(text.encode("utf-8")).digest(), "big")
    w = pow(s, -1, _N)
    pt = _add(_mul(e * w % _N, _G), _mul(r * w % _N, q))
    if pt is None:
        return False
    return pt[0] % _N == r
