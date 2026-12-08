# -*- coding: utf-8 -*-
"""对局页：选人阶段席位图（台账 A48 / A42 / A49 / A50 / A47 / A45 / A46 / A56）。

版式照冉晓给的图：一张大卡里左右两列并排，左列蓝方、右列红方，各 5 行；
左右同一行即同一席位（cellId 0-4 蓝、5-9 红），中间一条淡竖线。

三类身份靠层级区分、不另起色相（A49）：
  我      —— 左侧 4px 实心竖条 + 整行描边 + 「我」徽标 + 加粗
  组排    —— 左侧 3px 虚线竖条 + 「组排」小徽标
  普通队友 —— 无徽标、正常字重
三者都跟阵营走：蓝方蓝系三档亮度，红方红系三档，红方里不会出现蓝色。

刷新（A47 分层）：
  快层 1.5 秒只打一个 champ-select session，负责阵容 / 预选 / ban / 倒计时；
  名字 / 等级 / 段位属慢层，本次选人会话内每人只拉一次，结果进 _briefs 缓存；
  离开选人阶段立刻降频到 4 秒只问阶段，不空转。

取不到数据一律走原因码（A56），界面上写清是哪一种，不再出现光秃秃的「暂无」。
"""
import time

from PySide6.QtCore import Qt, QTimer, QPropertyAnimation, QEasingCurve
from PySide6.QtGui import QColor, QShortcut, QKeySequence
from PySide6.QtWidgets import (
    QLabel, QHBoxLayout, QVBoxLayout, QBoxLayout, QFrame, QWidget,
    QGraphicsOpacityEffect, QSizePolicy, QStackedWidget, QTableWidget,
    QTableWidgetItem, QAbstractItemView, QHeaderView,
)

from ui.base import BasePage
from ui.theme import LIGHT, DARK
from ui.async_task import run_async
from core import champ_select as CS
from core import lcu, lcu_extra
from core import lcu_reason as R
from core import bp_archive as BA

# 阵营基色：蓝方 / 红方各一支，三档亮度由它混向卡片底色得到，不再引入第三支色相
FACTION = {
    CS.SIDE_BLUE: {"cn": "蓝方", "base": "#2F6BD8"},
    CS.SIDE_RED: {"cn": "红方", "base": "#C6503F"},
}


def _fmt_day(ms) -> str:
    """战绩时间：客户端给的是毫秒时间戳，页面上只到「月-日 时:分」。"""
    try:
        v = float(ms or 0)
        if v > 1e12:
            v /= 1000.0
        if v <= 0:
            return "—"
        return time.strftime("%m-%d %H:%M", time.localtime(v))
    except Exception:
        return "—"


def _mix(c1: str, c2: str, k: float) -> str:
    """c1 按 k 混向 c2（k=0 全 c1，k=1 全 c2）。用来做同色系的亮度层级。"""
    a, b = QColor(c1), QColor(c2)
    return QColor(
        int(a.red() + (b.red() - a.red()) * k),
        int(a.green() + (b.green() - a.green()) * k),
        int(a.blue() + (b.blue() - a.blue()) * k),
    ).name()


class VDivider(QWidget):
    """1px 分隔线。用 paintEvent 自绘——QFrame 靠 QSS 背景在部分场景下不落笔。"""

    def __init__(self, color: str, parent=None):
        super().__init__(parent)
        self._color = QColor(color)
        self._vertical = True
        self.set_vertical(True)

    def set_vertical(self, on: bool):
        self._vertical = on
        if on:
            self.setFixedWidth(1)
            self.setMinimumHeight(0)
            self.setMaximumHeight(16777215)
            self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        else:
            self.setFixedHeight(1)
            self.setMaximumWidth(16777215)
            self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.update()

    def paintEvent(self, ev):
        from PySide6.QtGui import QPainter
        p = QPainter(self)
        p.fillRect(self.rect(), self._color)


class SeatRow(QFrame):
    """一个席位一行：席位号 / 名字 / 分路 / 英雄 / 状态 / 倒计时。

    行不重建，只改字——A50 要求「换英雄或换席位不整块闪」，所以英雄格变更时
    走 0.2 秒淡入，其余字段直接改文本。
    """

    def __init__(self, side: str, parent=None):
        super().__init__(parent)
        self.side = side
        self.setObjectName("BpRow")
        self.setMinimumHeight(46)
        self._last_champ = ""
        self._anim = None
        # 2026.12.07（A51 加）：只有本方的席位才挂点击（进召唤师档案）。
        # 用回调而不是信号：席位行是纯展示控件，加信号就得在页面里为 10 行各连一次。
        self._open = None

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 4, 0)
        lay.setSpacing(4)

        # 左侧竖条：我=4px 实心，组排=3px 虚线，普通=0
        self.bar = QFrame()
        self.bar.setFixedWidth(0)
        lay.addWidget(self.bar)

        self.cell = QLabel("P1")
        self.cell.setObjectName("Dim")
        self.cell.setFixedWidth(20)
        self.cell.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.cell)

        self.badge = QLabel("")
        self.badge.setObjectName("Badge")
        self.badge.setVisible(False)
        lay.addWidget(self.badge)

        # 默认窗口只有 900 宽、去掉侧栏和内边距每列约 290：名字与英雄位都靠弹性，
        # 固定列只留「读得出来」的最小宽度，两列才不会顶到窗口外面去。
        self.name = QLabel("—")
        self.name.setMinimumWidth(40)
        self.name.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        lay.addWidget(self.name, 2)

        self.pos = QLabel("")
        self.pos.setObjectName("Dim")
        self.pos.setFixedWidth(26)
        self.pos.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.pos)

        self.champ = QLabel("未选")
        self.champ.setMinimumWidth(64)
        self.champ.setMaximumWidth(130)
        self.champ.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.champ.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        lay.addWidget(self.champ, 2)

        self.state = QLabel("")
        self.state.setObjectName("Dim")
        self.state.setFixedWidth(24)
        self.state.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.state)

        self.clock = QLabel("")
        self.clock.setFixedWidth(24)
        self.clock.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        lay.addWidget(self.clock)

    # ---------- 点击（A51） ----------
    def set_open(self, cb):
        """挂 / 摘「点这一行进档案」。挂上空就退回普通行。"""
        self._open = cb
        self.setCursor(Qt.PointingHandCursor if cb else Qt.ArrowCursor)

    def mousePressEvent(self, ev):
        if self._open and ev.button() == Qt.LeftButton:
            try:
                self._open()
            except Exception:
                pass
            return
        super().mousePressEvent(ev)

    # ---------- 画一行 ----------
    def apply(self, d: dict, pal: dict, acting: bool, left: int, card_bg: str):
        base = FACTION[d.get("side", CS.SIDE_BLUE)]["base"]
        me, party = bool(d.get("me")), bool(d.get("party"))
        # 三档亮度：普通 0.55 / 组排 0.3 / 我 0（越靠本色越亮）
        k = 0.0 if me else (0.3 if party else 0.55)
        tone = _mix(base, card_bg, k)
        line = _mix(base, pal["border"], 0.45)

        self.cell.setText("P%d" % (int(d.get("cell", 0)) % 5 + 1))
        self.pos.setText(str(d.get("pos") or ""))
        name = str(d.get("name") or "")
        self.name.setText(name or "—")
        weight = 700 if me else (600 if party else 400)
        self.name.setStyleSheet("font-weight:%d;color:%s;" % (weight, pal["text"]))
        # 等级 / 段位是慢层数据，不上行（行里要塞 5 个字段），挂提示里
        brief = d.get("brief") or {}
        tip = []
        if brief.get("level"):
            tip.append("等级 %s" % brief["level"])
        if brief.get("tier"):
            tip.append("%s %s %s LP" % (brief["tier"], brief.get("division") or "",
                                        brief.get("lp") or 0))
        self.name.setToolTip(" · ".join(tip))

        if me:
            self.badge.setText("我")
            self.badge.setVisible(True)
            self.badge.setFixedHeight(20)
            self.badge.setAlignment(Qt.AlignCenter)
            self.badge.setStyleSheet(
                "QLabel{background:%s;color:#FFFFFF;border-radius:10px;"
                "padding:0 6px;font-size:11px;}" % tone)
        elif party:
            self.badge.setText("组排")
            self.badge.setVisible(True)
            self.badge.setFixedHeight(20)
            self.badge.setAlignment(Qt.AlignCenter)
            self.badge.setStyleSheet(
                "QLabel{background:transparent;color:%s;border:1px solid %s;"
                "border-radius:10px;padding:0 5px;font-size:11px;}" % (tone, tone))
        else:
            self.badge.setVisible(False)

        # 左侧竖条
        if me:
            self.bar.setFixedWidth(4)
            self.bar.setStyleSheet("background:%s;border-radius:2px;" % tone)
        elif party:
            self.bar.setFixedWidth(3)
            self.bar.setStyleSheet(
                "background:transparent;border-left:3px dotted %s;" % tone)
        else:
            self.bar.setFixedWidth(0)

        # 英雄三态：空（虚线 + 「未选」）/ 预选（描边）/ 已锁定（实心 + 加粗）
        cid = int(d.get("champion_id") or 0)
        label = str(d.get("champion") or "")
        if not label and cid:
            label = "英雄 %d" % cid
        if not cid:
            self.champ.setText("未选")
            self.champ.setStyleSheet(
                "color:%s;border:1px dashed %s;border-radius:5px;"
                "padding:1px 6px;font-weight:400;" % (pal["text3"], pal["border"]))
            self.state.setText("")
        elif d.get("locked"):
            self.champ.setText(label)
            # 锁定块要能托住白字：填充用「本色还多留八成」，仍按三档走，不糊成一片浅色
            fill = _mix(base, card_bg, 0.55 * k)
            self.champ.setStyleSheet(
                "color:#FFFFFF;background:%s;border:1px solid %s;border-radius:5px;"
                "padding:1px 6px;font-weight:700;" % (fill, fill))
            self.state.setText("锁定")
            self.state.setStyleSheet("color:%s;font-size:11px;"
                                     % _mix(base, card_bg, 0.15 * k))
        else:
            self.champ.setText(label)
            self.champ.setStyleSheet(
                "color:%s;border:1px solid %s;border-radius:5px;"
                "padding:1px 6px;background:transparent;" % (tone, tone))
            self.state.setText("预选")
            self.state.setStyleSheet("color:%s;font-size:11px;" % tone)

        if label != self._last_champ and self._last_champ:
            self._fade()
        self._last_champ = label

        # 正在选的那一行：整行高亮 + 行尾剩余秒数（A50）
        self.clock.setText(("%d s" % left) if acting and left > 0 else "")
        self.clock.setStyleSheet(
            "color:%s;font-weight:700;" % tone if acting else "color:%s;" % pal["text3"])

        bg = _mix(card_bg, base, 0.16) if acting else card_bg
        border = tone if me else (line if acting else pal["border"])
        width = 2 if me else 1
        self.setStyleSheet(
            "QFrame#BpRow{background:%s;border:%dpx solid %s;border-radius:7px;}"
            % (bg, width, border))
        self.cell.setStyleSheet("color:%s;font-size:11px;" % pal["text3"])
        self.pos.setStyleSheet("color:%s;font-size:11px;" % pal["text3"])

    def _fade(self):
        """换英雄时 0.2 秒淡入，不整块闪。"""
        try:
            eff = QGraphicsOpacityEffect(self.champ)
            self.champ.setGraphicsEffect(eff)
            anim = QPropertyAnimation(eff, b"opacity", self)
            anim.setDuration(200)
            anim.setStartValue(0.35)
            anim.setEndValue(1.0)
            anim.setEasingCurve(QEasingCurve.OutCubic)
            anim.start()
            self._anim = anim
        except Exception:
            pass


class BpPage(BasePage):
    title = "对局"

    def build(self):
        self._champs = {}
        self._party = set()
        self._party_at = 0.0
        self._briefs = {}
        self._asked = set()
        self._snap = None
        self._busy = False
        self._local_left = 0
        self._show_left_at = 0.0
        self._my_side = None       # 我在哪一方；只有本方的席位能点进档案
        self._prof = {}            # puuid -> {"at": 拉取时刻, "res": 返回}，缓存 60 秒
        self._prof_key = None      # 档案页当前显示的是谁（puuid）
        self._prof_cur = None      # (puuid, summoner_id, 名字)，「重新拉取」要用
        # 2026.12.08（A98 加）：选人时主动把本方 5 席的战绩查一遍存本地。
        # 一进游戏 champ-select 就 404，队友 puuid 再也拿不到，那时查分就没入口；
        # 所以不等用户点，人一齐就自己抓。按 sid 去重，一局只抓一次。
        self._warm_done = set()    # 已经抓过的那几局（sid）
        self._warm_busy = False
        self._warm_tip = ""        # 抓完写一句状态，挂在 hint 后面

        # 2026.12.07（A43 / A51 加）：这一页里放两块——席位图、召唤师档案。
        # 档案不另开页、不占导航，点本方席位在同一页里翻过去，返回键翻回来；
        # 三层封顶（我的信息 / 席位图 / 档案）是 T68 定下的版式，不给单个玩家建页。
        self._stack = QStackedWidget()
        self.body.addWidget(self._stack)
        self._bp_box = QWidget()
        self._bp_lay = QVBoxLayout(self._bp_box)
        self._bp_lay.setContentsMargins(0, 0, 0, 0)
        self._bp_lay.setSpacing(12)
        self._stack.addWidget(self._bp_box)

        primary = self.ctx.config.get("theme_color") or "#6CB4EE"
        self._pal = DARK if bool(self.ctx.config.get("dark")) else LIGHT
        self._primary = primary

        # ---- 状态条 ----
        _, top = self._card_in(self._bp_lay, "对局状态")
        row = QHBoxLayout()
        row.setSpacing(10)
        self.state = QLabel("还没检测")
        self.state.setObjectName("H2")
        row.addWidget(self.state, 1)
        self.left = QLabel("")
        self.left.setObjectName("H2")
        row.addWidget(self.left)
        b = self.primary_btn("重新检测")
        b.clicked.connect(self.manual)
        row.addWidget(b)
        # 2026.12.06（台账 A97）：对局不再单占导航，回常态页要有明确出口
        back = self.ghost_btn("‹ 回到游戏数据")
        back.clicked.connect(self._back)
        row.addWidget(back)
        top.addLayout(row)

        self.reason = QLabel("")
        self.reason.setObjectName("Muted")
        self.reason.setWordWrap(True)
        top.addWidget(self.reason)

        # 两套说明共用同一个标签：实时选人时讲刷新节奏，回看历史局时讲「这是存下来的」，
        # 否则回看页上还写着「每 1.5 秒刷一次」，自相矛盾（2026.12.07 A41 加）。
        self._hint_live = "每 1.5 秒刷一次；名字、等级、段位是慢层，本次选人里每人只拉一次。"
        self._hint_past = "这是存下来的一局，不是实时数据；点本方席位仍能看这名队友的档案。"
        self.hint = self.dim(self._hint_live)
        top.addWidget(self.hint)

        # ---- 席位图 ----
        _, mid = self._card_in(self._bp_lay, "阵容")
        # 用 QBoxLayout 而不是 QHBoxLayout：窗口太窄时能整条转成上下两段，
        # 不靠横向滚动条硬撑（默认 900 宽去掉侧栏只剩 600 出头，两列会被切）。
        cols = QBoxLayout(QBoxLayout.LeftToRight)
        cols.setSpacing(0)
        mid.addLayout(cols)
        self._cols = cols
        self._stacked = None

        self.col = {}
        self.rows = {}
        self.ban_labels = {}
        for i, side in enumerate((CS.SIDE_BLUE, CS.SIDE_RED)):
            col = QWidget()
            v = QVBoxLayout(col)
            v.setContentsMargins(0, 0, 0, 0)
            v.setSpacing(6)

            top_row = QHBoxLayout()
            top_row.setSpacing(8)
            nm = QLabel(FACTION[side]["cn"])
            nm.setObjectName("H2")
            top_row.addWidget(nm)
            self.ban_labels[side] = []
            for _ in range(5):
                chip = QLabel("")
                chip.setFixedSize(20, 20)
                chip.setAlignment(Qt.AlignCenter)
                chip.setStyleSheet(
                    "border:1px dashed %s;border-radius:4px;font-size:10px;"
                    "color:%s;" % (self._pal["border"], self._pal["text3"]))
                top_row.addWidget(chip)
                self.ban_labels[side].append(chip)
            top_row.addStretch(1)
            v.addLayout(top_row)

            rows = []
            for cell in range(5):
                r = SeatRow(side)
                v.addWidget(r)
                rows.append(r)
            self.rows[side] = rows
            cols.addWidget(col, 1)
            self.col[side] = col

            if i == 0:
                # 两列中间一条淡竖线：只占 1px，纵向拉满两列高度
                self._div = VDivider(self._pal["border"])
                cols.addWidget(self._div)
        self._bp_lay.addStretch(1)

        # ---- 召唤师档案（同页第二块，A43 / A51 / A52）----
        # 队友席位点进来：名字 / 等级 / 段位 / LP + 近 10 场逐场 + 汇总。
        # 只对本方开放——对手的战绩要先看客户端给不给，这一版不接（冉晓 12-07 定的）。
        prof = QWidget()
        pl = QVBoxLayout(prof)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.setSpacing(12)
        self._stack.addWidget(prof)

        _, ph = self._card_in(pl, "")
        hrow = QHBoxLayout()
        hrow.setSpacing(10)
        pf_back = self.ghost_btn("‹ 返回 BP")
        pf_back.clicked.connect(self._close_profile)
        hrow.addWidget(pf_back)
        self.pf_name = QLabel("召唤师档案")
        self.pf_name.setObjectName("H2")
        hrow.addWidget(self.pf_name)
        self.pf_rank = QLabel("")
        self.pf_rank.setObjectName("Muted")
        hrow.addWidget(self.pf_rank, 1)
        pf_again = self.ghost_btn("重新拉取")
        pf_again.clicked.connect(self._reload_profile)
        hrow.addWidget(pf_again)
        ph.addLayout(hrow)

        self.pf_sum = QLabel("")
        self.pf_sum.setObjectName("Muted")
        self.pf_sum.setWordWrap(True)
        ph.addWidget(self.pf_sum)

        self.pf_hint = self.dim("")
        self.pf_hint.setVisible(False)
        ph.addWidget(self.pf_hint)

        pt_card, pt = self._card_in(pl, "逐场明细")
        self.pf_table = QTableWidget(0, 7)
        self.pf_table.setHorizontalHeaderLabels(
            ["英雄", "胜负", "KDA", "补刀", "时长", "评分", "时间"])
        self.pf_table.verticalHeader().setVisible(False)
        self.pf_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.pf_table.setSelectionMode(QAbstractItemView.NoSelection)
        self.pf_table.setFocusPolicy(Qt.NoFocus)
        self.pf_table.setWordWrap(False)
        hh = self.pf_table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.Fixed)
        for c, w in ((0, 240), (1, 70), (2, 140), (3, 80), (4, 80), (5, 90), (6, 120)):
            self.pf_table.setColumnWidth(c, w)
        for c in range(1, 7):
            self.pf_table.horizontalHeaderItem(c).setTextAlignment(
                Qt.AlignCenter | Qt.AlignVCenter)
        self.pf_table.horizontalHeaderItem(0).setTextAlignment(
            Qt.AlignLeft | Qt.AlignVCenter)
        # 英雄名那列最宽，靠左读起来顺；给单元格留 8px 内边距，别贴着格子线
        self.pf_table.setStyleSheet("QTableWidget::item{padding-left:8px;}")
        self.pf_table.setMinimumHeight(300)
        self.pf_table.setVisible(False)
        # 表按列宽定宽、左边靠齐，右边留白——十场数据拉满整屏反而空
        self.pf_table.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        self.pf_table.setMinimumWidth(830)                 # 七列定宽之和，别出横向滚动条
        self.pf_table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        # 表格自己定宽（左靠），外面套一层铺满的容器——卡片才跟上面那张一样齐宽
        tbox = QWidget()
        trow = QHBoxLayout(tbox)
        trow.setContentsMargins(0, 0, 0, 0)
        trow.addWidget(self.pf_table)
        trow.addStretch(1)
        pt.addWidget(tbox)
        pt.addWidget(self.dim("评分是冉星按这场的数据本地算的 0-10 分（S/A/B/C），不是官方评分；"
                              "战绩由客户端提供，对方设了隐私时这里就是空的。"))
        pl.setStretchFactor(pt_card, 1)                   # 表格吃满剩余高度，10 场不用滚
        self._stack.setCurrentIndex(0)

        # Esc 回席位图：档案是同页切换，得有个不摸鼠标的出口
        self._esc = QShortcut(QKeySequence("Escape"), self)
        self._esc.setContext(Qt.WidgetWithChildrenShortcut)
        self._esc.activated.connect(self._close_profile)

        # ---- 定时器：快层 1.5 秒 / 空转 4 秒 ----
        # 页面在启动时就会建好（QStackedWidget 里藏着），所以这里只建不起；
        # 真正开轮询在 showEvent——看不见的页面不许打接口（A47）。
        self._fast = QTimer(self)
        self._fast.setInterval(1500)
        self._fast.timeout.connect(self.tick)
        self._tick1s = QTimer(self)
        self._tick1s.setInterval(1000)
        self._tick1s.timeout.connect(self._countdown)

    def showEvent(self, ev):
        super().showEvent(ev)
        # 每次进这一页都先给席位图：入口就是看这一把，不是看某个人的档案
        if getattr(self, "_stack", None) is not None:
            self._stack.setCurrentIndex(0)
        if not self._fast.isActive():
            self._fast.start()
        if not self._tick1s.isActive():
            self._tick1s.start()
        QTimer.singleShot(60, self.tick)

    # ---------- 卡片工厂 ----------
    def _card_in(self, lay, title: str = ""):
        """往指定布局里放一张卡。BasePage.card 只会往 self.body 里塞，
        这一页有两块视图，卡片得跟着视图走，所以单独要一个入口。"""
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

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        # 两列能并排就并排（蓝左红右）；窄到放不下就整条转上下两段，
        # 宁可改成上下，也不让红方被窗口切掉一半。
        narrow = self.width() < 560
        if narrow != self._stacked:
            self._stacked = narrow
            self._cols.setDirection(QBoxLayout.TopToBottom if narrow
                                    else QBoxLayout.LeftToRight)
            self._cols.setSpacing(10 if narrow else 0)
            self._div.setVisible(not narrow)
            self._div.set_vertical(not narrow)

    def hideEvent(self, ev):
        super().hideEvent(ev)
        # 切走就停：快层一停，接口一个都不发；回来重新 showEvent 再起
        self._fast.stop()
        self._tick1s.stop()

    # ---------- 取数 ----------
    def _back(self):
        """回游戏数据常态页。回调由主窗口注入，没注入就当没这回事。"""
        fn = getattr(self.ctx, "open_game", None)
        if callable(fn):
            try:
                fn()
            except Exception:
                pass

    def manual(self):
        self.state.setText("正在检测…")
        self._asked.clear()
        self.tick()

    def tick(self):
        if self._busy or not self.isVisible():
            return
        self._busy = True
        run_async(self._work, self._on_snap, self._on_fail)

    def _work(self):
        now = time.time()
        if now - self._party_at > 60:
            try:
                self._party = set(lcu_extra.fetch_party_puuids() or ())
            except Exception:
                self._party = set()
            self._party_at = now
        if not self._champs:
            try:
                self._champs = lcu_extra.fetch_champion_map() or {}
            except Exception:
                self._champs = {}
        names = {p: b.get("name", "") for p, b in self._briefs.items() if b.get("name")}
        return CS.fetch_snapshot(champs=self._champs, names=names, party_puuids=self._party)

    def _on_fail(self, err: str):
        self._busy = False
        self.state.setText("没拿到")
        self.reason.setText(R.text(R.make(R.ERROR, "取数异常", str(err))))

    def _on_snap(self, snap):
        self._busy = False
        self._snap = snap
        if snap.get("ok"):
            self._fast.setInterval(1500)
            self.state.setText("%s · 已在选人" % snap["phase_label"])
            self.reason.setText("")
            self.left.setText(("%d s" % snap["left"]) if snap["left"] else "")
            self._show_left_at = time.time()
            self._local_left = snap["left"]
            self._paint(snap)
            self._archive(snap)
            self._warm_profiles(snap)
            if getattr(self, "hint", None) is not None:
                live = getattr(self, "_hint_live", "")
                self.hint.setText((live + "　" + self._warm_tip) if self._warm_tip else live)
            self._ensure_briefs(snap)
        else:
            self._fast.setInterval(4000)
            r = snap.get("reason") or R.make(R.OUT_OF_PHASE, "不在选人阶段")
            self.state.setText("当前不在选人阶段" if r.get("code") == R.OUT_OF_PHASE
                               else "没拿到选人数据")
            self.reason.setText(R.text(r))
            self.left.setText("")
            self._paint(None)
            self._show_recent()

    def _archive(self, snap):
        """把这一局写进本地存档（A54）。

        选人一过客户端就不再回这份 10 人名单，所以边选边存，结算后才有的看。
        名字是慢层补的，存之前用 _briefs 补一遍；存盘失败只影响「以后能不能回看」，
        不打断界面（与 lol_history 的容错口径一致）。
        """
        try:
            d = dict(snap)
            for side in (CS.SIDE_BLUE, CS.SIDE_RED):
                rows = []
                for r in (d.get(side) or []):
                    r2 = dict(r)
                    b = self._briefs.get(r2.get("puuid")) or {}
                    if not r2.get("name") and b.get("name"):
                        r2["name"] = b["name"]
                    r2.pop("brief", None)
                    rows.append(r2)
                d[side] = rows
            BA.record_snap(self.ctx.store.dir, d)
        except Exception:
            pass

    # ---------- 选人时把战绩存下来（A98）----------
    def _warm_profiles(self, snap):
        """人一齐就把本方 5 席的战绩各查一次、落盘（2026-12-08 加）。

        起因：进游戏后 champ-select session 直接 404，队友的 puuid 就没了，
        那时想查分连入口都没有。窗口只有选人这几十秒，所以不等用户点开，
        本方 5 席一齐就主动抓一遍。每人一个接口，5 次，选人阶段完全来得及。

        一局只抓一次：按 sid（本局快照的 id）记在 _warm_done 里。每 1.5 秒轮询
        同一局 sid 不变，所以不会重复打接口。只抓本方——对手 puuid 客户端
        根本不给（7 表 X23），抓也抓不到。
        """
        if self._warm_busy or not isinstance(snap, dict):
            return
        try:
            sid = BA.snap_id(snap)
        except Exception:
            sid = ""
        if sid and sid in self._warm_done:
            return
        rows = [r for r in ((snap.get(self._my_side) or []) if self._my_side else [])
                if r.get("puuid") and r.get("side") == self._my_side]
        if len(rows) < 5:
            # 本方还缺人（客户端没给全）就先不抓：抓到一半的名单没有意义
            return
        targets = [(str(r.get("puuid")), r.get("summoner_id"),
                    str(r.get("name") or "")) for r in rows]
        self._warm_busy = True
        self._warm_tip = ""      # 新的一局：先把上一局那句话清掉，免得张冠李戴
        run_async(lambda: self._warm_work(targets),
                  lambda out: self._on_warm(sid, out),
                  lambda e: self._on_warm(sid, []))

    def _warm_work(self, targets):
        """后台串行抓 5 个人：每人一次接口，抓到就落档。不打接口失败就跳过。"""
        out = []
        for p, sid_, nm in (targets or []):
            if not p:
                continue
            try:
                res = lcu_extra.fetch_player_matches(p, sid_, 10)
            except Exception as e:
                res = {"ok": False, "games": [], "reason": str(e)}
            n = 0
            try:
                if res.get("ok") and res.get("games"):
                    BA.record_profile(self.ctx.store.dir, p, nm, res)
                    n = len(res["games"])
            except Exception:
                n = 0
            out.append(n)
        return out

    def _on_warm(self, sid, out):
        self._warm_busy = False
        if sid:
            self._warm_done.add(sid)
        cnt = []
        for n in (out or []):
            cnt.append(int(n or 0))
        if cnt:
            ok = sum(1 for n in cnt if n)
            self._warm_tip = "已存下本方 %d 人的战绩（%d 人读到），进游戏后仍可回看" % (
                len(cnt), ok)

    def _show_recent(self):
        """不在选人阶段时，把最近存下的一局画出来（A41：打完仍能看到这一局 10 人）。

        只在真有档时覆盖图案，没有就保持空图、文案不动；历史快照不带倒计时，
        也不会去拉任何人资料——它就是一张存下来的照片。
        """
        try:
            last = BA.recent_snap(self.ctx.store.dir)
        except Exception:
            last = None
        if not last:
            return False
        self._paint(last)
        ts = str(last.get("ts") or "")
        when = (ts[5:10] + " " + ts[11:16]) if len(ts) >= 16 else ""
        n = sum(1 for side in (CS.SIDE_BLUE, CS.SIDE_RED)
                for r in (last.get(side) or []) if r.get("puuid"))
        tip = "下面是最近存下的一局"
        if when:
            tip += "（%s）" % when
        tip += "，共 %d 人" % n
        if not last.get("complete"):
            tip += "，当时没凑齐 10 人"
        tip += "——选人一过客户端就不再给这份名单，只能看当时存的"
        self.reason.setText(tip)
        if getattr(self, "hint", None) is not None:
            self.hint.setText(getattr(self, "_hint_past", ""))
        return True

    def _ensure_briefs(self, snap):
        """慢层：名字/等级/段位，每人本次选人只拉一次（A47）。"""
        for d in (snap["blue"] + snap["red"]):
            p = d.get("puuid")
            if not p or p in self._asked or p in self._briefs:
                continue
            self._asked.add(p)
            run_async(lambda pp=p, sid=d.get("summoner_id"): lcu_extra.fetch_player_brief(pp, sid, 5),
                      lambda b, pp=p: self._on_brief(pp, b),
                      lambda e, pp=p: self._asked.discard(pp))

    def _on_brief(self, puuid, brief):
        if isinstance(brief, dict):
            self._briefs[puuid] = brief
        if self._snap:
            self._paint(self._snap)

    # ---------- 召唤师档案（A43 / A51 / A52）----------
    def _archived(self, puuid):
        """读这个人存在本地的近 10 场；没有就回 {}（A98）。

        返回结构和 lcu_extra.fetch_player_matches 一样，页面不用分两套画法：
        {ok, games, ts, name}。ts 是当时抓的时间，界面上要标出来。
        """
        try:
            d = BA.load_profile(self.ctx.store.dir, puuid)
        except Exception:
            return {}
        if not isinstance(d, dict):
            return {}
        games = d.get("games")
        if not isinstance(games, list) or not games:
            return {}
        return {"ok": True, "games": [g for g in games if isinstance(g, dict)],
                "reason": "", "ts": str(d.get("ts") or ""),
                "name": str(d.get("name") or "")}

    def _open_profile(self, puuid="", summoner_id=None, name="", from_past=False):
        """点本方席位进档案。同一页里翻，不新建页、不动导航。

        from_past=True 表示看的是存下来的那一局（选人早过了）：这时先读本地存档，
        读不到才去打接口——进游戏后 champ-select 已 404，实时那条基本是死的。
        """
        if not puuid:
            return False
        self._prof_cur = (puuid, summoner_id, name)
        self._prof_key = puuid
        brief = self._briefs.get(puuid) or {}
        nm = brief.get("name") or name or "这名玩家"
        self.pf_name.setText(nm)
        bits = []
        if brief.get("level"):
            bits.append("等级 %s" % brief["level"])
        if brief.get("tier"):
            bits.append("%s %s %s LP" % (brief.get("tier"), brief.get("division") or "",
                                         int(brief.get("lp") or 0)))
        self.pf_rank.setText(" · ".join(bits))
        self._stack.setCurrentIndex(1)

        if from_past:
            hit = self._archived(puuid)
            if hit:
                self._show_profile(hit, "存档")
                return True

        # 缓存 60 秒：来回点同一个队友不重复打接口（T68 定的按需拉）
        hit = self._prof.get(puuid)
        if hit and time.time() - hit.get("at", 0) < 60:
            self._show_profile(hit.get("res") or {})
            return True

        self.pf_table.setRowCount(0)
        self.pf_table.setVisible(False)
        self.pf_sum.setText("正在读这名队友的最近对局…")
        self.pf_hint.setText("")
        self.pf_hint.setVisible(False)
        run_async(lambda: lcu_extra.fetch_player_matches(puuid, summoner_id, 10),
                  lambda res: self._on_profile(puuid, res),
                  lambda e: self._on_profile(puuid, {"ok": False, "games": [],
                                                     "reason": str(e)}))
        return True

    def _on_profile(self, puuid, res):
        if puuid != self._prof_key:
            return
        good = bool(isinstance(res, dict) and res.get("ok")
                    and isinstance(res.get("games"), list) and res.get("games"))
        if isinstance(res, dict):
            self._prof[puuid] = {"at": time.time(), "res": res}
            # A54：查到的近 10 场顺手落档，按 puuid 覆盖；失败不落，免得把「一时没读到」记成空的
            try:
                nm = str((self._prof_cur or ("", None, ""))[2] or "")
                BA.record_profile(self.ctx.store.dir, puuid, nm, res)
            except Exception:
                pass
        if not good:
            # 实时没读到，但本地存过这一份：拿存档顶上，别让人看到一片空白（A98）
            hit = self._archived(puuid)
            if hit:
                self._show_profile(hit, "存档")
                return
        self._show_profile(res if isinstance(res, dict) else {})

    def _show_profile(self, res, stamp=""):
        rows = res.get("games") or []
        if not res.get("ok") or not rows:
            self.pf_table.setRowCount(0)
            self.pf_table.setVisible(False)
            self.pf_sum.setText("这名玩家的战绩没读到")
            self.pf_hint.setText(str(res.get("reason") or "客户端没给数据"))
            self.pf_hint.setVisible(True)
            return

        n = len(rows)
        wins = sum(1 for m in rows if m.get("win"))
        kda = sum((m.get("kills", 0) + m.get("assists", 0)) / max(1, m.get("deaths", 0))
                  for m in rows) / n
        scores = [m.get("score") for m in rows if isinstance(m.get("score"), (int, float))]
        avg = (sum(scores) / len(scores)) if scores else 0.0
        self.pf_sum.setText(
            "近 %d 场　%d 胜 %d 负　胜率 %d%%　场均 KDA %.2f　平均评分 %.1f" % (
                n, wins, n - wins, int(round(100.0 * wins / n)), kda, avg))
        if stamp:
            # 存档与实时必须分得清：这一份是哪天抓的、为什么只能看这一份
            ts = str(res.get("ts") or "")
            when = (ts[5:10].replace("-", "/") + " " + ts[11:16]) if len(ts) >= 16 else ""
            tip = "这是本地存下的那一份"
            if when:
                tip += "（%s 抓的）" % when
            tip += "；进游戏后客户端不再给这名队友的对局数据，所以走存档，不是现在查的。"
            self.pf_hint.setText(tip)
            self.pf_hint.setVisible(True)
        else:
            self.pf_hint.setText("")
            self.pf_hint.setVisible(False)

        t = self.pf_table
        t.setRowCount(0)
        t.setRowCount(n)
        for i, m in enumerate(rows):
            win = bool(m.get("win"))
            cells = [
                str(m.get("champion") or "—"),
                "胜" if win else "负",
                "%s / %s / %s" % (m.get("kills", 0), m.get("deaths", 0), m.get("assists", 0)),
                str(m.get("cs", 0)),
                "%d 分" % int(m.get("duration_min") or 0),
                ("%s %s" % (m.get("grade") or "", m.get("score")))
                if m.get("grade") else "—",
                _fmt_day(m.get("time")),
            ]
            for c, text in enumerate(cells):
                it = QTableWidgetItem(str(text))
                if c:
                    it.setTextAlignment(Qt.AlignCenter)
                t.setItem(i, c, it)
            # 【2026.12.07 A44 补齐】胜负整行铺底，与 lol_page 战绩表（第 556 行）
            # 同一组 token：win_bg / lose_bg 铺底、win / lose 深色字，不新增色值。
            # 原实现只给第 1 列「胜/负」上色，整行还是白底，与游戏数据页观感不一致。
            tone = self._pal.get("win") if win else self._pal.get("lose")
            bgc = self._pal.get("win_bg") if win else self._pal.get("lose_bg")
            if bgc:
                bg = QColor(bgc)
                for c in range(len(cells)):
                    t.item(i, c).setBackground(bg)
            t.item(i, 1).setForeground(QColor(tone or self._pal["text"]))
        for i in range(t.rowCount()):
            t.setRowHeight(i, 26)
        t.setVisible(True)

    def _close_profile(self):
        """回到席位图。返回键、Esc 都走这里。"""
        if getattr(self, "_stack", None) is None:
            return False
        self._stack.setCurrentIndex(0)
        return True

    def _reload_profile(self):
        """手点重拉：丢掉这一人的缓存，再打一次接口。

        走实时那条，不吃存档——用户点「重新拉取」就是不想看旧的。
        """
        cur = getattr(self, "_prof_cur", None)
        if not cur:
            return False
        self._prof.pop(cur[0], None)
        return self._open_profile(cur[0], cur[1], cur[2], False)

    # ---------- 画 ----------
    def _paint(self, snap):
        pal = self._pal
        card_bg = pal["card"]
        acting = snap.get("acting") if snap else None
        # 我在哪一方：本方名单里才有「我」。判出来只用来决定哪些席位可点，
        # 阵营色、席位号全都不受影响（红方在红方时，点的是红方的队友）。
        if snap:
            for s in (CS.SIDE_BLUE, CS.SIDE_RED):
                if any(r.get("me") for r in (snap.get(s) or [])):
                    self._my_side = s
                    break
        # 历史快照不该带倒计时：只有「当前正在选人」的快照才用本地走秒的值
        left = self._local_left if (snap and snap.get("ok")) else 0
        # 看的是不是「存下来的那一局」：决定点席位时先读存档还是先打接口（A98）
        past = not bool(snap and snap.get("ok"))
        for side in (CS.SIDE_BLUE, CS.SIDE_RED):
            rows = list((snap or {}).get(side) or [])
            # 没数据也铺满 5 行占位（席位号 + 未选），页面不至于塌成一条空卡
            while len(rows) < 5:
                base_cell = 0 if side == CS.SIDE_BLUE else 5
                rows.append({"side": side, "cell": base_cell + len(rows), "pos": "",
                             "name": "", "champion": "", "champion_id": 0,
                             "locked": False, "picking": False, "me": False,
                             "party": False, "puuid": "", "reason": None})
            for i, w in enumerate(self.rows[side]):
                if i < len(rows):
                    d = dict(rows[i])
                    b = self._briefs.get(d.get("puuid")) or {}
                    if not d.get("name") and b.get("name"):
                        d["name"] = b["name"]
                    d["brief"] = b
                    w.setVisible(True)
                    w.apply(d, pal, acting == d.get("cell"), left, card_bg)
                    # 本方且这个人真有 puuid 才能点：占位行、读不到人的行都不挂
                    pp = str(d.get("puuid") or "")
                    if pp and d.get("side") == self._my_side:
                        nm = str(d.get("name") or "")
                        sid = d.get("summoner_id")
                        w.set_open(lambda p=pp, s=sid, n=nm: self._open_profile(p, s, n, past))
                        w.setToolTip("点这一行进档案" + ("（%s）" % nm if nm else ""))
                    else:
                        w.set_open(None)
                        w.setToolTip("对手战绩下一版再看" if pp else "")
                else:
                    w.setVisible(False)
            bans = ((snap or {}).get("bans") or {}).get(side) or []
            for j, chip in enumerate(self.ban_labels[side]):
                if j < len(bans):
                    cid = bans[j].get("id") or 0
                    nm = str(bans[j].get("name") or "")
                    chip.setText((nm[:1] if nm else "禁"))
                    chip.setToolTip(nm or ("英雄 %d" % cid))
                    chip.setStyleSheet(
                        "border:1px solid %s;border-radius:4px;font-size:10px;"
                        "color:%s;background:%s;" % (FACTION[side]["base"],
                                                     pal["text"],
                                                     _mix(card_bg, FACTION[side]["base"], 0.2)))
                else:
                    chip.setText("")
                    chip.setToolTip("")
                    chip.setStyleSheet(
                        "border:1px dashed %s;border-radius:4px;font-size:10px;color:%s;"
                        % (pal["border"], pal["text3"]))

    def _countdown(self):
        """两次轮询之间本地走秒，界面上不出现「卡住不动」的倒计时。"""
        if not self._snap or not self._snap.get("ok"):
            return
        if time.time() - self._show_left_at > 3:
            return
        if self._local_left <= 0:
            return
        self._local_left -= 1
        self.left.setText("%d s" % self._local_left)
        acting = self._snap.get("acting")
        for side in (CS.SIDE_BLUE, CS.SIDE_RED):
            for w, d in zip(self.rows[side], self._snap.get(side) or []):
                if d.get("cell") == acting:
                    w.clock.setText("%d s" % self._local_left if self._local_left > 0 else "")


    def refresh(self):
        self.manual()
