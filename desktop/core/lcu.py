# -*- coding: utf-8 -*-
"""LCU（英雄联盟客户端）本地接口。

原理：客户端起来后会有 LeagueClientUx.exe 在跑，命令行里带 --app-port 和
--remoting-auth-token。客户端自己开了个只在本机监听的 HTTPS 接口，Basic 认证
（用户名固定 riot，密码就是 token），证书自签。

只读查询：不注入进程、不改客户端文件、不发游戏操作。

== 实测踩过的坑（2026-11 国服客户端，改动前务必看） ==
1. displayName / summonerName 恒为空，名字只在 gameName + tagLine。任何再依赖
   displayName 的判断都会误判「未登录」。
2. 一个机器上可能同时有多个 LeagueClientUx.exe（网吧/多开/旧实例没登录），
   所以这里是遍历所有实例逐个问，谁能给出账号就用谁。
3. 客户端目录里的 lockfile 可能是 0 字节的空文件，端口和 token 只能从进程
   命令行取，别指望 lockfile。
4. 战绩里没有 participantStats 字段，KDA 在 participants[].stats；要靠
   participantIdentities[].player.puuid 找到自己的 participantId 再匹配。
   列表接口（products/.../matches）每场只给本玩家 1 条 participant；
   要看这局 10 个人得走单场详情 /lol-match-history/v1/games/{gameId}，
   2026-11-29 实测该接口给满 10 条（count=10）。
5. 战绩上限约 21 场，请求 endIndex=40 也只回 21 条。gameCount 时有时无：
   2026-11-29 复验没有，2026-12-05 复验又回来了（=21）。别把它当稳定字段。
   拿不到更早的历史（要全量只能走服务端接口，桌面版不做）。
6. /lol-champ-select/v1/session 只在选人阶段可用，其余阶段返回 404
   「No active delegate」，属正常，不能当成故障。
7. gameDuration 是秒；极老版本可能给毫秒，这里按量级兜一下。
8. 段位接口有两种返回形态，而且会同时出现：queueMap 字典（键即
   queueType）与 queues 数组。2026-11-29 只见到 queueMap，2026-12-05
   两个字段同时给出。只认一种会静默返回空，两种都要接。
"""
import base64
import json
import re
import ssl
import urllib.error
import urllib.request

try:
    import psutil
except Exception:            # 没装 psutil 时降级成「永远连不上」，不让程序崩
    psutil = None

_CTX = ssl.create_default_context()
_CTX.check_hostname = False
_CTX.verify_mode = ssl.CERT_NONE

_UX_NAMES = ("leagueclientux.exe", "leagueclient.exe")

# 最近一次探测的现场信息，错误提示要用
_last = {"instances": 0, "port": None, "err": "", "reason": {}, "raw": ""}


def last_reason() -> dict:
    """最近一次取数没拿到的原因（台账 A56 的六型原因码，见 core/lcu_reason.py）。

    成功时返回空 dict。调用方拿它决定「界面怎么写、要不要记日志、要不要弹黄条」，
    不许自己再编「暂无」。
    """
    r = _last.get("reason")
    return dict(r) if isinstance(r, dict) else {}


def _pick(args: str, key: str):
    m = re.search(re.escape(key) + r"=([^\s\"]+)", args)
    return m.group(1) if m else None


def find_clients():
    """列出所有带端口和 token 的客户端实例：[(port, token, pid)]。"""
    out = []
    if psutil is None:
        return out
    for p in psutil.process_iter(["name", "cmdline", "pid"]):
        try:
            name = (p.info.get("name") or "").lower()
            if name not in _UX_NAMES:
                continue
            args = " ".join(p.info.get("cmdline") or [])
            port = _pick(args, "--app-port")
            token = _pick(args, "--remoting-auth-token")
            if port and token:
                out.append((int(port), token, p.info.get("pid")))
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess, ValueError):
            continue
    return out


def find_client():
    """保留旧接口：取第一个实例，没有就 None。"""
    cs = find_clients()
    return (cs[0][0], cs[0][1]) if cs else None


def is_running() -> bool:
    return bool(find_clients())


def _get(port: int, token: str, path: str, timeout: float = 3.0):
    """单实例 GET。返回 dict/list/str；404（当前阶段没数据）返回 None；其它错误抛出。"""
    url = "https://127.0.0.1:%d%s" % (port, path)
    req = urllib.request.Request(url)
    auth = base64.b64encode(("riot:" + token).encode()).decode()
    req.add_header("Authorization", "Basic " + auth)
    req.add_header("Accept", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_CTX) as r:
            body = r.read().decode("utf-8", "ignore")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise
    if not body:
        return {}
    try:
        return json.loads(body)
    except ValueError:
        # 拿到了但不是 JSON：多半客户端更新改了结构（台账 A56 的 format）
        from core import lcu_reason as R
        _last["reason"] = R.make(R.FORMAT, "返回的不是 JSON", body)
        _last["raw"] = body[:160]
        return body


def _any(path: str, timeout: float = 3.0):
    """遍历所有实例，取第一个拿得到数据的。返回 (数据, 端口)，都失败给 (None, None)。

    网吧多开时有的实例没登录、有的接口不认，这里不假设第一个就是对的。

    2026-12-06 改（A56）：失败不再只留一句 err，同时记一条原因码到 _last["reason"]，
    分 private / absent / out_of_phase / error / format / offline 六型 + unknown 兜底，
    由 lcu.last_reason() 取用。正常态（404 / 空响应 / 隐私）不写错误日志。
    """
    from core import lcu_reason as R
    cs = find_clients()
    if not cs:
        _last.update(instances=0, port=None, err="没检测到客户端进程",
                     reason=R.make(R.OFFLINE, "没检测到客户端进程"))
        return None, None

    err = ""
    reason = {}
    for port, token, pid in cs:
        try:
            d = _get(port, token, path, timeout)
        except Exception as e:
            err = "连不上客户端接口：%s" % e
            reason = R.from_exception(e, timeout)
            continue
        if isinstance(d, dict) and d.get("errorCode"):
            err = str(d.get("message") or d.get("errorCode"))
            reason = R.make(R.ERROR, "接口回了错误码",
                            str(d.get("errorCode")) + " " + str(d.get("message") or ""))
            continue
        if d is None:
            err = "接口暂不可用（当前阶段没有这项数据）"
            reason = R.make(R.OUT_OF_PHASE, "当前阶段没有这份数据（404）")
            continue
        _last.update(instances=len(cs), port=port, err="", reason={}, raw="")
        return d, port

    _last.update(instances=len(cs), port=cs[0][0], err=err, reason=reason,
                 raw=(reason or {}).get("raw", ""))
    return None, None


def _account_of(d):
    """返回 (名字, 标签)。名字认 gameName，标签是 tagLine；都空才退到 summonerId。"""
    if not isinstance(d, dict):
        return None, ""
    nm = d.get("displayName") or d.get("gameName") or d.get("name")
    tag = d.get("tagLine") or d.get("gameTag") or ""
    if nm:
        return nm, str(tag or "")
    if d.get("summonerId"):
        return "召唤师 %s" % d.get("summonerId"), ""
    return None, ""


def fetch_status():
    """给页面用的汇总。带上实例数，网吧多开时能看懂为什么。"""
    d, port = _any("/lol-summoner/v1/current-summoner")

    if d is None:
        if not _last["instances"]:
            return {"running": False, "logged_in": False, "instances": 0,
                    "msg": "没检测到英雄联盟客户端（LeagueClientUx.exe）"}
        return {"running": True, "logged_in": False, "instances": _last["instances"],
                "port": _last["port"], "msg": _last["err"] or "客户端已开，但还没登录账号"}

    name, tag = _account_of(d)
    if not name:
        return {"running": True, "logged_in": False, "instances": _last["instances"],
                "port": port, "msg": "客户端已开，但还没登录账号"}

    return {
        "running": True, "logged_in": True,
        "name": name, "tag": tag, "shown": (name + "#" + tag) if tag else name,
        "puuid": (d.get("puuid") if isinstance(d, dict) else None),
        "level": (d.get("summonerLevel") if isinstance(d, dict) else None),
        "icon": (d.get("profileIconId") if isinstance(d, dict) else None),
        "instances": _last["instances"], "port": port, "msg": "",
    }


def fetch_summoner():
    """兼容旧调用：返回 (ok, 账号数据或原因)。"""
    st = fetch_status()
    if st.get("logged_in"):
        return True, {"displayName": st.get("shown"),
                      "summonerLevel": st.get("level"),
                      "profileIconId": st.get("icon")}
    return False, st.get("msg")


def fetch_ranked():
    """段位：把 6 个队列原样交回去，渲染层自己挑重点。

    tier 可能是国服新词（SALT / JADE 之类），这里不翻译、不改写，
    免得把一个真段位猜错成假名字。
    """
    d, _ = _any("/lol-ranked/v1/current-ranked-stats")
    qs = d.get("queues") if isinstance(d, dict) else None
    if not isinstance(qs, list):
        # 2026-11-29 国服实测：这里返回的是 queueMap 字典（键即 queueType），
        # 不是 queues 数组；老版本/部分区服仍是数组。两种都接，否则段位恒空。
        qm = d.get("queueMap") if isinstance(d, dict) else None
        if isinstance(qm, dict):
            qs = []
            for key, val in qm.items():
                if isinstance(val, dict):
                    val = dict(val)
                    val.setdefault("queueType", key)
                    qs.append(val)
        else:
            qs = []
    out = []
    for q in qs:
        if not isinstance(q, dict):
            continue
        tier = str(q.get("tier") or "").upper()
        if not tier or tier == "NONE":
            continue
        out.append({
            "queue": q.get("queueType") or "",
            "tier": tier,
            "division": q.get("division") or "",
            "lp": q.get("leaguePoints") or 0,
            "wins": q.get("wins") or 0,
            "losses": q.get("losses") or 0,
        })
    return out


def fetch_mastery(limit: int = 5):
    """英雄熟练度前 N，按分数排。没数据返回空列表，不抛。"""
    d, _ = _any("/lol-champion-mastery/v1/local-player/champion-mastery")
    arr = d if isinstance(d, list) else []
    items = [x for x in arr if isinstance(x, dict) and x.get("championId")]
    items.sort(key=lambda x: x.get("championPoints") or 0, reverse=True)
    return [{"champion_id": x.get("championId"),
             "level": x.get("championLevel") or 0,
             "points": x.get("championPoints") or 0} for x in items[:limit]]


def _seconds(v):
    """gameDuration 是秒；万一给了毫秒，按量级折回来。"""
    try:
        v = float(v or 0)
    except (TypeError, ValueError):
        return 0
    if v > 100000:          # 明显是毫秒
        v = v / 1000.0
    return int(v)


def fetch_matches(limit: int = 20):
    """最近战绩。每场只挑渲染要用的字段，字段缺了就留空，不让整页崩。

    注意：上限大约 21 场，limit 要更大也没用；更早的历史这条接口给不了。
    """
    st = fetch_status()
    puuid = st.get("puuid")
    if not puuid:
        return []

    d, _ = _any("/lol-match-history/v1/products/lol/%s/matches?begIndex=0&endIndex=%d"
                % (puuid, int(limit)))
    games = ((d.get("games") or {}).get("games") if isinstance(d, dict) else None)
    if not isinstance(games, list):
        return []

    out = []
    for g in games:
        if not isinstance(g, dict):
            continue
        my_pid = None
        for it in (g.get("participantIdentities") or []):
            player = (it or {}).get("player") or {}
            if player.get("puuid") == puuid:
                my_pid = it.get("participantId")
                break
        parts = g.get("participants") or []
        me = None
        if my_pid is not None:
            me = next((p for p in parts if isinstance(p, dict)
                       and p.get("participantId") == my_pid), None)
        if me is None and parts:
            me = parts[0] if isinstance(parts[0], dict) else None
        me = me or {}

        # 旧版本把统计挂在 game.participantStats，这里一并兜住
        stats = me.get("stats")
        if not isinstance(stats, dict):
            stats = g.get("participantStats") if isinstance(g.get("participantStats"), dict) else {}

        lane = ""
        tl = me.get("timeline")
        if isinstance(tl, dict):
            lane = tl.get("lane") or tl.get("role") or ""

        out.append({
            "game_id": g.get("gameId"),
            "time": g.get("gameCreationDate") or "",
            "champion_id": me.get("championId"),
            "kills": stats.get("kills") or 0,
            "deaths": stats.get("deaths") or 0,
            "assists": stats.get("assists") or 0,
            "win": bool(stats.get("win")),
            "queue_id": g.get("queueId"),
            "duration_min": int(round(_seconds(g.get("gameDuration")) / 60.0)),
            "lane": lane,
            # 2026-11-30 补：渲染要「补刀 / 伤害 / 英雄等级」，都在同一个 stats 里，
            # 放在这里算完交给页面，页面不再自己碰原始 JSON。
            "cs": (stats.get("totalMinionsKilled") or 0) + (stats.get("neutralMinionsKilled") or 0),
            "damage": stats.get("totalDamageDealtToChampions") or 0,
            "champ_level": stats.get("champLevel") or 0,
        })
    # endIndex 是含端点的：要 20 场它回 21 条（实测 endIndex=10 回 11 场）。
    # 页面写「近 20 场」就得真的只有 20 行，多出来的在这里截掉，不让文案骗人。
    try:
        return out[:int(limit)]
    except (TypeError, ValueError):
        return out


def fetch_phase() -> str:
    """只问当前阶段，一次请求。

    【2026-12-05 加】定时器每轮都要知道阶段，原来 fetch_live 一并问 session，
    大厅里等于白多一次请求。拆出来给定时器用，压力少一半。
    """
    ph, _ = _any("/lol-gameflow/v1/gameflow-phase")
    if isinstance(ph, str):
        return ph
    if isinstance(ph, dict):
        return str(ph.get("phase") or "")
    return ""


def fetch_live(phase: str = None):
    """实时状态：阶段、队列、场上人数。选人阶段才有 champ-select 数据。

    【2026-12-05 改】不在选人 / 对局里时，只回阶段就结束：原来每 6 秒都额外
    问一次 /lol-gameflow/v1/session，大厅里那一次全是空的。请求量按实测
    从「每轮 2 次」降到「每轮 1 次」。
    """
    if phase is None:
        phase = fetch_phase()

    if phase not in ("ChampSelect", "InProgress"):
        return {"phase": phase, "queue": "", "queue_id": None, "players": 0}

    s, _ = _any("/lol-gameflow/v1/session")
    s = s if isinstance(s, dict) else {}
    data = s.get("gameData") if isinstance(s.get("gameData"), dict) else {}
    queue = data.get("queue") if isinstance(data.get("queue"), dict) else {}
    picks = data.get("playerChampionSelections")
    return {
        "phase": phase,
        "queue": queue.get("name") or "",
        "queue_id": queue.get("id"),
        "players": len(picks) if isinstance(picks, list) else 0,
    }
