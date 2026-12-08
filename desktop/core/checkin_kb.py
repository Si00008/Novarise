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

4. 2026.12.07 扩池：24 → 60 条。用户明确「不要待办主题级，只加打卡内容池」，
   所以新增条目全部挂在三个打卡项的标签下，没有读用户待办文本的路径。
   每条链接都实测过 HTTP 200，标题与正文关键词对得上才收；412/超时的一律不收。

5. 不做「换一批」。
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
             "午睡", "生物钟", "睡眠质量", "光照", "晨光", "睡眠环境",
             "打鼾", "泡脚", "周末补觉"],
    "优化与改进": ["微习惯", "习惯养成", "番茄工作法", "专注", "复盘",
                   "环境设计", "拖延", "效率", "久坐", "用眼", "饮水",
                   "饮食", "早餐", "肩颈", "情绪", "光照"],
    "不迟到不早退": ["通勤", "晨间流程", "时间预估", "缓冲时间",
                     "作息规律", "拖延", "专注", "早餐", "晨光", "光照"],
}

# 打卡项名里出现这些字，就按对应的关联词去匹配
_KEYWORD_TERMS = [
    (("睡", "眠", "熬夜", "早起"), "早睡"),
    (("迟到", "早退", "准时", "上班", "出门", "通勤", "打卡时间"), "不迟到不早退"),
    (("改进", "优化", "学习", "阅读", "专注", "效率", "复盘", "健身", "运动",
      "久坐", "眼", "肩", "颈", "喝水", "饮水", "饮食", "减重", "减脂"),
     "优化与改进"),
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

    # —— 2026.12.07 扩池：a25–a60（口径：只扩打卡池，不做待办主题级；每条都实测 200）——
    dict(id="a25", tier=1, ym="2025-08",
         t="睡眠质量不好？可以试试高钾晚餐",
         src="中国疾病预防控制中心 科技文献服务",
         url="https://literature.chinacdc.cn/xuekefuwu/gonggongweishengxueshuredianzhuiz/202508/t20250811_309256.html",
         s="晚餐钾摄入高与失眠症状更轻相关；菠菜、土豆、蘑菇、牛油果、香蕉含钾多，肾病人群先问医生。",
         tags=["睡眠质量", "饮食"]),
    dict(id="a26", tier=1, ym="2025-12",
         t="冬至起居：早睡晚起，等太阳出来再动",
         src="中国疾病预防控制中心 环境与健康相关产品安全所",
         url="https://iehs.chinacdc.cn/jkfh/kpzs/202512/t20251223_314231.html",
         s="冬至后建议 22–23 点入睡、太阳初照再起身；室内加湿、情绪平和，别在深夜耗着。",
         tags=["入睡时间", "起床时间", "作息规律"]),
    dict(id="a27", tier=3, ym="2026-09",
         t="午睡的“黄金时长”和“死亡区间”在哪",
         src="科普中国",
         url="https://cloud.kepuchina.cn/h5/detail?id=7500294932436168704",
         s="20–30 分钟刚好停在浅睡；超过 30 分钟易进深睡、醒后昏沉，长期超 1 小时与心血管和代谢风险相关。",
         tags=["午睡", "睡眠时长"]),
    dict(id="a28", tier=2, ym="2025-06",
         t="午睡 20 分钟效果最佳，这 4 个习惯反而伤身",
         src="央视网新闻频道",
         url="https://news.cctv.com/2025/06/18/ARTIilzGRc1G0vzVWjt6TRbu250618.shtml",
         s="推荐 20 分钟、不超过 30 分钟；《肥胖》2023 与《欧洲神经病学杂志》2024 两项研究都指向这条线。",
         tags=["午睡", "睡眠时长"]),
    dict(id="a29", tier=3, ym="2026-10",
         t="黄金 20 分钟：为什么睡久了反而更困",
         src="科普中国",
         url="https://cloud.kepuchina.cn/newSearch/imgText?id=7510452795156328448",
         s="20 分钟跨过浅睡期就醒，不触发睡眠惰性；NASA 实验里 26 分钟小睡让警觉性提高 54%。",
         tags=["午睡", "睡眠质量"]),
    dict(id="a30", tier=3, ym="2026-11",
         t="咖啡因与焦虑：下午那杯，晚上还在",
         src="科普中国网",
         url="https://www.kepuchina.cn/article/articleinfo?ar_id=767104&business_type=100&classify=0",
         s="半衰期 3–7 小时；睡前 6 小时摄入仍显著缩短总睡眠时间，深睡比例下降。",
         tags=["咖啡因", "入睡时间"]),
    dict(id="a31", tier=3, ym="2025-08",
         t="蓝光陷阱：手机正在“偷走”你的睡眠",
         src="科普中国网",
         url="https://www.kepuchina.cn/article/articleinfo?ar_id=629089&business_type=100",
         s="蓝光抑制褪黑素、把生物钟往后推；夜里刷久了就是“晚上睡不着、早上起不来”。",
         tags=["蓝光", "入睡时间", "生物钟"]),
    dict(id="a32", tier=3, ym="2026-07",
         t="睡前玩手机，为何越玩越清醒",
         src="科普中国",
         url="https://cloud.kepuchina.cn/h5/detail?id=7477488342879879168",
         s="夜间模式和调低亮度只是减弱蓝光，不是消除；不是自控力差，是生理层面被顶住了。",
         tags=["蓝光", "入睡时间"]),
    dict(id="a33", tier=1, ym="2020-06",
         t="心理健康素养十条：作息、睡眠与减压",
         src="中国疾病预防控制中心",
         url="https://www.chinacdc.cn/jkyj/yyyjk2/jswj13949/202006/t20200622_296953.html",
         s="按作息规律安排工作学习、睡眠问题及时就医、用运动调节情绪，别靠烟酒和刷手机解压。",
         tags=["作息规律", "睡眠质量", "情绪"]),
    dict(id="a34", tier=1, ym="2026-03",
         t="关注睡眠呼吸健康，远离阻塞性睡眠呼吸暂停",
         src="中国疾控中心 慢病中心",
         url="https://ncncd.chinacdc.cn/jkzt_14579/202603/t20260319_315615.htm",
         s="我国约 1.76 亿人患病；习惯性打鼾伴憋醒要早筛，减重、戒烟酒、侧卧，中重度首选呼吸机。",
         tags=["打鼾", "睡眠质量"]),
    dict(id="a35", tier=2, ym="2026-09",
         t="认识阻塞性睡眠呼吸暂停：隐匿的夜间健康杀手",
         src="新华网客户端",
         url="https://app.xinhuanet.com/news/article.html?articleId=20260918870f8c4bbf4e47d0a0066adf2252e74d",
         s="打鼾带呼吸停顿不是“睡得香”；长期间歇缺氧伤血压、心脏、血糖和记忆。",
         tags=["打鼾", "睡眠质量"]),
    dict(id="a36", tier=1, ym="2026-03",
         t="失眠？你可能是惹到了“光”",
         src="上海市卫生健康委员会",
         url="https://wsjkw.sh.gov.cn/jthl/20260305/b5cb6a318da34d18aa9b042572c4d819.html",
         s="6–9 点户外晨光 15–30 分钟校准生物钟；晚 8 点后调暗灯光，睡前 1 小时放下手机。",
         tags=["光照", "晨光", "蓝光", "起床时间"]),
    dict(id="a37", tier=2, ym="2025-08",
         t="掌握光的规律，实现好的睡眠",
         src="科普中国（人民网）",
         url="http://kpzg.people.com.cn/n1/2025/0828/c404214-40551482.html",
         s="人体生物钟略长于 24 小时，靠光校准；晨光 15–30 分钟，不戴墨镜、不隔玻璃。",
         tags=["晨光", "光照", "生物钟"]),
    dict(id="a38", tier=3, ym="2026-11",
         t="循光而行，校准人体生命时钟",
         src="科普中国网",
         url="https://www.kepuchina.cn/article/articleinfo?ar_id=762853&business_type=100&classify=0",
         s="起床 1 小时内到户外 10–30 分钟；阴雨天的户外光也远强于室内灯光，通勤路上就算数。",
         tags=["晨光", "光照", "起床时间"]),
    dict(id="a39", tier=3, ym="2026-08",
         t="推荐 7 个简单好用的早睡习惯",
         src="科普中国",
         url="https://cloud.kepuchina.cn/newSearch/imgText?id=7491508625960660992",
         s="先固定起床时间、早上晒 30 分钟、咖啡下午 2 点后停、留一点放松时间——比逼自己躺下管用。",
         tags=["起床时间", "晨光", "咖啡因", "入睡时间"]),
    dict(id="a40", tier=1, ym="2026-03",
         t="健康科普：这样改善睡眠",
         src="重庆市万盛经开区（卫生健康局）",
         url="https://ws.cq.gov.cn/bm/wsjsj/bmgkml/jkkpxx/jkzgcqxd/jkkp/202603/t20260323_15560963.html",
         s="卧室 18–22℃、遮光、安静；睡前 1 小时离开屏幕，40℃ 泡脚 15–20 分钟。",
         tags=["睡眠环境", "泡脚", "蓝光"]),
    dict(id="a41", tier=2, ym="2025-03",
         t="世界睡眠日：睡得好，更要睡得健康",
         src="新华网",
         url="http://www.xinhuanet.com/health/20250321/db99022e99914c6d8e499446a66f8cf5/c.html",
         s="固定上床和起床时间、周末别过度补觉；室温 18–22℃，床只用来睡。",
         tags=["作息规律", "睡眠环境", "起床时间"]),
    dict(id="a42", tier=2, ym="2017-01",
         t="新年健康计划怎样制定更容易实现",
         src="科普中国（人民网）",
         url="http://health.people.com.cn/n1/2017/0105/c404177-29001442.html",
         s="新习惯平均要 66 天（2–8 个月）；用环境提示替代意志力，比如桌上放一只水果。",
         tags=["习惯养成", "微习惯", "环境设计"]),
    dict(id="a43", tier=2, ym="2026-08",
         t="如何使运动成为日常习惯",
         src="中国经济网",
         url="http://fashion.ce.cn/yw/202608/t20260813_3144629.shtml",
         s="自动化平均 66 天、跨度 18–254 天；2024 年综述把健康习惯定在 2–5 个月，别在第 22 天放弃。",
         tags=["习惯养成", "微习惯"]),
    dict(id="a44", tier=1, ym="2025-12",
         t="拖延不是懒惰：你可能在“精心策划”一场安全的失败",
         src="辽宁省卫生健康委员会",
         url="https://wsjk.ln.gov.cn/wsjk/jkln/jkzs/2025122820534046055/index.shtml",
         s="用 5 分钟启动法绕过心理防御；失败时用对朋友的语气跟自己说话，降低对失败的恐惧。",
         tags=["拖延", "微习惯"]),
    dict(id="a45", tier=2, ym="2025-07",
         t="时间怎么会被大脑“偷走”",
         src="光明日报",
         url="https://epaper.gmw.cn/gmrb/html/2025-07/19/nw.D110000gmrb_20250719_1-07.htm",
         s="目标要具体到“今天写开头”，别说“我要写论文”；拆小步骤，避开“山太高”效应。",
         tags=["拖延", "时间预估", "专注"]),
    dict(id="a46", tier=2, ym="2026-09",
         t="应对焦虑障碍的日常生活小妙招",
         src="新华网",
         url="http://www.xinhuanet.com/finance/20260924/ffc439fbaf7f45cdba39f234922104a8/c.html",
         s="每天 10–20 分钟正念呼吸；急性焦虑用 4-7-8 呼吸或渐进肌肉放松，先让心率降下来。",
         tags=["情绪", "专注"]),
    dict(id="a47", tier=2, ym="2025-11",
         t="学会温柔地与自己相处",
         src="人民网",
         url="http://health.people.com.cn/n1/2025/1128/c14739-40613117.html",
         s="吸气数 4、屏息 4 秒、慢慢呼；正念冥想每天 10–15 分钟，缓解焦虑也提升专注。",
         tags=["情绪", "专注"]),
    dict(id="a48", tier=1, ym="2024-05",
         t="中国公民健康素养（2024 年版）",
         src="中国政府网（国家卫生健康委）",
         url="https://www.gov.cn/zhengce/zhengceku/202405/content_6954649.htm",
         s="健康成年人每周 150–300 分钟中等强度或 75–150 分钟高强度有氧，加 2–3 次抗阻训练。",
         tags=["微习惯", "作息规律", "久坐"]),
    dict(id="a49", tier=1, ym="2021-12",
         t="专家解读《中国人群身体活动指南（2021）》",
         src="国家疾病预防控制局",
         url="https://www.ndcpa.gov.cn/jbkzzx/c100047/second/list.html?id=cd12caea9b5142679f30891e73a4c81d",
         s="成年人每周 150–300 分钟中等强度、每周至少 2 天力量练习；日常多走动、多爬楼也算。",
         tags=["微习惯", "通勤", "久坐"]),
    dict(id="a50", tier=1, ym="2023-07",
         t="防控儿童青少年近视核心知识十条",
         src="中国政府网（国家卫生健康委）",
         url="https://www.gov.cn/zhengce/zhengceku/202307/content_6894284.htm",
         s="近距离用眼 20 分钟，向 6 米外远眺 20 秒以上；每天日间户外活动不少于 2 小时。",
         tags=["用眼", "专注"]),
    dict(id="a51", tier=1, ym="2026-04",
         t="久坐族必看：3 个动作远离颈椎病",
         src="安徽省卫生健康委员会",
         url="https://wjw.ah.gov.cn/ztzl/jkkp/58204651.html",
         s="头缓靠肩保持 5 秒、夹紧肩胛骨挺胸 10 秒；上下午各 3 分钟，比周末猛练一次管用。",
         tags=["肩颈", "久坐", "环境设计"]),
    dict(id="a52", tier=1, ym="2026-10",
         t="上班久坐浑身紧绷？四个动作舒缓疲劳",
         src="山西省卫生健康委员会",
         url="https://wjw.shanxi.gov.cn/zfxxgk/fdzdgknr/jkzx/202610/t20261021_10240236.shtml",
         s="原地仰头、抱头对抗、双手划船、双手下拉，各 2 组 ×20 次，工位旁就能做完。",
         tags=["肩颈", "久坐"]),
    dict(id="a53", tier=1, ym="2025-09",
         t="搞懂“吃的时间和顺序”，才能真减重",
         src="中国疾控中心 慢病中心",
         url="https://ncncd.chinacdc.cn/jkzt_14579/jiankangshfs/202509/t20250915_311764.htm",
         s="早餐建议 8 点前；12 周研究里 6:30–7:00 吃早餐的一组比 7:00–9:00 减得更多。",
         tags=["早餐", "饮食", "晨间流程"]),
    dict(id="a54", tier=1, ym="2025-12",
         t="早餐：应被重视的“大脑启动器”",
         src="中国疾病预防控制中心",
         url="https://www.chinacdc.cn/jkkp/yyjk/swyy/202512/t20251231_314379.html",
         s="不吃早餐上午注意力差，后面还容易报复性进食；一份合格早餐要有主食、优质蛋白和果蔬。",
         tags=["早餐", "饮食", "晨间流程"]),
    dict(id="a55", tier=2, ym="2022-05",
         t="膳食指南 2022｜准则六 规律进餐，足量饮水",
         src="中国居民膳食指南（中国营养学会）",
         url="http://dg.cnsoc.org/article/04/wDCyy7cWSJCN6pwKHOo5Dw.html",
         s="温和气候下男性每天 1700ml、女性 1500ml，少量多次，每次约 200ml，水温 10–40℃。",
         tags=["饮水", "微习惯"]),
    dict(id="a56", tier=1, ym="2026-06",
         t="天天都喝水，竟然没喝对",
         src="四川省卫生健康委员会",
         url="https://wsjkw.sc.gov.cn/scwsjkw/jkys/2026/6/15/a13a0a21f5de4eed95ed7006e41555b9.shtml",
         s="别等口渴才喝；每 1–2 小时一杯，每杯约 200ml；也不是越多越好，过量会增加肾脏负担。",
         tags=["饮水", "微习惯"]),
    dict(id="a57", tier=2, ym="2022-04",
         t="平衡膳食八准则——核心推荐",
         src="中国营养学会",
         url="https://www.cnsoc.org/notice/442220200.html",
         s="食物多样、吃动平衡、多吃蔬果奶类全谷大豆、适量鱼禽蛋瘦肉、少盐少油控糖限酒、规律进餐足量饮水、会烹会选会看标签、公筷分餐。",
         tags=["饮食", "微习惯"]),
    dict(id="a58", tier=1, ym="2026-03",
         t="睡出健康力：一份找回好睡眠的科学指南",
         src="宝鸡市疾病预防控制中心",
         url="https://www.baojicdc.cn/index.php?a=index&aid=3083&c=View&m=home",
         s="光线要暗、温度 18–22℃、声音要静；睡前 90 分钟停掉短视频和社交媒体。",
         tags=["睡眠环境", "光照", "睡眠质量"]),
    dict(id="a59", tier=2, ym="2026-01",
         t="周末补觉不是“睡越久越好”",
         src="科普中国（人民网）",
         url="http://kpzg.people.com.cn/n1/2026/0114/c404214-40645184.html",
         s="补觉只能缓解“困”，补不回代谢损伤；拆成白天 20–30 分钟短午睡，不晚于下午 3 点。",
         tags=["周末补觉", "午睡", "睡眠时长"]),
    dict(id="a60", tier=1, ym="2026-11",
         t="睡前泡脚好处多，但不是人人都适合",
         src="北京市卫生健康委员会",
         url="https://wjw.beijing.gov.cn/bmfw_20143/jkzs/jksh/202611/t20261106_4935246.html",
         s="水温 38–42℃、泡 15–20 分钟、睡前一小时；饭后别马上泡，糖尿病人要格外注意水温。",
         tags=["泡脚", "睡眠质量"]),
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


_FAMILY = (
    ("科普中国", "科普中国"),                 # 科普中国网 / 科普中国（人民网）/ cloud.kepuchina.cn
    ("中国疾病预防控制中心", "中国疾控中心"),   # 含科技文献服务、环境健康所等二级单位
    ("中国疾控中心", "中国疾控中心"),           # 慢病中心等简称写法
    ("中国政府网", "中国政府网"),               # 含（国家卫生健康委）
)


def _src_key(a: dict) -> str:
    """把同一发布主体的不同写法归成一族，只用于打散，不改展示用的 src。"""
    s = a.get("src") or ""
    for k, v in _FAMILY:
        if s.startswith(k):
            return v
    return s


def _spread(rows: list, last_src: str = "") -> list:
    """逐位贪心打散：每条都优先挑「与上一位不同发布主体、且余量最多」的条目，一条都不丢。

    为什么按族判断：60 条里「科普中国」系的三种写法合计 11 条，
    按字面 src 判断等于没打散（实测一屏 6 条里 5 条同族）。
    为什么优先消耗余量最多的：尾巴上若剩两条同族（如两条「中国政府网」），
    只顾取最高分就会把它们并排留到最后；先消耗多的那族才能散开。
    为什么不用「跳过」：跳过再补位，尾部会插进高分条目，
    列表看着就不像按关联排过（实测出现过 0.85 排在 0.79 后面）。
    """
    if len(rows) < 2:
        return rows
    rest, out, prev = list(rows), [], last_src
    while rest:
        pick = None
        for a in rest:                 # 分数序优先：取第一条不同族的
            if _src_key(a) != prev:
                pick = a
                break
        if pick is None:               # 剩下全是同一族，无解，按原序收尾
            out.extend(rest)
            break
        rest.remove(pick)
        out.append(pick)
        prev = _src_key(pick)
    # 收尾插空：批尾若只剩同族会与上一条贴住，把它挪到前面「前后都不同族」的空位
    for i in range(1, len(out)):
        if _src_key(out[i]) != _src_key(out[i - 1]):
            continue
        for k in range(len(out) - 1):
            if k in (i - 1, i):
                continue
            if _src_key(out[k]) != _src_key(out[i]) and _src_key(out[k + 1]) != _src_key(out[i]):
                out.insert(k + 1, out.pop(i))
                break
    return out


_SRC_CAP = 2


def _cap_src(rows: list, pool: list, want: list, now, cap: int = _SRC_CAP) -> list:
    """同一批里同一发布主体（按族算）最多 cap 条，超出的用池里分数最高、未达上限的条目顶替。

    60 条里「科普中国」系合计 11 条，光靠换位/插空打不散一屏 4–5 条同族；
    被顶替的条目只是推后，末尾那屏由 pool 剩余决定，允许收尾集中。
    """
    cnt, over = {}, []
    for i, a in enumerate(rows):
        n = cnt.get(_src_key(a), 0) + 1
        cnt[_src_key(a)] = n
        if n > cap:
            over.append(i)
    if not over:
        return rows
    used = {a["id"] for a in rows}
    spare = [a for a in _rank(pool, want, now) if a["id"] not in used]
    for i in over:
        old = rows[i]
        cnt[_src_key(old)] -= 1
        for a in spare:
            if a["id"] in used or cnt.get(_src_key(a), 0) >= cap:
                continue
            used.add(a["id"])
            cnt[_src_key(a)] = cnt.get(_src_key(a), 0) + 1
            rows[i] = a
            break
        else:
            cnt[_src_key(old)] += 1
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
    # last_src 传进来的是展示用的原始 src，先归一到族名，跨批判断才和 _spread 用同一把尺
    last_src = _src_key({"src": last_src}) if last_src else ""
    pool = [a for a in ARTICLES if a["id"] not in seen]
    if not pool:
        return []

    want_all = []
    for n in (names or []):
        for w in habit_terms(n):
            if w not in want_all:
                want_all.append(w)

    groups = []
    for n in (names or []):
        want = habit_terms(n)
        if want:
            groups.append(_rank(pool, want, now))

    if not groups:
        rows = _rank(pool, [], now)[:limit]
    else:
        # 按池内比例给每族一个本批上限：60 条里「科普中国」系占 11 条，
        # 不限的话一屏 6 条能出 5 条同族；定额太死又会让它们堆到最后一屏。
        fam_total = {}
        for a in pool:
            fam_total[_src_key(a)] = fam_total.get(_src_key(a), 0) + 1
        fam_all = {}
        for a in ARTICLES:
            fam_all[_src_key(a)] = fam_all.get(_src_key(a), 0) + 1

        def _allow(fam):
            return max(1, min(2, int(round(fam_total.get(fam, 0) * limit / float(len(pool))))))

        fam_used = {}
        blocked = set()
        rows, used, idx = [], set(), [0] * len(groups)
        while len(rows) < limit:
            moved = False
            for gi, g in enumerate(groups):
                if gi in blocked:
                    continue
                while idx[gi] < len(g) and g[idx[gi]]["id"] in used:
                    idx[gi] += 1
                if idx[gi] >= len(g):
                    blocked.add(gi)
                    continue
                a = g[idx[gi]]
                if fam_used.get(_src_key(a), 0) >= _allow(_src_key(a)):
                    blocked.add(gi)          # 本批该组先让位，不丢条目
                    continue
                idx[gi] += 1
                used.add(a["id"])
                fam_used[_src_key(a)] = fam_used.get(_src_key(a), 0) + 1
                rows.append(a)
                moved = True
                if len(rows) >= limit:
                    break
            if not moved:
                # 配额把整批卡住时放宽补齐：批要凑满 6 条，
                # 否则页面靠 len(batch)<6 判「已经到底」，会提前收尾。
                # 从全池挑「批内该族最少、分数最高」的，别一次补进 4–5 条同源。
                rest = [a for a in pool if a["id"] not in used]
                if not rest:
                    break
                # 补谁？看「这一族还剩多少未被消耗」的比例：剩得越多越优先，
                # 这样 60 条是均匀消耗掉的，不会把常见来源全堆到最后一屏。
                left_cnt = {}
                for x in rest:
                    left_cnt[_src_key(x)] = left_cnt.get(_src_key(x), 0) + 1
                a = max(rest, key=lambda x: (left_cnt[_src_key(x)] / float(fam_all.get(_src_key(x), 1)),
                                            score(x, want_all, now)))
                used.add(a["id"])
                fam_used[_src_key(a)] = fam_used.get(_src_key(a), 0) + 1
                rows.append(a)
                blocked.clear()

    rows = _cap_src(rows, pool, want_all, now)
    return [dict(a, score=round(score(a, want_all, now), 3))
            for a in _spread(rows, last_src)]


def more_like(art: dict, seen: set = None, limit: int = 3,
              now: datetime.date = None) -> list:
    """「多推」用：按这条的标签再取几条同类（台账 R164，2026.12.08 新增）。

    为什么按标签而不是按打卡项：右键点「多推」说的是「这条这类多给我几条」，
    指向的是内容主题，不是他哪个打卡项。按打卡项取会把整池的早睡内容再倒一遍，
    与「同类」不是一回事。

    交集为零的一律不要：再推出来的卡片要让人一眼看出是同一路，
    凑数补位只会显得在糊弄。交集数相同的，按 score（权威 + 新鲜度）排。
    seen 由页面传入（已推集合），这里只做「不重复当前视图里的卡」。
    """
    seen = set(seen or ())
    now = now or datetime.date.today()
    tags = set(art.get("tags") or [])
    pool = [a for a in ARTICLES if a["id"] not in seen and a["id"] != art.get("id")]
    if not tags or not pool:
        return []

    def _ov(a):
        return len(tags & set(a.get("tags") or []))

    rows = [a for a in pool if _ov(a) > 0]
    rows.sort(key=lambda a: (-_ov(a), -score(a, list(tags), now), a["id"]))
    return [dict(a, score=round(score(a, list(tags), now), 3)) for a in rows[:limit]]


def total() -> int:
    return len(ARTICLES)
