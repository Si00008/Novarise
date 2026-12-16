# -*- coding: utf-8 -*-
"""恢复码（2026.12.16 新增，V7 的 C1-3）。

分工：
  · 恢复码由本机生成一次，存在数据目录的 recover.json 里，用 DPAPI 加密（换账户即失效）；
  · 文件里另存一份明文的 codeFp（指纹），只用来「认码」和提示，不能反推码；
  · 每份搬运版报告的信封 B 用这个码封 K，所以换机器、换账户、删了设备钥匙时，
    输这个码就能把报告打开；
  · 重设恢复码之后，用旧码封掉的旧报告，新码解不开——按口径如实提示「得用当时那份码」。

为什么本机要存码本身而不是只存指纹：导出时要拿码去封信封 B。只存指纹的话，
每次导出都得让人手输一遍码，不现实。码的保存级别与设备钥匙同档（DPAPI + 当前账户），
对外只显示指纹。
"""
import hashlib
import json
import os
import secrets
import string

# 去掉了容易看错的 0 / O / 1 / I / L，剩下 31 个字符
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
GROUP = 5
GROUPS = 4
FILE_NAME = "recover.json"


def _now():
    import datetime
    return datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def path_of(data_dir):
    return os.path.join(str(data_dir), FILE_NAME)


def norm(code):
    """去掉连字符与空白，统一大写；和信封里的 code_bytes 同一套规范化。"""
    s = str(code or "")
    return "".join(ch for ch in s if ch.isalnum()).upper()


def fp_of(code):
    """指纹：只用于认码，不可反推。"""
    raw = hashlib.sha256(norm(code).encode("ascii")).digest()[:8]
    return raw.hex().upper()


def format_code(code):
    """统一显示形态：每 5 位一组、连字符分开。存盘只存规范化的裸串。"""
    s = norm(code)
    return "-".join(s[i:i + GROUP] for i in range(0, len(s), GROUP))


def make_code():
    chars = []
    for _ in range(GROUP * GROUPS):
        chars.append(secrets.choice(ALPHABET))
    return format_code("".join(chars))


def _read(data_dir):
    p = path_of(data_dir)
    if not os.path.exists(p):
        return None
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def load_code(data_dir):
    """取本机恢复码；没有返回 None，读不出来抛 RuntimeError。"""
    if not data_dir:
        return None
    try:
        rec = _read(data_dir)
    except Exception as e:
        raise RuntimeError("恢复码文件读不出来：%s" % e)
    if not rec:
        return None
    try:
        from core.sign import _unprotect, unb64u
        code = _unprotect(unb64u(rec.get("code_enc"))).decode("ascii")
    except Exception as e:
        raise RuntimeError("本机恢复码解不开（换过账户？）：%s" % e)
    return format_code(code)


def load_fp(data_dir):
    try:
        rec = _read(data_dir)
    except Exception:
        return ""
    return str((rec or {}).get("fp") or "")


def save_code(data_dir, code):
    from core.sign import _protect, b64u
    body = {
        "v": 1,
        "enc": "dpapi",
        "code_enc": b64u(_protect(norm(code).encode("ascii"))),
        "fp": fp_of(code),
        "madeAt": _now(),
    }
    p = path_of(data_dir)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(body, f, ensure_ascii=False, indent=2)
    # 回读校验：解得回来才替换，免得写出一份谁都读不出的码
    with open(tmp, "r", encoding="utf-8") as f:
        rec = json.load(f)
    from core.sign import _unprotect, unb64u as _un
    if _unprotect(_un(rec.get("code_enc"))).decode("ascii") != norm(code):
        try:
            os.remove(tmp)
        except Exception:
            pass
        raise RuntimeError("恢复码写入后校验不一致，已放弃覆盖")
    os.replace(tmp, p)
    return body


def ensure_code(data_dir):
    """有码就用（返回 (码, 指纹)），没有就生成一份存下。"""
    code = load_code(data_dir)
    if code:
        return code, fp_of(code)
    code = make_code()
    save_code(data_dir, code)
    return code, fp_of(code)


def reset_code(data_dir):
    """重设：换一份新码，旧报告的 B 段随之解不开（按口径提示用当时那份码）。"""
    code = make_code()
    save_code(data_dir, code)
    return code, fp_of(code)
