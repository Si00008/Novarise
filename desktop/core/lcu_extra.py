# -*- coding: utf-8 -*-
"""冉星 · LCU 必做项的补充函数（独立模块，不改原 core/lcu.py）

用法：放到 桌面版/0.0.0/core/lcu_extra.py，页面里 from core import lcu_extra 即可。
依赖原模块的 _any()（它已处理多实例、404、errorCode）。
"""
from core import lcu


_CHAMP = {"map": {}, "at": 0.0}


def fetch_champion_map(ttl=86400.0):
    """英雄 id -> 名字。带内存缓存；取不到返回空 dict，调用方自己兜底。"""
    import time
    now = time.time()
    if _CHAMP["map"] and now - _CHAMP["at"] < ttl:
        return _CHAMP["map"]
    d, _ = lcu._any("/lol-game-data/assets/v1/champion-summary.json", timeout=8.0)
    if not isinstance(d, list):
        return _CHAMP["map"]
    m = {}
    for x in d:
        if isinstance(x, dict) and isinstance(x.get("id"), int) and x.get("id") > 0:
            m[x["id"]] = x.get("name") or x.get("alias") or str(x["id"])
    if m:
        _CHAMP["map"] = m
        _CHAMP["at"] = now
    return m


def fetch_ranked_all():
    """段位：兼容两种返回形态（queues 数组 / queueMap 字典）。

    原 fetch_ranked() 只认数组，一旦服务端给字典就直接返回空——
    这是上次留下的隐患，这里做兼容版，不改原函数。
    """
    d, _ = lcu._any("/lol-ranked/v1/current-ranked-stats")
    if not isinstance(d, dict):
        return []

    rows = None
    if isinstance(d.get("queues"), list):
        rows = d["queues"]
    elif isinstance(d.get("queueMap"), dict):
        rows = []
        for k, v in d["queueMap"].items():
            if isinstance(v, dict):
                item = dict(v)
                if not item.get("queueType"):
                    item["queueType"] = k
                rows.append(item)
    if not isinstance(rows, list):
        return []

    out = []
    for q in rows:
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


def fetch_game_detail(game_id, limit_players=10, timeout=6.0):
    """单场详情（必做第 5 组）。

    返回 {"game_id", "players": [...], "count"}。
    国服这条接口可能只给本玩家 1 条 participant，也可能给满 10 条，
    这里不假设人数：有几条给几条，调用方按 count 决定怎么画。
    """
    if not game_id:
        return {"game_id": None, "players": [], "count": 0}
    d, _ = lcu._any("/lol-match-history/v1/games/%s" % game_id, timeout=timeout)
    if not isinstance(d, dict):
        return {"game_id": game_id, "players": [], "count": 0}

    parts = d.get("participants") if isinstance(d.get("participants"), list) else []
    idents = d.get("participantIdentities") if isinstance(d.get("participantIdentities"), list) else []

    who = {}
    for it in idents:
        if not isinstance(it, dict):
            continue
        pid = it.get("participantId")
        pl = it.get("player") if isinstance(it.get("player"), dict) else {}
        nm = pl.get("gameName") or pl.get("summonerName") or pl.get("displayName") or ""
        tag = pl.get("tagLine") or ""
        if nm and tag:
            nm = str(nm) + "#" + str(tag)
        who[pid] = {"puuid": pl.get("puuid"), "name": str(nm)}

    out = []
    for p in parts[:limit_players]:
        if not isinstance(p, dict):
            continue
        pid = p.get("participantId")
        st = p.get("stats") if isinstance(p.get("stats"), dict) else {}
        tl = p.get("timeline") if isinstance(p.get("timeline"), dict) else {}
        extra = who.get(pid) or {}
        out.append({
            "participant_id": pid,
            "puuid": extra.get("puuid"),
            "name": extra.get("name") or "",
            "champion_id": p.get("championId"),
            "team_id": p.get("teamId"),
            "lane": tl.get("lane") or tl.get("role") or "",
            "kills": st.get("kills") or 0,
            "deaths": st.get("deaths") or 0,
            "assists": st.get("assists") or 0,
            "win": bool(st.get("win")),
            "gold": st.get("goldEarned") or 0,
            "damage": st.get("totalDamageDealtToChampions") or 0,
        })
    return {"game_id": game_id, "players": out, "count": len(out)}


def fetch_teammate_matches(puuid, limit=5):
    """按 puuid 查任意玩家的最近战绩（用于「队友战绩」）。查不到返回空列表。"""
    if not puuid:
        return []
    d, _ = lcu._any(
        "/lol-match-history/v1/products/lol/%s/matches?begIndex=0&endIndex=%d" % (puuid, int(limit)),
        timeout=6.0)
    games = ((d.get("games") or {}).get("games") if isinstance(d, dict) else None)
    if not isinstance(games, list):
        return []
    out = []
    for g in games:
        if not isinstance(g, dict):
            continue
        out.append({
            "game_id": g.get("gameId"),
            "time": g.get("gameCreationDate") or "",
            "queue_id": g.get("queueId"),
            "duration_min": int((g.get("gameDuration") or 0) / 60),
        })
    return out


# ==================================================================
# 2026-12-02 追加：战利品（大厅·自己）与队友（选人/对局）
#
# 依据：2026-12-02 网吧机真实抓包（28 条 loot、对局中 10 人 gameflow）。
# 两条硬边界，写进代码免得以后又被当成 bug：
#   1. 战绩只有本地缓存，最多 20~21 场，begIndex 不生效，翻不到更早；
#   2. 队友只给「段位 + 胜场数 + 近 10 场概览」，他的负场字段国服恒为 0，
#      所以队友那一侧算不出胜率，只能用胜场数与近况指标说话。
# ==================================================================

# 战利品类型中文：没收录的原样显示，不猜
LOOT_CN = {
    "CHAMPION": "英雄", "SKIN": "皮肤", "SKIN_RENTAL": "皮肤租赁",
    "CHEST": "宝箱", "MATERIAL": "材料", "CURRENCY": "货币",
    "EMOTE": "表情", "WARD_SKIN": "守卫皮肤", "SUMMONERICON": "召唤师图标",
    "STATSTONE": "图标", "TOURNAMENT_FLAG": "旗帜", "TOURNAMENT_TROPHY": "奖杯",
    "BUNDLE": "礼包", "PROMO": "活动道具",
}

# 队友位置中文
POS_CN = {
    "TOP": "上单", "JUNGLE": "打野", "MIDDLE": "中单", "MID": "中单",
    "BOTTOM": "下路", "ADC": "下路", "UTILITY": "辅助", "SUPPORT": "辅助",
    "FILL": "补位",
}


def fetch_loot():
    """战利品汇总：总件数 / 按类型分组 / 可分解价值 / 新获得。

    接口 /lol-loot/v1/player-loot 返回数组，实测（2026-12-02）28 条，
    单条字段 lootId / type / rarity / count / localizedName / itemDesc /
    disenchantValue / upgradeEssenceValue / redeemableStatus / isNew。
    没数据返回 None（页面据此显示占位，不当成故障）。
    """
    d, _ = lcu._any("/lol-loot/v1/player-loot", timeout=6.0)
    if not isinstance(d, list):
        return None

    total = 0        # 条目数：一行战利品算一件，跟「共 N 件」的口径对齐
    pieces = 0       # 各条 count 之和，蓝色精萃这类一次几百的用它才准
    kinds = 0
    value = 0
    new = 0
    groups = {}
    for x in d:
        if not isinstance(x, dict):
            continue
        t = str(x.get("type") or "").upper() or "OTHER"
        try:
            n = int(x.get("count") or 1)
        except (TypeError, ValueError):
            n = 1
        total += 1
        pieces += n
        kinds += 1
        value += int(x.get("disenchantValue") or 0) * n
        if x.get("isNew"):
            new += 1
        g = groups.setdefault(t, {"type": t, "count": 0, "kinds": 0, "value": 0})
        g["count"] += n
        g["kinds"] += 1
        g["value"] += int(x.get("disenchantValue") or 0) * n

    rows = sorted(groups.values(), key=lambda g: -g["count"])
    for g in rows:
        g["label"] = LOOT_CN.get(g["type"], g["type"])
    return {"total": total, "pieces": pieces, "groups_n": len(rows),
            "kinds": kinds, "value": value, "new": new, "groups": rows}


def _brief_of(m: dict) -> dict:
    """把一处队伍成员（champ-select 或 gameflow）统一成同一种结构。"""
    return {
        "puuid": m.get("puuid") or "",
        "summoner_id": m.get("summonerId") or m.get("summonerIdLong") or None,
        "champion_id": m.get("championId") or 0,
        "cell": m.get("cellId") or m.get("teamParticipantId") or 0,
        "position": (m.get("assignedPosition") or m.get("selectedPosition")
                     or m.get("selectedRole") or ""),
    }


def fetch_party_puuids():
    """这一局跟自己组队的人（puuid 集合）。

    唯一来源是 lobby 的 members。实测（2026-12-02）这个接口只在「大厅等候 /
    选人」阶段存在，结算阶段 /lol-lobby/v2/lobby 直接 404 LOBBY_NOT_FOUND，
    所以拿不到就返回空集，不猜、不拿 champion-select 里的相邻位置凑数——
    组队标记宁可没有，也不能标错人。
    """
    out = set()
    for path in ("/lol-lobby/v2/lobby", "/lol-lobby/v2/lobby/members"):
        d, _ = lcu._any(path, timeout=3.0)
        items = None
        if isinstance(d, dict):
            items = d.get("members")
            party = d.get("party")
            if items is None and isinstance(party, dict):
                items = party.get("members")
        elif isinstance(d, list):
            items = d
        for m in (items or []):
            if isinstance(m, dict) and m.get("puuid"):
                out.add(m["puuid"])
        if out:
            break
    return out


def fetch_team():
    """这一局的双方阵容（我方 + 对方，一起返回）。

    选人阶段（ChampSelect）走 /lol-champ-select/v1/session 的 myTeam + theirTeam；
    其余阶段 champ-select 会 404，回退 gameflow session 的 gameData.teamOne /
    teamTwo（实测含 summonerId / puuid / championId / selectedPosition；
    summonerName 国服恒空，名字要另查）。

    每行带 side：1 = 我方，2 = 对方。页面把两边放同一张卡、按 side 分小标题，
    自己那一行再由页面高亮标「我」。

    人数不补：实测结算阶段 teamTwo 只回 3 人，缺的位置由页面画「—」，
    这里绝不凭空造行——没有的数据就是没有。
    """
    cur, _ = lcu._any("/lol-summoner/v1/current-summoner", timeout=4.0)
    me_puuid = cur.get("puuid") if isinstance(cur, dict) else None

    rows = []
    source = ""

    cs, _ = lcu._any("/lol-champ-select/v1/session", timeout=4.0)
    if isinstance(cs, dict):
        for side, key in ((1, "myTeam"), (2, "theirTeam")):
            for m in (cs.get(key) or []):
                if isinstance(m, dict) and (m.get("puuid") or m.get("summonerId")):
                    r = _brief_of(m)
                    r["side"] = side
                    rows.append(r)
        if rows:
            source = "select"

    if not rows:
        gf, _ = lcu._any("/lol-gameflow/v1/session", timeout=4.0)
        data = (gf.get("gameData") if isinstance(gf, dict) else None) or {}
        for side, key in ((1, "teamOne"), (2, "teamTwo")):
            for m in (data.get(key) or []):
                if isinstance(m, dict) and (m.get("puuid") or m.get("summonerId")):
                    r = _brief_of(m)
                    r["side"] = side
                    rows.append(r)
        if rows:
            source = "game"

    party = fetch_party_puuids()
    for r in rows:
        r["me"] = bool(me_puuid and r.get("puuid") == me_puuid)
        # 组队关系只在 lobby 里存在，结算阶段读不到就一个都不标（空集 → 全 False）
        r["mate"] = bool(party and r.get("puuid") in party and not r["me"])
        r["pos_label"] = POS_CN.get(str(r.get("position") or "").upper(),
                                    str(r.get("position") or "") or "—")
    # 我方整体在前、自己在最前，其余按选人格子号；对方跟在后面
    rows.sort(key=lambda r: (r.get("side") or 2, not r["me"], r.get("cell") or 0))
    # 故意返回 dict 而不是 (rows, source)：run_async 把「(bool, …) 二元组」当成
    # ok/fail 协议，返回二元组容易被它当成分支开关，dict 没有歧义。
    return {"rows": rows, "source": source}


def _parse_matches(games, puuid):
    """列表接口里每场只有 1 条 participant（就是被查的这个人），

    所以不需要按 puuid 找 participantId，直接取第 0 条即可。
    与 core/lcu.py 的 fetch_matches 不同：那个是「查自己」，这里要能查任何人。
    """
    out = []
    for g in games or []:
        if not isinstance(g, dict):
            continue
        parts = g.get("participants") or []
        me = next((p for p in parts if isinstance(p, dict)), None) or {}
        st = me.get("stats") if isinstance(me.get("stats"), dict) else {}
        try:
            dur = float(g.get("gameDuration") or 0)
        except (TypeError, ValueError):
            dur = 0
        if dur > 100000:            # 毫秒量级，折回秒
            dur /= 1000.0
        out.append({
            "game_id": g.get("gameId"),
            "win": bool(st.get("win")),
            "kills": st.get("kills") or 0,
            "deaths": st.get("deaths") or 0,
            "assists": st.get("assists") or 0,
            "cs": (st.get("totalMinionsKilled") or 0) + (st.get("neutralMinionsKilled") or 0),
            "damage": st.get("totalDamageDealtToChampions") or 0,
            "duration_min": int(round(dur / 60.0)),
            "queue_id": g.get("queueId"),
            # 2026.12.07（A52 加）：档案页要逐场画英雄和日期，这里一次带出来，
            # 免得页面上再朝 each game 的 participants 里翻一遍
            "champion_id": me.get("championId") or 0,
            "time": g.get("gameCreation") or g.get("gameStartTimestamp") or 0,
        })
    return out


def rate_player(matches):
    """按最近几场给一个「可解释」的评价，不贴人格标签。

    只用能算出来的东西：胜场、KDA、场均补刀。判定阈值写死在下面，
    页面上会把依据一起显示，用户能自己判断可信度。
    """
    n = len(matches or [])
    if not n:
        return {"label": "没记录", "tone": "none",
                "desc": "查不到这名玩家的最近对局", "games": 0}
    wins = sum(1 for m in matches if m.get("win"))
    kda = sum((m.get("kills", 0) + m.get("assists", 0)) / max(1, m.get("deaths", 0))
              for m in matches) / n
    cs = sum(m.get("cs", 0) for m in matches) / n
    rate = wins / n

    if kda >= 3.5 or rate >= 0.6:
        label, tone = "状态良好", "good"
    elif kda <= 1.5 or rate <= 0.3:
        label, tone = "状态低迷", "low"
    else:
        label, tone = "状态一般", "plain"

    return {"label": label, "tone": tone, "games": n,
            "wins": wins, "losses": n - wins, "kda": kda, "cs": cs,
            "rate": rate,
            "desc": "近 %d 场 %d 胜 %d 负 · 胜率 %d%% · KDA %.2f · 场均 %d 刀" % (
                n, wins, n - wins, int(round(100.0 * rate)), kda, int(cs))}


def fetch_player_brief(puuid, summoner_id=None, match_limit=20):
    """队友档案：名字 / 等级 / 头像 / 段位 / 近况评价。

    名字必须走 /lol-summoner/v1/summoners/{summonerId}：实测 by-puuid 那条
    对陌生玩家会返回空 gameName，by-summonerId 才有；「未公开」是账号自己
    设了隐私，属正常，不重试也不猜。

    段位只用 tier / division / leaguePoints。ranked-stats 对**别人**返回的
    losses 恒为 0（实测 288 胜 0 负、64 胜 0 负、46 胜 0 负、31 胜 0 负，
    全是假的），所以这个字段一个都不取，胜率一律拿自己拉的最近 20 场算。
    """
    out = {"name": "", "level": 0, "icon": 0, "tier": "", "division": "",
           "lp": 0, "recent": None, "error": ""}

    d = None
    if summoner_id:
        d, _ = lcu._any("/lol-summoner/v1/summoners/%s" % summoner_id, timeout=4.0)
    if not isinstance(d, dict) and puuid:
        d, _ = lcu._any("/lol-summoner/v1/summoners/by-puuid/%s" % puuid, timeout=4.0)
    if isinstance(d, dict):
        nm = d.get("gameName") or d.get("displayName") or ""
        tag = d.get("tagLine") or ""
        out["name"] = (str(nm) + "#" + str(tag)) if (nm and tag) else str(nm or "")
        out["level"] = d.get("summonerLevel") or 0
        out["icon"] = d.get("profileIconId") or 0

    if puuid:
        rk, _ = lcu._any("/lol-ranked/v1/ranked-stats/%s" % puuid, timeout=4.0)
        if isinstance(rk, dict):
            qm = rk.get("queueMap") if isinstance(rk.get("queueMap"), dict) else {}
            one = qm.get("RANKED_SOLO_5x5")
            if not (isinstance(one, dict) and str(one.get("tier") or "").upper() not in ("", "NONE")):
                one = None
                for _k, v in qm.items():
                    if isinstance(v, dict) and str(v.get("tier") or "").upper() not in ("", "NONE"):
                        one = v
                        break
            if isinstance(one, dict):
                out["tier"] = str(one.get("tier") or "").upper()
                out["division"] = one.get("division") or ""
                out["lp"] = one.get("leaguePoints") or 0
                # wins / losses 故意不取：对别人 losses 恒 0，取来只会算出一百胜率

        d2, _ = lcu._any(
            "/lol-match-history/v1/products/lol/%s/matches?begIndex=0&endIndex=%d"
            % (puuid, int(match_limit)), timeout=6.0)
        games = ((d2.get("games") or {}).get("games") if isinstance(d2, dict) else None)
        if isinstance(games, list):
            # endIndex 含端点（endIndex=10 实测回 11 场），这里按窗口硬截，
            # 免得「近 20 场」实际算 21 场，分母对不上
            out["recent"] = rate_player(_parse_matches(games, puuid)[:int(match_limit)])
    return out


def fetch_player_matches(puuid, summoner_id=None, limit=10):
    """按人拉最近 N 场逐场明细（A52），给「召唤师档案」用。

    和 fetch_player_brief 的区别：那边只算汇总（胜率 / KDA / 场均补刀），
    这边要把每一场摊开——英雄、胜负、KDA、补刀、时长、时间，外加单场评分
    （core/lcu_score，纯函数，0-10 分 + S/A/B/C）。

    接口是 /lol-match-history/v1/products/lol/{puuid}/matches：返回的每场
    只有 1 条 participant，就是被查的人自己，所以不用按 puuid 找 participantId。
    endIndex 含端点（endIndex=10 实测回 11 场），这里按窗口硬截到 limit。

    返回 {"ok": bool, "games": [...], "reason": ""}。查不到就 ok=False + 原因，
    不编场次——对手设了隐私、或这台客户端没缓存过这个人，都属正常。
    """
    from core import lcu_score

    n = max(1, int(limit or 10))
    if not puuid:
        return {"ok": False, "games": [], "reason": "这名玩家没有 puuid，客户端没给"}

    d, err = lcu._any(
        "/lol-match-history/v1/products/lol/%s/matches?begIndex=0&endIndex=%d"
        % (puuid, n), timeout=8.0)
    if not isinstance(d, dict):
        return {"ok": False, "games": [],
                "reason": "客户端没给这名玩家的对局记录（%s）" % (str(err) or "可能设了隐私")}

    games = ((d.get("games") or {}).get("games") if isinstance(d.get("games"), dict) else None)
    if not isinstance(games, list):
        return {"ok": False, "games": [], "reason": "客户端返回里没有 games 列表"}

    rows = _parse_matches(games, puuid)[:n]
    if not rows:
        return {"ok": False, "games": [], "reason": "这名玩家最近没有可读的对局"}

    champs = fetch_champion_map()
    for r in rows:
        cid = int(r.get("champion_id") or 0)
        r["champion"] = champs.get(cid) or ("英雄 %d" % cid if cid else "—")
        try:
            sc = lcu_score.score_match(r)
            r["score"] = sc.get("score")
            r["grade"] = sc.get("grade")
        except Exception:
            r["score"] = None
            r["grade"] = ""
    return {"ok": True, "games": rows, "reason": ""}


def fetch_team_briefs(members, match_limit=20):
    """给这一局的人逐个补档案。并发跑：10 个人各 3 个请求，串行要 30 次往返，
    并行压到 5 轮左右，选人阶段那几十秒才够用。单人失败只留 error，不拖累别人。
    """
    from concurrent.futures import ThreadPoolExecutor

    if not members:
        return []

    def one(m):
        try:
            b = fetch_player_brief(m.get("puuid"), m.get("summoner_id"), match_limit)
        except Exception as e:          # 单个查不到不影响整队
            b = {"error": str(e), "recent": None}
        merged = dict(m)
        merged.update(b)
        return merged

    with ThreadPoolExecutor(max_workers=min(6, max(1, len(members)))) as ex:
        return list(ex.map(one, members))