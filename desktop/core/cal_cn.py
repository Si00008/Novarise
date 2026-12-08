# -*- coding: utf-8 -*-
"""节日 / 节气数据（2026.12.08，台账 R166）。

数据文件 core/data/calendar_cn.json 由 0.1-开发工具\\生成日历数据.py 统一生成，
网页版用的是同一份内容（modules/life/calendar_cn.js），两端标签必须逐字一致。

数据口径：
  · 节气：紫金山天文台口径，2000–2060 每年 24 个，已用 2026 年的官方表逐条核对
  · 节日：只收大节日（除夕 / 春节 / 元宵 / 清明 / 端午 / 七夕 / 中秋 / 重阳 /
          元旦 / 情人节 / 劳动节 / 国庆节 / 万圣节 / 圣诞节）
  · 清明本身是节气，不再重复记一条节日
"""
import datetime
import functools
import json
import os

_DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "calendar_cn.json")


@functools.lru_cache(maxsize=1)
def _raw():
    with open(_DATA, encoding="utf-8") as f:
        return json.load(f)


def years():
    d = _raw()
    return d.get("from", 2000), d.get("to", 2060)


@functools.lru_cache(maxsize=128)
def month_tags(year: int, month: int):
    """某月每天对应的 (名称, 'f' 节日 / 't' 节气)，键为日号。

    同一天既撞节日又撞节气（如中秋逢秋分）时只留节日，
    与网页端 calTagOf() 同一口径。
    """
    bag = _raw().get("years", {}).get(str(year)) or []
    pre = "%02d-" % int(month)
    out = {}
    for md, name, kind in bag:
        if not md.startswith(pre):
            continue
        day = int(md[3:])
        if kind == "f" or day not in out:
            out[day] = (name, kind)
    return out


def tag_of(iso: str):
    """'2026-12-22' → ('冬至', 't')；没有就返回 None。"""
    try:
        d = datetime.date(*[int(x) for x in str(iso).split("-")])
    except Exception:
        return None
    return month_tags(d.year, d.month).get(d.day)
