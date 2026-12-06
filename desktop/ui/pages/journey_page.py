# -*- coding: utf-8 -*-
"""坚持历程（时间机器）：挑一天，看那天留下了什么。

只读页——所有写入都在待办 / 打卡 / 心情页完成，这里只负责回看。
"""
from PySide6.QtWidgets import QLabel, QHBoxLayout

from ui.base import BasePage
from ui.widgets import DateField
from ui.pages.todo_page import clear_layout
from core.storage import habit_count_on, today_str


class JourneyPage(BasePage):
    title = "坚持历程"

    def build(self):
        _, top = self.card("选择日期")
        row = QHBoxLayout()
        row.setSpacing(10)
        row.addWidget(QLabel("查看"))
        # 2026.12.02 改（R08 补齐）：与待办页同一个 DateField，双击可整串敲日期
        self.date_edit = DateField()
        self.date_edit.changed.connect(lambda *_: self.render_all())
        row.addWidget(self.date_edit)
        row.addStretch(1)
        self.head = QLabel("")
        self.head.setObjectName("Muted")
        row.addWidget(self.head)
        top.addLayout(row)

        _, self.todo_card = self.card("当天待办")
        self.todo_lay = self.todo_card.layout()

        _, self.habit_card = self.card("当天打卡")
        self.habit_lay = self.habit_card.layout()

        _, self.mood_card = self.card("当天心情")
        self.mood_lay = self.mood_card.layout()

    def _day(self) -> str:
        return self.date_edit.date()

    def _clear_card(self, lay, keep_first=True) -> None:
        """卡片布局里第一项是标题，清内容时保留它。"""
        start = 1 if keep_first and lay.count() else 0
        for i in reversed(range(start, lay.count())):
            item = lay.takeAt(i)
            w = item.widget()
            if w is not None:
                w.deleteLater()
            elif item.layout() is not None:
                clear_layout(item.layout())

    def render_all(self) -> None:
        day = self._day()
        d = self.ctx.data

        todos = [t for t in d.get("todos", []) if t.get("date") == day]
        done = sum(1 for t in todos if t.get("done"))
        mood = (d.get("mood") or {}).get(day) or {}
        habits = d.get("checkins", [])
        log = d.get("checkinLog", {})
        hit = sum(1 for h in habits
                  if habit_count_on(h, day, log) >= max(1, int(h.get("target", 1) or 1)))

        self.head.setText("%s%s" % (day, "（今天）" if day == today_str() else ""))

        # 待办
        self._clear_card(self.todo_lay)
        if not todos:
            self.todo_lay.addWidget(self.dim("这一天没有待办"))
        else:
            for t in todos:
                mark = "✓" if t.get("done") else "○"
                lab = QLabel("%s  %s   %s" % (mark, t.get("text", ""), t.get("type", "")))
                lab.setWordWrap(True)
                self.todo_lay.addWidget(lab)

        # 打卡
        self._clear_card(self.habit_lay)
        if not habits:
            self.habit_lay.addWidget(self.dim("还没有打卡项"))
        else:
            for h in habits:
                c = habit_count_on(h, day, log)
                tgt = max(1, int(h.get("target", 1) or 1))
                lab = QLabel("%s %s   %d / %d%s" % (h.get("emoji", "•"), h.get("name", ""), c, tgt,
                                                    "   达标" if c >= tgt else ""))
                self.habit_lay.addWidget(lab)
            sum_lab = QLabel("达标 %d / %d 项" % (hit, len(habits)))
            sum_lab.setObjectName("Dim")
            self.habit_lay.addWidget(sum_lab)

        # 心情
        self._clear_card(self.mood_lay)
        if not (mood.get("emoji") or mood.get("note")):
            self.mood_lay.addWidget(self.dim("这一天没记心情"))
        else:
            self.mood_lay.addWidget(QLabel("%s %s" % (mood.get("emoji", ""), mood.get("note", ""))))

    def refresh(self) -> None:
        self.render_all()
