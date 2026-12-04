# 更新日志 (Changelog)

## [2026.11.06] - AI 接入与游戏面板首版
- **AI 助手实装**：悬浮球 + 聊天面板上线，内置智谱 GLM-4-Flash 与豆包火山方舟大模型接入
- **多模型管理**：支持模型选择器与 API Key 本地存储，预留代理转发字段以应对跨域限制
- **游戏面板首版**：右侧悬浮菜单与多游戏数据面板上线，支持面板互斥切换与返回操作
- **响应式布局调优**：宽屏网格列宽下限调整（380px），修复卡片被最高卡拉伸的问题；全局卡片折叠动效实装

## [2026.11.10] - 后端 API 立项
- 编写 `Novarise-API`，定为纯 FastAPI 极简后端。
- 跑通三条路由：`/`（自检）、`/api/hello`（连通性）、`/api/get_game_data`（按游戏返回数据）
- 预置 maimai、dancecube、lol 等五个游戏假数据，打通前后端基础调用链

## [2026.11.11] - 前后端分离与真实查分上线
- **架构重构**：将单文件（约 206KB）重新拆分为 `index.html`、`style.css`、`app.js` 三文件架构，提升工程可维护性
- **接入真实数据**：彻底废弃 `mockGameData`，部署水鱼查分器 API，支持真实舞萌 DX B50 成绩查询
- **无状态安全机制**：采用透传架构，用户 Token 仅存于浏览器，每次查分通过请求头 `X-Import-Token` 传给后端，后端用完即弃
- **跨域方案终极解法**：放弃不稳定的 cpolar 内网穿透，采用 Netlify 静态托管 + 魔搭 (ModelScope) 云端后端。通过 Netlify `_redirects` 配置反向代理，完美绕过云端网关的 CORS 拦截

## [2026.11.12] - 移动端适配与体验大修
>完成前后端全链路联通，修复移动端兼容性问题，并解决多项历史遗留Bug。
1. 前端体验与UI修复
- **AI 聊天输入框升级**: 将原本的单行 input 文本框替换为支持多行的 textarea。新增高度自适应逻辑，并重构了键盘响应：电脑端按 Enter 发送、Shift+Enter 换行；手机端按 Enter 仅换行，点击发送按钮才发送。同时修复了旧代码在手机端回车时弹出的假回复提示
- **待办日期逻辑修复**: 解决了添加未来日期待办时，待办仍然落在今天的问题。修复了 `refreshAll()` 初始化时未给 `todoDate` 赋值导致的空值回退，现在页面加载和添加后都会正确重置为今日
- **折叠状态与UI遮挡修复**: 待办卡片折叠时，隐藏了“清空已完成”按钮以及条目里的日期标签。修复了移动端 AI 聊天面板底部发送键被 Netlify 角标遮挡的问题，增加了安全区 padding，并放大了发送按钮

2. 移动端与微信兼容性优化
针对红米 K80、苹果 16 等机型在微信内置浏览器中出现的页面被强制缩小、左右留白不对称等问题进行了重构。将全局布局网格从 `1fr` 强制改为 `minmax(0, 1fr)`，并允许待办输入行折行，彻底解决了内部元素撑破视口引发的 iOS 缩放问题

3. 后端与架构部署
- **代理与请求头重构**: 测试发现魔搭的 `api-inference` 网关会拦截 Authorization 请求头，最终采用 `Netlify` 的 _redirects 文件进行反向代理。前端直接请求同域 `/api`，由 `Netlify` 转发至魔搭的 `ms.show` 域名，并将请求头统一改回 X-Import-Token。后端 main.py 同步接收该请求头并透传给水鱼服务器
- **魔搭云端构建**: 解决了魔搭创空间长时间卡在“发布中”的问题，通过重新触发构建，成功将包含最新 main.py 的 Docker 镜像推送至云端

4. 下一步计划
- 注册 `UptimeRobot` 免费监控服务，用于定时 Ping 后端接口，避免魔搭免费容器因长时间闲置而休眠
- 完善 GitHub 的 README 文档，补充展示截图
- 推进舞立方的真实查分接口接入
- 规划数据库方案，逐步替代目前依赖 localStorage 的单机存储模式

## [2026.11.13] - 舞立方真实查分接入与架构定稿
- **多游戏矩阵扩展**：后端`main.py`正式接入舞立方（DanceCube）真实数据源，支持前端透传`Access-Token`与`UserID`拉取真实成绩
- **极客级状态管理**：前段新增舞立方专属绑定卡片，实现凭证的本地隔离与互拆显隐；优化了Token过期/无效的特定拦截与报错面板展示
- **架构瘦身与容错**：移除后端异常降级（拒绝虚假数据糊弄用户），拆分出详尽的HTTP状态码（401/500/502等），让排查问题不再抓瞎
- **⚠️部署平台大换血**：由于 Netlify 免费额度耗尽导致网页停用，前端全面迁移至 GitHub Pages。由于纯静态托管无服务端代理，放弃了直连魔搭方案。
- **Cloudflare Worker 代理接入**：引入 Cloudflare Workers 作为免费的跨域反向代理（每日 10 万次免费请求），完美解决 GitHub Pages 直连魔搭 API 的 CORS 拦截问题。
- **正式版封板**：本项目完成全链路的工程化闭环，正式发布`v1.0.0`版本，代码门面（License、README、更新日志）全面就绪

## [2026.11.18] - 后端跨域代理与前段解耦重构
- **文件物理拆分**：将原本 2000 多行的单体 `app.js` 拆分为 `app.js`（基础与生活模块）、`game.js`（游戏查分模块）、`ai.js`（AI 对话模块），并在 `index.html` 中按依赖顺序引入，大幅降低维护成本。
- **免服务器跨域代理（Cloudflare Worker）**：针对 ModelScope 网关严格拦截自定义 Header 以及 `workers.dev` 直连不稳定的问题，部署独立的 Cloudflare Worker 作为反向代理。Worker 端自动处理 OPTIONS 预检请求、抹除转发请求的 Origin/Referer 头，并覆写响应 CORS 头，解决线上跨域断流。
- **凭据请求头规范化**：前端查分凭证统一使用标准的 `Authorization: Bearer <token>` 进行透传；后端新增 `_bearer_token` 解析方法，兼容旧版头并支持舞立方 `userId` 通过 Query 参数传入，避免触发魔搭网关拦截。
- **AI 接口多模型聚合**：后端接入 `litellm` 聚合模块，支持通过环境变量快速配置智谱、DeepSeek 及百炼等平台的 API Key，实现模型故障转移与统一转发。(未完成)

## [2026.11.29] - 提建议入口与反馈问卷（已推）
- **设置页新增入口**：在「最近错误」与「清空所有打卡项」之间加入「提建议」一行，点右侧「写建议」打开反馈页
- **反馈问卷页**：新增 `feedback.html`，6 道题（常用功能、想要的功能、不顺手的地方、用的版本、评分、可选联系方式），支持一键复制内容或直接生成 GitHub Issue
- **发布脚本同步**：`发布.ps1` 的文件白名单加入 `feedback.html`，避免新页面漏推

## [2026.11.30] - 网页端 · 用户档案数据层与视图矩阵页（已推）
- **档案数据层**：新增 `core/archive.js`，把待办 / 心情 / 习惯打卡 / 汇总报告与游戏 rating 统一成一份档案对象（`novarise_archive_v1`），提供归一化、指纹比对、写入、合并与 JSON 导入导出
- **设置页档案入口**：新增「导出档案 HTML」「导出档案 JSON」「导入档案」三个按钮，导出即得一份可单独打开的档案页
- **游戏数据入档**：舞萌 / 舞立方查分成功后自动写入档案，英雄联盟战绩可手动入档
- **视图矩阵页**：新增 `archive.html`，按心理学模型选图（待办条、心情日历、习惯连击格、类型环形图），页面自包含、无外部依赖；右上角「!」浮层给出模型与图的对应表，模型名点入百度百科
- **发布脚本同步**：`发布.ps1` 白名单加入 `core\archive.js` 与 `archive.html`

## [2026.11.30] - 桌面端 · LOL / LCU 联调进度（本地，未进仓库）
- **多实例探测**：`core\lcu.py` 第 59 行 `find_clients()` 遍历全部 `LeagueClientUx` 进程，端口与令牌由第 54 行 `_pick()` 从命令行 `--app-port` / `--remoting-auth-token` 正则取；网吧 lockfile 为 0 字节时同样拿得到（实测 1 实例 / 端口 60577）
- **账号判定改正**：第 141 行 `_account_of()` 名字只认 `gameName`、标签取 `tagLine`，`fetch_status()`（第 154 行）返回 `shown=Si00008#74097` 并附带 `instances` / `port`；不再走恒空的 `displayName`，网吧多开时页面能看出为什么判成未登录
- **段位双形态**：第 190 行 `fetch_ranked()` 同时接 `queueMap` 字典与 `queues` 数组，摊平成统一结构 `queue / tier / division / lp / wins / losses`；`tier` 原样透出，SALT、JADE 这类新词不猜译
- **战绩解析**：第 251 行 `fetch_matches()` 先用 `participantIdentities` 匹配本人 `puuid` 取 `participantId`，再到 `participants` 里取同号那条（第 271–284 行），不再假设第 0 条是自己
- **补充函数**：新增 `core\lcu_extra.py`，提供 `fetch_champion_map()`（英雄 id → 名字，24 小时缓存）、`fetch_ranked_all()`、`fetch_game_detail()`（单场 10 人满编）、`fetch_teammate_matches()`
- **通道探针**：新增 `_lc_check.py`，客户端在线时打印实例数、端口、账号，用来先验「自写程序能不能连 LCU」再决定改页面
- **待办未清**：`ui\pages\lol_page.py` 仍是 11-27 版（3,650 B），账号卡 / 段位卡 / 21 行战绩 / 单场展开 / 熟练度 Top5 均未落到页面；打包 exe 是否被进程白名单拦下尚未验证（11-29 实测只有浏览器类进程能读）

## [2026.12.02] - 网页端 · 待办筛选与批量管理修复（已推）
- **视图切换补上监听**：`#todoViewTabs` 原先没有点击处理，只换高亮不写 `data.todoViewMode`，点「按类型」列表不重排；现在由 `bindEvents()` 补 click 委托，写入后立即重渲染并持久化
- **标题栏按钮不再被吞**：`bindTap()` 的 `touchend` 原来无条件 `preventDefault()`，触屏上把标题栏里「批量管理」的 click 一起吃掉；改为按钮 / tab / 输入框直接放行，元素自身就是按钮时（如「添加」）保持原逻辑，避免同一动作触发两次
- **批量范围对齐列表**：`getVisibleTodos()` 原来「有搜索词就忽略日期」，选今天再搜词会把昨天的也带出来；改为日期 ∩ 关键词取交集，全选、改分类、删除都走同一份结果
- **批量态看得见才管得着**：进入批量后自动展开所有分组、取消列表 3 条高度的裁切，批量栏显示「已选 M / 列表 N 条」，点分组标题不再退出批量模式
- **折叠态清干净**：`style.css` 补 `#todoSelectModeBtn` 与 `.todo-batch-bar` 的折叠隐藏，收起后不留任何操作入口
- **发布脚本同步**：`发布.ps1` / `冒烟测试.ps1` 的查找目录从「前端」改为兼容「网页版」，脚本已能正确定位源码
## [2026.12.02] - 网页端 · 心情词表 · 清空已完成确认 · 管理习惯（已推）
- **心情改用词表**：表情包不能当心情描述。按效价 × 唤醒九组、每组轻/中/重共 27 词，`modules\life\app.js` 顶部与桌面版同一份词表；记录写 `word / valence / arousal / intensity / emoji` 五字段（emoji 保留供旧数据反查），日历、心情详情、坚持历程统一「词优先」；`index.html` 原 `#moodEmojis` 换成 `#moodWords`，并补一行罗素环形模型科普
- **清空已完成加确认**：自建 `#confirmMask` 通用确认框——取消在左、确认在右、点窗口外侧等同取消，DOM 缺失时回退原生 confirm；`clearDone()` 改 async，文案带待清条数，不再一点就删
- **新增「管理习惯」入口**：习惯卡保留「管理分类」，旁边加「管理习惯」（`#habitItemManageBtn`）；弹窗可点图标轮换、改名（失焦即存）、↑↓ 调序、删除（走确认框并同步清掉 `checkinLog` 里该 id 的记录）；`renderCheckinCatFilter()` 改为保住两个 `.cat-manage-btn`，不再只挂回一个
- **验证**：9 个 js 语法通过、冒烟 58/58；browser-use 实测词表点选与选中态、确认框取消 / 确认 / 点外侧、管理习惯改图标 / 改名 / 调序 / 删除全部正确；数据版本升 2.4.12，与桌面 1.0.1004 一致

## [2026.12.02] - 网页端 · 档案报告合并成一份（已推）
- **报告合并**：`core/archive.js` 的 `buildHTML()` 改为「概览 → 游戏 rating → 待办 / 习惯打卡 / 心情记录 / 今日便签」，导出的 HTML 打开就能看到明细，不再只有规模三行
- **字段错位修复**：`readLifeSummary()` 原来读 `d.habits` / `d.moodLog`，而 life 模块实际写的是 `d.checkins` / `d.mood`，导致档案规模长期为 0；已按真实字段取值，并补 `noteDays`
- **新增 `readLifeDetail()`**：取待办（≤300 条，按日期倒序）、习惯项、心情（≤60 天）、便签（≤30 天），`exportHTML()` 写入 `obj.lifeDetail`，报告自包含
- **游戏标题带 rating**：各游戏板块 `<h2>` 加 `rating` 小标，与桌面端 `core/report_html.py` 逐字对齐；两端导出的板块标题、底部声明完全一致


## [2026.12.02] - 网页端 · 心情七选一 · 模型「!」浮层（已推）
- **心情改成一排七个**：`modules\life\app.js` 顶部新增 `MOOD_PICKS`（🤩兴奋 / 😄开心 / 🙂平静 / 😐平淡 / 😤烦躁 / 😔失落 / 😪疲惫），`renderMoodWords()` 渲染 7 个带 emoji 的胶囊；`core\style.css` 的 `.mood-words` 改 7 列 grid，≤760px 4 列、≤420px 3 列
- **可以自己写一句**：`index.html` 心情卡新增 `#moodCustomInput`（限 12 字）与「记下」，`selectMoodCustom()` 写 `word`、`emoji=✍️`、`custom=true`、坐标留空，回车即提交；旧 27 词记录仍按 `MOOD_LEVELS` 反查
- **心情卡右上角「!」**：标题行拆成 `#moodTitle` + `#moodHelp`，`initMoodHelp()` 注入 8 行「模型 ↔ 图」表并调 `bindHelp()`（悬停 0.5 s 显示、点模型名跳百度百科）；`renderMoodEditor` 只改标题文字，不会再吃掉按钮
- **报告页头「!」**：`core\archive.js` 新增 `MODEL_ROWS / baike / modelPopHTML / helpHTML / bindHelp`，`buildHTML()` 页头改 `.hd` 结构注入同一张表；`readLifeDetail()` 心情补 `emoji`，报告表格显示「😄 开心」
- **验证**：node 自检 13/13（浮层结构、8 个百科链接、悬停脚本），报告回归通过；Edge headless 截图确认真实首页七词一排 + 自定义输入 + 浮层展开 8 行

## [2026.12.02] - 桌面端 1.0.1008 · 修窗口边缘光标与「!」浮层（已推）
- **光标粘住**：`ui\frame.py` 第 24 行 `EDGE_GRAB` 4→6（连 12px 边距共 18px），第 220–223 行加 `self._cursor_watch`（60ms），第 250 行 `_sync_cursor()` 每拍按 `QCursor.pos()` 重算边缘状态——原来只在 `GlassShell.mouseMoveEvent` 里设光标，鼠标一进子控件事件被吃，缩放光标就一直挂着；第 258 行 `_apply_edge_cursor()`、第 278 行 `_set_cursor()`（同值跳过）、第 282 行 `_clear_cursor()` 分工清楚，拖动中（`mouseButtons() != NoButton`）不动
- **「!」一直闪**：旧版浮层是 `QFrame(None, Qt.Popup)` 独立窗口，一 show 原窗口就吃一次 Leave，hover 被重置 → 0.5s 弹、120ms 收、再弹。`ui\widgets.py` 第 298 行起整类重写：浮层改 `QFrame(self.window())` 同窗口子控件（`_build_pop` 第 407 行、`_show_pop` 第 424 行 `mapTo` 定位 + `raise_()`），`eventFilter`（第 352 行）只在弹出期间给 `QApplication` 装过滤器，按 `ev.globalPosition()` 判 `_hit()`（第 383 行）；`HIDE_MS` 120→320（第 318 行），慢速穿过 8px 空隙不再中途消失；点空白与窗口失焦立即收
- **验证**：`check_help_cursor.py` 事件模拟 21 项全 PASS（连跑 3 次一致）——按钮上停 0.72s 不闪、穿过空隙 120ms 不收、进浮层保持、移开 320ms 后收、点空白即收、四边与两角光标分发、中间与框外回箭头、看门狗自动清箭头；`check_help_real.py` 在真实 `MainWindow`（1177×662，含边框与页面滚动）里浮层 590×259 完整落在窗口内、压住内容不被盖；打包 selftest「1.0.1008 / 页面 8 / 加载失败 无 / 通过」
- **发布**：安装包 33.10 MB，sha256 `73e08ebb…`，commit `446e750`；本机 `/DIR=D:\Programs\Novarise` 静默覆盖后 selftest 通过

## [2026.12.02] - 桌面端 1.0.1009 · 日期框三处统一（已推）
- **问题**：上一版只把待办页的日期框换成 DateField，习惯打卡与坚持历程还是 `QDateEdit + setCalendarPopup`，同一个功能三个页两种长相，年份依旧只能一年年点
- **习惯打卡**：`ui\pages\habit_page.py` 第 33 行改 `DateField()`，第 34 行 `changed.connect(render_list)`；第 72 行 `_day()` 直接取 `date()`（ISO 字符串）；原第 173 行 `setReadOnly(False)` 删掉（DateField 没有只读态，「历史日期只读」仍由提示语与按钮禁用表达）；第 12/14/20 行清理 `QDate`、`QDateEdit` 导入并补 `DateField`
- **坚持历程**：`ui\pages\journey_page.py` 第 6–7 行 `QDate`/`QDateEdit` 导入整行删除，第 9 行补 `DateField`，第 23 行改 `DateField()`，第 42 行 `_day()` 同上
- **一致的行为**：标签常显年份（2026年12月2日）；单击弹 `QCalendarWidget`（点顶部年份直接跳年份表）；双击标签转输入框，认 `2026-12-02` / `2026年12月2日` / `2026/12/2` / `20261202` / `12-02`，认不出退回原值
- **验证**：`check_datefield.py` 34 项全 PASS（解析器 6 种写法、三页类型与初值、双击进编辑态、敲 2026-11-05 生效并回按钮态、日历弹窗定位在该日）；打包 selftest「1.0.1009 / 页面 8 / 加载失败 无 / 通过」；commit `2937b49`，本机已静默覆盖


## [2026.12.02] - 桌面端 1.0.1010 · 日历弹窗重做（已推）
- **问题**：日期弹窗还是 `QCalendarWidget` 的原生 Windows 皮肤——顶栏写「十二月、2026」，年份在月后面、中间还夹个顿号；月份表头红字、按钮方角，整块跟冉星的浅色圆角卡片不是一路
- **做法**：新增 `ui\calpop.py` 的 `CalendarPop`，整块自绘；`DateField.open_calendar()` 里那套 `QDialog + QCalendarWidget`（约 45 行）删掉
- **顶部**：`«` 切年、`‹` 切月、中间「2026年12月」（年份在前）、`›`、`»`；双击中间那行变输入框，整串敲 `2026-11-05` 跳到该日并选中，只敲 `2026年3月` 也能跳月
- **日格**：42 格按主题色画——选中实心主色、今天主色描边、非本月淡字、周末浅灰（不再刺眼红）；点一日即选中，双击直接确定
- **外观**：白卡 + 1px 边框 + 14px 圆角 + 轻微投影（QGraphicsDropShadowEffect），主色跟 `theme_color` 走，浅/深色自动适配
- **键盘**：Esc 关、回车确定、方向键走日、PageUp/PageDown 翻月
- **两个踩过的坑**：①隐藏握着焦点的 `QLineEdit` 会让输入法自己收尾，抛 `0x8001010d` 崩进程，所以藏之前先把焦点挪走；②每次弹出都新建浮层再 `deleteLater` 同样崩，改成按日期框缓存一份、只调 `reset()`
- **验证**：`check_calpop.py` 三页 51 项全 PASS；打包 selftest「1.0.1010 / 页面 8 / 加载失败 无 / 通过」；commit `33a1f0a`，本机已静默覆盖


## [2026.12.02] - 桌面端 1.0.1011 · 修日历浮层 QWindow 报错（已推）
- **现象**：1.0.1010 装好后点窗口标题栏/边框，顶部弹黄条 `TypeError: 'QWidget.isAncestorOf' called with wrong argument types: isAncestorOf(QWindow)`
- **根因**：`CalendarPop.eventFilter` 里一句 `not self.isAncestorOf(obj)` 默认 obj 一定是 QWidget。这个过滤器装在 `QApplication` 上，顶层 `QWindow` 的鼠标事件同样会进来
- **改法**：`ui\calpop.py` 第 288 行改成 `inside = isinstance(obj, QWidget) and self.isAncestorOf(obj)`，obj 是 QWindow 时短路为「点在浮层外」，照常收起、不再抛
- **验证**：`check_calpop.py` 新增「QWindow 事件不抛异常 / 点 QWindow 收起」两项 × 三页，共 57 项全 PASS；commit `29d542d`，线上 update.json 已刷 1.0.1011（34740391），本机已静默覆盖

## [2026.12.02] - 桌面端 1.0.1012 · 清空已完成加确认（已推）
- **现象**：待办页「清空已完成」点一下直接删，删完不可恢复，跟网页版 `askConfirm('确认清除今天已完成的 N 条待办吗？清除后不可恢复。')` 不对齐
- **改法**：新建 `ui\confirm.py` 的 `ConfirmDialog`，无边框 + 透明底 + `QFrame#ConfirmCard` 圆角白卡 + 投影；`todo_page.clear_done()` 在动数据之前先 `ask()`，返回 False 直接 return
- **为什么自绘**：`QMessageBox` 是系统皮肤，和冉星的白卡圆角完全两个样子；这套卡片后面单条删除、习惯删除都能直接复用
- **细节**：「取消」`setDefault(True)` 抢默认回车，红色只给「清除」；正文写「N 条」而不是只说「确定/取消」；没有已完成时不弹框只提示一句
- **主题**：`theme.py` 加 `danger`（浅 #C0453E / 深 #E06C75）与 `danger_dark`，悬停才变深，避免静止时压过主色
- **验证**：`check_confirm.py` 22 项全 PASS（含取消不动数据 4→4、确认后 4→1 且留下未完成、无已完成时不弹）；打包 selftest「1.0.1012 / 页面 8 / 加载失败 无 / 通过」；安装包 34743701 B / sha256 `2b8eb568…`

## [2026.12.02] - 桌面端 1.0.1013 · 删待办/删打卡也走同一张确认卡片（已推）
- **改法**：`todo_page._delete()`、`habit_page.delete_item()` 都换成 `ConfirmDialog.ask()`，`habit_page` 里最后那处 `QMessageBox.question` 一并撤掉
- **文案**：统一成「确定删除这条待办 / 这项打卡 / 这批待办吗？」，三处句式对齐，按钮统一写「删除」
- **内容回显**：删单条会带上条目文字，超 30 字截断加省略号——卡片宽度是固定的，长文案不截会横向撑开
- **打卡多一句**：「它在这份数据里的历史打卡记录也会一起清掉」，这一项删的不只是当天，是定义加全部历史
- **验证**：`check_confirm2.py` 22 项全 PASS（取消 4→4 不动、确认 4→3 删对、超长截断、打卡删后 checkinLog 里 hid 一并清掉）；打包 selftest「1.0.1013 / 页面 8 / 加载失败 无 / 通过」；安装包 34749316 B / sha256 `881ab1ec…`

## [2026.12.05] - 网页端 · 反馈页加联系方式（已推）
- **位置**：`feedback.html` 主表单卡下方新增「冉星联系方式」卡（第 140 行起），不挡问卷、不参与提交
- **内容**：QQ `2446473196`（第 144 行 `#qqNum`）、微信 `wivogla`（第 149 行 `#wxNum`，`.plain` 走等宽字距，免得 `l` 和 `1` 看混）
- **复制按钮**：两个 `data-copy` 小按钮（第 145、150 行）；逻辑在 223–239 行，优先 `navigator.clipboard.writeText`，不可用退回 `fallbackCopy`（`execCommand('copy')`），微信内置浏览器也能用；成功后按钮写「已复制」，1400ms 还原
- **验证**：线上打开，两按钮存在、点击文案变「已复制」、控制台 0 报错；420×1394 截图确认不挤问卷
- **提交**：`0bb7e5a`（首版）、`3ce585c`（微信号改等宽字距）

## [2026.12.05] - 网页端 · 坚持历程改成周复盘条（已推）
- **为什么改**：原来这张卡是「今日明细」——一句摘要加一列明细；标题数字取 `data.checkins.length`（打卡定义条数，不是天数），打卡读 `data.checkins[].count/countDate`（只有今天的数），心情区硬编码五个表情；在历程里给历史日期打卡还会覆盖今天的 count
- **新形态**：`index.html` 第 331–357 行，`#card-journey` 换骨架——标题右侧 `#journeyRange`（334）、`#journeyWeekTabs` 本周/上周（345）、`#journeyKpis` 三格（351）、`#journeyCells` 打卡七格（353）、`#journeyDays` 星期标注（354）、`#journeyMoodBars` 心情七条（355）、`#journeyLine` 一句结论（357）；原 `#journeySummary`/`#journeyDetail` 删掉
- **样式**：`core/style.css` 第 526–571 行整块 `.jv-*` 替换旧 `.journey-summary/.journey-detail-*`；打卡格 32px 高、心情条 48px 高、KPI 内边距 12px；断一天留虚线空洞（`i.gap::after`，第 556 行）、今天主色描边（`i.today`）；深色模式格子与心情条用 `rgba(var(--primary-rgb),0.14)` 兜底
- **口径**（`modules/life/app.js` 第 2081–2193 行 `renderJourney` 重写）：周一开始；打卡按天算，当日任一习惯到量即达标，历史读 `checkinLog[日期][id]`、今天读 `checkins[].count`；分母只算已过天数，未来格子淡显；结论按「第一个断点周几 + 之后连续达标几天」生成，没记录就写「这一周还没有记录」
- **辅助**：`WD_CN`（2048）、`JV_VALENCE_COLOR`（2050，好浅绿/中灰蓝/差浅红）、`JV_AROUSAL_HEIGHT`（2051，高 88/中 66/低 44）；`isoOfDate`（2054）、`isoAddDays`（2058）、`weekStartOf`（2063）、`mdOf`（2068）、`habitCountOn`（2070）、`moodEntryOf`（2076）；`journeyStats`（2052、2121）给折叠概览复用，`getCardOverviewData`（2226）折叠时显示本周达标天数
- **两条要求**：卡面只留数字与格条，**不出现任何心理学模型字样**（模型说明统一进「!」浮层，另行开工）；**便签行去掉**，上周没数据就空着，不补假数据
- **其他卡片没动**：同页 `card-checkin`/`card-todo`/`card-mood` 位置与高度不变；只这张比原来略长（手机宽 372px，桌面 1280 宽下高 380px）
- **验证**：本地 `127.0.0.1:8123` + Edge CDP 注入一周样例数据，11 项全过——本周 `5/6`/`3/6`/`6/6`、七格 `ok,ok,gap,ok,ok,ok today,future`、结论「打卡断在周三，后面 3 天接上了」；切上周 `11-23 → 11-29` 全留空、`0/7`、`—`、「这一周还没有记录」；日期框弹出「今天」能回；点心情条即时变高变色（`height:88%`、`#A8D5BA`）；打卡 +1 与勾待办后 KPI 实时刷新；折叠出 chip `5/6`、展开消失；深色模式底色正确；横向无溢出（`scrollWidth=390`）；页面报错 0
- **提交**：`4a2dae9`

## [2026.12.05] - APQP · 四份文件带版本号（已推）
- **改名**：`冉星宗旨与决策台账.xlsx` → `冉星宗旨与决策台账-v1.38.xlsx`；`立项书-冉星Novarise.md` → `立项书-冉星Novarise-v0.4.md`；`冉星思路整合档.md` → `冉星思路整合档-v1.0.md`；`冉星-导出报告与设备验证方案-V6.docx` 本来就有 V6，不动
- **站点跟随**：`APQP站点生成.py` 新增 `vsfx()` 从源文件名末尾解析版本，下载名跟原件同名同版（`Novarise-ledger-v1.38.xlsx` / `Novarise-plan-V6.docx` / `Novarise-proposal-v0.4.md` / `Novarise-thinking-v1.0.md`）；脚本里不再另写一份版本号，升版只改文件名
- **页面**：文件列表卡片标题下加一行原文件名（等宽小字），下载链接指向带版本的名字；台账在线预览页的「下载原件」同步；在线预览页名（`Novarise-*.html`）保持固定，旧收藏链接不断
- **版本不升**：四份文件都沿用原版本（台账 v1.38、立项书 v0.4、思路档 v1.0、方案 V6），只改文件名，不因改名开新版本
- **文内引用同步**：立项书 5 处、方案 docx 表格 1 处（`冉星宗旨与决策台账-v1.38.xlsx`）、台账「10-使用说明」1 处（思路档名）
- **台账**：新增 R84（已完成）、T89（思路：文件名自带版本），台账版本不变，仍 v1.38（已推）
- **验证**：本地生成后四个下载名与四个源文件名一一对应，`下载.html` 清单四个都在；加密后 16 个文件、明文残留 0；线上密文与本地逐字节一致