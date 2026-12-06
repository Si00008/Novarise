# -*- coding: utf-8 -*-
"""英雄联盟面板：账号 / 段位 / 战绩 / 单场展开 / 熟练度。

数据解析全在 core/lcu.py 与 core/lcu_extra.py，本页只负责画，不碰原始 JSON。
字段依据 2026-11-30 网吧机真实抓包（0.2-杂项/LCU实测结论-20261130.md）：

1. 名字只有 gameName + tagLine，displayName 恒为空；
2. 段位在 queueMap 里，一个账号可能同时有单双排 / 灵活 / 翡翠单双三档；
3. 战绩列表每场只给本玩家 1 条，5v5 必须再拉单场详情；
4. 熟练度接口给全量，这里只取前 5。

刷新策略：进页面拉一次全量；6 秒一次的定时器只探「连没连上」，
客户端从「未登录」变「已登录」时才顺带补拉一次数据，避免白烧接口。
"""
import time
from datetime import datetime, timezone

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QLabel, QHBoxLayout, QVBoxLayout, QComboBox, QProgressBar, QFrame,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView, QPushButton, QWidget,
)

from ui.theme import LIGHT, DARK
from core import lcu, lcu_extra, lol_history
from ui.async_task import run_async


# 队列名：只列国服常见档，没收录的显示「队列 ID 420」这种原值，不猜
QUEUE_CN = {
    420: "单双排", 440: "灵活组排", 430: "匹配", 400: "普通征召",
    450: "极地大乱斗", 490: "快速匹配", 720: "大乱斗克隆",
    1700: "斗魂竞技场", 2400: "斗魂竞技场", 1900: "无限火力",
}

# 排位队列键名：SALT / JADE 是国服特有档，官方没有中文名，
# 这里只把「JADE」原样保留、把队列结构翻成中文，绝不猜成翡翠/翡翠单双。
QUEUE_KEY_CN = {
    "RANKED_SOLO_5x5": "单双排",
    "RANKED_FLEX_SR": "灵活组排",
    "JADE_RANKED_SOLO_5x5": "JADE 单双排",
}

# 段位中文：SALT / JADE 这类国服新词没有官方中文，**原样显示**，不许猜译
TIER_CN = {
    "IRON": "黑铁", "BRONZE": "青铜", "SILVER": "白银", "GOLD": "黄金",
    "PLATINUM": "铂金", "EMERALD": "翡翠", "DIAMOND": "钻石",
    "MASTER": "大师", "GRANDMASTER": "宗师", "CHALLENGER": "王者",
}

# 段位卡主展示的优先级：单双排 > 灵活组排 > 其余
RANK_ORDER = ("RANKED_SOLO_5x5", "RANKED_FLEX_SR", "JADE_RANKED_SOLO_5x5")


def _fmt_time(s: str) -> str:
    """gameCreationDate 是 UTC ISO 串（…Z），转成本地「MM-DD HH:MM」。"""
    if not s:
        return "-"
    try:
        t = s.replace("Z", "+00:00")
        dt = datetime.fromisoformat(t)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone().strftime("%m-%d %H:%M")
    except Exception:
        return str(s)[:16]


def _fmt_int(v) -> str:
    try:
        return "{:,}".format(int(v or 0))
    except (TypeError, ValueError):
        return str(v)


def _collect() -> dict:
    """一次性把「自己这一侧」全部取回来。任一块出错只记一条，不影响其它块。

    队友是另一趟（_collect_team）：5 个人各 3 个接口，混在这里会把整页拖慢到
    十几秒，选人阶段根本等不起。
    """
    st = lcu.fetch_status()
    out = {"status": st, "ranked": [], "matches": [], "mastery": [],
           "champs": {}, "loot": None, "errors": []}
    if not st.get("logged_in"):
        return out

    def safe(key, fn):
        try:
            v = fn()
            if v:
                out[key] = v
        except Exception as e:
            out["errors"].append("%s：%s" % (key, e))

    safe("ranked", lcu_extra.fetch_ranked_all)
    safe("matches", lambda: lcu.fetch_matches(limit=20))
    safe("mastery", lambda: lcu.fetch_mastery(limit=5))
    safe("champs", lcu_extra.fetch_champion_map)
    safe("loot", lcu_extra.fetch_loot)
    return out


class LolPanel(QWidget):
    """英雄联盟的四块内容（连接 / 账号 / 段位 / 战绩 / 单场 / 熟练度）。

    2026-12-01 起它不再是独立页面，而是嵌进「游戏数据」页里当 MOBA 分类的内容面板，
    所以这里不画页面标题、不带滚动区——滚动由外层页面负责。
    """

    # ---------- 建界面 ----------
    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(12)
        self._build()
        self.lay.addStretch(1)

    # 页面基类里那几个控件工厂，这里按同样口径重建一份（面板不继承 BasePage）
    def _card(self, lay, title=""):
        frame = QFrame()
        frame.setObjectName("Card")
        inner = QVBoxLayout(frame)
        inner.setContentsMargins(14, 12, 14, 14)
        inner.setSpacing(8)
        if title:
            t = QLabel(title)
            t.setObjectName("H2")
            inner.addWidget(t)
        lay.addWidget(frame)
        return frame, inner

    def _muted(self, text):
        lab = QLabel(text)
        lab.setObjectName("Muted")
        lab.setWordWrap(True)
        return lab

    def _dim(self, text):
        lab = QLabel(text)
        lab.setObjectName("Dim")
        lab.setWordWrap(True)
        return lab

    def _btn(self, text, ghost=False):
        b = QPushButton(text)
        b.setObjectName("Ghost" if ghost else "Primary")
        b.setCursor(Qt.PointingHandCursor)
        return b

    def _build(self):
        self._champs = {}
        self._ranked = []
        self._matches = []
        self._loaded_at = 0.0
        self._loading = False
        self._last_phase = ""

        primary = self.ctx.config.get("theme_color") or "#6CB4EE"
        dark = bool(self.ctx.config.get("dark"))
        self._pal = DARK if dark else LIGHT
        self._primary = primary
        # 【2026.12.06 A44】胜负配色统一取 theme.py，页面里不再散写色值
        self._win_color = self._pal["win"]
        self._lose_color = self._pal["lose"]
        self._win_bg = self._pal["win_bg"]
        self._lose_bg = self._pal["lose_bg"]

        # ---- 连接状态 ----
        _, top = self._card(self.lay, "客户端连接")
        row = QHBoxLayout()
        row.setSpacing(8)
        self.state = QLabel("还没检测")
        self.state.setObjectName("H2")
        row.addWidget(self.state, 1)
        b = self._btn("重新检测")
        b.clicked.connect(lambda: self.probe())
        row.addWidget(b)
        b2 = self._btn("刷新数据", ghost=True)
        b2.clicked.connect(self.load)
        row.addWidget(b2)
        top.addLayout(row)

        self.hint = QLabel("")
        self.hint.setObjectName("Muted")
        self.hint.setWordWrap(True)
        top.addWidget(self.hint)

        # ---- 账号 ----
        _, who = self._card(self.lay, "当前账号")
        self.who_lay = QVBoxLayout()
        self.who_lay.setSpacing(6)
        who.addLayout(self.who_lay)

        # ---- 段位 ----
        _, rank = self._card(self.lay, "段位")
        rrow = QHBoxLayout()
        rrow.setSpacing(8)
        self.rank_combo = QComboBox()
        self.rank_combo.setMinimumWidth(150)
        self.rank_combo.currentIndexChanged.connect(self._render_rank_main)
        rrow.addWidget(self.rank_combo)
        rrow.addStretch(1)
        rank.addLayout(rrow)

        self.rank_main = QLabel("")
        self.rank_main.setStyleSheet("font-size: 20px; font-weight: 600;")
        rank.addWidget(self.rank_main)
        self.rank_sub = QLabel("")
        self.rank_sub.setObjectName("Muted")
        rank.addWidget(self.rank_sub)
        self.rank_rest = QVBoxLayout()
        self.rank_rest.setSpacing(2)
        rank.addLayout(self.rank_rest)

        # ---- 双方阵容（选人 / 对局）----
        # 大厅里没队伍时只留一句话。选人阶段把 10 个人列出来——这是玩家最急的
        # 那几十秒，所以名单先出、评价后补，不让一句「加载中」挡住整块。
        # 我方 / 对方放在同一张卡里，各带一行小标题；自己那行高亮标「我」。
        _, team = self._card(self.lay, "这一把的双方")
        self._team_source = ""
        self.team_note = QLabel("")
        self.team_note.setObjectName("Muted")
        self.team_note.setWordWrap(True)
        team.addWidget(self.team_note)
        self.team_lay = QVBoxLayout()
        self.team_lay.setSpacing(6)
        team.addLayout(self.team_lay)

        # ---- 战绩 ----
        _, match = self._card(self.lay, "近期战绩")
        self.match_sum = QLabel("")
        self.match_sum.setObjectName("Muted")
        match.addWidget(self.match_sum)
        # 本地累积库的收录情况：LCU 只给 20 场，越用越全，得让用户看见攒到哪了
        self.match_hist = QLabel("")
        self.match_hist.setObjectName("Dim")
        match.addWidget(self.match_hist)
        match.addWidget(self._dim("点任意一行，下面展开这局的十个人"))

        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(
            ["英雄", "结果", "KDA", "补刀", "伤害", "时长", "队列", "时间"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.Stretch)
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        # 队列 / 时间是定长文本，Stretch 会把它压成「11-29 ...」，按内容给宽
        hh.setSectionResizeMode(6, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(7, QHeaderView.ResizeToContents)
        self.table.cellClicked.connect(self._on_row)
        self.table.setVisible(False)
        match.addWidget(self.table)

        # ---- 单场展开 ----
        self.detail_card, det = self._card(self.lay, "单场 5v5")
        self.detail_hint = QLabel("点上面任意一场，这里展开十个人的数据。")
        self.detail_hint.setObjectName("Muted")
        self.detail_hint.setWordWrap(True)
        det.addWidget(self.detail_hint)

        self.detail_table = QTableWidget(0, 6)
        self.detail_table.setHorizontalHeaderLabels(
            ["阵营", "英雄", "玩家", "KDA", "金币", "伤害"])
        self.detail_table.verticalHeader().setVisible(False)
        self.detail_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.detail_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        # 玩家 ID 是「名字#tag」定长，Stretch 会截成「Si00008#74…」
        self.detail_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.detail_table.setVisible(False)
        det.addWidget(self.detail_table)
        self.detail_card.setVisible(False)

        # ---- 熟练度 ----
        _, mast = self._card(self.lay, "熟练度 Top5")
        self.mast_lay = QVBoxLayout()
        self.mast_lay.setSpacing(6)
        mast.addLayout(self.mast_lay)

        # ---- 战利品 ----
        # 只做「看得懂」的汇总：多少件、哪几类、能融出多少。不画图标网格——
        # 客户端给了 splashPath / tilePath，但那是它自己资源目录里的相对路径，
        # 桌面版没打包这些图，硬拼会全是破图。
        _, loot = self._card(self.lay, "战利品")
        self.loot_sum = QLabel("")
        self.loot_sum.setObjectName("Muted")
        self.loot_sum.setWordWrap(True)
        loot.addWidget(self.loot_sum)
        self.loot_lay = QVBoxLayout()
        self.loot_lay.setSpacing(3)
        loot.addLayout(self.loot_lay)

        self._placeholder()

        # 【2026-12-05 改】6 秒 → 15 秒，只测「连没连上」，不重拉全量。
        # 起因：账号被封这件事发生后，把对客户端的请求量压到最小——大厅里
        # 每轮 1 次（账号）+ 1 次（阶段），选人/对局才多一问。
        self._timer = QTimer(self)
        self._timer.setInterval(15000)
        self._timer.timeout.connect(self._auto)
        self._timer.start()

    def _placeholder(self):
        self._clear(self.who_lay)
        self.who_lay.addWidget(self._dim("连上客户端并登录后，这里显示召唤师名与等级"))
        for lay in (self.rank_rest, self.mast_lay, self.team_lay, self.loot_lay):
            self._clear(lay)
        self.team_note.setText("连上客户端后，选人 / 对局里双方的 10 个人会列在这里")
        self.loot_sum.setText("连上客户端后显示战利品汇总")
        # 段位卡在没有数据时只留一个空框，看起来像坏了；补一句话说明它等什么
        self.rank_rest.addWidget(self._dim("连上客户端后显示单双排 / 灵活组排等各档位"))
        self.rank_combo.clear()
        self.rank_combo.setVisible(False)
        self.rank_main.setText("")
        self.rank_sub.setText("")
        # 空的大字号行会把卡片撑成一块空白，隐藏掉，等有段位再显出来
        self.rank_main.setVisible(False)
        self.rank_sub.setVisible(False)
        self.match_sum.setText("等客户端连上后读取")
        self.table.setVisible(False)
        self.table.setRowCount(0)

    # ---------- 取数 ----------
    def _auto(self):
        if not self.isVisible():
            return
        self.probe(silent=True)
        # 数据只在「刚连上」或「放久了」时补拉，定时器不背这个锅
        # 【2026-12-05 改】120 秒 → 300 秒：全量一趟要问 5 个以上接口（含 20 场
        # 战绩、队友 10 人），原来两分钟一次，一天下来请求数很可观。
        if self.state.text() == "已连接" and time.time() - self._loaded_at > 300:
            self.load()
        # 阶段单探一次：大厅进选人只有几十秒，等五分钟的全量刷新赶不上
        run_async(lcu.fetch_live, self._on_phase, None)

    def probe(self, silent: bool = False):
        if not silent:
            self.state.setText("检测中…")
        run_async(lcu.fetch_status, self.on_status, self.on_fail)
        if not silent:
            # 手动检测才顺手问一次阶段：已进选人就自动切到对局视图（A97）。
            # silent=True 是后台空转探活，绝不抢用户视线。
            self.check_bp()

    def check_bp(self):
        """问一次实时阶段；在选人就切到对局视图。

        只认 ChampSelect 一族（含 FINALIZATION，选人最后 10 秒锁定）。
        取不到、没登录、在大厅，都安静地什么都不做。
        """
        def ok(live):
            try:
                phase = str((live or {}).get("phase") or "")
            except Exception:
                return
            if "ChampSelect" not in phase and "FINALIZATION" not in phase:
                return
            fn = getattr(self.ctx, "open_bp", None)
            if callable(fn):
                try:
                    fn()
                except Exception:
                    pass

        run_async(lcu.fetch_live, ok, None)

    def load(self):
        # 上一次还没回来就不再发：客户端恰好断开时，6 秒定时器会一直重试
        if self._loading:
            return
        self._loading = True
        if self.state.text() not in ("已连接", "读取中…"):
            self.state.setText("读取中…")
        run_async(_collect, self.on_data, self.on_fail)

    def on_fail(self, err: str):
        self._loading = False
        self.state.setText("检测失败")
        self.hint.setText(str(err))

    def on_status(self, st):
        st = st or {}
        n = int(st.get("instances") or 0)
        extra = "（本机有 %d 个客户端进程，已逐个试过）" % n if n > 1 else ""

        if st.get("logged_in"):
            was = self.state.text()
            self.state.setText("已连接")
            self.hint.setText("只读本机接口，不注入客户端，不涉及封号。" + extra)
            self._render_account(st)
            # 从未连接转到已连接，才自动补一次全量
            if was != "已连接" and time.time() - self._loaded_at > 5:
                self.load()
        elif st.get("running"):
            self.state.setText("客户端已开，未登录")
            self.hint.setText((st.get("msg") or "") + extra)
            self._placeholder()
        else:
            self.state.setText("客户端未运行")
            self.hint.setText(st.get("msg") or "")
            self._placeholder()

    def on_data(self, d):
        d = d or {}
        self._loading = False
        st = d.get("status") or {}
        if not st.get("logged_in"):
            self.on_status(st)
            return

        self.state.setText("已连接")
        self._champs = d.get("champs") or {}
        self._ranked = d.get("ranked") or []
        self._matches = d.get("matches") or []
        self._loaded_at = time.time()

        # 并进本地累积库：LCU 只给 20 场，攒着才有「完整生涯」
        try:
            self._hist = lol_history.record(self.ctx.store.dir, self._matches)
        except Exception:
            self._hist = None

        self._render_account(st)
        self._render_ranked()
        self._render_matches()
        self._render_mastery(d.get("mastery") or [])
        self._render_loot(d.get("loot"))
        # 队友是另一趟，放在最后发：自己这一屏先显示出来
        self.load_team()

        errs = d.get("errors") or []
        if errs:
            self.hint.setText("部分数据没取到：" + "；".join(errs))
        else:
            self.hint.setText("只读本机接口，不注入客户端，不涉及封号。")

    # ---------- 渲染 ----------
    def _cname(self, cid) -> str:
        return self._champs.get(cid) or ("英雄 %s" % cid)

    def _render_account(self, st):
        self._clear(self.who_lay)
        name = QLabel(str(st.get("shown") or st.get("name") or ""))
        name.setStyleSheet("font-size: 20px; font-weight: 600;")
        self.who_lay.addWidget(name)

        bits = []
        if st.get("level"):
            bits.append("等级 %s" % st.get("level"))
        if st.get("icon"):
            bits.append("头像 %s" % st.get("icon"))
        if st.get("instances"):
            bits.append("%d 个客户端实例" % int(st.get("instances")))
        self.who_lay.addWidget(self._muted("  ·  ".join(bits) or "账号信息不完整"))

    def _render_ranked(self):
        rows = list(self._ranked or [])

        self.rank_combo.blockSignals(True)
        self.rank_combo.clear()
        for r in rows:
            key = r.get("queue") or ""
            r["_label"] = QUEUE_KEY_CN.get(key) or key or "未知队列"
            self.rank_combo.addItem("%s　%s %s" % (r["_label"], TIER_CN.get(r.get("tier"), r.get("tier")),
                                                   r.get("division") or ""), key)
        # 默认主档：单双排 > 灵活 > 第一档
        idx = 0
        for key in RANK_ORDER:
            j = next((k for k, r in enumerate(rows) if r.get("queue") == key), None)
            if j is not None:
                idx = j
                break
        if rows:
            self.rank_combo.setCurrentIndex(idx)
        self.rank_combo.blockSignals(False)
        self.rank_combo.setVisible(bool(rows))

        if not rows:
            self._clear(self.rank_rest)
            self.rank_main.setText("暂无段位")
            self.rank_sub.setText("这个账号本赛季还没有定级成绩")
            self.rank_main.setVisible(True)
            self.rank_sub.setVisible(True)
            return

        self._render_rank_main()

    def _render_rank_main(self):
        rows = self._ranked or []
        if not rows:
            return
        self.rank_main.setVisible(True)
        self.rank_sub.setVisible(True)
        i = self.rank_combo.currentIndex()
        r = rows[i] if 0 <= i < len(rows) else rows[0]
        tier = TIER_CN.get(r.get("tier"), r.get("tier"))
        self.rank_main.setText("%s %s　%d LP" % (tier, r.get("division") or "", int(r.get("lp") or 0)))
        w, l = int(r.get("wins") or 0), int(r.get("losses") or 0)
        rate = int(round(100.0 * w / (w + l))) if (w + l) else 0
        self.rank_sub.setText("%s　%d 胜 %d 负（%d%%）" % (
            r.get("_label") or r.get("queue") or "", w, l, rate))

        # 「其余档位」只列非主档，否则主档会在上面和下面各出现一次
        self._clear(self.rank_rest)
        for j, o in enumerate(rows):
            if j == i:
                continue
            line = QLabel("%s　%s %s　%d LP　%d 胜 %d 负" % (
                o.get("_label") or o.get("queue"), TIER_CN.get(o.get("tier"), o.get("tier")),
                o.get("division") or "", int(o.get("lp") or 0),
                int(o.get("wins") or 0), int(o.get("losses") or 0)))
            line.setObjectName("Muted")
            self.rank_rest.addWidget(line)

    def _render_matches(self):
        rows = self._matches or []
        if not rows:
            self.match_sum.setText("这台账号最近没有可读的战绩")
            self.match_hist.setText("")
            self.table.setVisible(False)
            return

        wins = sum(1 for x in rows if x.get("win"))
        total = len(rows)
        kda = sum((x.get("kills", 0) + x.get("assists", 0)) / max(1, x.get("deaths", 0))
                  for x in rows) / total
        dur = sum(int(x.get("duration_min") or 0) for x in rows) / total
        self.match_sum.setText("近 %d 场　胜率 %d%%（%d 胜 %d 负）　场均 KDA %.2f　场均 %d 分钟" % (
            total, int(round(100.0 * wins / total)), wins, total - wins, kda, int(round(dur))))

        h = getattr(self, "_hist", None)
        if isinstance(h, dict) and h.get("count"):
            st = h.get("since_text") or ""
            self.match_hist.setText("已收录 %d 场 · 自 %s 起累计" % (int(h["count"]), st)
                                    if st else "已收录 %d 场" % int(h["count"]))
        else:
            self.match_hist.setText("")

        t = self.table
        t.setRowCount(0)
        t.setRowCount(len(rows))
        for i, m in enumerate(rows):
            win = bool(m.get("win"))
            cells = [
                self._cname(m.get("champion_id")),
                "胜" if win else "负",
                "%s / %s / %s" % (m.get("kills", 0), m.get("deaths", 0), m.get("assists", 0)),
                str(m.get("cs", 0)),
                _fmt_int(m.get("damage")),
                "%d 分" % int(m.get("duration_min") or 0),
                QUEUE_CN.get(m.get("queue_id"), "队列 %s" % m.get("queue_id")),
                _fmt_time(m.get("time")),
            ]
            for c, text in enumerate(cells):
                it = QTableWidgetItem(str(text))
                if c in (1, 2, 3, 4, 5):
                    it.setTextAlignment(Qt.AlignCenter)
                if c == 0:
                    it.setData(Qt.UserRole, m.get("game_id"))
                t.setItem(i, c, it)
            # 【2026.12.06 A44】胜负整行铺底 + 胜/负两字加深，一眼分出胜场负场
            color = self._win_color if win else self._lose_color
            bg = QColor(self._win_bg if win else self._lose_bg)
            for c in range(len(cells)):
                t.item(i, c).setBackground(bg)
            t.item(i, 1).setForeground(QColor(color))

        for i in range(t.rowCount()):
            t.setRowHeight(i, 26)
        t.setVisible(True)
        self._fit_table(t)

    def _render_mastery(self, rows):
        self._clear(self.mast_lay)
        if not rows:
            self.mast_lay.addWidget(self._dim("还没读到熟练度数据"))
            return
        top = max(int(r.get("points") or 0) for r in rows) or 1
        for r in rows:
            line = QHBoxLayout()
            line.setSpacing(8)
            nm = QLabel(self._cname(r.get("champion_id")))
            nm.setMinimumWidth(96)
            line.addWidget(nm)

            lv = QLabel("Lv%s" % int(r.get("level") or 0))
            lv.setObjectName("Muted")
            lv.setMinimumWidth(48)
            line.addWidget(lv)

            bar = QProgressBar()
            bar.setRange(0, top)
            bar.setValue(int(r.get("points") or 0))
            bar.setTextVisible(False)
            bar.setFixedHeight(6)
            bar.setStyleSheet(
                "QProgressBar{background:%s;border:none;border-radius:3px;}"
                "QProgressBar::chunk{background:%s;border-radius:3px;}"
                % (self._pal["border"], self._primary))
            line.addWidget(bar, 1)

            pts = QLabel(_fmt_int(r.get("points")))
            pts.setObjectName("Muted")
            pts.setMinimumWidth(78)
            pts.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            line.addWidget(pts)
            self.mast_lay.addLayout(line)

    # ---------- 队友 ----------
    def load_team(self):
        """队友单独一趟，失败只影响这一张卡。"""
        run_async(lcu_extra.fetch_team, self.on_team, self.on_team_fail)

    def on_team_fail(self, err: str):
        self._clear(self.team_lay)
        self.team_note.setText("队友这块没读出来：%s" % err)

    def on_team(self, res):
        res = res if isinstance(res, dict) else {}
        rows = res.get("rows") or []
        self._team_source = res.get("source") or ""
        self._clear(self.team_lay)
        if not rows:
            self.team_note.setText("现在没在选人 / 对局里。开一局，选人时双方 10 个人会列在这里。")
            return
        self.team_note.setText("选人阶段 · 双方名单已经上屏，名字段位随后补"
                               if self._team_source == "select" else
                               "对局中 · 双方名单已经上屏，名字段位随后补")
        self.team_lay.addWidget(self._dim("正在补这 %d 个人的名字、段位和近况…" % len(rows)))
        run_async(lambda: lcu_extra.fetch_team_briefs(rows), self._render_team, self.on_team_fail)

    def _render_team(self, briefs):
        rows = briefs or []
        self._clear(self.team_lay)
        if not rows:
            self.team_lay.addWidget(self._dim("这一局没读到人"))
            return
        self.team_note.setText(
            "选人阶段 · 名字段位来自客户端，评价按各自最近 20 场算"
            if self._team_source == "select" else
            "对局中 · 名字段位来自客户端，评价按各自最近 20 场算")
        mine = [r for r in rows if (r.get("side") or 1) == 1]
        theirs = [r for r in rows if (r.get("side") or 1) == 2]
        self._team_block("我方", mine)
        self._team_block("对方", theirs)

    def _team_block(self, title, rows):
        """一组人：一行小标题 + 最多 5 个位置。

        人数不够只补「—」占位，绝不造人：实测结算阶段 gameflow 的 teamTwo
        只回 3 人，那是客户端没给，不是这里能补的。
        """
        head = QLabel(title)
        head.setObjectName("Dim")
        head.setStyleSheet("font-weight:600;")
        self.team_lay.addWidget(head)
        if not rows:
            self.team_lay.addWidget(self._dim("客户端这次没给%s的名单" % title))
            return
        for r in rows:
            self.team_lay.addLayout(self._team_row(r))
        for _ in range(max(0, 5 - len(rows))):
            self.team_lay.addLayout(self._team_row(None, blank=True))

    def _team_row(self, r, blank=False):
        """一行一个人：位置 / 名字 / 等级 / 段位 / 评价 / 依据。

        自己那一行：名字加粗 + 主题色 + 后缀「（我）」。
        """
        line = QHBoxLayout()
        line.setSpacing(10)

        # 自己那行左侧一根竖条：一眼能找到「我在哪」，不用靠读名字
        if not blank and r.get("me"):
            bar = QFrame()
            bar.setFixedSize(4, 20)
            bar.setStyleSheet("background:%s; border-radius:2px;" % self._primary)
            line.addWidget(bar)
        elif not blank:
            gap = QFrame()
            gap.setFixedSize(4, 20)
            gap.setStyleSheet("background:transparent;")
            line.addWidget(gap)

        pos = QLabel("—" if blank else str(r.get("pos_label") or "—"))
        pos.setObjectName("Muted")
        pos.setMinimumWidth(84)
        line.addWidget(pos)

        name_txt = "—" if blank else str(r.get("name") or "未公开")
        if not blank and r.get("me"):
            name_txt = name_txt + "（我）"
        elif not blank and r.get("mate"):
            # 组队关系只在大厅/选人阶段读得到，读不到就一个都不标
            name_txt = name_txt + " · 组队"
        nm = QLabel(name_txt)
        nm.setMinimumWidth(150)
        if not blank and r.get("me"):
            nm.setStyleSheet("font-weight:700; color:%s;" % self._primary)
        line.addWidget(nm)

        lv = QLabel("—" if blank else (("Lv%s" % int(r.get("level"))) if r.get("level") else "Lv—"))
        lv.setObjectName("Muted")
        lv.setMinimumWidth(56)
        line.addWidget(lv)

        if blank:
            rk = "—"
        elif r.get("tier"):
            rk = "%s %s" % (TIER_CN.get(r["tier"], r["tier"]), r.get("division") or "")
        elif r.get("level"):
            # 人读到了、只是没打过排位，才叫未定级
            rk = "未定级"
        else:
            # 结算阶段的对方只回 puuid，名字和段位都取不到——写「未定级」会被当成真没定级
            rk = "—"
        rk_lab = QLabel(rk)
        rk_lab.setMinimumWidth(96)
        line.addWidget(rk_lab)

        if blank:
            # 空位只画一条淡线，不写「状态一般」这种容易被当成真人的字
            filler = QLabel("")
            filler.setObjectName("Dim")
            line.addWidget(filler, 1)
            return line

        rc = r.get("recent") or {}
        tone = rc.get("tone") or "none"
        color = {"good": self._win_color, "low": self._lose_color}.get(tone, self._pal["text2"])
        ev = QLabel(str(rc.get("label") or "—"))
        ev.setStyleSheet("color:%s; font-weight: 600;" % color)
        ev.setMinimumWidth(64)
        line.addWidget(ev)

        desc = QLabel(str(rc.get("desc") or ""))
        desc.setObjectName("Dim")
        line.addWidget(desc, 1)
        return line

    def _on_phase(self, live):
        """阶段一变就补一趟队友：大厅进选人只有几十秒，等两分钟的全量刷新来不及。"""
        ph = str((live or {}).get("phase") or "")
        if ph == self._last_phase:
            return
        prev, self._last_phase = self._last_phase, ph
        if ph in ("ChampSelect", "InProgress") or prev in ("ChampSelect", "InProgress"):
            self.load_team()

    # ---------- 战利品 ----------
    def _render_loot(self, d):
        self._clear(self.loot_lay)
        if not isinstance(d, dict):
            self.loot_sum.setText("没读到战利品：客户端没给数据，或这台机器还没加载过战利品页")
            return
        # 「共 N 件」按列表条目数算（一行一件），「M 类」按类型分组数算；
        # 蓝色精萃这类一次几百的进 pieces，不拿来冒充件数
        self.loot_sum.setText("共 %d 件 · %d 类 · 可分解价值约 %s · 新获得 %d 件" % (
            int(d.get("total") or 0), int(d.get("groups_n") or d.get("kinds") or 0),
            _fmt_int(d.get("value") or 0), int(d.get("new") or 0)))

        groups = d.get("groups") or []
        for g in groups[:8]:
            line = QHBoxLayout()
            line.setSpacing(8)
            nm = QLabel(str(g.get("label") or g.get("type") or "其它"))
            nm.setMinimumWidth(84)
            line.addWidget(nm)
            cnt = QLabel("%d 件 / %d 种" % (int(g.get("count") or 0), int(g.get("kinds") or 0)))
            cnt.setObjectName("Muted")
            line.addWidget(cnt)
            line.addStretch(1)
            v = int(g.get("value") or 0)
            # 只写数字看不出是什么，补个单位说明；没分解价值的写「不可分解」而不是光秃秃的 0
            val = QLabel("不可分解" if v <= 0 else "可分解 %s" % _fmt_int(v))
            val.setObjectName("Dim")
            line.addWidget(val)
            self.loot_lay.addLayout(line)
        if len(groups) > 8:
            self.loot_lay.addWidget(self._dim("另有 %d 类没列出来" % (len(groups) - 8)))

    # ---------- 单场展开 ----------
    def _on_row(self, row: int, _col: int):
        it = self.table.item(row, 0)
        if it is None:
            return
        gid = it.data(Qt.UserRole)
        if not gid:
            return
        self.detail_card.setVisible(True)
        self.detail_hint.setText("正在读第 %d 场的十人数据…" % (row + 1))
        run_async(lambda: lcu_extra.fetch_game_detail(gid), self._on_detail, self._on_detail_fail)

    def _on_detail_fail(self, err: str):
        self.detail_hint.setText("这局读不出来：%s" % err)

    def _on_detail(self, d):
        d = d or {}
        players = d.get("players") or []
        if not players:
            self.detail_hint.setText("这局只拿到本玩家的数据，对方阵容客户端没给。")
            self.detail_table.setVisible(False)
            return

        self.detail_hint.setText("第 %s 场　共 %d 人" % (d.get("game_id"), len(players)))
        # 蓝方（100）在上，红方（200）在下，同队按金币降序，看核心更直观
        players = sorted(players, key=lambda p: (p.get("team_id") != 100, -(p.get("gold") or 0)))
        t = self.detail_table
        t.setRowCount(0)
        t.setRowCount(len(players))
        for i, p in enumerate(players):
            win = bool(p.get("win"))
            cells = [
                "蓝方" if p.get("team_id") == 100 else "红方",
                self._cname(p.get("champion_id")),
                p.get("name") or "-",
                "%s / %s / %s" % (p.get("kills", 0), p.get("deaths", 0), p.get("assists", 0)),
                _fmt_int(p.get("gold")),
                _fmt_int(p.get("damage")),
            ]
            bg = QColor(self._win_bg if win else self._lose_bg)
            for c, text in enumerate(cells):
                it = QTableWidgetItem(str(text))
                if c in (0, 3, 4, 5):
                    it.setTextAlignment(Qt.AlignCenter)
                it.setBackground(bg)      # 【2026.12.06 A44】单场 5v5 与战绩表同一套底色
                t.setItem(i, c, it)
            t.setRowHeight(i, 26)
        t.setVisible(True)
        self._fit_table(t)

    # ---------- 小工具 ----------
    @staticmethod
    def _clear(lay):
        """清空布局，并立刻断开父子关系。

        todo_page.clear_layout 只做 deleteLater：控件要到下一轮事件循环才真消失，
        同一帧里重画会看到「旧文字压在新文字旁边」的残影（离屏截图里实际出现过）。
        这里补一句 setParent(None)，视觉上当场就干净。
        """
        while lay.count():
            item = lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
            elif item.layout() is not None:
                LolPanel._clear(item.layout())

    @staticmethod
    def _fit_table(t: QTableWidget):
        """表格按行数撑开，避免页面里再套一层滚动条。"""
        rows = sum(t.rowHeight(i) for i in range(t.rowCount()))
        t.setFixedHeight(rows + t.horizontalHeader().height() + 8)

    def refresh(self):
        self.probe(silent=True)
        if self.state.text() == "已连接" and time.time() - self._loaded_at > 30:
            self.load()
