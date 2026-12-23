![冉星仪表盘截图](./Novarise.png)

# 冉星 Novarise

> 每天打开一次的生活仪表盘。网页版打开即用，Windows 桌面版可装在本机；两端数据同一套格式，报告能互相导入导出。

## 入口

| 用途 | 地址 |
| --- | --- |
| 网页版 | https://si00008.github.io/Novarise/ |
| 下载页（网页版 / 桌面版二选一） | https://si00008.github.io/Novarise/download.html |
| 更新日志 | [changelog.md](./changelog.md) |
| 反馈 | https://si00008.github.io/Novarise/feedback.html |

## 现在有什么

| 模块 | 内容 |
| --- | --- |
| 今日 | 问候、日期、坚持历程、每日一句 |
| 待办事项 | 条目卡片、完成态、清空已完成（带确认） |
| 快捷便签 | 随手记一条，跟着当天走 |
| 心情记录 | 七选一 + 情况词，日历按月看 |
| 习惯与打卡 | 按天打卡、连续天数、达标口径两端一致 |
| 档案 | 视图矩阵，翻历史各页的快照（[archive.html](./archive.html)） |
| 报告 | 导出成一份 HTML（搬运版 / 外发版），可再导入还原 |
| 游戏数据 | 舞萌 DX、舞立方、英雄联盟、英雄联盟手游 的成绩面板 |
| AI | 对话面板（`modules/ai`） |

界面是卡片式折叠布局，深浅色主题切换，移动端一套自适应。

## 目录

```
.
├── index.html            网页版主页面
├── download.html         下载页
├── feedback.html         反馈页
├── archive.html          档案 · 视图矩阵
├── changelog.md          更新日志
├── README.md / LICENSE / Novarise.png
├── favicon.ico           站点图标兜底（根路径请求）
├── favicon/              多尺寸图标：16/32/192/512 与暗色变体、apple-touch-icon
├── core/                 网页端基础模块
│   ├── style.css         全站样式
│   ├── shared.js errors.js undo.js      公共函数、错误兜底、撤销
│   ├── canonical.js sign.js            规范化与签名
│   ├── datepicker.js                   自定义日期控件
│   ├── archive.js panel.js dayfacts.js 档案、面板、今日取数
│   ├── audit.js                        数据体检（只报不改）
│   └── report.js                       报告导出 / 导入
├── modules/              业务模块
│   ├── life/             app.js 主逻辑、calendar_cn.js 农历
│   ├── game/             游戏数据面板（game.js）
│   ├── lol/              英雄联盟查分页
│   └── ai/               AI 对话
├── desktop/              桌面端源码（Qt 原生，不含游戏模块）
├── release/              两个安装包 + update.json（自动更新清单）
├── apqp/                 项目台账与方案（加密，gate.js 为门禁页）
└── tools/                发布前核验、探测脚本
```

## 本地跑起来

网页端是纯静态文件，起个本地 HTTP 服务就行——**不要直接双击 HTML**，`file://` 会拦 fetch，localStorage 也可能失效。

```bash
python -m http.server 8000
# 打开 http://127.0.0.1:8000/
```

要联调查分接口，本地得同时有后端跑在 `127.0.0.1:8080`：`modules/game/game.js` 第 18 行按 hostname 判断，本机（127.0.0.1 / localhost / file:）走本地 8080，其余走线上地址。

## 后端

查分后端是 FastAPI 的无状态透传：不存 Token、不落库、请求完即弃，部署在魔搭 ModelScope 空间，线上地址写在 `modules/game/game.js` 的 `API_BASE`。**后端源码不在本仓库**。查分失败时先看后端还活着没（浏览器打开 `<后端地址>/docs`）。前端直连该地址，不再依赖 `_redirects` 之类的同域代理。

## 桌面端

`desktop/` 是桌面端源码（Python + PySide6），能力与网页版同源，多说一句部署与打包见 [desktop/README.md](./desktop/README.md)。

- 安装包放在 `release/`，两个版本：
  - `Novarise-setup_1.0.1078.exe` —— **冉星**，默认下载的就是它，游戏模块整块换成了「工作代理」
  - `Novarise-self_1.0.1077.exe` —— 自用版，给本机个人使用，比冉星多一块本机游戏数据；源码不进仓库
- 自动更新读 `release/update.json`：`version` / `url` / `sha256` / `size` / `notes`，客户端下完先校验 SHA256 再装。清单指向的是**冉星**那份，用自用版的机器别开自动更新，否则会被覆盖成不带游戏的版本

## 版本

| 端 | 在哪看当前版本 |
| --- | --- |
| 网页版 | `modules/life/app.js` 的 `APP_VERSION`（`core/report.js` 的 `APP_V` 同步） |
| 桌面版 | `release/update.json` 的 `version` |

历史改动逐条记在 `changelog.md`，标注「已推站点」的条目表示已上线，没标的说明还在工作区。

## 许可

MIT，见 [LICENSE](./LICENSE)。欢迎在 [反馈页](https://si00008.github.io/Novarise/feedback.html) 或 Issue 里说问题、提建议；觉得有用就点个 Star ⭐。
