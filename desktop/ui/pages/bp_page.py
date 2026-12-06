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
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QLabel, QHBoxLayout, QVBoxLayout, QBoxLayout, QFrame, QWidget,
    QGraphicsOpacityEffect, QSizePolicy,
)

from ui.base import BasePage
from ui.theme import LIGHT, DARK
from ui.async_task import run_async
from core import champ_select as CS
from core import lcu, lcu_extra
from core import lcu_reason as R

# 阵营基色：蓝方 / 红方各一支，三档亮度由它混向卡片底色得到，不再引入第三支色相
FACTION = {
    CS.SIDE_BLUE: {"cn": "蓝方", "base": "#2F6BD8"},
    CS.SIDE_RED: {"cn": "红方", "base": "#C6503F"},
}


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

        primary = self.ctx.config.get("theme_color") or "#6CB4EE"
        self._pal = DARK if bool(self.ctx.config.get("dark")) else LIGHT
        self._primary = primary

        # ---- 状态条 ----
        _, top = self.card("对局状态")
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

        self.hint = self.dim("每 1.5 秒刷一次；名字、等级、段位是慢层，"
                             "本次选人里每人只拉一次。")
        top.addWidget(self.hint)

        # ---- 席位图 ----
        _, mid = self.card("阵容")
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
        if not self._fast.isActive():
            self._fast.start()
        if not self._tick1s.isActive():
            self._tick1s.start()
        QTimer.singleShot(60, self.tick)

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
            self._ensure_briefs(snap)
        else:
            self._fast.setInterval(4000)
            r = snap.get("reason") or R.make(R.OUT_OF_PHASE, "不在选人阶段")
            self.state.setText("当前不在选人阶段" if r.get("code") == R.OUT_OF_PHASE
                               else "没拿到选人数据")
            self.reason.setText(R.text(r))
            self.left.setText("")
            self._paint(None)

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

    # ---------- 画 ----------
    def _paint(self, snap):
        pal = self._pal
        card_bg = pal["card"]
        acting = snap.get("acting") if snap else None
        left = self._local_left if snap else 0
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
