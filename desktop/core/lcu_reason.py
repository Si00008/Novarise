# -*- coding: utf-8 -*-
"""LCU 取不到数据的原因码（台账 A56）。

原来所有「没拿到」都压成一句「暂无」，用户分不清是「客户端没开」「这个阶段本来
就没有」「人家设了隐私」还是「接口真出错了」。这里一处定义、处处复用：

  private       未公开      接口成功，但玩家自己设了隐私       正常，不记日志
  absent        客户端没给  接口成功，响应里就是没有这个人/字段 正常，不记日志
  out_of_phase  不在这个阶段 404，属预期                         正常，不记日志
  error         接口出错    连不上 / 超时 / 非 200              记日志，不打断操作
  format        结构不认识  拿到了但不是预期形状，多半客户端更新 记日志，不打断操作
  offline       客户端没开或未登录                              记日志，不打断操作
  unknown       兜底        真判断不出来，把原始片段照抄给用户   记日志，不打断操作

三条不许破的线：
  1. 不许猜。判断不出来就走 unknown，并把原始片段带上。
  2. 正常态不许进错误日志、不弹黄条（out_of_phase / private / absent）。
  3. 每条缺失都要说清是哪一种，界面上不许再出现光秃秃的「暂无」。
"""

PRIVATE = "private"
ABSENT = "absent"
OUT_OF_PHASE = "out_of_phase"
ERROR = "error"
FORMAT = "format"
OFFLINE = "offline"
UNKNOWN = "unknown"

ALL = (PRIVATE, ABSENT, OUT_OF_PHASE, ERROR, FORMAT, OFFLINE, UNKNOWN)

# normal=True 的正常态：不进错误日志、不弹黄条
INFO = {
    PRIVATE:      {"label": "未公开",     "note": "玩家自己设了隐私",             "normal": True},
    ABSENT:       {"label": "客户端没给", "note": "接口成功，响应里没有这项",     "normal": True},
    OUT_OF_PHASE: {"label": "不在这个阶段", "note": "当前阶段本来就没有这份数据", "normal": True},
    ERROR:        {"label": "接口出错",   "note": "连不上 / 超时 / 非 200",       "normal": False},
    FORMAT:       {"label": "结构不认识", "note": "拿到了但不是预期形状",         "normal": False},
    OFFLINE:      {"label": "客户端没开", "note": "没检测到客户端进程或没登录",   "normal": False},
    UNKNOWN:      {"label": "原因不明",   "note": "判断不出来，原始片段见后",     "normal": False},
}


def make(code: str, detail: str = "", raw: str = "") -> dict:
    """造一条原因。code 只认 ALL 里那几个，别的归 unknown，绝不新造词。"""
    c = code if code in ALL else UNKNOWN
    info = INFO[c]
    return {"code": c, "label": info["label"], "note": info["note"],
            "normal": info["normal"], "detail": str(detail or ""),
            "raw": str(raw or "")[:160]}


def text(r) -> str:
    """一行字：`标签 · 说明`，error / format / unknown 后面带原始片段。"""
    if not isinstance(r, dict) or not r.get("code"):
        return ""
    out = r["label"]
    if r.get("detail"):
        out += " · " + r["detail"]
    elif r.get("note"):
        out += " · " + r["note"]
    if r["code"] in (ERROR, FORMAT, UNKNOWN) and r.get("raw"):
        out += "（" + r["raw"] + "）"
    return out


def is_normal(r) -> bool:
    return bool(isinstance(r, dict) and INFO.get(r.get("code"), {}).get("normal"))


def from_exception(e: Exception, timeout: float = 0) -> dict:
    """网络层异常 → 原因。超时与其它错误分开写，方便对日志。"""
    nm = type(e).__name__
    raw = "%s: %s" % (nm, str(e)[:100])
    if "timeout" in nm.lower() or "timed out" in str(e).lower():
        return make(ERROR, "超时 %.1fs" % timeout if timeout else "请求超时", raw)
    if "HTTP" in nm or "http" in str(e)[:20]:
        return make(ERROR, "HTTP 错误", raw)
    return make(ERROR, "连不上客户端接口", raw)
