# -*- coding: utf-8 -*-
"""坚持历程（时间机器）：挑一天，看那天留下了什么。

只读页——所有写入都在待办 / 打卡 / 心情页完成，这里只负责回看。
2026.12.18 改：取数统一走 core.storage.day_facts（与网页 core/dayfacts.js 对齐），
打卡三态（没点 / 点过未达标 / 达标）在颜色上分开，并显示那天标的情况。
"""
from PySide6.QtWidgets import QLabel, QHBoxLayout, QWidget

from ui.base import BasePage
from ui.widgets import DateField
from ui.pages.todo_page import clear_layout
from core.storage import day_facts, today_str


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
        """卡片布局里第一项是标题，清内容时保留它。

        【2026.12.18 改】补 setParent(None)：deleteLater 要等事件循环空下来才真回收，
        这中间旧行还挂在原位会画出来，换日期时上一版的行会闪一下。先摘父子关系，
        立刻从画面消失，再交给 deleteLater 慢慢回收（与 todo_page.clear_layout 同一套）。
        """
        start = 1 if keep_first and lay.count() else 0
        for i in reversed(range(start, lay.count())):
            item = lay.takeAt(i)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
            elif item.layout() is not None:
                clear_layout(item.layout())

    def render_all(self) -> None:
        day = self._day()
        facts = day_facts(self.ctx.data, day)
        mood = facts["mood"] or {}
        note = facts["note"]

        # 情况（补记 / 请假 / …）直接摆在标题上，不用点开也知道那天为什么空着
        self.head.setText("%s%s%s" % (
            day,
            "（今天）" if facts["isToday"] else "",
            ("　·　情况：" + note) if note else ""))

        # 待办
        self._clear_card(self.todo_lay)
        if not facts["todos"]:
            self.todo_lay.addWidget(self.dim("这一天没有待办"))
        else:
            for t in facts["todos"]:
                mark = "✓" if t.get("done") else "○"
                lab = QLabel("%s  %s   %s" % (mark, t.get("text", ""), t.get("type", "")))
                lab.setWordWrap(True)
                self.todo_lay.addWidget(lab)

        # 打卡：三态在颜色上分开（2026.12.18 与网页端同一套语义）
        #   ok   = 达标        → 主题色 + 实心点
        #   soft = 点过未达标   → 次要色 + 淡色点
        #   none = 没点         → 灰 + 空心点
        self._clear_card(self.habit_lay)
        items = facts["checkins"]
        if not items:
            self.habit_lay.addWidget(self.dim("还没有打卡项"))
        else:
            for h in items:
                self.habit_lay.addWidget(self._habit_row(h))
            sum_lab = QLabel("达标 %d / %d 项　·　点过 %d 项" % (
                facts["hitCount"], len(items), facts["checkedCount"]))
            sum_lab.setObjectName("Dim")
            self.habit_lay.addWidget(sum_lab)

        # 心情
        self._clear_card(self.mood_lay)
        if not (mood.get("emoji") or mood.get("note") or mood.get("word")):
            self.mood_lay.addWidget(self.dim("这一天没记心情"))
        else:
            self.mood_lay.addWidget(QLabel("%s %s" % (mood.get("emoji", ""), mood.get("note", ""))))

    def _habit_row(self, h: dict) -> QWidget:
        """一行打卡：行首一枚状态点 + 文字。

        【2026.12.18 增】桌面原来只靠文字颜色区分三态，跟网页 .jv-cells 的
        「达标实心 / 点过淡点 / 没点空心」对不上。这里补上那枚点：
        用字符 ● / ○，颜色交给 theme 的 #DotOk / #DotSoft / #DotNone，
        主题色和深浅色切了都会跟着走，不在代码里写死颜色。
        """
        st = h["state"]
        row = QWidget()
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        dot = QLabel("●" if st != "none" else "○")
        dot.setObjectName({"ok": "DotOk", "soft": "DotSoft"}.get(st, "DotNone"))
        dot.setFixedWidth(14)
        lay.addWidget(dot)
        tail = "   达标" if st == "ok" else ("   未达标" if st == "soft" else "")
        lab = QLabel("%s %s   %d / %d%s" % (
            h.get("emoji", "•"), h.get("name", ""), h["count"], h["target"], tail))
        lab.setObjectName("Ok" if st == "ok" else ("Soft" if st == "soft" else "Dim"))
        lab.setWordWrap(True)
        lay.addWidget(lab, 1)
        return row

    def refresh(self) -> None:
        self.render_all()
