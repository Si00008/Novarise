# -*- coding: utf-8 -*-
"""小图表：7 天链条与进度链。

2026.12.06 新增（台账 R85）：今日页要跟「今日合并页-样板」对齐，
需要一条能一眼看出「哪几天接上了」的横条。QProgressBar 只能表达
一个数，表达不了「七天里哪几天断了」，所以这里自绘。

两种用法：
  ChainBar(items, labels=True)   打卡 7 天链（下方带一~日）
  ChainBar(items, labels=False)  心情 7 段条 / 卡内小进度（无文字）

items 每项是一个 dict：{"kind": "all|part|none|blank|mood-good|mood-plain|mood-bad|done|undone"}，
可带 "today": True 让那天的日字高亮。
"""
from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

# 与报告网页版同一套观感：浅底卡片上一组圆角方块，颜色只承担「状态」这一件事
# 【2026.12.18 改】打卡 7 天链加 soft（点过但没全达标）：浅底 + 中央一枚 5px 淡点，
# 与网页 .jv-cells i.soft 同形；原来的 part（至少一项达标）保留映射，老调用不炸。
FILL = {
    "all": "#7FC8F8",
    "part": "#A9D8F5",
    "soft": "#EDF2FA",
    "none": "#E8EEF6",
    "blank": "#F2F5FA",
    "done": "#7FC8F8",
    "undone": "#E8EEF6",
    "mood-good": "#8FD0B0",
    "mood-plain": "#9DB8D6",
    "mood-bad": "#E3AFAF",
    "mood-none": "#EDF1F7",
}
STROKE = {
    "all": "#5FB4EE",
    "part": "#8CC8EE",
    "soft": "#D9E4F2",
    "none": "#DCE4EF",
    "blank": "#E6EBF3",
    "done": "#5FB4EE",
    "undone": "#DCE4EF",
    "mood-good": "#6FBF9A",
    "mood-plain": "#7F9EC0",
    "mood-bad": "#D08F8F",
    "mood-none": "#E1E7F0",
}


class ChainBar(QWidget):
    """一排圆角块。labels=True 时下方再画一排日字。"""

    BAR_H = 15
    LAB_H = 17
    GAP = 7

    def __init__(self, parent=None, labels: bool = False, mini: bool = False):
        super().__init__(parent)
        self._items = []
        self._labels = labels
        self._mini = mini
        self._today_color = "#4FA3DC"
        self._text_color = "#9CA3AF"
        h = (self.BAR_H + self.LAB_H) if labels else (10 if mini else self.BAR_H)
        self._h = h
        self.setFixedHeight(h)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def sizeHint(self) -> QSize:
        return QSize(240, self._h)

    def set_items(self, items) -> None:
        self._items = list(items or [])
        self.update()

    def set_colors(self, today: str = "", text: str = "") -> None:
        if today:
            self._today_color = today
        if text:
            self._text_color = text
        self.update()

    def paintEvent(self, _ev) -> None:
        n = len(self._items)
        if n <= 0:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w = self.width()
        gap = self.GAP
        cw = (w - gap * (n - 1)) / float(n)
        bar_h = 10 if self._mini else self.BAR_H
        radius = bar_h / 2.0 if self._mini else 5.0

        for i, it in enumerate(self._items):
            kind = str(it.get("kind") or "none")
            x = i * (cw + gap)
            rect = QRectF(x, 0, max(1.0, cw), bar_h)
            fill = QColor(FILL.get(kind, FILL["none"]))
            stroke = QColor(STROKE.get(kind, STROKE["none"]))
            pen = QPen(stroke)
            pen.setWidthF(1.0)
            p.setPen(pen)
            p.setBrush(fill)
            p.drawRoundedRect(rect, radius, radius)

            if it.get("outline"):
                # 「今天还没打」那一格：白底 + 主题色描边，和样板一致
                p.setBrush(QColor("#FFFFFF"))
                pen2 = QPen(QColor(self._today_color))
                pen2.setWidthF(1.4)
                p.setPen(pen2)
                p.drawRoundedRect(rect.adjusted(0.6, 0.6, -0.6, -0.6), radius, radius)

            if kind == "soft":
                # 【2026.12.18 增】点过没打满：浅底里点一枚 5px 淡点。
                # 透明度和直径都跟网页 .jv-cells i.soft 的 ::after 对齐
                # （5px / opacity .42），两端一眼是同一个记号。
                # 迷你条只有 10px 高，点先不画，免得糊成一团。
                if not self._mini:
                    dot = QColor(self._today_color)
                    dot.setAlphaF(0.42)
                    p.setPen(Qt.NoPen)
                    p.setBrush(dot)
                    p.drawEllipse(QPointF(rect.center().x(), rect.center().y()), 2.5, 2.5)

        if self._labels:
            f = QFont(self.font())
            f.setPointSizeF(max(7.5, f.pointSizeF() - 2))
            p.setFont(f)
            for i, it in enumerate(self._items):
                x = i * (cw + gap)
                p.setPen(QColor(self._today_color if it.get("today") else self._text_color))
                p.drawText(QRectF(x, bar_h + 1, cw, self.LAB_H - 2),
                           Qt.AlignHCenter | Qt.AlignVCenter, str(it.get("label") or ""))
        p.end()
