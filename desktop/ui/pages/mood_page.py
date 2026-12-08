# -*- coding: utf-8 -*-
"""心情页。

数据形状与网页版一致：
    data['mood']['YYYY-MM-DD'] = {'word': '开心', 'valence': '好',
                                  'arousal': '中', 'intensity': 2,
                                  'emoji': '🙂', 'note': '...'}

2026.12.02 改（台账 R09 / R10）：
  · 「今天的心情」改名「今日心情」
  · 页面上改成「品」字：上今日心情、左下历史记录、右下留空
  · 历史记录从一行一条改成卡片
  · 选词代替表情包，词表见 core/mood_words.py（与网页端同一套）
  · 图标被裁是因为按钮 42×42 装不下 20px 的表情，改成横排胶囊按钮后不再有裁切
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QLabel, QPushButton, QTextEdit, QHBoxLayout, QVBoxLayout, QGridLayout,
    QFrame, QButtonGroup, QLineEdit,
)

from ui.base import BasePage
from ui.pages.todo_page import clear_layout
from ui.widgets import HelpPop
from core.storage import today_str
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

        # 右下留空：放一个透明占位，保证左边历史卡不会被拉满整行
        blank = QFrame()
        blank.setObjectName("MoodBlank")
        blank.setMinimumHeight(60)
        grid.addWidget(blank, 1, 1)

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
