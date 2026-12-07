# -*- coding: utf-8 -*-
"""页面基类与公共控件。

加一个新功能的标准动作只有三步，这是「软件自己加功能要便捷」的实现：
  1. 在 ui/pages/ 下新建 xxx_page.py，继承 BasePage，实现 refresh()
  2. 在 ui/main_window.py 的 PAGE_REGISTRY 里加一行
  3. 别的地方不用动
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QWidget, QFrame, QLabel, QVBoxLayout, QHBoxLayout, QPushButton,
    QScrollArea, QSizePolicy,
)


class Ctx:
    """页面共享的上下文。所有页面只通过它拿数据和服务，不各自读文件。"""

    def __init__(self, store, hub, config):
        self.store = store
        self.hub = hub
        self.config = config
        self.toast_fn = None        # 由主窗口注入
        # 2026-12-06 加（台账 A97）：对局页不再单独占导航，改成游戏数据页里的
        # 第二个视图。页面之间要能互相跳，就靠这两个回调，由主窗口注入；
        # 注入前是 None，页面里一律 getattr + callable 兜着，不许直接调用。
        self.open_bp = None          # 切到「对局」视图
        self.open_game = None        # 切回「游戏数据」常态视图

    @property
    def data(self) -> dict:
        return self.store.data

    def mark(self) -> None:
        self.store.mark()

    def toast(self, msg: str) -> None:
        if self.toast_fn:
            self.toast_fn(msg)

    def apply_import(self, path: str) -> tuple:
        """导入一份报告 / 备份，成功后刷新全部页面、把设置写回，返回 (ok, msg)。

        2026.12.07 加（拖入导入）：这五步原来只写在设置页 do_import 里，
        现在「拖文件进窗口」也要走同一套。抽到 Ctx 上，两条入口共用，
        以后加第三条（比如命令行）也不会各写一遍、行为分叉。
        """
        ok, msg = self.store.import_from(path)
        if not ok:
            return ok, msg
        reload_all = getattr(self, "reload_all_fn", None)
        if reload_all:
            reload_all()
        # 报告里带了主题色 / 深色时写回 config 再重刷样式：
        # 桌面的真设置存在 config 里，只改 data 界面不会变
        imp = getattr(self.store, "imported_settings", None) or {}
        if imp.get("theme_color"):
            self.config.set("theme_color", imp["theme_color"])
        if "dark" in imp:
            self.config.set("dark", bool(imp["dark"]))
        apply_theme = getattr(self, "apply_theme_fn", None)
        if apply_theme:
            apply_theme()
        return ok, msg


class BasePage(QWidget):
    """所有页面的父类：统一滚动容器 + 标题，子类往 self.body 里塞控件。"""

    title = "页面"

    def __init__(self, ctx: Ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # 2026.12.07 改（R150）：原来是局部变量，子类拿不到滚动条。
        # 打卡页的「无限下滑 + 一键回顶」都要操作它，存成 self.scroll 供子类用。
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        outer.addWidget(scroll)
        self.scroll = scroll

        holder = QWidget()
        scroll.setWidget(holder)

        self.body = QVBoxLayout(holder)
        self.body.setContentsMargins(22, 18, 22, 22)
        self.body.setSpacing(12)

        head = QLabel(self.title)
        head.setObjectName("H1")
        self.body.addWidget(head)

        self.build()

        # 关键：底部留一个弹性空位。否则窗口一拉高，剩余高度会被分给各个控件，
        # 出现「便签卡中间一片空白」这种拉伸变形。
        self.body.addStretch(1)

    def build(self) -> None:
        """子类在这里建自己的界面。"""

    def refresh(self) -> None:
        """数据变了 / 切到本页时调用。"""

    # ---------- 控件工厂 ----------
    def card(self, title: str = "") -> tuple:
        """返回 (卡片 Frame, 内部竖向布局)。用 tuple 是为了不额外查询子控件。"""
        frame = QFrame()
        frame.setObjectName("Card")
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(14, 12, 14, 14)
        lay.setSpacing(8)
        if title:
            t = QLabel(title)
            t.setObjectName("H2")
            lay.addWidget(t)
        self.body.addWidget(frame)
        return frame, lay

    def muted(self, text: str) -> QLabel:
        lab = QLabel(text)
        lab.setObjectName("Muted")
        lab.setWordWrap(True)
        return lab

    def dim(self, text: str) -> QLabel:
        lab = QLabel(text)
        lab.setObjectName("Dim")
        lab.setWordWrap(True)
        return lab

    def primary_btn(self, text: str) -> QPushButton:
        b = QPushButton(text)
        b.setObjectName("Primary")
        b.setCursor(Qt.PointingHandCursor)
        return b

    def ghost_btn(self, text: str) -> QPushButton:
        b = QPushButton(text)
        b.setObjectName("Ghost")
        b.setCursor(Qt.PointingHandCursor)
        b.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        return b

    def row(self, *widgets) -> QHBoxLayout:
        lay = QHBoxLayout()
        lay.setSpacing(8)
        for w in widgets:
            if isinstance(w, int):
                lay.addStretch(w)
            elif w is not None:
                lay.addWidget(w)
        return lay
