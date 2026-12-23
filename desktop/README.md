# 冉星 Novarise 桌面版 源码目录

不套壳的 Windows 版：界面是 Qt 原生控件画的，没有 WebView，也不是把网页装进一个壳里。

## 怎么跑

- 装了安装包：开始菜单 / 桌面快捷方式。默认装到 `%LOCALAPPDATA%\Programs\Novarise`，安装向导可改路径
- 开发态：装好 `requirements.txt` 的依赖（PySide6）后，在源码目录 `python main.py`

## 目录分两格

    源码\          运行时真正要读的东西：assets / core / ui / main.py / README / requirements
    构建\    只有打包装包时才用的：自检.py / 打包.ps1 / 生成更新清单.ps1 / Novarise.spec / 冉星安装包.iss / ChineseSimplified.isl

判断一条文件该放哪：程序运行时会不会读它。会读的留「源码」，只有打包时才碰的丢「构建」。

仓库里的 `desktop/` 就是「源码」那一格；构建脚本留在本地工作区，因为它们依赖本机的 Inno Setup 与 PyInstaller 环境。

## 自检

    python ..\构建\自检.py

覆盖：数据字段与网页版对齐 / 导出导入往返 / 坏文件被拒 / 快照回滚 / 七个页面全部能构造能刷新 / `--goto` 定位。
自检会把数据目录指到临时文件夹，**不碰你的真实数据**。退出码 0 = 全过。

打包后的程序也自带自检，用来确认打包没把页面漏掉：

    Novarise.exe --selftest

结果写在 `%TEMP%\novarise_selftest.txt`。

## 数据在哪

    %APPDATA%\Novarise\
      data.json      主数据（结构与网页版完全一致，可直接互导）
      settings.json  本机配置（后端地址、token、主题、窗口尺寸、更新源）
      snapshots\     每天第一份自动留档，留 7 份
      logs\          运行日志（超过 200KB 自动滚动）
      errors.json    最近 5 条错误，设置页「最近错误」读它
      更新日志.md     版本改了什么，进设置页时自动补当前版本段

导入网页版备份：设置页 → 导入备份。导入前自动留快照，导错了能回滚。
**新装的人是空数据**，要把网页版导出的 JSON 导进来，历史待办/打卡/心情才会出现。

## 七个页面

今日 / 待办事项 / 心情记录 / 习惯打卡 / 工作代理 / AI 对话 / 设置

「工作代理」接的是方案 V0.3 表 22：先选分类（质量与台账 / 设计出图 / 测量与数据 / 文档与报告 / 知识检索），再选具体事项。目前每一项都标「待接入」并禁用——没接的东西不给假数据。`--goto hub`（也认 `轮毂` / `轮毂建模`）直接落到轮毂建模，`--goto sheet`（也认 `钣金` / `钣金件`）落到钣金件建模。

## 加一个新功能（三步）

1. `ui\pages\` 下新建 `xxx_page.py`，继承 `BasePage`，实现 `build()` 与 `refresh()`
2. `ui\main_window.py` 的 `PAGE_REGISTRY` 加一行 `("名字", "ui.pages.xxx_page", "XxxPage")`
3. 完事。别的地方不用动

卡片里要反复重画列表时，标题和内容必须分两层布局：`card("标题")` 返回的布局里放一个子 `QVBoxLayout`，清空子布局。
直接清卡片布局会把标题一起删掉（打卡页踩过一次）。

## 版本号规则（四段制）

    X.Y.ZZZZ
    │ │ └─── 进度刻度：完成一轮改动 +1（1000 起表示已进测试阶段）
    │ └───── 大阶段
    └─────── 从 0 开始

| 版本 | 含义 |
|---|---|
| `0.0.0000` | 新建文件夹，还跑不起来 |
| `1.0.0000` | 做出来能用了，但是毛坯 |
| `1.0.1000` | 进入测试阶段 |
| `1.0.1078` | 当前：商业版壳，游戏模块换成工作代理 |

只改 `core\appinfo.py` 的 `VERSION`；`冉星安装包.iss` 的版本号由 `打包.ps1` 用 `/D` 注入，不用手改。比较逻辑按段转数字，`1.0.1078 > 1.0.1000 > 1.0.0000` 都成立，无需为四段制改代码。

三条硬规矩：

1. **只能往上加，绝不降号**。自动更新按数值比大小（`core/update.py` 的 `parse_version`），降号会让所有用户永远收不到更新
2. 每个阶段留 999 轮迭代（`x000`～`x999`），到 `x999` 就该进下一阶段
3. 版本号只在 `core\appinfo.py` 改一处，安装包名、窗口标题、更新清单、日志段全部从它读

## 打包

一条命令搞定打包 + 自检 + 编安装包（在 `构建\` 目录里执行）：

    cd ..\构建
    .\打包.ps1                  打包 + 自检 + 编安装包
    .\打包.ps1 -SkipInstaller   只打包 + 自检（调界面时快一些）

脚本内部做的事：清 `dist` → PyInstaller 打包 → 把 `dist\Novarise\*` 展平到 `dist\` → 跑产物自检 → 编安装包。脚本用自身位置反推源码目录（`..\源码`），所以从哪个目录调用都不影响。

产物结构（**没有** 多余的 `dist\Novarise\` 那一层）：

    dist\
      Novarise.exe
      _internal\

两个容易踩的点：

1. **`--collect-submodules ui.pages` 不能省**：页面是 `importlib` 按字符串导入的，PyInstaller 静态分析看不见，省了这句打出来所有页面都会「加载失败」
2. **必须在项目目录里执行打包**：这句参数靠当前工作目录解析 `ui.pages`，在别的目录调用会静默收集到 0 个页面模块，产物照样生成、自检却全挂

## 安装包

    "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" ..\构建\冉星安装包.iss

`[Files]` 的来源是 `dist\*`（不是 `dist\Novarise\*`），跟上面展平后的结构对应。

产物：`安装包\冉星安装包_<版本>.exe`（约 33 MB，版本号取自 `core\appinfo.py`）

- 默认装到 `%LOCALAPPDATA%\Programs\Novarise`，安装向导里可以自己改路径；**静默安装本机时必须带 `/DIR="D:\Programs\Novarise"`**，否则会装回 C 盘变成两份
- 不需要管理员权限，因此不弹 UAC
- 自带卸载程序，装完安装包本身可以删
- 语言文件 `ChineseSimplified.isl` 必须带 UTF-8 BOM，否则中文变乱码

## 自动更新

链路：`update.json`（清单）+ 安装包，两条文件放静态托管即可，不需要服务器。

**托管位置**：GitHub Pages 的 `/release/` 目录，和网页版同一个站点

    线上  https://si00008.github.io/Novarise/release/update.json
          https://si00008.github.io/Novarise/release/Novarise-setup_<版本>.exe
    仓库  <仓库>\release\        （GitHub Si00008/Novarise，main 分支）

安装包在托管目录里改叫 `Novarise-setup_<版本>.exe`：Pages 对中文文件名的 URL 编码行为不保证，全 ASCII 最省事。本地产物仍是中文名。

**发版流程**（三条命令）：

    .\打包.ps1                      产出 安装包\冉星安装包_<版本>.exe
    .\生成更新清单.ps1              复制成 Novarise-setup_<版本>.exe 到 release，写 update.json，删旧包
    cd <仓库> ; git add release ; git commit -m "chore: 桌面端 <版本>" ; git push

推上去等 1–3 分钟 Pages 构，`update.json` 就能访问。**托管目录只留最新一版**，旧包靠 changelog 能回退，别让仓库被几十个 33 MB 的包撑着。

**客户端行为**：

- 启动 7 秒后自动比对一次，24 小时内不重复查；设置 › 关于 › 软件更新 可手动「检查更新」
- 有新版顶部出黄条，点「去更新」跳设置页点「下载并安装」；下载走 sha256 校验，装完静默覆盖原安装目录
- 查失败不弹窗，只写 `运行日志.log`
- 想彻底不联网查：关掉「启动时自动检查」那个勾选，别用清空地址的办法（`update_url` 为空时会被自动补回出厂地址）

清单最少两个字段：

```json
{ "version": "1.0.1078", "url": "https://…/Novarise-setup_1.0.1078.exe" }
```

可选 `sha256` / `size` / `notes` / `min_version` / `channel` / `forced`。

## 这一版不含游戏

与本机游戏相关的联动、查分、BP 界面都不在这份源码里。带联动能力的版本另有安装包（`release/Novarise-self_1.0.1077.exe`），源码留在本地工作区，不进仓库。

源码里还剩几处历史字样（`core/appinfo.py` 的版本历史注释、`core/api.py` 顶部的接口清单注释、`settings_page.py` 的改动说明），功能代码已经全删干净——这三处是记录，不是残留实现。

## 还没做的

- 工作代理九项的具体接法（设计出图、质量台账、测量数据各是一条独立线，见 APQP 里的 3D 出图方案）
- 打卡项的新增 / 编辑 / 删除（现在只有网页版已有的项，只能在今天加减次数）
- 深色模式逐页校对（切换能用，个别控件对比度待调）
- 自动更新的「真机走一遍」：下载 → 校验 → 静默覆盖，还没在本机完整跑过
