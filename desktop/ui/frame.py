# -*- coding: utf-8 -*-
"""无边框窗口壳：自绘标题栏、圆角、阴影、边缘缩放。

为什么不用系统标题栏：系统那条是直角细条、还带一整套 Windows 灰按钮，
和冉星这套圆角卡片完全不搭；微信 / QQ 都是自绘，用户也按这个认。

技术要点（三条，都踩过）：
1. FramelessWindowHint 去掉系统边框，WA_TranslucentBackground 才能让圆角外真透明；
   没有透明属性，圆角四角会露出直角底。
2. 拖动 / 缩放走 Qt 6 自带的 startSystemMove / startSystemResize，
   不自己算鼠标位移——手算在缩放时会抖、在多屏 DPI 下会跳。
3. 最大化必须把圆角归零、阴影关掉，否则贴着屏幕四角会露出透明缝。
"""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QPixmap
from PySide6.QtWidgets import (
    QApplication, QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel,
    QPushButton, QVBoxLayout, QWidget,
)

from .theme import DARK, LIGHT

PAD = 12          # 阴影留白（窗口内边距，视觉边缘在这 12px 里侧）
EDGE_GRAB = 6     # 边缘抓取余量（原 4，手感太窄，2026.12.02 提到 6）
RADIUS = 12

_LIGHT_EXTRA = {
    "title_from": "#FFFFFF",
    "title_to": "#F7FAFD",
}

_DARK_EXTRA = {
    "title_from": "#232A36",
    "title_to": "#1D2430",
}


def win_qss(dark: bool = False) -> str:
    """窗口壳的样式，拼在主题 QSS 后面。"""
    p = dict(DARK if dark else LIGHT)
    p.update(_DARK_EXTRA if dark else _LIGHT_EXTRA)
    return """
QFrame#WinRoot {{
    background: {bg};
    border: 1px solid {border};
    border-radius: {radius}px;
}}
QFrame#WinRoot[max="true"] {{
    border-radius: 0;
    border: none;
}}
QWidget#TitleBar {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 {title_from}, stop:1 {title_to});
    border-top-left-radius: 0;
    border-top-right-radius: {radius_in}px;
    border-bottom: 1px solid {border};
}}
QWidget#TitleBar[max="true"] {{
    border-radius: 0;
}}
QFrame#Side {{
    border-top-left-radius: {radius_in}px;
    border-bottom-left-radius: {radius_in}px;
}}
QFrame#Side[max="true"] {{
    border-radius: 0;
}}
QLabel#TitleText {{
    color: {text};
    font-size: 13px;
    font-weight: 600;
    background: transparent;
}}
QPushButton#WinMin, QPushButton#WinMax, QPushButton#WinClose {{
    background: transparent;
    border: none;
    border-radius: 6px;
    color: {text2};
    font-size: 12px;
    padding: 0;
}}
QPushButton#WinMin:hover, QPushButton#WinMax:hover {{
    background: {hover};
    color: {text};
}}
QPushButton#WinClose:hover {{
    background: #E81123;
    color: #FFFFFF;
}}
QFrame#WinRoot QStatusBar {{
    border-bottom-left-radius: 0;
    border-bottom-right-radius: {radius}px;
    padding: 1px 14px 4px 14px;
}}
QFrame#WinRoot[max="true"] QStatusBar {{
    border-radius: 0;
}}
""".format(bg=p["bg"], card=p["card"], border=p["border"], text=p["text"],
           text2=p["text2"], hover=p["hover"], radius=RADIUS, radius_in=RADIUS - 1,
           title_from=p["title_from"], title_to=p["title_to"])


class TitleBar(QWidget):
    """标题栏：图标 + 名字 + 最小化 / 最大化 / 关闭。

    按钮不抢焦点（NoFocus），否则点一下最大化会把正在输入的光标弄丢。

    2026-12-18：不再显示「冉星 版本号」。这一条现在只占右侧内容区的宽度，
    左边一整条让给侧栏（侧栏顶到窗口顶部，与标题栏同一高度贯通）。
    所以 title 传空串时，图标和文字都不建，只留拖拽区 + 三个窗口按钮。
    """

    def __init__(self, win, title: str = "", icon_path: str = ""):
        super().__init__(win)
        self.win = win
        self.setObjectName("TitleBar")
        self.setFixedHeight(46)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 0, 8, 0)
        lay.setSpacing(9)

        self.title = None
        if title:
            if icon_path:
                pix = QPixmap(icon_path)
                if not pix.isNull():
                    lab = QLabel(self)
                    lab.setPixmap(pix.scaled(22, 22, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                    lay.addWidget(lab)

            self.title = QLabel(title, self)
            self.title.setObjectName("TitleText")
            lay.addWidget(self.title)
        lay.addStretch(1)

        self.btn_min = self._btn("─", "WinMin", self.win.showMinimized)
        self.btn_max = self._btn("□", "WinMax", self.win.toggle_max)
        self.btn_close = self._btn("✕", "WinClose", self.win.close)
        for b in (self.btn_min, self.btn_max, self.btn_close):
            lay.addWidget(b)

    def _btn(self, text: str, name: str, slot) -> QPushButton:
        b = QPushButton(text, self)
        b.setObjectName(name)
        b.setFixedSize(44, 30)
        b.setCursor(Qt.PointingHandCursor)
        b.setFocusPolicy(Qt.NoFocus)
        b.clicked.connect(slot)
        return b

    def set_max_icon(self, maxed: bool) -> None:
        self.btn_max.setText("❐" if maxed else "□")

    # 拖动：交给系统，多屏 / 高 DPI 都不抖。
    # 双击最大化不能用 mouseDoubleClickEvent——startSystemMove 一旦接管，
    # 第二次按下会被移动到系统那边，dblclick 永远等不到；所以自己按间隔判断。
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            import time
            now = time.monotonic()
            if now - getattr(self, "_last_press", 0.0) < 0.35:
                self._last_press = 0.0
                self.win.toggle_max()
                e.accept()
                return
            self._last_press = now
            h = self.win.windowHandle()
            if h is not None:
                h.startSystemMove()
            e.accept()
            return
        super().mousePressEvent(e)


class WinRoot(QFrame):
    """圆角容器：装标题栏 + 内容 + 底部状态条，并挂投影。"""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("WinRoot")
        self.setProperty("max", "false")

        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(0)

        self.shadow = QGraphicsDropShadowEffect(self)
        self.shadow.setBlurRadius(26)
        self.shadow.setOffset(0, 5)
        self.shadow.setColor(QColor(0, 0, 0, 90))
        self.setGraphicsEffect(self.shadow)

    def set_maximized(self, maxed: bool) -> None:
        self.setProperty("max", "true" if maxed else "false")
        self.style().unpolish(self)
        self.style().polish(self)
        # 2026-12-18：标题栏不再是最外层第一个控件（它现在和内容并排在右侧列里），
        # 别再按下标去取 widget——那样拿到的是 QLayoutItem，isinstance 恒为假，
        # 最大化图标就一直不切换。按类型找。
        bar = self.findChild(TitleBar)
        if bar is not None:
            bar.setProperty("max", "true" if maxed else "false")
            bar.style().unpolish(bar)
            bar.style().polish(bar)
            bar.set_max_icon(maxed)
        # 侧栏现在通到窗口左上/左下角，最大化时也得把圆角归零，不然贴屏幕会露缝
        side = self.findChild(QFrame, "Side")
        if side is not None:
            side.setProperty("max", "true" if maxed else "false")
            side.style().unpolish(side)
            side.style().polish(side)
        self.shadow.setEnabled(not maxed)


class GlassShell(QWidget):
    """最外层：透明，给投影留 12px 白边；窗口边缘的缩放也在这里处理。

    为什么要把缩放挂在最外层而不是 WinRoot：WinRoot 边缘被标题栏和内容占住，
    鼠标事件先被子控件吃掉，只有这层白边是没人认领的。
    """

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setMouseTracking(True)

        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(PAD, PAD, PAD, PAD)
        self.lay.setSpacing(0)

        self.root = WinRoot(win)
        self.lay.addWidget(self.root)

        # 光标看门狗：内容区被 root 的子控件占着，鼠标一进去 GlassShell 就收不到
        # mouseMove，光标会粘在 SizeHor / SizeVer 上不下来（用户反馈「挪到中间还
        # 一直显示调整大小」）。改成每 60ms 按全局鼠标位置校正一次，进出边缘都立刻复位。
        self._cursor_watch = QTimer(self)
        self._cursor_watch.setInterval(60)
        self._cursor_watch.timeout.connect(self._sync_cursor)
        self._cursor_watch.start()

    def set_maximized(self, maxed: bool) -> None:
        m = 0 if maxed else PAD
        self.lay.setContentsMargins(m, m, m, m)
        self.root.set_maximized(maxed)

    # ---------- 边缘缩放 ----------
    def _edges(self, pos):
        r = self.rect()
        d = PAD + EDGE_GRAB
        e = Qt.Edges()
        if pos.x() <= d:
            e |= Qt.LeftEdge
        elif pos.x() >= r.width() - d:
            e |= Qt.RightEdge
        if pos.y() <= d:
            e |= Qt.TopEdge
        elif pos.y() >= r.height() - d:
            e |= Qt.BottomEdge
        return e

    def mouseMoveEvent(self, ev):
        self._apply_edge_cursor(ev.position().toPoint())
        super().mouseMoveEvent(ev)

    # ---------- 光标 ----------
    def _sync_cursor(self):
        """定时按全局鼠标位置校正边缘光标（鼠标按下期间不动，免得拖动时跳）。"""
        if not self.win.isVisible():
            return
        if QApplication.mouseButtons() != Qt.NoButton:
            return
        self._apply_edge_cursor(self.mapFromGlobal(QCursor.pos()))

    def _apply_edge_cursor(self, pos):
        if self.win.isMaximized() or not self.rect().contains(pos):
            self._clear_cursor()
            return
        e = self._edges(pos)
        left = bool(e & Qt.LeftEdge)
        right = bool(e & Qt.RightEdge)
        top = bool(e & Qt.TopEdge)
        bottom = bool(e & Qt.BottomEdge)
        if (left and top) or (right and bottom):
            self._set_cursor(Qt.SizeFDiagCursor)
        elif (right and top) or (left and bottom):
            self._set_cursor(Qt.SizeBDiagCursor)
        elif left or right:
            self._set_cursor(Qt.SizeHorCursor)
        elif top or bottom:
            self._set_cursor(Qt.SizeVerCursor)
        else:
            self._clear_cursor()

    def _set_cursor(self, shape):
        if self.cursor().shape() != shape:
            self.setCursor(shape)

    def _clear_cursor(self):
        if self.cursor().shape() != Qt.ArrowCursor:
            self.unsetCursor()

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton and not self.win.isMaximized():
            e = self._edges(ev.position().toPoint())
            if e:
                h = self.win.windowHandle()
                if h is not None:
                    h.startSystemResize(e)
                ev.accept()
                return
        super().mousePressEvent(ev)

    def mouseReleaseEvent(self, ev):
        self._clear_cursor()
        super().mouseReleaseEvent(ev)
