# -*- coding: utf-8 -*-
"""日期日历浮层（2026.12.02，台账 R36）。

为什么不用 QCalendarWidget：它整块是原生 Windows 皮肤，导航栏固定
「十二月、2026」这种顺序（年份在后、中间还带顿号），月份表头红字、
按钮方角，在冉星这套浅色圆角卡片里怎么看怎么像别的软件。这里自绘一份：

  · 导航栏「‹ 2026年12月 ›」，年份放在月份前面；两侧 « » 直接跨年
  · 导航栏文字双击变输入框，整串敲 2026-11-05 直接跳过去并选中
  · 日期格按主题色画：选中实心主色、今天描边、非本月淡字，周末不做红字
  · 点一天=选中（点确定生效），双击一天=选中并直接确定
  · Esc 关、←/→/↑/↓ 走日、PageUp/PageDown 翻月、回车确定

作为父窗口的子控件浮在日期框下方，跟 HelpPop 同一套做法：不走独立顶层
窗口，避免「新窗口一 show 就把父窗口 hover 状态重置」那类抖动。
"""
import datetime

from PySide6.QtCore import QEvent, QPoint, Qt, Signal
from PySide6.QtGui import QColor, QKeyEvent
from PySide6.QtWidgets import (
    QApplication, QFrame, QGraphicsDropShadowEffect, QGridLayout, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget,
)

WEEK = ["一", "二", "三", "四", "五", "六", "日"]   # 周一起排，跟旧日历同一口径


def _parse_ym(text: str):
    """把「2026-11」「2026年11月」「202611」这类只到月的写法读成 (年, 月)。"""
    s = (text or "").strip()
    for a, b in (("年", "-"), ("月", "-"), ("日", ""), ("/", "-"), (".", "-")):
        s = s.replace(a, b)
    s = s.replace(" ", "")
    parts = [p for p in s.split("-") if p]
    try:
        if len(parts) == 1 and len(parts[0]) == 6:
            return int(parts[0][:4]), int(parts[0][4:])
        if len(parts) == 2 and len(parts[0]) == 4:
            return int(parts[0]), int(parts[1])
    except Exception:
        pass
    return None


class CalendarPop(QFrame):
    """自绘日历浮层。picked 只在「确定 / 双击某天」时发出。"""

    picked = Signal(str)

    def __init__(self, parent, iso: str):
        super().__init__(parent)
        self.setObjectName("DatePop")
        self.setAttribute(Qt.WA_StyledBackground, True)
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(26)
        shadow.setOffset(0, 7)
        shadow.setColor(QColor(31, 41, 55, 42))
        self.setGraphicsEffect(shadow)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setFixedWidth(292)   # 7×38 格 + 两侧 12 + 1px 边框，刚好贴齐

        today = datetime.date.today()
        try:
            self._sel = datetime.date(*[int(x) for x in iso.split("-")])
        except Exception:
            self._sel = today
        self._today = today
        self._cur = self._sel.replace(day=1)      # 当前显示的月份（1 号）

        self._days = []                            # 42 个日期按钮
        self._app_filter = False
        self._build()
        self._refresh()

    # ---------- 搭界面 ----------
    def _build(self) -> None:
        v = QVBoxLayout(self)
        v.setContentsMargins(12, 10, 12, 10)
        v.setSpacing(6)

        top = QHBoxLayout()
        top.setSpacing(4)
        b_pp = self._nav("«", "上一年", -12)
        b_p = self._nav("‹", "上一月", -1)
        b_n = self._nav("›", "下一月", 1)
        b_nn = self._nav("»", "下一年", 12)
        for b in (b_pp, b_p, b_n, b_nn):
            b.setFixedSize(26, 26)

        mid = QGridLayout()
        mid.setContentsMargins(0, 0, 0, 0)
        mid.setSpacing(0)
        self.title = QPushButton("2026年12月", self)
        self.title.setObjectName("CalTitle")
        self.title.setCursor(Qt.PointingHandCursor)
        self.title.setToolTip("双击直接输入年月日（如 2026-11-05）")
        self.title.installEventFilter(self)
        mid.addWidget(self.title, 0, 0)

        self.title_edit = QLineEdit(self)
        self.title_edit.setObjectName("CalTitleEdit")
        self.title_edit.setVisible(False)
        self.title_edit.setToolTip("回车跳转，Esc 退出")
        self.title_edit.returnPressed.connect(self._commit_title)
        self.title_edit.installEventFilter(self)
        mid.addWidget(self.title_edit, 0, 0)

        top.addWidget(b_pp)
        top.addWidget(b_p)
        top.addLayout(mid, 1)
        top.addWidget(b_n)
        top.addWidget(b_nn)
        v.addLayout(top)

        head = QGridLayout()
        head.setContentsMargins(0, 0, 0, 0)
        head.setHorizontalSpacing(0)
        for i, t in enumerate(WEEK):
            lb = QLabel(t, self)
            lb.setObjectName("CalHead")
            lb.setAlignment(Qt.AlignCenter)
            lb.setFixedHeight(22)
            head.addWidget(lb, 0, i)
        v.addLayout(head)

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(0)
        grid.setVerticalSpacing(0)
        for i in range(42):
            b = QPushButton("", self)
            b.setObjectName("CalDay")
            b.setFixedSize(38, 32)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=i: self._pick(k))
            b.installEventFilter(self)          # 双击走 eventFilter
            grid.addWidget(b, i // 7, i % 7)
            self._days.append(b)
        v.addLayout(grid)

        v.addWidget(self._sep())

        bottom = QHBoxLayout()
        bottom.setSpacing(6)
        b_today = QPushButton("今天", self)
        b_today.setObjectName("Ghost")
        b_today.setCursor(Qt.PointingHandCursor)
        b_today.clicked.connect(self._go_today)
        b_cancel = QPushButton("取消", self)
        b_cancel.clicked.connect(self.close_pop)
        b_ok = QPushButton("确定", self)
        b_ok.setObjectName("Primary")
        b_ok.clicked.connect(self._accept)
        for b in (b_today, b_cancel, b_ok):
            b.setCursor(Qt.PointingHandCursor)
            b.setFixedHeight(28)
        bottom.addWidget(b_today)
        bottom.addStretch(1)
        bottom.addWidget(b_cancel)
        bottom.addWidget(b_ok)
        v.addLayout(bottom)

    def _nav(self, text: str, tip: str, delta: int) -> QPushButton:
        b = QPushButton(text, self)
        b.setObjectName("CalNav")
        b.setToolTip(tip)
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(lambda: self._shift_month(delta))
        return b

    def _sep(self) -> QFrame:
        s = QFrame(self)
        s.setObjectName("Sep")
        s.setFixedHeight(1)
        return s

    # ---------- 画格子 ----------
    def _refresh(self) -> None:
        y, m = self._cur.year, self._cur.month
        self.title.setText("%d年%d月" % (y, m))
        first = self._cur - datetime.timedelta(days=self._cur.weekday())
        for i, b in enumerate(self._days):
            day = first + datetime.timedelta(days=i)
            b.setText(str(day.day))
            out = day.month != m
            sel = day == self._sel
            b.setProperty("out", "true" if out else "false")
            b.setProperty("sel", "true" if sel else "false")
            b.setProperty("today", "true" if (day == self._today and not sel) else "false")
            b.setProperty("wday", "true" if day.weekday() >= 5 else "false")
            for prop in ("out", "sel", "today", "wday"):
                b.style().unpolish(b)
            b.style().polish(b)

    def _shift_month(self, delta: int) -> None:
        y, m = self._cur.year, self._cur.month
        m += delta
        while m < 1:
            m += 12
            y -= 1
        while m > 12:
            m -= 12
            y += 1
        self._cur = datetime.date(y, m, 1)
        self._refresh()

    def _move_day(self, days: int) -> None:
        d = self._sel + datetime.timedelta(days=days)
        self._sel = d
        self._cur = d.replace(day=1)
        self._refresh()

    def _pick(self, idx: int) -> None:
        first = self._cur - datetime.timedelta(days=self._cur.weekday())
        d = first + datetime.timedelta(days=idx)
        self._sel = d
        if d.month != self._cur.month:
            self._cur = d.replace(day=1)
        self._refresh()

    def _go_today(self) -> None:
        self._sel = self._today
        self._cur = self._today.replace(day=1)
        self._refresh()

    def _accept(self) -> None:
        iso = self._sel.strftime("%Y-%m-%d")
        self.close_pop()
        self.picked.emit(iso)

    # ---------- 顶部标题：双击改输入 ----------
    def _start_title_edit(self) -> None:
        self.title_edit.setText(self._sel.strftime("%Y-%m-%d"))
        self.title.setVisible(False)
        self.title_edit.setVisible(True)
        self.title_edit.setFocus()
        self.title_edit.selectAll()

    def _end_title_edit(self) -> None:
        # 先把焦点从输入框挪走再隐藏：藏一个握着焦点的 QLineEdit 会让输入法
        # （IME）在消息处理中途自己收尾，本机实测直接抛 0x8001010d 崩掉
        if self.title_edit.hasFocus():
            self.setFocus(Qt.PopupFocusReason)
        self.title_edit.setVisible(False)
        self.title.setVisible(True)

    def reset(self, iso: str) -> None:
        """复用同一个浮层时把选中日/显示月恢复到新值。"""
        try:
            d = datetime.date(*[int(x) for x in str(iso).split("-")])
        except Exception:
            d = self._today
        self._today = datetime.date.today()
        self._sel = d
        self._cur = d.replace(day=1)
        self._end_title_edit()
        self._refresh()

    def _commit_title(self) -> None:
        s = self.title_edit.text().strip()
        ym = _parse_ym(s)
        try:
            if ym:
                self._cur = datetime.date(ym[0], ym[1], 1)
            else:
                from ui.widgets import DateField
                iso = DateField.parse(s)
                if not iso:
                    self._end_title_edit()
                    return
                d = datetime.date(*[int(x) for x in iso.split("-")])
                self._sel = d
                self._cur = d.replace(day=1)
        except Exception:
            self._end_title_edit()
            return
        self._end_title_edit()
        self._refresh()

    # ---------- 事件 ----------
    def eventFilter(self, obj, ev):
        # 同一个 eventFilter 兼两份活：子控件事件 + 全局「点窗外就收」
        # 注意 obj 不一定是 QWidget：装在 QApplication 上的过滤器连顶层 QWindow
        # 的事件（点标题栏、窗口边框）也收得到，isAncestorOf 只认 QWidget，
        # 直接拿 QWindow 去问会抛 TypeError —— 那种情况本来就等于「点在浮层外」
        if ev.type() == QEvent.MouseButtonPress and self.isVisible() and obj is not self:
            inside = isinstance(obj, QWidget) and self.isAncestorOf(obj)
            if not inside:
                gp = ev.globalPosition().toPoint()
                if not self.rect().contains(self.mapFromGlobal(gp)):
                    self.close_pop()
                return False
        if obj is self.title and ev.type() == QEvent.MouseButtonDblClick:
            self._start_title_edit()
            return True
        if obj is self.title_edit and isinstance(ev, QKeyEvent):
            if ev.key() == Qt.Key_Escape:
                self._end_title_edit()
                return True
            # 回车必须在编辑框这一层吃掉：QLineEdit 对 Return 只 emit 信号然后
            # ignore，事件会继续冒泡到浮层的 keyPressEvent，那儿再看到回车就成了
            # 「敲完日期顺手把窗口也确定了」
            if ev.key() in (Qt.Key_Return, Qt.Key_Enter):
                self._commit_title()
                return True
        if isinstance(obj, QPushButton) and obj in self._days and ev.type() == QEvent.MouseButtonDblClick:
            self._pick(self._days.index(obj))
            self._accept()
            return True
        return super().eventFilter(obj, ev)

    def keyPressEvent(self, ev: QKeyEvent) -> None:
        # 标题在编辑态时，按键交给 QLineEdit 自己处理（它对 Return 只 emit 信号并
        # ignore，事件会冒泡到这里，不拦就会「回车=直接确定并关窗」）
        if self.title_edit.isVisible():
            super().keyPressEvent(ev)
            return
        k = ev.key()
        if k == Qt.Key_Escape:
            self.close_pop()
        elif k in (Qt.Key_Return, Qt.Key_Enter):
            self._accept()
        elif k == Qt.Key_Left:
            self._move_day(-1)
        elif k == Qt.Key_Right:
            self._move_day(1)
        elif k == Qt.Key_Up:
            self._move_day(-7)
        elif k == Qt.Key_Down:
            self._move_day(7)
        elif k == Qt.Key_PageUp:
            self._shift_month(-1)
        elif k == Qt.Key_PageDown:
            self._shift_month(1)
        else:
            super().keyPressEvent(ev)

    # ---------- 开关 ----------
    def open_near(self, anchor) -> None:
        """浮在 anchor（日期框按钮）下方；下方放不下就上翻。"""
        win = self.parentWidget()
        self.adjustSize()
        w, h = self.width(), self.height()
        top_left = anchor.mapTo(win, QPoint(0, 0))
        x = top_left.x()
        y = top_left.y() + anchor.height() + 6
        x = max(8, min(x, win.width() - w - 8))
        if y + h > win.height() - 8:
            y_up = top_left.y() - h - 6
            if y_up >= 8:
                y = y_up
            else:
                y = max(8, win.height() - h - 8)
        self.move(x, y)
        self.show()
        self.raise_()
        self.setFocus()
        self._watch(True)

    def close_pop(self) -> None:
        self._watch(False)
        if self.title_edit.isVisible():
            self._end_title_edit()
        self.hide()   # 先只隐藏，不销毁

    def _watch(self, on: bool) -> None:
        app = QApplication.instance()
        if app is None:
            return
        if on and not self._app_filter:
            app.installEventFilter(self)
            self._app_filter = True
        elif not on and self._app_filter:
            app.removeEventFilter(self)
            self._app_filter = False

    def hideEvent(self, ev) -> None:
        self._watch(False)
        super().hideEvent(ev)

    def mousePressEvent(self, ev) -> None:
        # 点浮层空白处不要关，交给子控件
        ev.accept()
