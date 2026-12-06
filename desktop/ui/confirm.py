# -*- coding: utf-8 -*-
"""确认弹窗（2026.12.02，台账 R38）。

为什么不用 QMessageBox：它是系统原生对话框，灰底方角、按钮也是系统样式，
在冉星这套浅色圆角卡片里一眼看出是别人的东西（日历弹窗刚因为同一原因重做）。
这里自绘一张卡片：白底 14px 圆角 + 轻投影，标题 16px、正文淡灰、右下两颗按钮，
危险操作用主题里的 danger 色。

用法：
    if ConfirmDialog.ask(self, "清除已完成", "确认清除 N 条吗？清除后不可恢复。", "清除"):
        ...
静态 ask() 返回 True/False，不抛、不需要自己管理对象生命周期。
"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QDialog, QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel,
    QPushButton, QVBoxLayout,
)


class ConfirmDialog(QDialog):
    def __init__(self, parent, title: str, text: str,
                 ok_text: str = "确定", cancel_text: str = "取消",
                 danger: bool = True):
        super().__init__(parent)
        # 无边框 + 透明底，圆角交给内层卡片画；阴影也贴在那张卡上
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setModal(True)
        self.setWindowTitle(title)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 18)      # 给投影留出空间
        outer.setSpacing(0)

        card = QFrame(self)
        card.setObjectName("ConfirmCard")
        shadow = QGraphicsDropShadowEffect(card)
        shadow.setBlurRadius(28)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(31, 41, 55, 46))
        card.setGraphicsEffect(shadow)
        outer.addWidget(card)

        v = QVBoxLayout(card)
        v.setContentsMargins(22, 18, 22, 16)
        v.setSpacing(10)

        lb_title = QLabel(title, card)
        lb_title.setObjectName("ConfirmTitle")
        v.addWidget(lb_title)

        lb_text = QLabel(text, card)
        lb_text.setObjectName("ConfirmText")
        lb_text.setWordWrap(True)
        lb_text.setMinimumWidth(320)
        lb_text.setMaximumWidth(360)
        v.addWidget(lb_text)

        v.addSpacing(4)

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch(1)
        self.b_cancel = QPushButton(cancel_text, card)
        self.b_ok = QPushButton(ok_text, card)
        self.b_ok.setObjectName("Danger" if danger else "Primary")
        for b in (self.b_cancel, self.b_ok):
            b.setCursor(Qt.PointingHandCursor)
            b.setFixedHeight(32)
            b.setMinimumWidth(76)
        row.addWidget(self.b_cancel)
        row.addWidget(self.b_ok)
        v.addLayout(row)

        self.b_cancel.clicked.connect(self.reject)
        self.b_ok.clicked.connect(self.accept)
        # 默认焦点压在「取消」上：清空类操作不可恢复，别的键不敢替用户决定
        self.b_cancel.setDefault(True)
        self.b_cancel.setFocus()

        self.adjustSize()

    # 居中到父窗口
    def showEvent(self, ev) -> None:
        super().showEvent(ev)
        p = self.parentWidget()
        if p is not None:
            center = p.window().frameGeometry().center()
            self.move(center - self.rect().center())
        self.b_cancel.setFocus()

    @staticmethod
    def ask(parent, title: str, text: str,
            ok_text: str = "确定", danger: bool = True) -> bool:
        dlg = ConfirmDialog(parent, title, text, ok_text, "取消", danger)
        try:
            return dlg.exec() == QDialog.Accepted
        finally:
            dlg.deleteLater()
