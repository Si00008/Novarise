# -*- coding: utf-8 -*-
"""回家第一轮自检：必做 6 组逐个打印。放在 桌面版/0.0.0/ 根目录，用 venv python 运行。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core import lcu

try:
    from core import lcu_extra
except Exception as exc:
    print("!! lcu_extra 导入失败:", exc)
    lcu_extra = None


def line(t):
    print("")
    print("=== " + t + " ===")


line("0. 客户端")
cs = lcu.find_clients()
print("实例数:", len(cs), "端口:", [c[0] for c in cs])
if not cs:
    print("!! 没有客户端，先启动并登录英雄联盟")
    sys.exit(0)

line("1. 账号")
st = lcu.fetch_status()
print(st)

line("2. 段位")
if lcu_extra:
    print(lcu_extra.fetch_ranked_all())
else:
    print(lcu.fetch_ranked())

line("3. 熟练度")
print(lcu.fetch_mastery(5))

line("4. 战绩")
ms = lcu.fetch_matches(20)
print("条数:", len(ms))
for g in ms[:3]:
    print("  ", g.get("time"),
          "champ", g.get("champion_id"),
          "%s/%s/%s" % (g.get("kills"), g.get("deaths"), g.get("assists")),
          "胜" if g.get("win") else "负",
          str(g.get("duration_min")) + "min",
          g.get("lane"))

line("5. 单场详情（关键）")
if ms and lcu_extra:
    d = lcu_extra.fetch_game_detail(ms[0].get("game_id"))
    print("game_id:", d["game_id"], " 人数:", d["count"])
    for p in d["players"]:
        print("  ", p["team_id"],
              p["name"] or "(无名)",
              "champ", p["champion_id"],
              "%s/%s/%s" % (p["kills"], p["deaths"], p["assists"]),
              p["lane"])
    if d["count"] == 1:
        print("!! 只有 1 条：国服裁剪了单场详情，队友数据改走选人/房间接口")
    elif d["count"] >= 10:
        print("OK 满 10 人，可以做双方战绩面板")
else:
    print("!! 无战绩或 lcu_extra 缺失，跳过")

line("6. 对局阶段")
print(lcu.fetch_live())

line("7. 英雄名映射")
if lcu_extra:
    cm = lcu_extra.fetch_champion_map()
    print("英雄条数:", len(cm), " 142 ->", cm.get(142), " 497 ->", cm.get(497))
else:
    print("!! lcu_extra 缺失")

line("8. 队友战绩（可选）")
if ms and lcu_extra:
    d = lcu_extra.fetch_game_detail(ms[0].get("game_id"))
    mate = None
    for p in d["players"]:
        if p.get("puuid") and p["puuid"] != st.get("puuid"):
            mate = p["puuid"]
            break
    if mate:
        mm = lcu_extra.fetch_teammate_matches(mate, 3)
        print("队友 puuid:", mate[:12] + "...", " 查到战绩:", len(mm))
    else:
        print("没有可用的队友 puuid（单场只给了自己）")
else:
    print("跳过")

print("")
print("=== 结束 ===")