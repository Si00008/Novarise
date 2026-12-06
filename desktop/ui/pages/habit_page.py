# -*- coding: utf-8 -*-
"""习惯打卡页。

规则与网页版一致：
  · 只有「今天」能加减，历史日期只读（避免改坏历史记录）
  · 每次改动同时写 count / countDate / checkinLog[今天][习惯id]
  · 连续天数：昨天有记录就在原基础上 +1，断了就重置为 1
"""
import datetime
import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QLabel, QComboBox, QHBoxLayout, QProgressBar, QPushButton, QVBoxLayout,
    QDialog,
)

from ui.base import BasePage
from ui.confirm import ConfirmDialog
from ui.pages.todo_page import clear_layout
from ui.widgets import DateField, HabitDialog
from core.storage import habit_count_on, today_str, ALL_CAT


class HabitPage(BasePage):
    title = "习惯打卡"

    def build(self):
        # 2026.12.06 改（台账 R20）：原来这张筛选卡自己有个标题「查看」，
        # 待办页同样的筛选行没有标题，两页一对比就显得多一层。去掉标题，
        # 行内顺序与待办页一致：日期 → 分类 → 右侧说明。
        _, flt = self.card()
        row = QHBoxLayout()
        row.setSpacing(10)
        row.addWidget(QLabel("日期"))
        # 2026.12.02 改（R08 补齐）：与待办页同一个 DateField，双击可整串敲日期
        self.date_edit = DateField()
        self.date_edit.changed.connect(lambda *_: self.render_list())
        row.addWidget(self.date_edit)

        row.addWidget(QLabel("分类"))
        self.cat_box = QComboBox()
        self.cat_box.setMinimumWidth(96)
        self.cat_box.currentTextChanged.connect(lambda *_: self.render_list())
        row.addWidget(self.cat_box)

        row.addStretch(1)
        self.tip = QLabel("")
        self.tip.setObjectName("Dim")
        row.addWidget(self.tip)
        flt.addLayout(row)

        # 标题和列表内容必须分开放：之前直接清空这个布局，会把「打卡项」标题一起删掉，
        # 表现为刷新后卡片标题凭空消失。
        # 2026.12.02 改（R04）：标题行自己拼，右侧挂「新建打卡项」——用 card(title)
        # 的话标题是单独一个 QLabel，加不了同行按钮。
        self.list_frame, _outer = self.card("")
        head = QHBoxLayout()
        head.setSpacing(8)
        head_title = QLabel("打卡项")
        head_title.setObjectName("H2")
        self.head_title = head_title
        head.addWidget(head_title)
        head.addStretch(1)
        self.new_btn = self.ghost_btn("新建打卡项")
        self.new_btn.clicked.connect(self.new_item)
        head.addWidget(self.new_btn)
        _outer.addLayout(head)

        self.list_lay = QVBoxLayout()
        self.list_lay.setSpacing(10)
        _outer.addLayout(self.list_lay)

    # ---------- 数据 ----------
    def _day(self) -> str:
        return self.date_edit.date()

    def _cats(self) -> list:
        cats = self.ctx.data.get("habitCats")
        base = cats if isinstance(cats, list) and cats else ["健康", "学习", "工作", "生活", "成长", "兴趣"]
        return [ALL_CAT] + base

    def _count(self, item: dict) -> int:
        return habit_count_on(item, self._day(), self.ctx.data.get("checkinLog", {}))

    def change(self, item: dict, delta: int) -> None:
        day = self._day()
        today = today_str()
        if day != today:
            self.ctx.toast("历史日期只能看，不能改")
            return

        new = max(0, int(item.get("count", 0)) + delta)
        item["count"] = new
        item["countDate"] = today

        if new > 0 and item.get("lastDate") != today:
            y = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
            item["streak"] = int(item.get("streak", 0)) + 1 if item.get("lastDate") == y else 1
            item["lastDate"] = today

        log = self.ctx.data.setdefault("checkinLog", {})
        if not isinstance(log.get(today), dict):
            log[today] = {}
        log[today][item.get("id")] = new

        self.ctx.mark()
        self.render_list()

    # ---------- 打卡项的新增 / 编辑 / 删除（台账 R04） ----------
    def _cat_names(self) -> list:
        """可选分类，去掉「全部」——「全部」是筛选项，不能写进数据。"""
        return self._cats()[1:]

    def new_item(self) -> None:
        dlg = HabitDialog(self._cat_names(), parent=self)
        if dlg.exec() != QDialog.Accepted:
            return
        v = dlg.value()
        item = {
            "id": "c%d" % int(time.time() * 1000),
            "name": v["name"],
            "emoji": v["emoji"],
            "target": v["target"],
            "count": 0,
            "countDate": today_str(),      # 与网页端 addCheckin() 一致
            "streak": 0,
            "lastDate": "",
            "category": v["category"],
            "planDays": v["planDays"],
        }
        self.ctx.data.setdefault("checkins", []).append(item)
        self.ctx.mark()
        self.refresh()
        self.ctx.toast("已新建「%s」" % v["name"])

    def edit_item(self, item: dict) -> None:
        dlg = HabitDialog(self._cat_names(), item, parent=self)
        if dlg.exec() != QDialog.Accepted:
            return
        v = dlg.value()
        # 只覆盖定义类字段，count / streak / lastDate 原样保留
        item.update(v)
        self.ctx.mark()
        self.refresh()
        self.ctx.toast("已保存「%s」" % v["name"])

    def delete_item(self, item: dict) -> None:
        name = str(item.get("name") or "")
        # 2026.12.02 改（台账 R39）：原来是 QMessageBox 的系统框，跟待办那边
        # 的自绘卡片两个样子；换成同一张卡片，句式也统一成「确定删除…吗？」。
        ok = ConfirmDialog.ask(
            self, "删除打卡",
            ("确定删除这项打卡吗？\n「%s」\n它在这份数据里的历史打卡记录也会一起清掉。"
             % name) if name else "确定删除这项打卡吗？", "删除")
        if not ok:
            return
        hid = item.get("id")
        data = self.ctx.data
        data["checkins"] = [c for c in (data.get("checkins") or []) if c is not item]
        log = data.get("checkinLog")
        if isinstance(log, dict) and hid:
            for node in log.values():
                if isinstance(node, dict):
                    node.pop(hid, None)
        self.ctx.mark()
        self.refresh()
        self.ctx.toast("已删除「%s」" % name)

    # ---------- 渲染 ----------
    def _step_btn(self, text: str) -> QPushButton:
        """加减一：原来是无边框灰字，贴在进度条尾巴上像说明文字。
        R20 要求加描边，做成跟日期框同一档的方按钮，一眼能看出是能点的。"""
        b = QPushButton(text)
        b.setObjectName("Plus")
        b.setCursor(Qt.PointingHandCursor)
        b.setFixedSize(34, 26)
        return b

    def render_list(self) -> None:
        clear_layout(self.list_lay)

        day = self._day()
        is_today = day == today_str()
        self.tip.setText("今天，可以打卡" if is_today else "历史日期，只读")

        cat = self.cat_box.currentText() or ALL_CAT
        # 【R04 改】网页端写的是 category，桌面原来读 cat，两边各写一份、互相看不见；
        # 现在统一读 category，老数据由 migrate_data 迁过来。
        items = [c for c in self.ctx.data.get("checkins", [])
                 if cat == ALL_CAT or (c.get("category") or "生活") == cat]

        done = 0
        for it in items:
            count = self._count(it)
            target = max(1, int(it.get("target", 1) or 1))
            if count >= target:
                done += 1

            row = QHBoxLayout()
            row.setSpacing(10)

            name = QLabel("%s  %s" % (it.get("emoji", "•"), it.get("name", "")))
            name.setMinimumWidth(110)
            row.addWidget(name)

            bar = QProgressBar()
            bar.setRange(0, target)
            bar.setValue(min(count, target))
            bar.setTextVisible(False)
            bar.setFixedHeight(10)
            row.addWidget(bar, 1)

            num = QLabel("%d / %d" % (count, target))
            num.setObjectName("Muted")
            num.setMinimumWidth(56)
            num.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            row.addWidget(num)

            streak = QLabel("连续 %d 天" % int(it.get("streak", 0) or 0))
            streak.setObjectName("Dim")
            streak.setMinimumWidth(66)
            row.addWidget(streak)

            if is_today:
                minus = self._step_btn("−1")
                minus.clicked.connect(lambda *_, x=it: self.change(x, -1))
                row.addWidget(minus)
                plus = self._step_btn("+1")
                plus.clicked.connect(lambda *_, x=it: self.change(x, +1))
                row.addWidget(plus)

            # 编辑 / 删除改的是「定义」，任何日期都该能改；打卡数才受今天限制
            edit = self.ghost_btn("编辑")
            edit.clicked.connect(lambda *_, x=it: self.edit_item(x))
            row.addWidget(edit)
            dele = self.ghost_btn("删除")
            dele.clicked.connect(lambda *_, x=it: self.delete_item(x))
            row.addWidget(dele)

            self.list_lay.addLayout(row)

        if not items:
            self.list_lay.addWidget(self.muted("这个分类下还没有打卡项"))

        summary = QLabel("已达标 %d / %d 项" % (done, len(items)))
        summary.setObjectName("Muted")
        self.list_lay.addWidget(summary)

    def refresh(self) -> None:
        cats = self._cats()
        if [self.cat_box.itemText(i) for i in range(self.cat_box.count())] != cats:
            cur = self.cat_box.currentText()
            self.cat_box.clear()
            self.cat_box.addItems(cats)
            self.cat_box.setCurrentText(cur if cur in cats else ALL_CAT)
        self.render_list()
