# -*- coding: utf-8 -*-
"""主窗口：左侧导航 + 右侧页面堆栈 + 顶部错误黄条。

页面全部按「注册表 + 动态导入」装配，某页崩了不会拖死整个程序，
只会在那一页显示失败原因——这是大厂那套「模块隔离」的最小实现。
"""
import importlib
import os
import sys
import time

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QCloseEvent, QIcon, QPixmap, QPainter, QPainterPath
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QFrame, QLabel, QVBoxLayout, QHBoxLayout, QMessageBox,
    QListWidget, QListWidgetItem, QStackedWidget, QPushButton, QStatusBar,
)

from core.appinfo import APP_NAME, APP_TITLE, VERSION, DATA_VERSION, data_home
from core import avatar as AV
from core.storage import Store
from core.errors import ErrorHub
from core.config import Config
from core.update import fetch_manifest, is_newer

from .base import Ctx, BasePage
from .async_task import run_async
from .frame import GlassShell, TitleBar, win_qss
from .theme import qss, BAR_QSS


def _icon_path() -> str:
    """软件图标。源码跑取 assets/，打包后取 PyInstaller 的解包目录。"""
    for base in (getattr(sys, "_MEIPASS", ""),
                 os.path.dirname(os.path.dirname(os.path.abspath(__file__)))):
        if not base:
            continue
        p = os.path.join(base, "assets", "冉星图标.png")
        if os.path.isfile(p):
            return p
    return ""

# 【加功能就在这加一行】名称、模块、类名，别的地方不用改
# 2026.12.06 改（台账 R23/R85）：导航「待办」改叫「待办事项」——「待办」两个字
# 在侧栏里像个动词，跟「习惯打卡」「心情记录」这种名词不同档。
# 「坚持历程」整页并进「今日」，注册表里删掉；journey_page.py 保留不删，
# --goto 的老调用由 goto() 里的别名兜到今日页。
PAGE_REGISTRY = [
    ("今日", "ui.pages.home_page", "HomePage"),
    ("待办事项", "ui.pages.todo_page", "TodoPage"),
    ("心情记录", "ui.pages.mood_page", "MoodPage"),
    ("习惯打卡", "ui.pages.habit_page", "HabitPage"),
    ("游戏数据", "ui.pages.game_page", "GamePage"),
    # 2026.12.06 改（台账 A97）：选人席位图不再单独占导航，改成「游戏数据」页里
    # 的第二个视图——没进选人只显示常态页，手动检测到选人才自动切过去，
    # 两个视图之间有按钮互相切。页面实例仍在栈里（_open_bp 里装配），
    # 只是导航不列，所以这里不再注册。
    ("AI 对话", "ui.pages.ai_page", "AiPage"),
    ("设置", "ui.pages.settings_page", "SettingsPage"),
]


class PlaceholderPage(BasePage):
    def __init__(self, ctx, title, err):
        self.title = title
        self._err = err
        super().__init__(ctx)

    def build(self):
        self.body.addWidget(self.muted("这个页面暂时不可用。"))
        self.body.addWidget(self.dim(self._err))


class _DropMask(QWidget):
    """拖文件进窗口时的整窗提示层，对齐网页 2.8.10 的 .drop-mask。

    2026.12.07 加（台账 R151）：用户口径「各端导入方式必须完全一致」——
    网页能拖进来，桌面也得能拖。桌面其实拿得到文件名，但文案与网页保持一致，
    不让两边看起来像两个不同的功能。
    """

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("DropMask")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet("QWidget#DropMask { background: rgba(17, 24, 39, 0.55); }")
        self.hide()

        box = QFrame()
        box.setObjectName("DropBox")
        box.setStyleSheet(
            "QFrame#DropBox { background: rgba(17, 24, 39, 0.94);"
            " border: 1px solid rgba(255, 255, 255, 0.18); border-radius: 16px; }")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(28, 22, 28, 22)
        lay.setSpacing(6)

        ico = QLabel("📥")
        ico.setAlignment(Qt.AlignCenter)
        ico.setStyleSheet("font-size: 30px; background: transparent;")
        lay.addWidget(ico)

        t1 = QLabel("松开，导入这份报告")
        t1.setAlignment(Qt.AlignCenter)
        t1.setStyleSheet("color: #FFFFFF; font-size: 16px; font-weight: 600;"
                         " background: transparent;")
        lay.addWidget(t1)

        t2 = QLabel("认冉星导出的报告（.html），也认旧版 JSON 与档案\n"
                    "导入前会自动留一份快照，可回滚")
        t2.setAlignment(Qt.AlignCenter)
        t2.setStyleSheet("color: rgba(255, 255, 255, 0.78); font-size: 12px;"
                         " background: transparent;")
        lay.addWidget(t2)

        self._box = box
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(box)
        row.addStretch(1)
        outer.addStretch(1)
        outer.addLayout(row)
        outer.addStretch(1)

    def put_on(self) -> None:
        p = self.parentWidget()
        if p is not None:
            self.setGeometry(p.rect())
        self.raise_()
        self.show()

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        self._box.setFixedWidth(max(280, min(420, self.width() - 80)))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        # 先读本机设置，再开数据层：数据目录可能被用户在设置页改过（R11）
        self.config = Config()
        self.store = Store(data_dir=self.config.get("data_dir") or "")
        self.hub = ErrorHub()
        self.hub.install()

        self.ctx = Ctx(self.store, self.hub, self.config)
        self.ctx.toast_fn = self.toast
        self.ctx.apply_theme_fn = self.apply_theme      # 设置页改主题时回调
        self.ctx.reload_all_fn = self.reload_all        # 导入 / 回滚后刷新全部页面

        self.hub.notified.connect(self.show_error)

        # 无框窗口：标题栏、圆角、阴影全部自绘（微信 / QQ 那套做法）
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setWindowTitle("%s %s" % (APP_NAME, VERSION))
        ic = _icon_path()
        if ic:
            self.setWindowIcon(QIcon(ic))
        self.resize(int(self.config.get("win_w")), int(self.config.get("win_h")))
        self.setMinimumSize(900, 620)

        self._build_ui()
        self.apply_theme()
        self._fit_screen()

        # 2026.12.07 加（R151 拖入导入）：主窗口接住文件拖拽，遮罩挂在圆角壳上
        self.setAcceptDrops(True)
        self._drop_mask = _DropMask(self.shell)

        self.store.saved.connect(lambda t: self.status.showMessage("已自动保存  " + t, 4000))
        self.store.failed.connect(lambda m: self.hub.record("存储", "保存失败", m))

        # 启动 7 秒后再查更新：先让窗口画出来、数据加载完，别和首屏抢网络
        QTimer.singleShot(7000, self.auto_check_update)

    # ---------- 界面装配 ----------
    def _build_ui(self) -> None:
        # 透明壳 → 圆角容器；容器里横向分两块：左边侧栏（通到窗口顶/底），
        # 右边一列（标题栏 / 提示条 / 页面栈 / 状态条）。
        # 2026.12.18：标题栏不再显示「冉星 版本号」，也不再横跨整窗——
        # 文字那条去掉后，侧栏顶到窗口顶部，与标题栏同一高度贯通。
        self.shell = GlassShell(self)
        self.setCentralWidget(self.shell)
        self.title_bar = TitleBar(self, "", "")
        root = self.shell.root.lay

        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)
        right.addWidget(self.title_bar)

        # 顶部黄条：出错才出现
        self.err_bar = QFrame()
        self.err_bar.setObjectName("ErrBar")
        self.err_bar.setVisible(False)
        bar = QHBoxLayout(self.err_bar)
        bar.setContentsMargins(14, 8, 8, 8)
        bar.setSpacing(8)
        self.err_text = QLabel("")
        self.err_text.setObjectName("ErrBarText")
        self.err_text.setWordWrap(True)
        bar.addWidget(self.err_text, 1)
        btn_close = QPushButton("×")
        btn_close.setObjectName("Ghost")
        btn_close.setFixedWidth(30)
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.clicked.connect(lambda: self.err_bar.setVisible(False))
        bar.addWidget(btn_close)
        right.addWidget(self.err_bar)

        self._err_timer = QTimer(self)
        self._err_timer.setSingleShot(True)
        self._err_timer.timeout.connect(lambda: self.err_bar.setVisible(False))

        # 新版本提示条：启动自检发现新版才出现，比弹窗轻，不打断手头的事
        self.update_bar = QFrame()
        self.update_bar.setObjectName("UpdateBar")
        self.update_bar.setVisible(False)
        ubar = QHBoxLayout(self.update_bar)
        ubar.setContentsMargins(14, 8, 8, 8)
        ubar.setSpacing(8)
        self.update_text = QLabel("")
        self.update_text.setObjectName("UpdateBarText")
        self.update_text.setWordWrap(True)
        ubar.addWidget(self.update_text, 1)
        btn_go = QPushButton("去更新")
        btn_go.setObjectName("Ghost")
        btn_go.setCursor(Qt.PointingHandCursor)
        btn_go.clicked.connect(self.goto_settings_update)
        ubar.addWidget(btn_go)
        btn_uclose = QPushButton("×")
        btn_uclose.setObjectName("Ghost")
        btn_uclose.setFixedWidth(30)
        btn_uclose.setCursor(Qt.PointingHandCursor)
        btn_uclose.clicked.connect(lambda: self.update_bar.setVisible(False))
        ubar.addWidget(btn_uclose)
        right.addWidget(self.update_bar)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        side = QFrame()
        side.setObjectName("Side")
        side.setFixedWidth(172)
        side_lay = QVBoxLayout(side)
        side_lay.setContentsMargins(8, 0, 8, 12)
        side_lay.setSpacing(8)

        # 2026-12-18：侧栏顶到窗口顶部。头部这一行固定 46px，和右侧标题栏同高，
        # 左右两块在一条线上接通——这就是「顶上去做贯通」。头像与名字跟用户昵称
        # 走；版本号不在这块显示（版本只留在右下状态栏）。
        top_wrap = QWidget(side)
        top_wrap.setObjectName("SideHead")
        top_wrap.setFixedHeight(46)
        top = QHBoxLayout(top_wrap)
        top.setContentsMargins(6, 0, 2, 0)
        top.setSpacing(9)
        self.avatar = QLabel("")
        self.avatar.setFixedSize(40, 40)
        self.avatar.setAlignment(Qt.AlignCenter)
        self.avatar.setStyleSheet(
            "background: rgba(108,180,238,0.18); border-radius: 10px;"
            " font-size: 21px; font-family: 'Segoe UI Emoji','微软雅黑';")
        top.addWidget(self.avatar)

        self.brand = QLabel(APP_NAME)
        self.brand.setObjectName("H1")
        self.brand.setStyleSheet("font-size: 15px; font-weight: 600;")
        self.brand.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        top.addWidget(self.brand, 1)
        side_lay.addWidget(top_wrap)
        # 头部这一行底下补一条 1px 线，正好和右侧标题栏那条底边接成一条直线
        sep = QFrame()
        sep.setObjectName("Sep")
        side_lay.addWidget(sep)
        side_lay.addSpacing(4)

        self.nav = QListWidget()
        self.nav.setCursor(Qt.PointingHandCursor)
        self.nav.currentRowChanged.connect(self._on_nav)
        side_lay.addWidget(self.nav, 1)
        body.addWidget(side)

        self.stack = QStackedWidget()
        right.addWidget(self.stack, 1)

        for name, mod, cls in PAGE_REGISTRY:
            try:
                m = importlib.import_module(mod)
                page = getattr(m, cls)(self.ctx)
            except Exception as e:
                self.hub.record("启动", "页面加载失败：" + name, "%s: %s" % (mod, e))
                page = PlaceholderPage(self.ctx, name, "%s → %s" % (mod, e))
            self.stack.addWidget(page)
            QListWidgetItem(name, self.nav)

        # 选人席位图：只进栈、不进导航（A97）。
        # 单独装配而不是写进注册表，是因为导航 QListWidget 的行号要和 stack 索引
        # 一一对应，多一行就会错位——所以它挂在最后，靠 _open_bp / _open_game 手动切。
        self.bp_page = None
        self._bp_idx = -1
        self._game_idx = self._index_of("游戏数据")
        try:
            from ui.pages.bp_page import BpPage
            self.bp_page = BpPage(self.ctx)
            self._bp_idx = self.stack.addWidget(self.bp_page)
        except Exception as e:
            self.hub.record("启动", "对局视图加载失败", repr(e))

        # 页面之间互相跳用的回调（Ctx 里默认 None，页面侧都做了 callable 兜底）
        self.ctx.open_bp = self._open_bp
        self.ctx.open_game = self._open_game

        self.status = QStatusBar()
        # 不用 QMainWindow.setStatusBar：那是挂在窗口外的独立区域，会把圆角下沿切断
        right.addWidget(self.status)
        self.status.showMessage("就绪  ·  数据目录 " + data_home(), 6000)
        ver = QLabel("版本 %s  |  数据版本 %s" % (VERSION, DATA_VERSION))
        ver.setObjectName("Dim")
        self.status.addPermanentWidget(ver)

        # 右侧这一列装齐了，再和左侧栏并排交给根布局（顺序反了会只剩半个窗口）
        body.addLayout(right, 1)
        root.addLayout(body, 1)

        if self.nav.count():
            self.nav.setCurrentRow(0)

        # 2026-12-18：昵称/头像改了要让侧栏立刻跟上（设置页保存后回调这一条）
        self.ctx.on_profile_changed = self.refresh_brand
        self.refresh_brand()

    def refresh_brand(self) -> None:
        """侧栏的头像与名字：用户选过图片就显示那张图，否则回落到产品图标。

        2026-12-18 改（台账 R198）：桌面端加了头像入口之后，data.avatar 可能是
        用户自己选的 data:image（与网页端同一字段、同一套“不裁切不压缩”口径），
        这时必须显示用户那张；空着、只是 emoji、或网页导过来的是 http 链接
        （本机不联网取图，也不该偷偷请求别人的服务器）才回落到 assets 图标。
        2026-12-18 再改（R199）：本机原图落盘之后，avatarFile 才是「用户那张原图」，
        优先读它（按 96 缩着读，40×40 显示用不着整张大图）；没有文件才回落 dataURL。
        名字仍然跟 data.nickname 走，没填就回落到 APP_NAME。
        """
        av = ""
        rel = ""
        nm = ""
        try:
            av = str(self.ctx.data.get("avatar") or "").strip()
        except Exception:
            av = ""
        try:
            rel = str(self.ctx.data.get("avatarFile") or "").strip()
        except Exception:
            rel = ""
        try:
            nm = str(self.ctx.data.get("nickname") or "").strip()
        except Exception:
            nm = ""

        size = 40
        radius = 10
        pix = QPixmap()
        if rel:
            try:
                pix = AV.pixmap_file(AV.abs_of(rel, self.ctx.store.dir), 96)
            except Exception:
                pix = QPixmap()
        if pix.isNull() and AV.is_image(av):
            try:
                pix = AV.pixmap_of(av)
            except Exception:
                pix = QPixmap()
        if pix.isNull():
            src = _icon_path()
            pix = QPixmap(src) if src else QPixmap()
        if not pix.isNull():
            scaled = pix.scaled(size, size, Qt.KeepAspectRatioByExpanding,
                                Qt.SmoothTransformation)
            # 按扩展比例缩放后多出来的一边取中间那块，头像才不会被拉扁
            cx = max(0, (scaled.width() - size) // 2)
            cy = max(0, (scaled.height() - size) // 2)
            if scaled.width() != size or scaled.height() != size:
                scaled = scaled.copy(cx, cy, size, size)
            canvas = QPixmap(size, size)
            canvas.fill(Qt.transparent)
            painter = QPainter(canvas)
            painter.setRenderHint(QPainter.Antialiasing, True)
            clip = QPainterPath()
            clip.addRoundedRect(0, 0, size, size, radius, radius)
            painter.setClipPath(clip)
            painter.drawPixmap(0, 0, scaled)
            painter.end()
            self.avatar.setText("")      # 上一次可能是 emoji 文本，别让两者叠着
            self.avatar.setPixmap(canvas)
        else:
            # 只有 emoji（或什么都没有）才走文字；data:/http 的开头两个字符不能当头像
            plain = av if av and not av.startswith(("data:", "http")) else "😊"
            self.avatar.setText(plain[:2])

        self.brand.setText(nm or APP_NAME)
        self.brand.setToolTip("设置 → 个人 → 昵称，改这里就会跟着变")

    # ---------- 行为 ----------
    def _index_of(self, nav_name: str) -> int:
        """导航名 → 栈索引；找不到回 -1。注册表顺序就是栈顺序。"""
        for i, (name, _m, _c) in enumerate(PAGE_REGISTRY):
            if name == nav_name:
                return i
        return -1

    def _open_bp(self) -> bool:
        """切到对局视图。导航高亮仍停在「游戏数据」——它是对局视图的入口。

        只在选人阶段被调用（LolPanel.check_bp 里判过阶段），平时用户也能在
        游戏数据页点「查看对局」手动进。
        """
        if self.bp_page is None or self._bp_idx < 0 or self._game_idx < 0:
            return False
        if self.nav.currentRow() != self._game_idx:
            # 先让导航落到游戏数据，保证侧栏高亮和 stack 的行号不打架
            self.nav.setCurrentRow(self._game_idx)
        self.stack.setCurrentIndex(self._bp_idx)
        return True

    def _open_game(self) -> bool:
        """从对局视图切回游戏数据常态页。"""
        if self._game_idx < 0:
            return False
        if self.nav.currentRow() != self._game_idx:
            self.nav.setCurrentRow(self._game_idx)
            return True
        self.stack.setCurrentIndex(self._game_idx)
        page = self.stack.widget(self._game_idx)
        if hasattr(page, "refresh"):
            try:
                page.refresh()
            except Exception:
                pass
        return True

    def _on_nav(self, idx: int) -> None:
        if idx < 0:
            return
        self.refresh_brand()
        self.stack.setCurrentIndex(idx)
        page = self.stack.currentWidget()
        if hasattr(page, "refresh"):
            try:
                page.refresh()
            except Exception as e:
                self.hub.record("报错", "刷新页面失败：" + str(getattr(page, "title", "")), repr(e))

    def toast(self, msg: str) -> None:
        self.status.showMessage(str(msg), 5000)

    def _fit_screen(self) -> None:
        """按屏幕可用区域摆正并居中。

        为什么需要：125% / 150% 缩放屏上，按逻辑像素算的窗口会超出屏幕右边，
        标题栏的关闭按钮直接跑到屏幕外，用户没法关窗口。
        """
        from PySide6.QtGui import QGuiApplication
        sc = self.screen() or QGuiApplication.primaryScreen()
        if sc is None:
            return
        avail = sc.availableGeometry()
        w = min(self.width(), int(avail.width() * 0.92))
        h = min(self.height(), int(avail.height() * 0.92))
        self.resize(max(self.minimumWidth(), w), max(self.minimumHeight(), h))
        self.move(avail.x() + (avail.width() - self.width()) // 2,
                  avail.y() + (avail.height() - self.height()) // 2)

    def showEvent(self, e) -> None:
        """首次显示后摆正位置。

        无框窗口第一次 show 时，位置由 Windows 决定，show 之前调的 move 会被盖掉，
        所以放到事件循环第一帧再 move——这也是为什么不用构造函数里那次调用定位。
        """
        super().showEvent(e)
        if not getattr(self, "_fitted", False):
            self._fitted = True
            QTimer.singleShot(0, self._fit_screen)

    def toggle_max(self) -> None:
        """标题栏双击 / 最大化按钮走的都是这里。"""
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def changeEvent(self, e) -> None:
        """系统 Win+↑ / 拖到屏幕顶端也会改状态，统一在这里同步圆角和阴影。"""
        super().changeEvent(e)
        if e.type() == QEvent.WindowStateChange:
            shell = getattr(self, "shell", None)
            if shell is not None:
                try:
                    shell.set_maximized(self.isMaximized())
                except Exception:
                    pass

    def goto(self, key: str) -> bool:
        """按名字 / 模块名 / 类名跳到某一页。

        —— 2026-12-01 起英雄联盟不再是独立页面，并进「游戏数据」的 MOBA 分类里。
        为了让 --goto=lol、--watch 这类老调用（快捷方式、开机脚本）不失效，
        这里把 lol / lol_page / lolpanel 一律重定向到游戏数据页，并顺手选中英雄联盟。
        """
        k = (key or "").strip().lower()
        if not k:
            return False

        # 2026.12.06：坚持历程并进今日后，老快捷方式的 --goto=journey 一律落到今日
        if k in ("journey", "journey_page", "journeypage", "坚持历程"):
            for i, (name, mod, cls) in enumerate(PAGE_REGISTRY):
                if name == "今日":
                    self.nav.setCurrentRow(i)
                    return True
            return False

        # 2026.12.06：对局视图不再占导航，--goto=对局 / bp 落到游戏数据页的对局视图
        if k in ("对局", "bp", "bp_page", "bppage"):
            return self._open_bp()

        alias = {"lol": "lol", "lol_page": "lol", "lolpage": "lol", "lolpanel": "lol"}
        if k in alias:
            for i, (name, mod, cls) in enumerate(PAGE_REGISTRY):
                if name == "游戏数据":
                    self.nav.setCurrentRow(i)
                    page = self.stack.widget(i)
                    sel = getattr(page, "select_game", None)
                    if callable(sel):
                        try:
                            sel(alias[k])
                        except Exception:
                            pass
                    return True
            return False

        for i, (name, mod, cls) in enumerate(PAGE_REGISTRY):
            if k in (name.lower(), mod.lower(), cls.lower()) or k in mod.lower() or k in cls.lower():
                self.nav.setCurrentRow(i)
                return True
        return False

    def reload_all(self) -> None:
        """数据被整体替换（导入 / 回滚）后，把所有页面重画一遍。"""
        for i in range(self.stack.count()):
            w = self.stack.widget(i)
            if hasattr(w, "refresh"):
                try:
                    w.refresh()
                except Exception as e:
                    self.hub.record("报错", "整页刷新失败", repr(e))

    # ---------- 拖入导入（2026.12.07 加，R151，对齐网页 2.8.10） ----------
    DROP_MAX_BYTES = 5 * 1024 * 1024      # 与网页端同一上限：报告一般只有几十 KB

    @staticmethod
    def _dropped_path(mime) -> str:
        """从拖拽数据里挑出第一个能导的文件；不是 .html/.htm/.json 就当没拖过。"""
        if mime is None or not mime.hasUrls():
            return ""
        for u in mime.urls():
            if not u.isLocalFile():
                continue
            # Qt6 的 toLocalFile() 给的是正斜杠（C:/Users/…），统一成反斜杠，
            # 免得后面显示、比对、日志里同一路径两种写法
            p = os.path.normpath(str(u.toLocalFile()))
            if p.lower().endswith((".html", ".htm", ".json")):
                return p
        return ""

    def dragEnterEvent(self, e) -> None:
        if not self._dropped_path(e.mimeData()):
            e.ignore()
            return
        e.acceptProposedAction()
        self._drop_mask.put_on()

    def dragMoveEvent(self, e) -> None:
        if self._dropped_path(e.mimeData()):
            e.acceptProposedAction()
        else:
            e.ignore()

    def dragLeaveEvent(self, e) -> None:
        self._drop_mask.hide()
        super().dragLeaveEvent(e)

    def dropEvent(self, e) -> None:
        self._drop_mask.hide()
        path = self._dropped_path(e.mimeData())
        if not path:
            e.ignore()
            return
        e.acceptProposedAction()
        self._import_dropped(path)

    def _import_dropped(self, path: str) -> None:
        """拖入后的确认与落库。确认文案、快照、刷新全部走 ctx.apply_import，
        与设置页那颗「导入报告」是同一条路，不另写一份。"""
        name = os.path.basename(path)
        try:
            size = os.path.getsize(path)
        except OSError:
            self.toast("这个文件读不出来，换一个再试")
            return
        if size > self.DROP_MAX_BYTES:
            self.toast("文件偏大（%d KB），报告一般只有几十 KB" % round(size / 1024))
            return
        # 2026.12.16 改（C1-4）：确认与风险说明统一由 ctx.apply_import 的体检弹框来问，
        # 这里不再自己问一遍，免得同一个动作弹两次。
        ok, msg = self.ctx.apply_import(path, parent=self)
        self.toast(msg if ok else "导入失败")
        QMessageBox.information(self, "导入", msg)

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        m = getattr(self, "_drop_mask", None)
        if m is not None and m.isVisible():
            m.setGeometry(self.shell.rect())

    def show_error(self, text: str) -> None:
        self.err_text.setText(text)
        self.err_bar.setVisible(True)
        self.err_bar.setProperty("dark", str(bool(self.config.get("dark"))).lower())
        self._err_timer.start(12000)

    # ---------- 自动更新 ----------
    def auto_check_update(self) -> None:
        """启动后台看一眼有没有新版本。

        三道闸：开关关着、更新源没填、24 小时内查过——任一命中就安静跳过。
        查更新失败什么都不弹（没网、源挂了都不是用户的错），只记进错误日志。
        """
        try:
            if not bool(self.config.get("auto_update_check")):
                return
            url = str(self.config.get("update_url") or "").strip()
            if not url:
                return
            last = float(self.config.get("last_update_check") or 0)
            now = time.time()
            if last and now - last < 24 * 3600:
                return
        except Exception:
            return

        def ok(m):
            try:
                self.config.set("last_update_check", time.time())
            except Exception:
                pass
            if is_newer(m["version"], VERSION):
                self.update_text.setText(
                    "有新版本 v%s 可以装（当前 v%s）。装的时候冉星会自己关掉，重开就是新版。"
                    % (m["version"], VERSION))
                self.update_bar.setVisible(True)
                self.update_bar.setProperty("dark", str(bool(self.config.get("dark"))).lower())

        def fail(err):
            self.hub.record("更新", "自动检查更新失败", str(err))

        run_async(lambda: fetch_manifest(url), ok, fail)

    def goto_settings_update(self) -> None:
        """黄条上的「去更新」：跳到设置页并立刻查一次，让用户看到状态和安装按钮。"""
        if not self.goto("设置"):
            return
        page = self.stack.currentWidget()
        fn = getattr(page, "check_update", None)
        if callable(fn):
            try:
                fn()
            except Exception as e:
                self.hub.record("更新", "手动检查更新失败", repr(e))
        self.update_bar.setVisible(False)

    def apply_theme(self) -> None:
        dark = bool(self.config.get("dark"))
        color = self.config.get("theme_color") or "#6CB4EE"
        self.setStyleSheet(qss(color, dark) + BAR_QSS + win_qss(dark))
        self.err_bar.setProperty("dark", str(dark).lower())
        self.update_bar.setProperty("dark", str(dark).lower())
        # 属性变化后要重新 polish，否则 QSS 里的 [dark="true"] 不生效
        for bar in (self.err_bar, self.update_bar):
            bar.style().unpolish(bar)
            bar.style().polish(bar)

    def closeEvent(self, e: QCloseEvent) -> None:
        try:
            self.config.set("win_w", self.width())
            self.config.set("win_h", self.height())
            self.store.save_now()
        except Exception:
            pass
        super().closeEvent(e)
