# -*- coding: utf-8 -*-
"""战绩的本地累积库。

LCU 的战绩接口只回最近 20 场左右（实测 gameCount 20 / 21），没有翻页、也没有
更早的历史，`begIndex` / `endIndex` 全部无效。想要「完整生涯」只有一条路：
每次读到就并进来，按 gameId 去重，攒成自己的库。

单独存 `lol_matches.json`，不塞进 data.json——它是缓存，不是用户手写的数据，
不该跟着备份 / 导出一起变大，也不该掺进 DATA_VERSION 的兼容判断。
"""
import datetime
import json
import os

FILE_NAME = "lol_matches.json"
CAP = 5000                      # 单账号最多留 5000 场，再多也只丢最旧的


def path_of(folder: str) -> str:
    return os.path.join(folder, FILE_NAME)


def _empty() -> dict:
    return {"since": "", "games": []}


def load(folder: str) -> dict:
    """读库。坏档 / 没有都当空库，绝不因此让页面报错。"""
    p = path_of(folder or "")
    if not folder or not os.path.exists(p):
        return _empty()
    try:
        with open(p, "r", encoding="utf-8") as f:
            d = json.load(f)
    except Exception:
        return _empty()
    if not isinstance(d, dict):
        return _empty()
    games = d.get("games")
    if not isinstance(games, list):
        games = []
    return {"since": str(d.get("since") or ""), "games": [g for g in games if isinstance(g, dict)]}


def since_text(since: str) -> str:
    """首收时间 → 「12-02 22:05」。桌面里所有时点都不带年份，栏位太窄。"""
    s = str(since or "")
    if len(s) >= 16 and s[4] == "-" and s[7] == "-":
        return s[5:10] + " " + s[11:16]
    return ""


def record(folder: str, matches) -> dict:
    """把这次读到的战绩并进库，返回 {"count", "added", "since", "since_text"}。

    按 game_id 去重：同一场每次刷新都会读到，重复写会让「已收录 N 场」虚高。
    """
    cur = load(folder)
    seen = {str(g.get("game_id")) for g in cur["games"] if g.get("game_id") is not None}
    added = 0
    fresh = []
    for m in (matches or []):
        if not isinstance(m, dict):
            continue
        gid = m.get("game_id")
        if gid is None or str(gid) in seen:
            continue
        seen.add(str(gid))
        fresh.append(m)
        added += 1

    if added:
        games = fresh + cur["games"]
        since = cur["since"]
        if not since:
            since = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        games = games[:CAP]
        _save(folder, {"since": since, "games": games})
        cur = {"since": since, "games": games}

    return {"count": len(cur["games"]), "added": added,
            "since": cur["since"], "since_text": since_text(cur["since"])}


def _save(folder: str, d: dict) -> None:
    if not folder:
        return
    os.makedirs(folder, exist_ok=True)
    p = path_of(folder)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(d, ensure_ascii=False, indent=1))
    os.replace(tmp, p)
