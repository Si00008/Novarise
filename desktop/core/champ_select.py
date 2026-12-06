# -*- coding: utf-8 -*-
"""选人阶段快照（台账 A45 / A46 / A47 / A50 的数据层）。

只要一份能直接画图的快照，不在界面里碰原始 JSON：

  · 两方各 5 人：cellId 0-4 蓝方、5-9 红方，左右同行即同席位（A46）
  · 每人当前英雄、三态（空 / 预选 / 已锁定）、是否正在选（A50）
  · 双方 ban 列表、阶段名与剩余秒数（A50）
  · 读不到（不在选人 / 客户端没开 / 接口出错）不抛异常，返回 ok=False + 原因码（A56）

实测约束（2026-12-03 抓包）：
  · myTeam 满 5 人；theirTeam 结算阶段只回 3 人、summonerName 恒空——缺的人画「—」，
    不补人不造数（A41 的坑，这里只保证「有几个人画几个人」）
  · actions 是二维数组，一个 cell 可能有多条；completed=True 才算落定
  · timer.adjustedTimeLeftInPhase 是毫秒
"""
import time

from core import lcu
from core import lcu_reason as R

SIDE_BLUE = "blue"
SIDE_RED = "red"

PHASE_CN = {
    "PLANNING": "禁用阶段",
    "BAN_PICK": "选人阶段",
    "FINALIZATION": "确认阶段",
    "GAME_STARTING": "即将开始",
}

POS_CN = {
    "top": "上单", "jungle": "打野", "middle": "中单",
    "bottom": "下路", "utility": "辅助",
}

# 快层缓存：只缓存「上一次快照的时间戳」，给界面判断 1.5 秒够不够用（A47）
_last_fetch = {"at": 0.0, "ok": False}


def _pos_label(member, cell):
    pos = str((member or {}).get("assignedPosition") or "").strip().lower()
    if pos in POS_CN:
        return POS_CN[pos]
    # A46：分路为空就写 P1-P5 席位号，绝不按 cellId 猜成上单打野
    return "P%d" % (cell % 5 + 1)


def _picker_of(actions, cell):
    """从 actions 里找出这个 cell 的选人动作：返回 (champion_id, locked, picking)。"""
    champ, locked, picking = 0, False, False
    for group in actions or []:
        if not isinstance(group, list):
            continue
        for a in group:
            if not isinstance(a, dict):
                continue
            if a.get("actorCellId") != cell:
                continue
            if str(a.get("type") or "").lower() != "pick":
                continue
            cid = int(a.get("championId") or 0)
            if a.get("completed"):
                locked = True
                if cid:
                    champ = cid
            elif a.get("isInProgress"):
                picking = True
                if cid:
                    champ = cid
    return champ, locked, picking


def _bans_of(actions, side):
    """按动作顺序收这一方的 ban（completed 的才算），最多 5 个。"""
    out = []
    for group in actions or []:
        if not isinstance(group, list):
            continue
        for a in group:
            if not isinstance(a, dict):
                continue
            if str(a.get("type") or "").lower() != "ban":
                continue
            cell = a.get("actorCellId")
            if not isinstance(cell, int):
                continue
            mine = (cell < 5) if side == SIDE_BLUE else (cell >= 5)
            if not mine:
                continue
            cid = int(a.get("championId") or 0)
            if a.get("completed") and cid:
                out.append(cid)
    return out[:5]


def _acting(actions):
    """正在选的那个人（有且只有一个 isInProgress 的 pick/ban 动作）。"""
    for group in actions or []:
        if not isinstance(group, list):
            continue
        for a in group:
            if isinstance(a, dict) and a.get("isInProgress") and a.get("actorCellId") is not None:
                try:
                    return int(a.get("actorCellId"))
                except (TypeError, ValueError):
                    return None
    return None


def _seat(cell, side, member, actions, my_cell):
    member = member if isinstance(member, dict) else None
    champ, locked, picking = _picker_of(actions, cell)
    if member is None:
        # A41 / A56：客户端没给这个人，就画「—」，并且说清是「客户端没给」
        return {"cell": cell, "side": side, "pos": "P%d" % (cell % 5 + 1),
                "puuid": "", "summoner_id": None, "name": "", "champion_id": 0,
                "champion": "", "locked": False, "picking": False,
                "me": False, "party": False, "brief": None,
                "reason": R.make(R.ABSENT, "这一侧客户端只回了部分席位")}
    intent = int(member.get("championPickIntent") or 0)
    cid = champ or intent
    return {
        "cell": cell, "side": side, "pos": _pos_label(member, cell),
        "puuid": str(member.get("puuid") or ""),
        "summoner_id": member.get("summonerId"),
        "name": "",
        "champion_id": cid,
        "champion": "",
        "locked": locked,
        "picking": picking,
        "me": (cell == my_cell),
        "party": False,
        "brief": None,
        "reason": None,
    }


def normalize(session, my_cell=None, champs=None, names=None, party_puuids=None) -> dict:
    """把 champ-select session 折成一份能直接画图的快照（纯函数，可单测）。

    champs: {championId: 名字}；names: {puuid: 昵称}（慢层补）；party_puuids: 与我组排的 puuid 集合。
    """
    champs = champs or {}
    names = names or {}
    party = set(party_puuids or ())
    s = session if isinstance(session, dict) else {}
    actions = s.get("actions") or []
    t = s.get("timer") if isinstance(s.get("timer"), dict) else {}
    phase = str(t.get("phase") or s.get("timerPhase") or "").upper()
    try:
        left_ms = float(t.get("adjustedTimeLeftInPhase") or 0)
    except (TypeError, ValueError):
        left_ms = 0.0
    try:
        total_ms = float(t.get("totalTimeInPhase") or 0)
    except (TypeError, ValueError):
        total_ms = 0.0

    mine = s.get("myTeam") if isinstance(s.get("myTeam"), list) else []
    theirs = s.get("theirTeam") if isinstance(s.get("theirTeam"), list) else []
    by_cell = {}
    for m in list(mine) + list(theirs):
        if isinstance(m, dict) and isinstance(m.get("cellId"), int):
            by_cell[m["cellId"]] = m
    if my_cell is None:
        try:
            my_cell = int(s.get("localPlayerCellId"))
        except (TypeError, ValueError):
            my_cell = None

    def build(lo, hi, side):
        rows = []
        for cell in range(lo, hi + 1):
            row = _seat(cell, side, by_cell.get(cell), actions, my_cell)
            if row["puuid"]:
                row["name"] = str(names.get(row["puuid"]) or "")
                row["party"] = row["puuid"] in party
            if row["champion_id"]:
                row["champion"] = str(champs.get(row["champion_id"]) or "")
            rows.append(row)
        return rows

    blue = build(0, 4, SIDE_BLUE)
    red = build(5, 9, SIDE_RED)
    bans = {SIDE_BLUE: _bans_of(actions, SIDE_BLUE), SIDE_RED: _bans_of(actions, SIDE_RED)}

    return {
        "ok": True,
        "phase": phase,
        "phase_label": PHASE_CN.get(phase, phase or "选人阶段"),
        "left": int(round(left_ms / 1000.0)) if left_ms else 0,
        "total": int(round(total_ms / 1000.0)) if total_ms else 0,
        "my_cell": my_cell,
        "acting": _acting(actions),
        "blue": blue,
        "red": red,
        "bans": {SIDE_BLUE: [{"id": c, "name": str(champs.get(c) or "")} for c in bans[SIDE_BLUE]],
                 SIDE_RED: [{"id": c, "name": str(champs.get(c) or "")} for c in bans[SIDE_RED]]},
    }


def empty(reason=None) -> dict:
    return {"ok": False, "phase": "", "phase_label": "", "left": 0, "total": 0,
            "my_cell": None, "acting": None, "blue": [], "red": [],
            "bans": {SIDE_BLUE: [], SIDE_RED: []},
            "reason": reason or R.make(R.OUT_OF_PHASE, "不在选人阶段")}


def fetch_snapshot(champs=None, names=None, party_puuids=None) -> dict:
    """读一次 /lol-champ-select/v1/session。读不到按原因码返回，不抛异常（A45）。"""
    # 先在门口分开「客户端没开」和「不在选人」：fetch_phase() 拿不到东西时返回空串，
    # 直接往下走会一律记成 out_of_phase，界面就会把「没开客户端」说成「不在选人」（A56）。
    if not lcu.is_running():
        return empty(R.make(R.OFFLINE, "没找到英雄联盟客户端"))
    ph = lcu.fetch_phase()
    if ph != "ChampSelect":
        r = lcu.last_reason()
        if r and r.get("code") == R.OFFLINE:
            return empty(r)
        return empty(R.make(R.OUT_OF_PHASE, "当前阶段：%s" % (ph or "未知")))
    s, _port = lcu._any("/lol-champ-select/v1/session", timeout=2.5)
    _last_fetch.update(at=time.time(), ok=isinstance(s, dict))
    if isinstance(s, dict):
        return normalize(s, champs=champs, names=names, party_puuids=party_puuids)
    r = lcu.last_reason()
    if not r:
        r = R.make(R.UNKNOWN, "接口没返回内容", "")
    elif r.get("code") == R.OUT_OF_PHASE:
        # 刚离开选人：阶段问到 ChampSelect，但 session 已 404，属正常
        r = R.make(R.OUT_OF_PHASE, "刚离开选人阶段（session 已 404）")
    return empty(r)


def last_fetch_at() -> float:
    return float(_last_fetch.get("at") or 0.0)
