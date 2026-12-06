# -*- coding: utf-8 -*-
"""待办页。

与网页版行为对齐：
  · 按日期筛选，也可切「全部」
  · 添加时落到当前筛选的那一天
  · 勾选即完成，删除即移除
  · 清空已完成（只清当前筛出来的，避免误删）

2026.12.06 改（台账 R19/R24）：一条待办原来只是一行「勾选框 + 日期 + 删除」，
标题和元信息挤在同一条水平线上，长标题一多就糊成一片。现在每条是一张卡片：
第一层是标题（勾选框就是标题本身），第二层是类型与日期，逾期的标红。
「清空已完成」原来是无边框的灰字，混在统计行里看不见，改成带描边的常规按钮。
"""
import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QLineEdit, QComboBox, QCheckBox, QFrame, QLabel, QHBoxLayout, QPushButton, QVBoxLayout,
)

from ui.base import BasePage
from ui.confirm import ConfirmDialog
from ui.widgets import DateField
from core.storage import today_str


def clear_layout(lay) -> None:
    """清空一个布局里的所有控件。重绘列表前必须调，否则会叠罗汉。

    2026.12.06 补 setParent(None)：deleteLater 要等事件循环空下来才真正回收，
    这中间控件还挂在原位、还是会画出来。实测切页/改日期时，上一版的行会在
    列表顶上闪一下（比如打卡页左上角冒出个「+1」）。先摘掉父子关系，
    控件立刻从画面消失，再交给 deleteLater 慢慢回收。
    """
    while lay.count():
        item = lay.takeAt(0)
        w = item.widget()
        if w is not None:
            w.setParent(None)
            w.deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())


class TodoPage(BasePage):
    title = "待办事项"

    def build(self):
        d = self.ctx.data

        # ---- 添加行 ----
        _, add_lay = self.card()
        add_row = QHBoxLayout()
        add_row.setSpacing(8)
        self.inp = QLineEdit()
        self.inp.setPlaceholderText("添加新待办…")
        self.inp.returnPressed.connect(self.add_todo)
        add_row.addWidget(self.inp, 1)

        self.type_box = QComboBox()
        self.type_box.setMinimumWidth(92)
        self.type_box.addItems(self._cats())
        add_row.addWidget(self.type_box)

        btn = self.primary_btn("添加")
        btn.clicked.connect(self.add_todo)
        add_row.addWidget(btn)
        add_lay.addLayout(add_row)

        # ---- 筛选行 ----
        # 2026.12.02 改（R08）：搜索挪到最左、日期靠右，每个框前面补标题
        _, flt_lay = self.card()
        flt_row = QHBoxLayout()
        flt_row.setSpacing(10)

        flt_row.addWidget(QLabel("搜索"))
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索待办…")
        self.search.setMaximumWidth(200)
        self.search.textChanged.connect(lambda *_: self.render_list())
        flt_row.addWidget(self.search)

        flt_row.addStretch(1)

        flt_row.addWidget(QLabel("日期"))
        self.date_edit = DateField()
        self.date_edit.changed.connect(lambda *_: self.render_list())
        flt_row.addWidget(self.date_edit)

        self.all_check = QCheckBox("全部待办")
        self.all_check.stateChanged.connect(lambda *_: self.render_list())
        flt_row.addWidget(self.all_check)

        self.only_undone = QCheckBox("只看未完成")
        self.only_undone.stateChanged.connect(lambda *_: self.render_list())
        flt_row.addWidget(self.only_undone)

        flt_lay.addLayout(flt_row)

        # ---- 统计 + 清空 ----
        _, stat_lay = self.card()
        stat_row = QHBoxLayout()
        self.stat_label = QLabel("")
        self.stat_label.setObjectName("Muted")
        stat_row.addWidget(self.stat_label, 1)
        clear_btn = QPushButton("清空已完成")
        clear_btn.setCursor(Qt.PointingHandCursor)
        clear_btn.clicked.connect(self.clear_done)
        stat_row.addWidget(clear_btn)
        stat_lay.addLayout(stat_row)

        # ---- 列表 ----
        self.list_frame, self.list_lay = self.card()
        self.list_lay.setSpacing(6)

    # ---------- 数据 ----------
    def _cats(self) -> list:
        cats = self.ctx.data.get("todoCats")
        return cats if isinstance(cats, list) and cats else ["工作", "生活", "学习", "效率", "项目", "其他"]

    def _current_date(self) -> str:
        return self.date_edit.date()

    def _visible(self) -> list:
        todos = self.ctx.data.get("todos", [])
        if not self.all_check.isChecked():
            ds = self._current_date()
            todos = [t for t in todos if t.get("date") == ds]
        if self.only_undone.isChecked():
            todos = [t for t in todos if not t.get("done")]
        kw = self.search.text().strip()
        if kw:
            todos = [t for t in todos if kw in str(t.get("text", ""))]
        return todos

    def add_todo(self) -> None:
        text = self.inp.text().strip()
        if not text:
            self.ctx.toast("先写点什么")
            return
        self.ctx.data.setdefault("todos", []).append({
            "id": "t" + str(int(time.time() * 1000)),
            "text": text,
            "done": False,
            "date": self._current_date(),
            "type": self.type_box.currentText(),
        })
        self.inp.clear()
        self.ctx.mark()
        self.render_list()
        self.ctx.toast("已添加")

    def clear_done(self) -> None:
        todo_list = self.ctx.data.get("todos", [])
        vis = self._visible()
        done_ids = {t.get("id") for t in vis if t.get("done")}
        if not done_ids:
            self.ctx.toast("当前没有已完成的")
            return
        # 2026.12.02 加确认（台账 R38）：原来点一下就直接删，清的是当前筛选出来
        # 的那几条，删完没法撤销，一次误点就没了。文案按统一句式「确定删除…吗？」，
        # 顺手把条数写进正文，让用户知道要删几条而不是只看到两个按钮。
        ok = ConfirmDialog.ask(
            self, "清除已完成",
            "确定删除这批待办吗？\n这 %d 条已完成的会一起清掉，且不可恢复。"
            % len(done_ids), "删除")
        if not ok:
            return
        self.ctx.data["todos"] = [t for t in todo_list if t.get("id") not in done_ids]
        self.ctx.mark()
        self.render_list()
        self.ctx.toast("已清空 %d 条已完成" % len(done_ids))

    def _toggle(self, todo: dict, checked: bool) -> None:
        todo["done"] = bool(checked)
        self.ctx.mark()
        self.stat_label.setText(self._stat_text())

    def _delete(self, todo: dict) -> None:
        # 2026.12.02 加确认（台账 R39）：跟「清空已完成」同一张卡片、同一句式。
        # 单条删除原来点一下就没了，删除按钮还紧挨着勾选框，手滑就丢一条。
        text = str(todo.get("text") or "").strip()
        if len(text) > 30:
            text = text[:30] + "…"
        ok = ConfirmDialog.ask(
            self, "删除待办",
            ("确定删除这条待办吗？\n「%s」" % text) if text else "确定删除这条待办吗？",
            "删除")
        if not ok:
            return
        self.ctx.data["todos"] = [t for t in self.ctx.data.get("todos", [])
                                  if t.get("id") != todo.get("id")]
        self.ctx.mark()
        self.render_list()

    def _stat_text(self) -> str:
        vis = self._visible()
        done = sum(1 for t in vis if t.get("done"))
        total = len(vis)
        pct = int(round(done * 100 / total)) if total else 0
        return "当前 %d 条 · 已完成 %d 条（%d%%）" % (total, done, pct)

    def render_list(self) -> None:
        clear_layout(self.list_lay)
        vis = self._visible()

        if not vis:
            empty = QLabel("这一天没有待办，享受轻松时光")
            empty.setObjectName("Dim")
            self.list_lay.addWidget(empty)
        else:
            # 未完成在前，完成在后
            vis = sorted(vis, key=lambda t: (1 if t.get("done") else 0, str(t.get("date", "")))
                         )
            for t in vis:
                self.list_lay.addWidget(self._item_card(t))

        self.stat_label.setText(self._stat_text())

    def _item_card(self, t: dict) -> QFrame:
        """一条待办一张卡：第一层标题（勾选框即标题），第二层类型、日期、删除。"""
        done = bool(t.get("done"))
        frame = QFrame()
        frame.setObjectName("TodoCard")
        frame.setProperty("done", "true" if done else "false")
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(11, 7, 7, 7)
        lay.setSpacing(1)

        top = QHBoxLayout()
        top.setSpacing(6)
        cb = QCheckBox(str(t.get("text", "")))
        cb.setChecked(done)
        cb.setCursor(Qt.PointingHandCursor)
        if done:
            cb.setStyleSheet("color: #9CA3AF; text-decoration: line-through;")
        cb.stateChanged.connect(lambda state, tt=t: self._toggle(tt, state == Qt.Checked))
        top.addWidget(cb, 1)

        dele = self.ghost_btn("删除")
        dele.clicked.connect(lambda *_, tt=t: self._delete(tt))
        top.addWidget(dele)
        lay.addLayout(top)

        day = str(t.get("date", "") or "")
        met = []
        if str(t.get("type") or "").strip():
            met.append(str(t.get("type")))
        if day:
            met.append(day)
        meta = QLabel(" · ".join(met) or "—")
        meta.setObjectName("Dim")
        overdue = bool(day) and not done and day < today_str()
        if overdue:
            meta.setText((" · ".join(met) or "—") + "  ·  已逾期")
            meta.setStyleSheet("color: #C0453E; font-size: 12px;")
        # 与勾选框文字对齐：勾选框 15px 宽 + 6px 间距
        lay.setContentsMargins(11, 7, 7, 7)
        meta.setContentsMargins(21, 0, 0, 0)
        lay.addWidget(meta)
        return frame

    def refresh(self) -> None:
        # 分类可能在设置页被改过
        cats = self._cats()
        if [self.type_box.itemText(i) for i in range(self.type_box.count())] != cats:
            cur = self.type_box.currentText()
            self.type_box.clear()
            self.type_box.addItems(cats)
            if cur in cats:
                self.type_box.setCurrentText(cur)
        self.render_list()
