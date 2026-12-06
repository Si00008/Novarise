# -*- coding: utf-8 -*-
"""游戏数据页：先选分类，再选具体游戏。

为什么要分两层：游戏会越来越多（MOBA / 音游 / 沙盒 / RPG / 塔防），
一上来就把十几个游戏平铺在下拉里，找起来费劲；分类是稳定的，游戏是会长出来的。

数据源分三种，页面上只认这三种：
  lcu  —— 本机客户端接口（英雄联盟就是它），不走后端、不要凭证
  api  —— 后端 /api/get_game_data（舞萌 / 舞立方）
  todo —— 已排期、还没接入，按钮直接禁用，绝不假装能拉

英雄联盟原来是导航里的独立一页，2026-12-01 起并进这里当 MOBA 的内容面板，
导航里不再单列——这是用户明确要求的「不要放在外面」。
"""
import json

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QLabel, QComboBox, QHBoxLayout, QVBoxLayout, QWidget,
    QTableWidget, QTableWidgetItem, QHeaderView,
)

from ui.base import BasePage
from ui.pages.todo_page import clear_layout
from ui.pages.lol_page import LolPanel
from core.api import GAME_LABELS, fetch_game
from ui.async_task import run_async

# 分类顺序就是界面上的顺序，新分类加在这里即可
CATEGORY_ORDER = ["MOBA", "音游", "沙盒", "RPG", "塔防"]

# (游戏 id, 显示名, 数据源, 说明)
#   lcu  = 读本机客户端，不需要 token
#   api  = 走后端 /api/get_game_data
#   todo = 已排期未接入
CATALOG = {
    "MOBA": [
        ("lol", "英雄联盟（国服）", "lcu", "读本机客户端，不需要 Token"),
    ],
    "音游": [
        ("maimai", "舞萌 DX", "api", "需要舞萌 Token"),
        ("dancecube", "舞立方", "api", "需要 Token + UserID"),
    ],
    "沙盒": [
        ("minecraft", "我的世界", "todo", "已排期，尚未接入"),
    ],
    "RPG": [
        ("genshin", "原神", "todo", "已排期，尚未接入"),
        ("endfield", "终末地", "todo", "已排期，尚未接入"),
    ],
    "塔防": [
        ("arknights", "明日方舟", "todo", "已排期，尚未接入"),
    ],
}


class GamePage(BasePage):
    title = "游戏数据"

    def build(self):
        # ---- 两级选择 ----
        _, top = self.card("选择游戏")
        row = QHBoxLayout()
        row.setSpacing(8)

        self.cat_box = QComboBox()
        self.cat_box.setMinimumWidth(96)
        for c in CATEGORY_ORDER:
            self.cat_box.addItem(c, c)
        row.addWidget(self.cat_box)

        self.game_box = QComboBox()
        self.game_box.setMinimumWidth(170)
        row.addWidget(self.game_box)

        self.pull = self.primary_btn("拉取数据")
        self.pull.clicked.connect(self.fetch)
        row.addWidget(self.pull)

        # 2026.12.06（台账 A97）：对局视图不再是独立导航页，出口放这里，
        # 只在英雄联盟（lcu）时出现——音游那些没有「对局」可看。
        self.bp_btn = self.ghost_btn("查看对局 ›")
        self.bp_btn.clicked.connect(self.open_bp)
        self.bp_btn.setVisible(False)
        row.addWidget(self.bp_btn)

        row.addStretch(1)
        self.state = QLabel("")
        self.state.setObjectName("Muted")
        row.addWidget(self.state)
        top.addLayout(row)

        self.note = self.dim("")
        top.addWidget(self.note)

        # ---- 内容区：LOL 面板 / 通用结果，按数据源显隐 ----
        # 这里不用 QStackedWidget：栈的高度取所有页的最大值，切到音游时会顶出一大片空白。
        # 用 show/hide 切换，隐藏的控件不占高度。
        self.content = QWidget()
        cl = QVBoxLayout(self.content)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(8)
        self.body.addWidget(self.content)
        self._src = ""

        self.lol_panel = LolPanel(self.ctx)
        cl.addWidget(self.lol_panel)

        self.api_page = QWidget()
        api_lay = QVBoxLayout(self.api_page)
        api_lay.setContentsMargins(0, 0, 0, 0)
        api_lay.setSpacing(8)
        _, self.result_lay = self._card_into(api_lay, "结果")
        # 卡片内分两层：text_lay 只装会变的文字（清空只清它），表格常驻。
        # 2026-12-01 修：表格原来直接 addWidget 进 result_lay，每次刷新都被
        # clear_layout 里的 deleteLater 删掉，下一帧再 setVisible / setRowCount
        # 就抛 libshiboken: Internal C++ object (QTableWidget) already deleted。
        self.text_lay = QVBoxLayout()
        self.text_lay.setContentsMargins(0, 0, 0, 0)
        self.text_lay.setSpacing(6)
        self.result_lay.addLayout(self.text_lay)

        self.raw = self.muted("")
        self.text_lay.addWidget(self.raw)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["项目", "值", "备注"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setMinimumHeight(240)
        self.table.setVisible(False)
        self.result_lay.addWidget(self.table)
        api_lay.addStretch(1)
        cl.addWidget(self.api_page)
        self.api_page.setVisible(False)

        self.cat_box.currentIndexChanged.connect(self._on_cat)
        self.game_box.currentIndexChanged.connect(self._on_game)
        self._on_cat(0)

    def _card_into(self, lay, title=""):
        """往指定布局里加一张卡片（默认 card() 只往 self.body 里塞）。"""
        from PySide6.QtWidgets import QFrame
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

    # ---------- 选择联动 ----------
    def _on_cat(self, _idx):
        cat = self.cat_box.currentData()
        self.game_box.blockSignals(True)
        self.game_box.clear()
        for gid, name, src, note in CATALOG.get(cat, []):
            self.game_box.addItem(name, (gid, src, note))
        self.game_box.blockSignals(False)
        if self.game_box.count():
            self._on_game(0)

    def _on_game(self, _idx):
        data = self.game_box.currentData()
        if not data:
            return
        gid, src, note = data
        self.note.setText(note)
        self.state.setText("")
        self._src = src

        if src == "lcu":
            self.api_page.setVisible(False)
            self.lol_panel.setVisible(True)
            self.bp_btn.setVisible(True)
            self.pull.setText("重新读取")
            self.pull.setEnabled(True)
            self.lol_panel.refresh()
            return

        self.bp_btn.setVisible(False)
        self.lol_panel.setVisible(False)
        self.api_page.setVisible(True)
        if src == "todo":
            self.pull.setText("暂未接入")
            self.pull.setEnabled(False)
            clear_layout(self.text_lay)
            self.raw = self.muted("%s 还没做，排在后面。" % self.game_box.currentText())
            self.text_lay.addWidget(self.raw)
            self.table.setVisible(False)
            return

        self.pull.setText("拉取数据")
        self.pull.setEnabled(True)

    # ---------- 取数 ----------
    def open_bp(self):
        """进对局视图。回调由主窗口注入；没注入就什么都不做。"""
        fn = getattr(self.ctx, "open_bp", None)
        if callable(fn):
            try:
                fn()
            except Exception:
                pass

    def fetch(self):
        data = self.game_box.currentData()
        if not data:
            return
        gid, src, _note = data
        if src == "lcu":
            # 手动点「重新读取」：先补一次全量，同时问一次阶段——
            # 客户端在跑且已经进选人，就自动切到对局视图（A97 的要求：
            # 只有手动检测才自动跳，后台轮询不许抢用户视线）。
            self.lol_panel.load()
            self.lol_panel.check_bp()
            return
        if src != "api":
            return

        base = self.ctx.config.get("api_base")
        token = self.ctx.config.get("maimai_token") if gid == "maimai" else self.ctx.config.get("dc_token")
        uid = self.ctx.config.get("dc_user_id")

        self.state.setText("正在拉取 %s …" % GAME_LABELS.get(gid, gid))
        run_async(lambda: fetch_game(base, gid, token=token, user_id=uid),
                  self.on_ok, self.on_fail)

    def on_fail(self, err: str):
        self.state.setText("失败")
        clear_layout(self.text_lay)
        self.table.setVisible(False)
        self.raw = self.muted("没拉到数据：\n" + err)
        self.text_lay.addWidget(self.raw)

    def on_ok(self, data):
        self.state.setText("已获取")
        clear_layout(self.text_lay)
        self.table.setVisible(True)
        self.table.setRowCount(0)

        if not isinstance(data, dict):
            self._show_raw(data)
            return

        def add(k, v, note=""):
            r = self.table.rowCount()
            self.table.insertRow(r)
            self.table.setItem(r, 0, QTableWidgetItem(str(k)))
            self.table.setItem(r, 1, QTableWidgetItem(str(v)))
            self.table.setItem(r, 2, QTableWidgetItem(str(note)))

        if data.get("label"):
            add("数据源", data.get("label"))
        player = data.get("player")
        if isinstance(player, dict):
            for k, v in player.items():
                add("玩家 · " + str(k), v)
        elif player:
            add("玩家", player)

        stats = data.get("stats")
        if isinstance(stats, list):
            for s in stats:
                if isinstance(s, dict):
                    add(s.get("label") or s.get("name") or "统计", s.get("value"), "")
        elif isinstance(stats, dict):
            for k, v in stats.items():
                add("统计 · " + str(k), v)

        matches = data.get("matches")
        if isinstance(matches, list):
            add("战绩条数", len(matches), "明细见下")
            for i, m in enumerate(matches[:15], 1):
                if isinstance(m, dict):
                    title = m.get("title") or m.get("song") or m.get("name") or ("第 %d 条" % i)
                    add("战绩 %d" % i, title, m.get("sub") or m.get("score") or "")
                else:
                    add("战绩 %d" % i, m)

        if data.get("tip"):
            add("提示", data.get("tip"))

        if self.table.rowCount() == 0:
            self._show_raw(data)

    def _show_raw(self, data):
        text = json.dumps(data, ensure_ascii=False, indent=2) if isinstance(data, (dict, list)) else str(data)
        clear_layout(self.text_lay)
        self.table.setVisible(False)
        self.raw = self.muted(text[:4000])
        self.raw.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.text_lay.addWidget(self.raw)

    # ---------- 对外 ----------
    def select_game(self, gid: str) -> bool:
        """按游戏 id 选中（--goto=lol 走这里）。找不到返回 False。"""
        for ci, cat in enumerate(CATEGORY_ORDER):
            for gi, (g, _n, _s, _note) in enumerate(CATALOG.get(cat, [])):
                if g == gid:
                    self.cat_box.setCurrentIndex(ci)
                    self.game_box.setCurrentIndex(gi)
                    return True
        return False

    def refresh(self):
        # 只有停在 LOL 上才需要主动探一次；其它数据源由用户点按钮
        if self._src == "lcu":
            self.lol_panel.refresh()
