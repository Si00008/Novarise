# -*- coding: utf-8 -*-
"""打卡常识内容库与推荐排序（台账 R150，1.0.1032 新增）。

设计口径（2026.12.07 与用户谈定，改动前先看这段）：

1. 只存指针，不存正文。
   每条只有：编号 / 标题 / 发布主体 / 链接 / 一句自写摘要 / 标签 / 权威档 / 年月。
   不存正文、不镜像页面、不抓封面图、不写爬虫。卡片点开是浏览器里的原文，
   这样引用站外内容不构成转载，也不会随原站改版失真。

2. 标签是「关联词组」，不是「属于哪个打卡项」。
   一条内容可以同时命中「早睡」和「不迟到不早退」。所以三个打卡项共用
   一个池子，靠标签交集排序，不做三份重复内容。用户看到的左上角没有角标，
   因为它本来就不只属于一项。

3. 权威看发布主体，不看平台大小。
   政府 / 卫健部门 = 档 1；权威机构、学会、高校、中央媒体 = 档 2；
   科普平台 = 档 3。抖音只收机构官方号（本轮未收，因为视频内容无法逐条核实）。

4. 不做「换一批」。
   随机奖励 + 无限下滑是短视频的成瘾结构，与自律工具的目标相反：
   用户来这里是为了打卡，不是为了滑。所以顺序是确定的，一路向下能看到底，
   到底给一张收束卡，不再补货。
"""
import datetime

# ---------- 关联词组 ----------
# 打卡项名 → 检索/匹配用的关联词。用户自建打卡项不会正好叫这三个名字，
# 所以下面还有 _KEYWORD_TERMS 按字面兜底。
RELATE = {
    "早睡": ["入睡时间", "起床时间", "睡眠时长", "蓝光", "咖啡因",
             "午睡", "生物钟", "睡眠质量"],
    "优化与改进": ["微习惯", "习惯养成", "番茄工作法", "专注", "复盘",
                   "环境设计", "拖延", "效率"],
    "不迟到不早退": ["通勤", "晨间流程", "时间预估", "缓冲时间",
                     "作息规律", "拖延", "专注"],
}

# 打卡项名里出现这些字，就按对应的关联词去匹配
_KEYWORD_TERMS = [
    (("睡", "眠", "熬夜", "早起"), "早睡"),
    (("迟到", "早退", "准时", "上班", "出门", "通勤", "打卡时间"), "不迟到不早退"),
    (("改进", "优化", "学习", "阅读", "专注", "效率", "复盘", "健身", "运动"), "优化与改进"),
]

# 权威档 → 权重（打分用）
_TIER_W = {1: 1.0, 2: 0.8, 3: 0.6}

# ---------- 内容 ----------
# tier 1 政府/卫健部门 · 2 权威机构/学会/高校/中央媒体 · 3 科普平台
# ym 为原发布年月；查不到发布日期的留空，按中性新鲜度算，不许编。
ARTICLES = [
    # —— 睡眠 / 早起 ——
    dict(id="a01", tier=1, ym="2025-03",
         t="全国爱卫办发布睡眠健康核心信息及释义",
         src="全国爱国卫生运动委员会办公室（中国政府网）",
         url="https://www.gov.cn/lianbo/bumen/202503/content_7014409.htm",
         s="成年人推荐 22–23 点入睡、6–7 点起床；失眠、打鼾憋气要就医，别硬扛。",
         tags=["入睡时间", "起床时间", "睡眠时长", "作息规律"]),
    dict(id="a02", tier=1, ym="2026-06",
         t="睡多睡少都催人老？6~8 小时最佳",
         src="中国疾病预防控制中心 科技文献服务",
         url="https://literature.chinacdc.cn/xuekefuwu/gonggongweishengxueshuredianzhuiz/202606/t20260630_1837545.html",
         s="50 万成年人的 U 型关系：不足 6 小时或超过 8 小时，都关联更高的疾病与全因死亡风险。",
         tags=["睡眠时长", "睡眠质量"]),
    dict(id="a03", tier=3, ym="2026-07",
         t="睡眠债不是周末补一觉就能还清的",
         src="科普中国",
         url="https://cloud.kepuchina.cn/h5/detail?id=7478520191617318912",
         s="补觉只能缓解一部分；固定起床时间、午睡 20–30 分钟，比周末大睡更有效。",
         tags=["睡眠时长", "起床时间", "午睡", "生物钟"]),
    dict(id="a04", tier=3, ym="2026-11",
         t="想睡得舒服、醒得不累，记住这 4 条",
         src="科普中国",
         url="https://cloud.kepuchina.cn/newSearch/imgText?id=7520612833222569984",
         s="固定起床时间、按睡眠周期排入睡点、床只用来睡、睡前 8 小时不碰咖啡因。",
         tags=["起床时间", "午睡", "蓝光", "咖啡因", "睡眠质量"]),
    dict(id="a05", tier=2, ym="2026-03",
         t="控体重先要睡好觉",
         src="人民日报·健康时报",
         url="http://paper.people.com.cn/jksb/pc/content/202603/20/content_30148688.html",
         s="睡不够会推高食欲、影响血糖；规律作息 + 午睡不超过 1 小时，比单纯少吃更稳。",
         tags=["作息规律", "午睡", "睡眠时长", "睡眠质量"]),
    dict(id="a06", tier=2, ym="2026-08",
         t="为什么说 23 点后睡觉的人“亏大了”：7 个早睡习惯",
         src="人民日报健康客户端（新华网转载）",
         url="https://app.xinhuanet.com/news/article.html?articleId=20260824d6770b51217d4166ad4239fcd110d2aa",
         s="先固定起床时间、早上晒 30 分钟太阳、咖啡因下午 2 点后停——比逼自己早躺下管用。",
         tags=["起床时间", "晨间流程", "咖啡因", "入睡时间"]),
    dict(id="a07", tier=2, ym="2026-03",
         t="你的睡眠还好吗",
         src="新华网",
         url="https://app.xinhuanet.com/news/article.html?articleId=5082318316f2dad800d399e80b32caed",
         s="咖啡最好下午 2 点前喝，午睡别超半小时，多梦且白天累说明睡眠结构有问题。",
         tags=["咖啡因", "午睡", "蓝光"]),
    dict(id="a08", tier=2, ym="2026-03",
         t="如何提升全生命周期睡眠健康",
         src="新华网",
         url="https://app.xinhuanet.com/news/article.html?articleId=1fdf784bdf3990705201cce6fd8b63fe",
         s="睡前 1 小时调暗灯光、不看屏幕；早上拉开窗帘借光促醒，把生物钟往前拨。",
         tags=["蓝光", "午睡", "作息规律"]),
    dict(id="a09", tier=1, ym="2025-03",
         t="想晚上睡得香，白天这么做",
         src="无锡市卫生健康委员会",
         url="http://wjw.wuxi.gov.cn/doc/2025/03/19/4529209.shtml",
         s="白天久坐、缺光照、缺运动，晚上就难睡；蓝光和刺激内容会把睡意顶回去。",
         tags=["蓝光", "作息规律", "睡眠质量"]),

    # —— 习惯养成 / 效率 ——
    dict(id="a10", tier=3, ym="2025-02",
         t="21 天就能养成一个好习惯，你真的需要吗？",
         src="科普中国",
         url="https://cloud.kepuchina.cn/h5/detail?id=7246290716663164928",
         s="21 天是流传最广的误读；习惯自动化平均要两个多月，别在第 22 天放弃。",
         tags=["微习惯", "习惯养成", "复盘"]),
    dict(id="a11", tier=3, ym="2026-01",
         t="如何成功养成运动习惯？",
         src="科普中国",
         url="https://cloud.kepuchina.cn/h5/detail?id=7160305413220909056",
         s="把门槛降到「换上鞋就算开始」，用固定场景做提示，比靠意志力顶更持久。",
         tags=["微习惯", "习惯养成", "环境设计"]),
    dict(id="a12", tier=3, ym="2025-10",
         t="“番茄工作法”真的科学吗？你的大脑需要一张“课表”",
         src="科普中国",
         url="https://cloud.kepuchina.cn/h5/detail?id=7382185162645118976",
         s="25 分钟够进入专注、又不至于疲劳；5 分钟休息是给注意力残余画句号。",
         tags=["番茄工作法", "专注", "效率"]),
    dict(id="a13", tier=3, ym="2023-10",
         t="番茄学习法具体怎么做",
         src="科普中国",
         url="https://cloud.kepuchina.cn/h5/detail?id=7108425759126171648",
         s="先把任务拆到「25 分钟能做完」再计时；中断要记下来，回头分析为什么断。",
         tags=["番茄工作法", "专注", "复盘"]),
    dict(id="a14", tier=2, ym="",
         t="时间管理方法之番茄工作法",
         src="清华大学学生学习与发展指导中心",
         url="https://learning.tsinghua.edu.cn/__local/1/6F/79/3370ACF7FB448FD12F628E17847_7D76B8D4_49DF8.pdf",
         s="一个番茄不可分割，中途被打断就作废重来；四个番茄后再长休一次。",
         tags=["番茄工作法", "专注", "时间预估"]),
    dict(id="a15", tier=3, ym="2026-05",
         t="办公一族的科学小改变",
         src="科普中国",
         url="https://cloud.kepuchina.cn/h5/detail?id=7469398925393346560",
         s="工位每小时起身一次、屏幕抬高、手边只留当前任务，都是在改环境而不是改意志。",
         tags=["环境设计", "微习惯", "专注"]),
    dict(id="a16", tier=2, ym="2026-10",
         t="为什么 8:02 不想干活，非要等到 8:15？",
         src="中国心理学会心理学普及工作委员会（科普中国）",
         url="https://cloud.kepuchina.cn/h5/detail?id=7511959824546275328",
         s="等整点是在等「完美时刻」；给自己 5–10 分钟容错窗口，8:04 开始也算准时。",
         tags=["晨间流程", "专注", "时间预估"]),
    dict(id="a17", tier=1, ym="2025-12",
         t="职场人：久坐、熬夜、三餐不定，怎么破",
         src="中国疾病预防控制中心 职业健康",
         url="https://www.chinacdc.cn/jkkp/zyjk/zyjk/zybfzzs/202512/t20251225_314274.html",
         s="久坐 6–8 小时是独立风险；每小时站立伸展 5 分钟、每周量腰围，比一次性猛练有效。",
         tags=["作息规律", "专注", "睡眠质量"]),

    # —— 通勤 / 守时 ——
    dict(id="a18", tier=1, ym="2026-08",
         t="提前一站下车、多爬几层楼",
         src="福建省卫生健康委员会",
         url="https://wjw.fj.gov.cn/ztzl/jkjy/jksh/202608/t20260828_7205957.htm",
         s="通勤路上提前 1–2 站下车快走，是把「没时间运动」变成「顺路完成」的最低成本做法。",
         tags=["通勤", "晨间流程", "微习惯"]),
    dict(id="a19", tier=2, ym="2019-11",
         t="“再见吧拖延症”：意志力不是药，管理线索才是",
         src="中国科学院大学（心理所 王利刚）",
         url="https://news.ucas.ac.cn/xydt/bc63d04dd1b049ec9db6e2a5b9dff6d5.htm",
         s="拖延不是意志力不够：管住环境线索（工作机不放游戏）、把难事放在精力最好的时段。",
         tags=["拖延", "环境设计", "时间预估", "微习惯"]),
    dict(id="a20", tier=2, ym="2026-01",
         t="病理性拖延的遗传基础：一项 8 年双生子追踪",
         src="中国科学院心理研究所",
         url="https://psych.cas.cn/news/kyjz/202601/t20260116_8108786.html",
         s="拖延有中等遗传度（约 0.47），与伏隔核发育偏离相关——别把它全算成态度问题。",
         tags=["拖延", "时间预估"]),
    dict(id="a21", tier=1, ym="2026-01",
         t="早高峰为什么要“早点走”：把赶时间换成留缓冲",
         src="汕头市人民政府（公安交管）",
         url="https://www.shantou.gov.cn/stsgaj/gkmlpt/content/2/2504/post_2504992.html",
         s="按导航时间再多留 10–15 分钟，这十几分钟不是浪费，是不被迟到裹挟的缓冲带。",
         tags=["缓冲时间", "通勤", "时间预估"]),
    dict(id="a22", tier=1, ym="2025-09",
         t="碎片化运动：通勤路上怎么把零碎时间用掉",
         src="中国疾控中心 慢病中心",
         url="https://ncncd.chinacdc.cn/jkzt_14579/jiankangshfs/202509/t20250915_311766.htm",
         s="每次 5–15 分钟就能算数；提前一两站下车快步走、爬三层楼，都在中等强度区间。",
         tags=["通勤", "微习惯", "晨间流程"]),
    dict(id="a23", tier=2, ym="2026-08",
         t="性价比高、容易坚持的运动来了",
         src="新华网",
         url="https://www.news.cn/health/20260810/bb2537af237e427d8056f1c75ac71c4e/c.html",
         s="工位提踵、坐姿抬腿、提前一站下车走 10–15 分钟，都是不用换衣服的运动。",
         tags=["通勤", "微习惯", "专注"]),
    dict(id="a24", tier=1, ym="2025-10",
         t="门槛低、时间少、收益大：碎片化运动怎么做",
         src="福建省卫生健康委员会",
         url="https://wjw.fj.gov.cn/ztzl/jkjy/jksh/202510/t20251015_7021451.htm",
         s="把运动拆进通勤：提前 1–2 站下车、每分钟 80–100 米快走，就算一次有效活动。",
         tags=["通勤", "微习惯", "缓冲时间"]),
]


def habit_terms(name: str) -> list:
    """打卡项名 → 关联词表。先按全名匹配，再按字面关键词兜底。"""
    name = str(name or "")
    hit = []
    for key, words in RELATE.items():
        if key and (key in name or name in key):
            hit += words
    for kws, key in _KEYWORD_TERMS:
        if any(k in name for k in kws):
            hit += RELATE.get(key, [])
    # 去重且保持顺序
    out = []
    for w in hit:
        if w not in out:
            out.append(w)
    return out


def _age_months(ym: str, now: datetime.date) -> float:
    """原发布年月到现在的月数；没有日期返回 None。"""
    try:
        y, m = str(ym).split("-")
        return max(0.0, (now.year - int(y)) * 12 + (now.month - int(m)))
    except Exception:
        return None


def score(a: dict, want: list, now: datetime.date) -> float:
    """关联度 0.5 + 权威 0.3 + 新鲜 0.2。

    关联度 = 标签交集数 / 3，封顶 1（3 个交集就算完全命中，避免长尾词表刷分）。
    没有交集不淘汰，只是分数低——池子小的时候不能断流。
    """
    inter = len(set(a.get("tags") or []) & set(want))
    rel = min(1.0, inter / 3.0)
    auth = _TIER_W.get(int(a.get("tier", 3)), 0.6)
    age = _age_months(a.get("ym", ""), now)
    fresh = 0.5 if age is None else 1.0 / (1.0 + 0.035 * age)
    return rel * 0.5 + auth * 0.3 + fresh * 0.2


def _rank(pool: list, want: list, now: datetime.date) -> list:
    return sorted(pool, key=lambda a: (-score(a, want, now), a["id"]))


def _spread(rows: list, last_src: str = "") -> list:
    """相邻同来源就与后面换位，一条都不丢。

    为什么不用「跳过」：跳过再补位，尾部会插进高分条目，
    列表看着就不像按关联排过（实测出现过 0.85 排在 0.79 后面）。
    """
    if len(rows) < 2:
        return rows
    for i in range(len(rows)):
        prev = rows[i - 1]["src"] if i else last_src
        if rows[i]["src"] != prev:
            continue
        for j in range(i + 1, len(rows)):
            if rows[j]["src"] != prev:
                rows[i], rows[j] = rows[j], rows[i]
                break
    return rows


def feed(names: list, seen: set = None, limit: int = 6,
         now: datetime.date = None, last_src: str = "") -> list:
    """按当前打卡项算一批推荐。

    names    当前全部打卡项名（不受分类筛选影响——常识跟分类无关）
    seen     已经推过的 id，往下滑时传进来做去重窗口
    limit    本次追加几条（两列 × 3 行 = 6）
    last_src 上一批最后一条的发布主体，用来避免跨批相邻同源

    轮转取数：每个打卡项各出一条，再各出第二条。
    只按全局分数取的话，「不迟到不早退」标签多（通勤/专注/作息都算），
    首屏会变成一屏运动科普，早睡一条都挤不上来。
    """
    seen = set(seen or ())
    now = now or datetime.date.today()
    pool = [a for a in ARTICLES if a["id"] not in seen]
    if not pool:
        return []

    groups = []
    for n in (names or []):
        want = habit_terms(n)
        if want:
            groups.append(_rank(pool, want, now))

    if not groups:
        rows = _rank(pool, [], now)[:limit]
    else:
        rows, used, idx = [], set(), [0] * len(groups)
        while len(rows) < limit:
            moved = False
            for gi, g in enumerate(groups):
                while idx[gi] < len(g) and g[idx[gi]]["id"] in used:
                    idx[gi] += 1
                if idx[gi] < len(g):
                    a = g[idx[gi]]
                    idx[gi] += 1
                    used.add(a["id"])
                    rows.append(a)
                    moved = True
                    if len(rows) >= limit:
                        break
            if not moved:
                break

    want_all = []
    for n in (names or []):
        for w in habit_terms(n):
            if w not in want_all:
                want_all.append(w)
    return [dict(a, score=round(score(a, want_all, now), 3))
            for a in _spread(rows, last_src)]


def total() -> int:
    return len(ARTICLES)
