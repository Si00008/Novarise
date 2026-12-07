# -*- coding: utf-8 -*-
"""对局快照与玩家档案的本地存档（台账 A41 / A54）。

为什么单独存文件：

  · 选人阶段一过，champ-select session 立刻 404，那份「这一局双方 10 人」只在
    内存里活几十秒；结算阶段 theirTeam 还只回 3 人、summonerName 恒空。所以
    「打完了还想看这一局有谁」只能靠自己先存下来——这是 A41 的那个坑。
  · 查过的玩家近 10 场同理：LCU 只回最近 20 场左右，不存就永远只剩当下这一次。
  · 两份都是缓存，不是用户手写的数据：不塞进 data.json、不参与 DATA_VERSION 的
    兼容判断、不跟着备份导出一起变大（与 core/lol_history.py 同一口径）。

两个文件（都落在 data_root 指向的目录）：

  bp_snapshots.json  {"since", "games": [...]}    一局一条，按 sid 覆盖更新，CAP 200
  lol_profiles.json  {"since", "players": {...}}  一人一条，按 puuid 覆盖，每人 CAP 10 场

sid 怎么来：champ-select 的 session 不带 gameId，所以用「我方 5 人 puuid 排序后
的哈希 + 30 分钟时间档」造一个。同一局里每 1.5 秒轮询一次都是同一个 sid，英雄和
ban 逐步补全全靠覆盖更新；两局之间若同队且间隔不到 30 分钟，会被并成一局——这是
已知取舍：宁可覆盖，也不把同一局堆成十几条。
"""
import datetime
import hashlib
import json
import os
import time

SNAP_FILE = "bp_snapshots.json"
PROF_FILE = "lol_profiles.json"

SNAP_CAP = 200          # 最多留 200 局，再多丢最旧的
PROF_CAP = 10           # 每个玩家留最近 10 场（与档案页一致）
PROF_MAX = 500          # 最多记 500 个 puuid，防长期使用把文件撑大

SLOT_SEC = 1800         # sid 的时间档：30 分钟

# 只存画图要用的字段：brief 是慢层缓存，随会话失效，不该进档
_ROW_KEYS = ("cell", "side", "pos", "puuid", "summoner_id", "name",
             "champion_id", "champion", "locked", "picking", "me", "party", "reason")


def _now() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def _path(folder: str, name: str) -> str:
    return os.path.join(folder or "", name)


def _empty_snaps() -> dict:
    return {"since": "", "games": []}


def _empty_profs() -> dict:
    return {"since": "", "players": {}}


def _load(folder: str, name: str, empty) -> dict:
    """读档。没有 / 坏档 / 结构不对，一律当空档，绝不因此让页面报错。"""
    p = _path(folder, name)
    if not folder or not os.path.exists(p):
        return empty()
    try:
        with open(p, "r", encoding="utf-8") as f:
            d = json.load(f)
    except Exception:
        return empty()
    if not isinstance(d, dict):
        return empty()
    out = empty()
    out["since"] = str(d.get("since") or "")
    if "games" in out:
        games = d.get("games")
        out["games"] = [g for g in games if isinstance(g, dict)] if isinstance(games, list) else []
    else:
        players = d.get("players")
        if isinstance(players, dict):
            out["players"] = {str(k): v for k, v in players.items() if isinstance(v, dict)}
    return out


def _save(folder: str, name: str, obj: dict) -> None:
    if not folder:
        return
    os.makedirs(folder, exist_ok=True)
    p = _path(folder, name)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(obj, ensure_ascii=False, indent=1))
    os.replace(tmp, p)


# ---------------- 本局快照 ----------------

def snap_id(snap, at=None) -> str:
    """给这一局造一个 id：我方 5 人 puuid 排序哈希 + 30 分钟时间档。

    没有 puuid（客户端一个人都没给）就返回空串，调用方据此不落档。
    """
    rows = (snap or {}).get("blue")
    blues = sorted(str(r.get("puuid") or "") for r in (rows or []) if r.get("puuid"))
    if not blues:
        return ""
    base = hashlib.sha1("|".join(blues).encode("utf-8")).hexdigest()[:8]
    slot = int((at if at is not None else time.time()) // SLOT_SEC)
    return "%s-%d" % (base, slot)


def _rows(rows) -> list:
    out = []
    for r in rows or []:
        if not isinstance(r, dict):
            continue
        out.append({k: r.get(k) for k in _ROW_KEYS if k in r})
    return out


def _bans(bans) -> dict:
    b = bans if isinstance(bans, dict) else {}
    out = {}
    for side in ("blue", "red"):
        arr = []
        for c in (b.get(side) or []):
            if isinstance(c, dict):
                arr.append({"id": c.get("id") or 0, "name": str(c.get("name") or "")})
            elif isinstance(c, int):
                arr.append({"id": c, "name": ""})
        out[side] = arr
    return out


def record_snap(folder: str, snap, at=None) -> dict:
    """把当前选人快照写进档，返回 {"added", "count", "sid"}。

    同一 sid 覆盖更新（英雄、ban 是逐步补全的），不同 sid 插到最前。
    """
    if not folder or not isinstance(snap, dict) or not snap.get("ok"):
        return {"added": 0, "count": 0, "sid": ""}
    sid = snap_id(snap, at)
    if not sid:
        return {"added": 0, "count": 0, "sid": ""}

    cur = _load(folder, SNAP_FILE, _empty_snaps)
    games = [g for g in cur["games"] if str(g.get("sid")) != sid]
    added = 1 if len(games) == len(cur["games"]) else 0

    blue = _rows(snap.get("blue"))
    red = _rows(snap.get("red"))
    entry = {
        "sid": sid,
        "ts": _now(),
        "my_cell": snap.get("my_cell"),
        "phase": str(snap.get("phase") or ""),
        "phase_label": str(snap.get("phase_label") or ""),
        "blue": blue,
        "red": red,
        "bans": _bans(snap.get("bans")),
        # 10 人齐不齐：结算后回看时据此提示「这一局只存到 N 人」
        "complete": (sum(1 for r in blue if r.get("puuid")) == 5
                     and sum(1 for r in red if r.get("puuid")) == 5),
    }
    games.insert(0, entry)
    games = games[:SNAP_CAP]
    since = cur["since"] or _now()
    _save(folder, SNAP_FILE, {"since": since, "games": games})
    return {"added": added, "count": len(games), "sid": sid}


def recent_snap(folder: str):
    """最近一局快照；没有就返回 None。"""
    games = _load(folder, SNAP_FILE, _empty_snaps)["games"]
    return games[0] if games else None


def snap_count(folder: str) -> int:
    return len(_load(folder, SNAP_FILE, _empty_snaps)["games"])


# ---------------- 玩家档案 ----------------

def record_profile(folder: str, puuid: str, name: str, res) -> dict:
    """把一次查到的近 10 场按 puuid 覆盖写进档。

    res 就是 lcu_extra.fetch_player_matches 的返回；只有 ok 且真有对局才写，
    失败不落档——免得把人一时读不到记成「这个人是空的」。
    """
    puuid = str(puuid or "")
    if not folder or not puuid or not isinstance(res, dict):
        return {"ok": False, "count": 0}
    games = res.get("games")
    if not res.get("ok") or not isinstance(games, list) or not games:
        return {"ok": False, "count": 0}

    cur = _load(folder, PROF_FILE, _empty_profs)
    players = dict(cur["players"])
    players[puuid] = {
        "name": str(name or ""),
        "ts": _now(),
        "games": [g for g in games if isinstance(g, dict)][:PROF_CAP],
    }
    if len(players) > PROF_MAX:
        # 超上限只留最近写过的若干个
        ordered = sorted(players.items(), key=lambda kv: str(kv[1].get("ts") or ""), reverse=True)
        players = dict(ordered[:PROF_MAX])
    since = cur["since"] or _now()
    _save(folder, PROF_FILE, {"since": since, "players": players})
    return {"ok": True, "count": len(players)}


def load_profile(folder: str, puuid: str) -> dict:
    """读某个人的存档；没有就返回 {}。"""
    if not folder or not puuid:
        return {}
    return _load(folder, PROF_FILE, _empty_profs)["players"].get(str(puuid)) or {}


def profile_count(folder: str) -> int:
    return len(_load(folder, PROF_FILE, _empty_profs)["players"])
