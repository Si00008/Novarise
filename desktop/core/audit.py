# -*- coding: utf-8 -*-
"""audit.py —— 数据体检（桌面端），规则号与网页 core/audit.js 一一对应（2026.12.18，台账 R194 / T151）

    为什么两端各写一份，而不是共用一份：网页是 JS、桌面是 Python，没有共享运行时。
    所以约定是「规则号 + 输出形状 + 文案逐字一致」，用同一份夹具（fixture）分别跑两遍，
    逐字节比对结果——不一致就是有一边写错了，不许靠肉眼核对。

    六条规则（K1–K6），都是「只在能被证明时才报」，宁可少报也不误报：
      K1  今天：桶里 count 与今天日志对不上（warn）；桶里有数但日志没这条（info）
      K2  日志里出现未来日期 / 日期格式不对（error）
      K3  标了情况，但那天没有任何打卡记录（warn；今天不查）
      K4  情况词不在词表里（warn）
      K5  连续天数与日志推出来的差 >= 2（info；只在今天真打过时核验）
      K6  日志里有已删除习惯的孤儿 id（warn）

    纯函数：不读全局、不写库、不改传进来的 data。
"""
from datetime import date, datetime, timedelta

NOTE_KINDS = ["补记", "补做", "请假", "生病", "外出", "加班", "出差", "太累", "忘了", "断了", "其他"]
LEVEL_ORDER = {"error": 3, "warn": 2, "info": 1}


def today_str() -> str:
    return date.today().isoformat()


def _is_day(s) -> bool:
    if not isinstance(s, str) or len(s) != 10:
        return False
    try:
        datetime.strptime(s, "%Y-%m-%d")
        return True
    except ValueError:
        return False


def _num(v) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def audit(data, today: str = "") -> list:
    """返回 issues 列表：[{code, level, day, msg}]，顺序与网页端一致（同一个遍历顺序）。"""
    d = data or {}
    today = today or today_str()
    out = []

    habits = d.get("checkins") if isinstance(d.get("checkins"), list) else []
    log = d.get("checkinLog") if isinstance(d.get("checkinLog"), dict) else {}
    note = d.get("checkinNote") if isinstance(d.get("checkinNote"), dict) else {}
    ids = {}
    for h in habits:
        if isinstance(h, dict) and h.get("id"):
            ids[h["id"]] = h

    # ---- K1 今天：桶与日志对齐（两个方向都查）----
    lg_today = log.get(today) if isinstance(log.get(today), dict) else None
    for h in habits:
        if not isinstance(h, dict) or not h.get("id"):
            continue
        cnt = _num(h.get("count"))
        lgv = None
        if lg_today is not None and isinstance(lg_today.get(h["id"]), (int, float)):
            lgv = _num(lg_today[h["id"]])
        name = h.get("name") or h.get("id")
        if h.get("countDate") == today and lgv is not None and lgv != cnt:
            out.append({"code": "K1", "level": "warn", "day": today,
                        "msg": "「%s」今天桶里 %d 次，今天日志 %d 次，两处不一致" % (name, cnt, lgv)})
        if h.get("countDate") == today and cnt > 0 and lgv is None:
            out.append({"code": "K1", "level": "info", "day": today,
                        "msg": "「%s」今天桶里 %d 次，但今天日志里没有这条" % (name, cnt)})

    # ---- K2 日志里的未来日期 / 格式不对 ----
    for day in log.keys():
        if not _is_day(day):
            out.append({"code": "K2", "level": "error", "day": day,
                        "msg": "日志里的日期格式不对：%s" % day})
        elif day > today:
            out.append({"code": "K2", "level": "error", "day": day,
                        "msg": "日志里出现了未来日期：%s" % day})

    # ---- K3 标了情况，但那天没打卡（今天不查）----
    for day in note.keys():
        node = note.get(day)
        kind = node.get("kind") if isinstance(node, dict) else None
        if not kind:
            continue
        if day == today:
            continue
        any_hit = False
        lg = log.get(day)
        if isinstance(lg, dict):
            for k, v in lg.items():
                if _num(v) > 0:
                    any_hit = True
        if not any_hit:
            out.append({"code": "K3", "level": "warn", "day": day,
                        "msg": "%s 标了「%s」，但那天没有任何打卡记录" % (day, kind)})

    # ---- K4 情况词不在词表 ----
    for day in note.keys():
        node = note.get(day)
        kind = node.get("kind") if isinstance(node, dict) else None
        if not kind:
            continue
        if str(kind) not in NOTE_KINDS:
            out.append({"code": "K4", "level": "warn", "day": day,
                        "msg": "%s 的情况词不在词表：%s" % (day, kind)})

    # ---- K5 连续天数与日志推出的不符（只在今天真打过时核验）----
    for h in habits:
        if not isinstance(h, dict) or not h.get("id"):
            continue
        if h.get("countDate") != today:
            continue
        claimed = _num(h.get("streak"))
        if claimed <= 0:
            continue
        run = 1 if _num(h.get("count")) > 0 else 0
        cur = datetime.strptime(today, "%Y-%m-%d").date()
        guard = 0
        while guard < 400:
            guard += 1
            cur = cur - timedelta(days=1)
            ds = cur.isoformat()
            node = log.get(ds)
            n = _num(node.get(h["id"])) if isinstance(node, dict) else 0
            if n <= 0:
                break
            run += 1
        if abs(run - claimed) >= 2:
            name = h.get("name") or h.get("id")
            out.append({"code": "K5", "level": "info", "day": today,
                        "msg": "「%s」写着连续 %d 天，日志推出来 %d 天" % (name, claimed, run)})

    # ---- K6 孤儿 id ----
    for day in log.keys():
        node = log.get(day)
        if not isinstance(node, dict):
            continue
        for hid, v in node.items():
            if hid not in ids and _num(v) > 0:
                out.append({"code": "K6", "level": "warn", "day": day,
                            "msg": "%s 的日志里有不存在的习惯 id：%s" % (day, hid)})

    return out


def summary(issues) -> dict:
    """给界面用的一句话汇总：{'error': n, 'warn': n, 'info': n, 'total': n}"""
    s = {"error": 0, "warn": 0, "info": 0, "total": len(issues or [])}
    for it in (issues or []):
        lv = it.get("level") or "info"
        s[lv] = s.get(lv, 0) + 1
    return s
