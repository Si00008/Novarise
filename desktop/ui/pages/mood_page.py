# -*- coding: utf-8 -*-
"""心情页。

数据形状与网页版一致：
    data['mood']['YYYY-MM-DD'] = {'word': '开心', 'valence': '好',
                                  'arousal': '中', 'intensity': 2,
                                  'emoji': '🙂', 'note': '...'}

2026.12.02 改（台账 R09 / R10 / R17）：
  · 「今天的心情」改名「今日心情」；页面上改成「品」字：上今日心情、左下历史记录、右下留空
  · 历史记录从一行一条改成卡片；选词代替表情包，词表见 core/mood_words.py（与网页端同一套）
  · 一排 7 个常用词 + 「对不上就自己写一句」，图标不再被 42×42 按钮裁掉

2026.12.08 改（台账 R166）：
  · 右下原来的空白位改成「月历」：整月 42 格，格子里除了日号还标节日 / 节气
  · 节日 / 节气数据在 core/data/calendar_cn.json，与网页版 calendar_cn.js 同一份生成结果
"""
import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QLabel, QPushButton, QTextEdit, QHBoxLayout, QVBoxLayout, QGridLayout,
    QFrame, QButtonGroup, QLineEdit,
)

from ui.base import BasePage
from ui.pages.todo_page import clear_layout
from ui.widgets import HelpPop
from core.storage import today_str
from core import cal_cn as CC
from core import mood_words as MW


class MoodPage(BasePage):
    title = "心情记录"

    def build(self):
        # 品字形：两列网格，第一行跨两列，第二行左边历史、右边留白
        grid = QGridLayout()
        grid.setSpacing(12)
        grid.setColumnStretch(0, 2)
        grid.setColumnStretch(1, 1)
        self.body.addLayout(grid)

        today_card, t_lay = self._card("今日心情", with_help=True)
        grid.addWidget(today_card, 0, 0, 1, 2)

        # ---- 一排 7 个常用词（2026.12.02 改 R17：原来是九宫格 27 词，选起来太慢）----
        words_grid = QGridLayout()
        words_grid.setHorizontalSpacing(8)
        words_grid.setVerticalSpacing(8)
        self.word_group = QButtonGroup(self)
        self.word_group.setExclusive(True)
        self.word_btns = {}
        for i, p in enumerate(MW.PICK_WORDS):
            words_grid.setColumnStretch(i, 1)
            b = QPushButton("%s %s" % (p["emoji"], p["word"]))
            b.setObjectName("MoodWord")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setMinimumWidth(0)
            b.setToolTip("%s（%s · %s唤醒）" % (p["word"], p["valence"], p["arousal"]))
            b.clicked.connect(lambda *_, x=p["word"]: self.pick(x))
            self.word_group.addButton(b)
            self.word_btns[p["word"]] = b
            words_grid.addWidget(b, 0, i)
        t_lay.addLayout(words_grid)

        # ---- 对不上就自己写一句（2026.12.02 新增 R17）----
        custom = QHBoxLayout()
        custom.setSpacing(8)
        self.custom_edit = QLineEdit()
        self.custom_edit.setPlaceholderText(MW.CUSTOM_HINT)
        self.custom_edit.setMaxLength(MW.CUSTOM_MAX)
        self.custom_edit.returnPressed.connect(self.pick_custom)
        custom.addWidget(self.custom_edit, 1)
        self.custom_btn = self.ghost_btn("记下")
        self.custom_btn.clicked.connect(self.pick_custom)
        custom.addWidget(self.custom_btn)
        t_lay.addLayout(custom)

        self.note = QTextEdit()
        self.note.setPlaceholderText("今天发生了什么，一句话就够…")
        self.note.setFixedHeight(74)
        self.note.textChanged.connect(self._on_note)
        t_lay.addWidget(self.note)

        self.pick_label = QLabel("")
        self.pick_label.setObjectName("Dim")
        t_lay.addWidget(self.pick_label)

        # ---- 历史记录（左下） ----
        hist_card, h_lay = self._card("历史记录")
        grid.addWidget(hist_card, 1, 0)
        self.hist_grid = QGridLayout()
        self.hist_grid.setHorizontalSpacing(8)
        self.hist_grid.setVerticalSpacing(8)
        self.hist_grid.setColumnStretch(0, 1)
        self.hist_grid.setColumnStretch(1, 1)
        h_lay.addLayout(self.hist_grid)
        h_lay.addStretch(1)      # 月历把这一行撑高后，历史卡的内容要贴顶，不能浮到中间

        # 右下：月历（2026.12.08 新增 R166）——原来这里是空白占位，现在摆整月
        cal_card, cal_lay = self._card("")
        grid.addWidget(cal_card, 1, 1)
        self._build_cal(cal_lay)

        note = self.dim(MW.SCIENCE_NOTE)
        self.body.addWidget(note)

    def _card(self, title: str = "", with_help: bool = False):
        """和 BasePage.card 一样，但只返回卡片本身、不往 body 里塞。

        品字形是网格布局，卡片得由调用方摆进 QGridLayout，不能直接落到 body。
        with_help=True 时标题行右侧挂一个「!」（HelpPop），点/悬停 0.5s 看模型对照。
        """
        frame = QFrame()
        frame.setObjectName("Card")
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(14, 12, 14, 14)
        lay.setSpacing(8)
        if title:
            if with_help:
                head = QHBoxLayout()
                head.setSpacing(6)
                t = QLabel(title)
                t.setObjectName("H2")
                head.addWidget(t)
                head.addStretch(1)
                self.help_pop = HelpPop(frame, title="心理学模型说明")
                head.addWidget(self.help_pop, 0, Qt.AlignTop)
                lay.addLayout(head)
            else:
                t = QLabel(title)
                t.setObjectName("H2")
                lay.addWidget(t)
        return frame, lay

    # ---------- 月历（2026.12.08 新增 R166） ----------
    WEEK_CN = ["日", "一", "二", "三", "四", "五", "六"]   # 周日打头，与网页月历同一口径

    def _build_cal(self, lay) -> None:
        """搭月历骨架：标题行 + 「‹ 2026年12月 ›」+ 星期行 + 42 格。

        「本月」按钮用来从翻远了的月份回来。格子只读，格子里三样东西：
        日号（右上角贴当天心情 emoji）+ 节日 / 节气名（节日用主色加粗，节气用弱色）。
        """
        head = QHBoxLayout()
        head.setSpacing(6)
        t = QLabel("月历")
        t.setObjectName("H2")
        head.addWidget(t)
        head.addStretch(1)
        self.cal_back = self.ghost_btn("本月")
        self.cal_back.setFixedHeight(24)
        self.cal_back.setToolTip("回到本月")
        self.cal_back.clicked.connect(self._cal_now)
        head.addWidget(self.cal_back, 0, Qt.AlignTop)
        lay.addLayout(head)

        bar = QHBoxLayout()
        bar.setSpacing(2)
        self.cal_prev = self._cal_nav("‹", "上一月", -1)
        self.cal_month = QLabel("")
        self.cal_month.setObjectName("CalMonth")
        self.cal_month.setAlignment(Qt.AlignCenter)
        self.cal_next = self._cal_nav("›", "下一月", 1)
        bar.addStretch(1)        # 「‹ 2026年12月 ›」三个贴在一起居中，别分到卡片两头
        bar.addWidget(self.cal_prev)
        bar.addWidget(self.cal_month)
        bar.addWidget(self.cal_next)
        bar.addStretch(1)
        lay.addLayout(bar)

        self.cal_cells = []                 # [(frame, num_label, emo_label, tag_label)]
        cell_grid = QGridLayout()
        cell_grid.setContentsMargins(0, 0, 0, 0)
        cell_grid.setHorizontalSpacing(2)
        cell_grid.setVerticalSpacing(2)
        # 表头和 42 格用同一张 7 列网格（列宽都按 42 定死），再整体居中——
        # 分成两张网格会各自算宽，列就对不齐
        for i, w in enumerate(self.WEEK_CN):
            lb = QLabel(w)
            lb.setObjectName("CalHead")
            lb.setAlignment(Qt.AlignCenter)
            lb.setFixedWidth(42)
            cell_grid.addWidget(lb, 0, i)
        for i in range(42):
            cell = QFrame()
            cell.setObjectName("CalCell")
            cell.setFixedSize(42, 38)        # 定宽：7 列等宽，日号和标签才在一条竖线上
            v = QVBoxLayout(cell)
            v.setContentsMargins(0, 2, 0, 2)
            v.setSpacing(0)
            top = QHBoxLayout()
            top.setContentsMargins(0, 0, 0, 0)
            top.setSpacing(1)
            num = QLabel("")
            num.setObjectName("CalNum")
            num.setAlignment(Qt.AlignCenter)
            emo = QLabel("")
            emo.setObjectName("CalEmo")
            emo.setAlignment(Qt.AlignCenter)
            pad = QLabel("")                 # 左边留出和 emoji 等宽的空位，日号才是真居中
            pad.setFixedWidth(12)
            emo.setFixedWidth(12)
            top.addWidget(pad, 0)
            top.addWidget(num, 1)
            top.addWidget(emo, 0)
            v.addLayout(top)
            tag = QLabel("")
            tag.setObjectName("CalTag")
            tag.setAlignment(Qt.AlignCenter)
            tag.setMinimumWidth(0)
            v.addWidget(tag)
            cell_grid.addWidget(cell, 1 + i // 7, i % 7)
            self.cal_cells.append((cell, num, emo, tag))
        row = QHBoxLayout()                 # 整张日历左右留白后居中，不贴卡片左墙
        row.addStretch(1)
        row.addLayout(cell_grid)
        row.addStretch(1)
        lay.addLayout(row)

        today = datetime.date.today()
        self._cal_y, self._cal_m = today.year, today.month
        self._render_cal()

    def _cal_nav(self, text: str, tip: str, delta: int) -> QPushButton:
        b = QPushButton(text)
        b.setObjectName("CalNav")
        b.setFixedSize(22, 22)
        b.setCursor(Qt.PointingHandCursor)
        b.setToolTip(tip)
        b.clicked.connect(lambda *_, d=delta: self._cal_shift(d))
        return b

    def _cal_shift(self, delta: int) -> None:
        y0, y1 = CC.years()
        y, m = self._cal_y, self._cal_m + delta
        while m < 1:
            m += 12
            y -= 1
        while m > 12:
            m -= 12
            y += 1
        if (y, m) < (y0, 1):                # 数据只到 2000–2060，越界就停住不翻
            y, m = y0, 1
        if (y, m) > (y1, 12):
            y, m = y1, 12
        self._cal_y, self._cal_m = y, m
        self._render_cal()

    def _cal_now(self) -> None:
        today = datetime.date.today()
        self._cal_y, self._cal_m = today.year, today.month
        self._render_cal()

    def _render_cal(self) -> None:
        y, m = self._cal_y, self._cal_m
        self.cal_month.setText("%d年%d月" % (y, m))
        tags = CC.month_tags(y, m)
        first = datetime.date(y, m, 1)
        # 周日打头：Python weekday() 里周一=0，往后挪一格
        offset = (first.weekday() + 1) % 7
        today = datetime.date.today()
        mood = self.ctx.data.get("mood", {})
        for i, (cell, num, emo, tag) in enumerate(self.cal_cells):
            d = first + datetime.timedelta(days=i - offset)
            out = d.month != m
            ds = d.strftime("%Y-%m-%d")
            num.setText(str(d.day))
            entry = mood.get(ds) if isinstance(mood.get(ds), dict) else None
            emo.setText((MW.emoji_of_entry(entry) if entry else "") or "")
            hit = tags.get(d.day) if not out else None
            name, kind = hit if hit else ("", "")
            tag.setText(name)
            tag.setProperty("kind", kind)
            for lb in (num, tag, emo):
                lb.setProperty("out", "true" if out else "false")
                lb.setProperty("today", "true" if d == today else "false")
                lb.style().unpolish(lb)
                lb.style().polish(lb)
            cell.setProperty("today", "true" if d == today else "false")
            cell.style().unpolish(cell)
            cell.style().polish(cell)
            tips = ["%d月%d日" % (d.month, d.day)]
            if name:
                tips.append(name + ("节" if kind == "f" and len(name) == 2 else ""))
            word = MW.word_of_entry(entry) if entry else ""
            if word:
                tips.append("心情 " + word)
            cell.setToolTip(" · ".join(tips))

    # ---------- 数据 ----------
    def _today_entry(self) -> dict:
        mood = self.ctx.data.setdefault("mood", {})
        if not isinstance(mood.get(today_str()), dict):
            mood[today_str()] = {"word": "", "emoji": "", "note": ""}
        return mood[today_str()]

    def pick(self, word: str) -> None:
        entry = self._today_entry()
        # 2026.12.02 改（R17）：先认 7 个常用词（各自带独立 emoji），再回落 27 词表
        info = MW.pick_info(word)
        entry["word"] = word
        entry["valence"] = info.get("valence", "")
        entry["arousal"] = info.get("arousal", "")
        entry["intensity"] = info.get("intensity", 0)
        # 同步写旧字段：网页端日历圆点、旧备份都还在读 emoji
        entry["emoji"] = info.get("emoji", MW.CUSTOM_EMOJI)
        entry.pop("custom", None)
        self.ctx.mark()
        self._sync()
        self.render_hist()

    def pick_custom(self) -> None:
        """自己写一句：没有固定情绪坐标，只记文字 + ✍️。"""
        word = self.custom_edit.text().strip()[:MW.CUSTOM_MAX]
        if not word:
            return
        entry = self._today_entry()
        entry["word"] = word
        entry["valence"] = ""
        entry["arousal"] = ""
        entry["intensity"] = 0
        entry["emoji"] = MW.CUSTOM_EMOJI
        entry["custom"] = True
        self.ctx.mark()
        self.custom_edit.clear()
        self._sync()
        self.render_hist()

    def _on_note(self) -> None:
        entry = self._today_entry()
        entry["note"] = self.note.toPlainText()
        self.ctx.mark()

    def _sync(self) -> None:
        entry = self._today_entry()
        word = MW.word_of_entry(entry)
        for w, b in self.word_btns.items():
            b.blockSignals(True)
            b.setChecked(w == word)
            b.blockSignals(False)
        if word:
            info = MW.pick_info(word)
            emoji = MW.emoji_of_entry(entry) or MW.CUSTOM_EMOJI
            if info.get("arousal"):
                idx = max(1, min(3, int(info.get("intensity", 1) or 1)))
                self.pick_label.setText("%s 今天记的是「%s」· %s唤醒 · 程度%s"
                                        % (emoji, word, info.get("arousal", ""),
                                           MW.INTENSITY_LABEL[idx - 1]))
            else:
                self.pick_label.setText("%s 今天记的是「%s」（自己写的）" % (emoji, word))
        else:
            self.pick_label.setText("还没选")

    # ---------- 历史 ----------
    def render_hist(self) -> None:
        clear_layout(self.hist_grid)
        mood = self.ctx.data.get("mood", {})
        days = sorted(
            [d for d, v in mood.items()
             if isinstance(v, dict) and (MW.word_of_entry(v) or v.get("note"))],
            reverse=True)[:6]
        if not days:
            self.hist_grid.addWidget(self.muted("还没有记录"), 0, 0)
            return

        for i, d in enumerate(days):
            v = mood[d]
            card = QFrame()
            card.setObjectName("MiniCard")
            lay = QVBoxLayout(card)
            lay.setContentsMargins(10, 7, 10, 9)
            lay.setSpacing(3)

            top = QHBoxLayout()
            top.setSpacing(6)
            # 2026.12.02 改（R17）：历史卡片也带 emoji，一眼看出是哪种状态
            wl = QLabel("%s %s" % (MW.emoji_of_entry(v) or "—", MW.word_of_entry(v) or "—"))
            wl.setStyleSheet("font-size: 14px; font-weight: 600;")
            top.addWidget(wl)
            top.addStretch(1)
            dl = QLabel(d[5:].replace("-", "."))
            dl.setObjectName("Dim")
            top.addWidget(dl)
            lay.addLayout(top)

            text = str(v.get("note") or "").strip()
            if text:
                nl = QLabel(text[:26] + ("…" if len(text) > 26 else ""))
                nl.setObjectName("Muted")
                nl.setWordWrap(True)
                lay.addWidget(nl)
            self.hist_grid.addWidget(card, i // 2, i % 2)

    def refresh(self) -> None:
        entry = self._today_entry()
        if self.note.toPlainText() != str(entry.get("note") or ""):
            self.note.blockSignals(True)
            self.note.setPlainText(str(entry.get("note") or ""))
            self.note.blockSignals(False)
        self._sync()
        self.render_hist()
        self._render_cal()      # 2026.12.08 新增 R166：月历格里的心情 emoji 跟记录同步
