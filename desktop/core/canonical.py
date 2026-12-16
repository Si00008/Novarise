"""canonical.py — 报告的规范化序列化（RFC 8785 / JCS 三条落地，桌面端）

【2026.12.16 新建】与网页端 core/canonical.js 必须逐字节等价。
桌面端将来要验签 / 签名，就得和浏览器算出同一串字节；两边只要有一处不同，
签名永远对不上，而错误现象会伪装成"文件被改过"。

三条规则：
1. 压行：分隔符 "," ":" 之间不加任何空白。
2. 键递归字典序：排的是 UTF-16 码元，不是 Python 的码点序（BMP 内一致，
   非 BMP 会差，本产品键名都是 ASCII，边界情况见 _sort_key）。
3. 数字/字符串走"最短可回读"表示：字符串用 ensure_ascii=False，
   数字按 ECMAScript Number::toString 的口径（见 _num）。

不支持 None 以外的空值语义：undefined 无法表达，由调用方先剔除字段。
NaN / Infinity / 循环引用 / Decimal / datetime / bytes 一律抛错，不静默降级。
"""
from __future__ import annotations

import math
import re

MAX_DEPTH = 64
_SCI = re.compile(r"e\+?0*(\d+)")


class CanonicalError(TypeError):
    pass


def _num(v):
    """按 ECMAScript 的 Number::toString 输出（与 JSON.stringify 对齐）。

    Python 的 repr 在 1e16 就切科学计数法，JS 要到 1e21 才切；
    这里取 repr 的最短数字串，再按 JS 的规则重新摆小数点。
    """
    if isinstance(v, bool):                      # bool 是 int 的子类，先挡掉
        raise CanonicalError("bool 应走 true/false 分支")
    neg = False
    if isinstance(v, float):
        if math.isnan(v) or math.isinf(v):
            raise CanonicalError("数字必须是有限值，收到 %r" % v)
        if v == 0:
            return "0"                            # -0.0 也是 0
        neg = v < 0 or (v == 0 and math.copysign(1, v) < 0)
        v = abs(v)
    else:
        if v < 0:
            neg = True
            v = -v
        if v >= 2 ** 53:                          # 落到 double，与网页端一致
            return _num(float(v))

    # 最短数字串 + 十进制位移：交给 Decimal 读 repr，别自己猜小数点
    if isinstance(v, float):
        from decimal import Decimal
        t = Decimal(repr(v)).as_tuple()
        digits = "".join(str(x) for x in t.digits)
        e10 = t.exponent
    else:
        digits = str(v)
        e10 = 0

    # 去掉尾随零，位移跟着加；前导零不可能出现（Decimal 不给）
    while len(digits) > 1 and digits.endswith("0"):
        digits = digits[:-1]
        e10 += 1

    k = len(digits)                 # 位数
    n = e10 + k                     # 小数点位置：value = 0.digits × 10^n

    if k <= n <= 21:
        body = digits + "0" * (n - k)
    elif 0 < n <= 21:
        body = digits[:n] + "." + digits[n:]
    elif -6 < n <= 0:
        body = "0." + "0" * (-n) + digits
    else:
        exp = n - 1
        mant = digits[0] + ("." + digits[1:] if len(digits) > 1 else "")
        body = "%se%s%d" % (mant, "+" if exp > 0 else "-", abs(exp))
    return ("-" if neg else "") + body


def _str(v):
    import json
    return json.dumps(v, ensure_ascii=False)


def _sort_key(k):
    """UTF-16 码元序：BMP 内与码点序一致；非 BMP（emoji 等）按代理对拆开比较。"""
    out = []
    for ch in k:
        cp = ord(ch)
        if cp > 0xFFFF:
            cp -= 0x10000
            out.append(0xD800 + (cp >> 10))
            out.append(0xDC00 + (cp & 0x3FF))
        else:
            out.append(cp)
    return out


def _encode(value, depth, seen):
    if depth > MAX_DEPTH:
        raise CanonicalError("嵌套超过 %d 层，疑似循环引用" % MAX_DEPTH)
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, str):
        return _str(value)
    if isinstance(value, int):
        # 2^53 以上的整数：网页端只能拿到 double，Python 若坚持精确整数，
        # 两端就会算出不同字节。这里主动降到 double 口径，保证"同一份数据同一串字节"。
        # 代价是末几位会丢——长 ID / 订单号请以字符串存。
        if abs(value) >= 2 ** 53:
            return _num(float(value))
        return _num(value)
    if isinstance(value, float):
        return _num(value)
    if isinstance(value, (list, tuple)):
        if id(value) in seen:
            raise CanonicalError("存在循环引用")
        seen.add(id(value))
        parts = []
        for i, item in enumerate(value):
            parts.append(_encode(item, depth + 1, seen))
        seen.discard(id(value))
        return "[" + ",".join(parts) + "]"
    if isinstance(value, dict):
        if id(value) in seen:
            raise CanonicalError("存在循环引用")
        seen.add(id(value))
        pairs = []
        for k in sorted(value.keys(), key=_sort_key):
            if not isinstance(k, str):
                raise CanonicalError("键必须是字符串，收到 %r" % (k,))
            v = value[k]
            if v is None:
                pairs.append(_str(k) + ":null")
            else:
                pairs.append(_str(k) + ":" + _encode(v, depth + 1, seen))
        seen.discard(id(value))
        return "{" + ",".join(pairs) + "}"
    raise CanonicalError("不认识的类型 %s" % type(value).__name__)


def canonical(obj) -> str:
    """对象 → 规范化 JSON 字符串。"""
    return _encode(obj, 0, set())


def fingerprint(obj) -> str:
    """FNV-1a 32 位，只为对账，不用于安全。

    按 UTF-16 码元逐个混入，与网页端 for(charCodeAt) 的口径一致——
    emoji 在 Python 里是一个码点、在 JS 里是一对代理，不拆开就对不上。
    """
    s = canonical(obj)
    b = s.encode("utf-16-le")
    h = 0x811C9DC5
    for i in range(0, len(b), 2):
        unit = int.from_bytes(b[i:i + 2], "little")
        h ^= unit
        h = (h * 0x01000193) & 0xFFFFFFFF
    return "%08x:%d" % (h, len(b) // 2)   # 长度也按 UTF-16 码元，与 JS 的 s.length 对齐
