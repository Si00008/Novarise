"""信封加密（搬运版报告用）——纯 Python，无第三方依赖。

口径与网页端 core/envelope.js 一致（第六/十一章表 11）：

  · 数据钥匙 K：AES-256，一次一换，只在内存
  · 数据段：AES-GCM-256，IV 12 字节随机，AAD 绑格式版本与段名
  · 信封 A：AES-256-KW 封 K，KEK 是本机密钥（桌面用 DPAPI 加密存盘，网页存不可导出对象）
  · 信封 B：AES-256-KW 封 K，KEK = HKDF-SHA256(恢复码字节, 盐 16 字节, info 固定串)
  · 解不开时只报「哪把钥匙不对」，不区分「文件被改」

AES 与 GCM 都是这里自己实现的：桌面要 PyInstaller 打包，少一个依赖少一处事故；
实现口径以 FIPS-197 / NIST SP 800-38D / RFC 3394 为准，向量测试见测试脚本。
"""

import base64
import hashlib
import hmac
import secrets

ENV_VERSION = 1
ENV_ALG = "A256GCM+A256KW"
AAD = "novarise.report.enc-v1"
HKDF_INFO = b"novarise-envelope-v1"
KW_IV = 0xA6A6A6A6A6A6A6A6


class EnvelopeError(Exception):
    """信封/加密的错。消息写清楚是哪一步、哪把钥匙。"""


def b64u(raw):
    return base64.urlsafe_b64encode(bytes(raw)).decode("ascii").rstrip("=")


def unb64u(text):
    s = str(text or "").strip()
    if not s:
        raise EnvelopeError("空串没法解 base64")
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


# ------------------------------------------------------------------- AES 基础

def _make_sbox():
    sbox = [0] * 256
    p = q = 1
    while True:
        p = (p ^ ((p << 1) & 0xFF) ^ (0x1B if p & 0x80 else 0)) & 0xFF
        q ^= q << 1
        q ^= q << 2
        q ^= q << 4
        q &= 0xFF
        if q & 0x80:
            q ^= 0x09
        x = (q ^ ((q << 1) | (q >> 7)) & 0xFF
             ^ ((q << 2) | (q >> 6)) & 0xFF
             ^ ((q << 3) | (q >> 5)) & 0xFF
             ^ ((q << 4) | (q >> 4)) & 0xFF)
        sbox[p] = (x ^ 0x63) & 0xFF
        if p == 1:
            break
    sbox[0] = 0x63
    return sbox


_SBOX = _make_sbox()
_INV_SBOX = [0] * 256
for _i, _v in enumerate(_SBOX):
    _INV_SBOX[_v] = _i

_RCON = [0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36]


def _xtime(a):
    a <<= 1
    if a & 0x100:
        a ^= 0x11B
    return a & 0xFF


def _mul(a, b):
    out = 0
    while b:
        if b & 1:
            out ^= a
        a = _xtime(a)
        b >>= 1
    return out


def _expand_key(key):
    if len(key) not in (16, 24, 32):
        raise EnvelopeError("AES 密钥长度必须是 16/24/32 字节，收到 %d" % len(key))
    nk = len(key) // 4
    nr = nk + 6
    w = [list(key[4 * i:4 * i + 4]) for i in range(nk)]
    total = 4 * (nr + 1)
    for i in range(nk, total):
        t = list(w[i - 1])
        if i % nk == 0:
            t = t[1:] + t[:1]
            t = [_SBOX[b] for b in t]
            t[0] ^= _RCON[i // nk - 1]
        elif nk > 6 and i % nk == 4:
            t = [_SBOX[b] for b in t]
        w.append([w[i - nk][j] ^ t[j] for j in range(4)])
    return w, nr


def _add_round_key(state, words, rnd):
    for c in range(4):
        w = words[rnd * 4 + c]
        for r in range(4):
            state[r][c] ^= w[r]


def _block_encrypt(words, nr, block):
    st = [[block[r + 4 * c] for c in range(4)] for r in range(4)]
    _add_round_key(st, words, 0)
    for rnd in range(1, nr + 1):
        for r in range(4):
            for c in range(4):
                st[r][c] = _SBOX[st[r][c]]
        for r in range(1, 4):
            st[r] = st[r][r:] + st[r][:r]
        if rnd != nr:
            for c in range(4):
                a0, a1, a2, a3 = st[0][c], st[1][c], st[2][c], st[3][c]
                st[0][c] = _mul(a0, 2) ^ _mul(a1, 3) ^ a2 ^ a3
                st[1][c] = a0 ^ _mul(a1, 2) ^ _mul(a2, 3) ^ a3
                st[2][c] = a0 ^ a1 ^ _mul(a2, 2) ^ _mul(a3, 3)
                st[3][c] = _mul(a0, 3) ^ a1 ^ a2 ^ _mul(a3, 2)
        _add_round_key(st, words, rnd)
    return bytes(st[r][c] for c in range(4) for r in range(4))


def _block_decrypt(words, nr, block):
    st = [[block[r + 4 * c] for c in range(4)] for r in range(4)]
    _add_round_key(st, words, nr)
    for rnd in range(nr - 1, -1, -1):
        for r in range(1, 4):
            st[r] = st[r][-r:] + st[r][:-r]
        for r in range(4):
            for c in range(4):
                st[r][c] = _INV_SBOX[st[r][c]]
        _add_round_key(st, words, rnd)
        if rnd != 0:
            for c in range(4):
                a0, a1, a2, a3 = st[0][c], st[1][c], st[2][c], st[3][c]
                st[0][c] = _mul(a0, 14) ^ _mul(a1, 11) ^ _mul(a2, 13) ^ _mul(a3, 9)
                st[1][c] = _mul(a0, 9) ^ _mul(a1, 14) ^ _mul(a2, 11) ^ _mul(a3, 13)
                st[2][c] = _mul(a0, 13) ^ _mul(a1, 9) ^ _mul(a2, 14) ^ _mul(a3, 11)
                st[3][c] = _mul(a0, 11) ^ _mul(a1, 13) ^ _mul(a2, 9) ^ _mul(a3, 14)
    return bytes(st[r][c] for c in range(4) for r in range(4))


class AES:
    def __init__(self, key):
        self.words, self.nr = _expand_key(bytes(key))

    def encrypt_block(self, block):
        if len(block) != 16:
            raise EnvelopeError("AES 分组必须是 16 字节")
        return _block_encrypt(self.words, self.nr, block)

    def decrypt_block(self, block):
        if len(block) != 16:
            raise EnvelopeError("AES 分组必须是 16 字节")
        return _block_decrypt(self.words, self.nr, block)


# ------------------------------------------------------------------- GCM

def _gf_mul(x, y):
    z = 0
    v = y
    for i in range(128):
        if (x >> (127 - i)) & 1:
            z ^= v
        v = (v >> 1) ^ (0xE1000000000000000000000000000000 if v & 1 else 0)
    return z


def _ghash(h, aad, ct):
    y = 0
    for _, data in ((0, aad), (0, ct)):
        for i in range(0, len(data), 16):
            blk = data[i:i + 16]
            blk = blk + b"\x00" * (16 - len(blk))
            y = _gf_mul(y ^ int.from_bytes(blk, "big"), h)
    lens = (len(aad) * 8).to_bytes(8, "big") + (len(ct) * 8).to_bytes(8, "big")
    y = _gf_mul(y ^ int.from_bytes(lens, "big"), h)
    return y


def _ctr(aes, iv, data):
    """GCM 的 CTR：J0 = IV||0x00000001 留给标签，正文从计数器 2 开始。"""
    j0 = iv + b"\x00\x00\x00\x01"
    out = bytearray()
    counter = 2
    for i in range(0, len(data), 16):
        ctr = iv + (counter & 0xFFFFFFFF).to_bytes(4, "big")
        ks = aes.encrypt_block(ctr)
        blk = data[i:i + 16]
        out += bytes(a ^ b for a, b in zip(blk, ks))
        counter += 1
    return bytes(out), j0


def gcm_encrypt(key, plaintext, aad=b"", iv=None):
    if len(key) != 32:
        raise EnvelopeError("数据钥匙必须是 AES-256 的 32 字节")
    iv = iv or secrets.token_bytes(12)
    if len(iv) != 12:
        raise EnvelopeError("GCM 的 IV 必须是 12 字节")
    aes = AES(key)
    h = int.from_bytes(aes.encrypt_block(b"\x00" * 16), "big")
    ct, j0 = _ctr(aes, iv, plaintext)
    s = _ghash(h, aad, ct)
    tag = bytes(a ^ b for a, b in zip(aes.encrypt_block(j0), s.to_bytes(16, "big")))
    return ct, iv, tag


def gcm_decrypt(key, ct, iv, tag, aad=b""):
    if len(key) != 32:
        raise EnvelopeError("数据钥匙必须是 AES-256 的 32 字节")
    if len(tag) != 16:
        raise EnvelopeError("认证标签必须是 16 字节")
    aes = AES(key)
    h = int.from_bytes(aes.encrypt_block(b"\x00" * 16), "big")
    s = _ghash(h, aad, ct)
    j0 = iv + b"\x00\x00\x00\x01"
    want = bytes(a ^ b for a, b in zip(aes.encrypt_block(j0), s.to_bytes(16, "big")))
    if not hmac.compare_digest(want, bytes(tag)):
        raise EnvelopeError("认证标签对不上：内容被改过，或钥匙不对")
    pt, _j0 = _ctr(aes, iv, ct)
    return pt


# ------------------------------------------------------------------- AES-KW

def kw_wrap(kek, key):
    if len(kek) != 32:
        raise EnvelopeError("信封用的 KEK 必须是 AES-256 的 32 字节")
    if len(key) % 8 or len(key) < 16:
        raise EnvelopeError("被信封装的钥匙长度必须是 8 的倍数且不小于 16 字节")
    aes = AES(kek)
    n = len(key) // 8
    rs = [key[i * 8:(i + 1) * 8] for i in range(n)]
    a = KW_IV.to_bytes(8, "big")
    for j in range(6):
        for i in range(n):
            b = aes.encrypt_block(a + rs[i])
            t = n * j + i + 1
            a = (int.from_bytes(b[:8], "big") ^ t).to_bytes(8, "big")
            rs[i] = b[8:]
    return a + b"".join(rs)


def kw_unwrap(kek, wrapped):
    if len(kek) != 32:
        raise EnvelopeError("信封用的 KEK 必须是 AES-256 的 32 字节")
    if len(wrapped) % 8 or len(wrapped) < 24:
        raise EnvelopeError("信封长度不对，读不出来")
    aes = AES(kek)
    n = len(wrapped) // 8 - 1
    a = wrapped[:8]
    rs = [wrapped[8 + i * 8:16 + i * 8] for i in range(n)]
    for j in range(5, -1, -1):
        for i in range(n - 1, -1, -1):
            t = n * j + i + 1
            b = aes.decrypt_block((int.from_bytes(a, "big") ^ t).to_bytes(8, "big") + rs[i])
            a = b[:8]
            rs[i] = b[8:]
    if a != KW_IV.to_bytes(8, "big"):
        raise EnvelopeError("信封校验位对不上：不是这把钥匙封的")
    return b"".join(rs)


# ------------------------------------------------------------------- HKDF

def hkdf_sha256(ikm, salt, info=HKDF_INFO, length=32):
    if not salt:
        salt = b"\x00" * 32
    prk = hmac.new(salt, ikm, hashlib.sha256).digest()
    out = b""
    t = b""
    i = 1
    while len(out) < length:
        t = hmac.new(prk, t + info + bytes([i]), hashlib.sha256).digest()
        out += t
        i += 1
    return out[:length]


def code_bytes(code):
    """恢复码的规范化字节：去掉连字符与空白，大小写不敏感。"""
    s = str(code or "")
    return "".join(ch for ch in s if ch.isalnum()).upper().encode("ascii")


# ------------------------------------------------------------------- 信封

def make_env(payload_text, local_kek=None, recover_code=None, k=None):
    """把数据段文本加密成信封段。local_kek 是本机 32 字节 KEK；没有就只留恢复码信封。"""
    if not payload_text:
        raise EnvelopeError("数据段是空的，没什么可加密")
    k = k or secrets.token_bytes(32)
    ct, iv, tag = gcm_encrypt(k, payload_text.encode("utf-8"), AAD.encode("utf-8"))
    env = {
        "v": ENV_VERSION,
        "alg": ENV_ALG,
        "aad": AAD,
        "iv": b64u(iv),
        "ct": b64u(ct),
        "tag": b64u(tag),
        "k": {"a": None, "b": None},
        "madeAt": __import__("datetime").datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
    }
    if local_kek:
        env["k"]["a"] = b64u(kw_wrap(local_kek, k))
    if recover_code:
        salt = secrets.token_bytes(16)
        kek = hkdf_sha256(code_bytes(recover_code), salt)
        env["k"]["b"] = {"salt": b64u(salt), "wrap": b64u(kw_wrap(kek, k))}
    return env, k


def env_k_with_local(env, local_kek):
    """解信封 A。"""
    a = (env.get("k") or {}).get("a")
    if not a:
        raise EnvelopeError("这份报告里没有本机信封，得用恢复码开")
    k = kw_unwrap(local_kek, unb64u(a))
    if len(k) != 32:
        raise EnvelopeError("本机信封解出来的钥匙长度不对")
    return k


def env_k_with_code(env, code):
    """解信封 B。"""
    b = (env.get("k") or {}).get("b")
    if not b:
        raise EnvelopeError("这份报告里没有恢复码信封")
    salt = unb64u(b.get("salt"))
    kek = hkdf_sha256(code_bytes(code), salt)
    try:
        k = kw_unwrap(kek, unb64u(b.get("wrap")))
    except EnvelopeError:
        raise EnvelopeError("恢复码不对：信封解不开")
    if len(k) != 32:
        raise EnvelopeError("恢复码信封解出来的钥匙长度不对")
    return k


def env_decrypt(env, k):
    """用数据钥匙 K 解密文，返回数据段文本。"""
    try:
        iv = unb64u(env.get("iv"))
        ct = unb64u(env.get("ct"))
        tag = unb64u(env.get("tag"))
    except EnvelopeError:
        raise
    except Exception as e:
        raise EnvelopeError("信封段字段读不出来：%s" % e)
    aad = str(env.get("aad") or AAD).encode("utf-8")
    pt = gcm_decrypt(k, ct, iv, tag, aad)
    try:
        return pt.decode("utf-8")
    except Exception:
        raise EnvelopeError("解出来的内容不是 UTF-8 文本")
