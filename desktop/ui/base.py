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
    QScrollArea, QSizePolicy, QMessageBox,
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
        # 2026-12-18 加：昵称改了要立刻刷侧栏头像与名字，由主窗口注入；
        # 注入前是 None，页面里一律 getattr + callable 兜着。
        self.on_profile_changed = None

    @property
    def data(self) -> dict:
        return self.store.data

    def mark(self) -> None:
        self.store.mark()

    def toast(self, msg: str) -> None:
        if self.toast_fn:
            self.toast_fn(msg)

    def diag_text(self, info: dict, path: str = "") -> str:
        """把体检结果拼成一段给人看的话。"""
        import os
        lines = []
        if path:
            lines.append("文件：%s" % os.path.basename(path))
        if info.get("title"):
            lines.append("【%s】" % info["title"])
        for x in info.get("lines") or []:
            lines.append("· " + str(x))
        return "\n".join(lines)

    def ask_code(self, parent, reason: str) -> tuple:
        """弹一句恢复码输入框。返回 (码, 是否确认)。用户取消 = 什么都没改。"""
        from PySide6.QtWidgets import QInputDialog, QLineEdit
        code, ok = QInputDialog.getText(
            parent, "这份报告要恢复码",
            reason + "\n\n恢复码形如 ABCDE-FGHJK-MNPQR-STUVW，大小写与连字符都不计较。",
            QLineEdit.Normal, "")
        return str(code or "").strip(), bool(ok)

    def apply_import(self, path: str, parent=None) -> tuple:
        """导入一份报告 / 备份，成功后刷新全部页面、把设置写回，返回 (ok, msg)。

        2026.12.07 加（拖入导入）：这五步原来只写在设置页 do_import 里，
        现在「拖文件进窗口」也要走同一套。抽到 Ctx 上，两条入口共用，
        以后加第三条（比如命令行）也不会各写一遍、行为分叉。

        2026.12.16 改（C1-4）：导入前先体检（只读），把「这是什么、开了会怎样、
        有什么风险」摊在人面前再动手；体检不过就直接停，一个字都不写。
        恢复码最多问三次，取消或三次都不对就原样退出。
        """
        info = self.store.peek_import(path)
        tries = 0
        used = ""
        while info.get("need_code") and tries < 3:
            code, entered = self.ask_code(parent, self.diag_text(info, path))
            if not entered:
                return False, "没输恢复码，本机数据一个字没动"
            tries += 1
            used = code
            info = self.store.peek_import(path, code=code)
        if info.get("need_code"):
            return False, "恢复码连试 %d 次都不对，先停在这，本机数据没动。\n\n%s" % (
                tries, self.diag_text(info, path))
        if not info.get("importable"):
            return False, self.diag_text(info, path)

        text = self.diag_text(info, path)
        # 陌生设备：问一句要不要认（2026.12.16 增，C2-1）。
        # 不肯认也能导，只是下次还提示陌生——「陌生」是提示，不是门禁。
        if parent is not None and info.get("trust") == "stranger" and info.get("signer_fp"):
            fp = info["signer_fp"]
            who = {"desktop": "桌面端", "web": "网页端"}.get(info.get("signer") or "", "一台设备")
            # 2026.12.16 增（方案 15.2）：名字在签名范围内、改不了，就用它自己报的那个；
            # 报告里没带名字的旧文件，退回按形态+日期起名。
            shown = str(info.get("dev_name") or "").strip() or who
            ret = QMessageBox.question(
                parent, "这台设备还没认过",
                "签名来自陌生设备（%s）。\n\n"
                "如果是你自己的另一台设备，点「是」加进本机信任列表，"
                "以后它导出的报告只报名字；不是自己的就点「否」，这次照样能导。"
                % shown,
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if ret == QMessageBox.Yes:
                from core import trust
                name = shown
                if not str(info.get("dev_name") or "").strip():
                    name = "%s · %s" % (who, __import__("time").strftime("%m-%d"))
                trust.add(fp, name, self.store.dir, note="导入时认得",
                          platform=str(info.get("dev_platform") or ""), by="本机")
                text += "\n\n已把这台加进信任列表：%s" % name
        if parent is not None:
            ret = QMessageBox.question(
                parent, "确认导入",
                text + "\n\n导入前会自动留一份快照，可回滚。继续？",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if ret != QMessageBox.Yes:
                return False, "已取消，本机数据没动"

        ok, msg, need = self.store.import_from(path, code=used)
        if need:
            # 体检那一步已经问过码了，走到这里说明文件在中间变了，不再反复问
            return False, msg
        if not ok:
            return ok, msg
        # 认过的设备记一次使用时间，淘汰时按它排序
        if info.get("signer_fp") and info.get("trust") == "known":
            from core import trust
            trust.touch(info["signer_fp"], self.store.dir)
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
