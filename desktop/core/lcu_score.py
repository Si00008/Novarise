# -*- coding: utf-8 -*-
"""单场评分纯函数（A53）：一场战绩字典进，0-10 分 + S/A/B/C 等级出。

为什么单开一个文件：这个分是用来「看自己趋势」的，不联网、不读配置、不碰 UI，
只吃字典、只吐字典，才好写死断言（main.py 的 --selftest 里直接跑）。

权重（合计 100 分，除 10 得 0-10 分）：
    KDA        50 分，KDA 6 封顶（(击杀+助攻)/死亡，死亡按 1 兜底）
    每分钟补刀  20 分，8 刀/分封顶
    每分钟伤害  20 分，1000/分封顶
    胜负        10 分，赢给满、输给 0

等级：S ≥ 8.5，A ≥ 7.0，B ≥ 5.0，其余 C。

明确不是官方评分，也不是 WeGame 那种对线精算：界面引用时必须带上 NOTE 这句话。
"""
from __future__ import annotations

VERSION = "1.0.0"

NOTE = "本地估算，非官方评分"

# ---- 权重与阈值：全在这一处，改分只改这里 ----
W_KDA = 50.0
W_CS = 20.0
W_DMG = 20.0
W_WIN = 10.0

KDA_CAP = 6.0            # KDA 6.0 及以上满 50 分
CS_PER_MIN_CAP = 8.0     # 每分钟 8 刀及以上满 20 分
DMG_PER_MIN_CAP = 1000.0  # 每分钟 1000 伤害及以上满 20 分

GRADE_S = 8.5
GRADE_A = 7.0
GRADE_B = 5.0


def _num(x, default=0.0):
    """把 None / 字符串 / 布尔都压成 float，脏数据不让它抛异常。"""
    if x is None or isinstance(x, bool):
        return float(default)
    try:
        v = float(x)
    except (TypeError, ValueError):
        return float(default)
    if v != v or v in (float("inf"), float("-inf")):
        return float(default)
    return v


def grade_of(score: float) -> str:
    """分数 → S/A/B/C。"""
    if score >= GRADE_S:
        return "S"
    if score >= GRADE_A:
        return "A"
    if score >= GRADE_B:
        return "B"
    return "C"


def score_match(match: dict) -> dict:
    """一场结构化战绩 → 评分结果。

    入参取 lcu.lol_history 里已有的字段，缺哪个按 0 算：
        kills / deaths / assists / cs / damage / duration_min / win
    返回：
        {"score": 7.6, "grade": "A", "note": NOTE, "parts": {...}}
        parts 里给每项实际得分与算它用的中间量，界面要展示细项时直接取。
    """
    m = match or {}
    k = _num(m.get("kills"))
    d = _num(m.get("deaths"))
    a = _num(m.get("assists"))
    cs = _num(m.get("cs"))
    dmg = _num(m.get("damage"))
    mins = _num(m.get("duration_min"))
    win = bool(m.get("win"))

    # 分钟数为 0（没读到时长）时不拿 0 去做分母，两项按 0 分算，别把一场好局判成 C
    has_time = mins > 0

    kda = (k + a) / max(1.0, d)
    cs_min = (cs / mins) if has_time else 0.0
    dmg_min = (dmg / mins) if has_time else 0.0

    s_kda = W_KDA * min(kda, KDA_CAP) / KDA_CAP
    s_cs = W_CS * min(cs_min, CS_PER_MIN_CAP) / CS_PER_MIN_CAP
    s_dmg = W_DMG * min(dmg_min, DMG_PER_MIN_CAP) / DMG_PER_MIN_CAP
    s_win = W_WIN if win else 0.0

    total100 = s_kda + s_cs + s_dmg + s_win
    score = round(total100 / 10.0, 1)

    return {
        "score": score,
        "grade": grade_of(score),
        "note": NOTE,
        "parts": {
            "kda": round(kda, 2),
            "cs_per_min": round(cs_min, 2),
            "dmg_per_min": round(dmg_min, 1),
            "has_time": has_time,
            "kda_score": round(s_kda, 1),
            "cs_score": round(s_cs, 1),
            "dmg_score": round(s_dmg, 1),
            "win_score": round(s_win, 1),
            "total100": round(total100, 1),
        },
    }


def score_many(rows) -> list:
    """批量：给一组战绩，队尾补上 score / grade，方便界面直接画。"""
    out = []
    for r in rows or []:
        item = dict(r or {})
        res = score_match(item)
        item["score"] = res["score"]
        item["grade"] = res["grade"]
        out.append(item)
    return out
