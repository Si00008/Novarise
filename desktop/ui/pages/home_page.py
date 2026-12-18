# -*- coding: utf-8 -*-
"""今日页：进软件第一眼看到的东西。

2026.12.06 重做（台账 R85，按「今日合并页-样板」）：
  四块——问候 / 坚持历程 / 每日一句 / 临时便签。
  「坚持历程」原来是独立一页（journey_page），天天要在两页之间来回看，
  现在并进今日：左边三个数（打卡 / 待办 / 心情），下面是本周（或上周）
  七天的链条与心情条，最后一句现算的结论。原来的「今日概览」不再是
  一张卡，两句提示直接并进问候卡，少一层方框。
  「今日便签」改名「临时便签」，并把固定 96px 高改成随内容自动增高。
"""
import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QTextEdit, QVBoxLayout,
)

from ui.base import BasePage
from ui.charts import ChainBar
from ui.widgets import DateField
from core.storage import habit_count_on, today_str
from core import mood_words

QUOTES = [
    "今天也要好好吃饭，好好睡觉。", "慢慢来，比较快。", "你已经做得很好了。",
    "生活明朗，万物可爱。", "保持热爱，奔赴山海。", "今日事，今日毕。",
    "健康是1，其他都是0。", "阅读是一座随身携带的避难所。", "运动是治愈一切的良药。",
    "早睡早起，赛过人参补身体。", "别着急，你想要的岁月都会给你。", "今天的努力，是明天的实力。",
    "温柔半两，从容一生。", "愿你眼里有光，心中有梦。", "每一天都是新的开始。",
    "好好爱自己，是终身浪漫的开始。", "做一个温暖的人，像星星一样。", "把日子过成诗，把生活过成画。",
    "心若向阳，无畏悲伤。", "你笑起来真好看，像春天的花一样。",
]

WEEKDAY_CN = ["一", "二", "三", "四", "五", "六", "日"]
NOTE_MIN_H = 74
NOTE_MAX_H = 260


class HomePage(BasePage):
    title = "今日"

    def build(self):
        self._week_offset = 0          # 0 本周（周一起）· 1 上周
        self._hero_note = None

        # ---------------- 问候 ----------------
        _, hero = self.card()
        greeting = QLabel(self._greeting(self.ctx.data.get("nickname", "小伙伴")))
        greeting.setObjectName("H1")
        hero.addWidget(greeting)
        date_lab = QLabel(self._date_text())
        date_lab.setObjectName("Muted")
        hero.addWidget(date_lab)

        # 原「今日概览」的两句话，直接并进这张卡：今天记没记心情、有没有到期的待办
        self.hint_mood = QLabel("")
        self.hint_mood.setObjectName("Muted")
        self.hint_todo = QLabel("")
        self.hint_todo.setObjectName("Muted")
        self.hint_todo.setWordWrap(True)
        hero.addSpacing(2)
        hero.addWidget(self.hint_mood)
        hero.addWidget(self.hint_todo)

        # ---------------- 坚持历程 ----------------
        self.jour_card, jc = self.card()
        head = QHBoxLayout()
        head.setSpacing(8)
        t = QLabel("🏃 坚持历程")
        t.setObjectName("H2")
        head.addWidget(t)
        head.addStretch(1)
        self.jour_span = QLabel("")
        self.jour_span.setObjectName("Dim")
        head.addWidget(self.jour_span)
        jc.addLayout(head)

        ctrl = QHBoxLayout()
        ctrl.setSpacing(8)
        self.date_edit = DateField()
        self.date_edit.set_date(today_str(), emit=False)
        self.date_edit.changed.connect(self._on_pick_date)
        ctrl.addWidget(self.date_edit)
        self.b_this = QPushButton("本周")
        self.b_last = QPushButton("上周")
        for b, off in ((self.b_this, 0), (self.b_last, 1)):
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setObjectName("Seg")
            b.clicked.connect(lambda *_, o=off: self.set_week(o))
            ctrl.addWidget(b)
        self.b_this.setChecked(True)
        ctrl.addStretch(1)
        jc.addLayout(ctrl)

        stats = QHBoxLayout()
        stats.setSpacing(9)
        self.card_check, self.val_check, self.bar_check = self._mini(stats, "打卡")
        self.card_todo, self.val_todo, self.bar_todo = self._mini(stats, "待办")
        self.card_mood, self.val_mood, self.mood_dots = self._mini(stats, "心情", dots=True)
        jc.addLayout(stats)

        self.chain = ChainBar(labels=True)
        jc.addWidget(self.chain)

        self.mood_strip = ChainBar(labels=False, mini=False)
        jc.addWidget(self.mood_strip)

        self.jour_note = QLabel("")
        self.jour_note.setObjectName("Muted")
        self.jour_note.setWordWrap(True)
        jc.addWidget(self.jour_note)

        # ---------------- 每日一句 ----------------
        _, q_card = self.card("每日一句")
        self.quote_label = QLabel("")
        self.quote_label.setAlignment(Qt.AlignCenter)
        self.quote_label.setWordWrap(True)
        self.quote_label.setStyleSheet("font-size: 17px; padding: 12px 0 8px 0;")
        q_card.addWidget(self.quote_label)
        q_row = QHBoxLayout()
        q_row.addStretch(1)
        b_next = self.ghost_btn("换一句")
        b_next.clicked.connect(self.next_quote)
        q_row.addWidget(b_next)
        b_fav = self.ghost_btn("收藏")
        b_fav.clicked.connect(self.fav_quote)
        q_row.addWidget(b_fav)
        q_card.addLayout(q_row)

        # ---------------- 临时便签 ----------------
        _, n_card = self.card("临时便签")
        self.note = QTextEdit()
        self.note.setPlaceholderText("写点什么，只存在今天这一页…")
        self.note.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.note.setFixedHeight(NOTE_MIN_H)
        self.note.textChanged.connect(self._on_note)
        n_card.addWidget(self.note)

    # ---------- 小卡：标题 + 大数 + 一条链 ----------
    def _mini(self, row_lay, caption: str, dots: bool = False):
        """三张同构小卡：左边一个数、右边一句解释，底下一条极细的进度链。

        心情那一格用的是小圆点而不是链：心情只有「记没记」，没有靶值，
        画成进度条会让人以为还差几格。
        """
        frame = QFrame()
        frame.setObjectName("MiniCard")
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(11, 8, 11, 8)
        lay.setSpacing(5)
        cap = QLabel(caption)
        cap.setObjectName("Dim")
        lay.addWidget(cap)

        line = QHBoxLayout()
        line.setSpacing(6)
        big = QLabel("—")
        big.setObjectName("Num")
        line.addWidget(big)
        sub = QLabel("")
        sub.setObjectName("Muted")
        sub.setWordWrap(True)
        line.addWidget(sub, 1)
        lay.addLayout(line)

        if dots:
            chain = QLabel("")
            chain.setStyleSheet("font-size: 12px;")
            lay.addWidget(chain)
        else:
            chain = ChainBar(mini=True)
            lay.addWidget(chain)
        row_lay.addWidget(frame, 1)
        return frame, (big, sub), chain

    # ---------- 文本 ----------
    @staticmethod
    def _greeting(name: str) -> str:
        h = datetime.datetime.now().hour
        if h < 6:
            word = "夜深了"
        elif h < 11:
            word = "早上好"
        elif h < 14:
            word = "中午好"
        elif h < 18:
            word = "下午好"
        else:
            word = "晚上好"
        return "%s，%s" % (word, name)

    @staticmethod
    def _date_text() -> str:
        now = datetime.datetime.now()
        week = WEEKDAY_CN[now.weekday()]
        return "%d年%d月%d日  星期%s" % (now.year, now.month, now.day, week)

    # ---------- 每日一句 ----------
    def _current_quote(self) -> str:
        q = self.ctx.data.get("quote", {})
        custom = (q.get("customText") or "").strip()
        if custom:
            return custom
        idx = int(q.get("currentIdx", 0) or 0) % len(QUOTES)
        return QUOTES[idx]

    def next_quote(self) -> None:
        q = self.ctx.data.setdefault("quote", {})
        q["currentIdx"] = (int(q.get("currentIdx", 0) or 0) + 1) % len(QUOTES)
        q["customText"] = ""
        self.ctx.mark()
        self.quote_label.setText(self._current_quote())

    def fav_quote(self) -> None:
        text = self._current_quote()
        q = self.ctx.data.setdefault("quote", {})
        favs = q.setdefault("favorites", [])
        if any((f.get("text") == text) for f in favs if isinstance(f, dict)):
            self.ctx.toast("这句已经收藏过了")
            return
        favs.insert(0, {"text": text, "date": today_str()})
        self.ctx.mark()
        self.ctx.toast("已收藏")

    # ---------- 便签 ----------
    def _on_note(self) -> None:
        notes = self.ctx.data.setdefault("notes", {})
        notes[today_str()] = self.note.toPlainText()
        # 网页版同时回写旧字段 note，让导出的备份里也能看到当天内容
        self.ctx.data["note"] = self.note.toPlainText()
        self.ctx.mark()
        self._fit_note()

    def _fit_note(self) -> None:
        """随内容自动增高：一行时是最小高，写多了往下长，到上限再出滚动条。"""
        doc_h = int(self.note.document().size().height())
        h = max(NOTE_MIN_H, min(NOTE_MAX_H, doc_h + 18))
        if abs(h - self.note.height()) > 1:
            self.note.setFixedHeight(h)

    # ---------- 坚持历程 ----------
    def set_week(self, offset: int) -> None:
        self._week_offset = int(offset)
        self.b_this.setChecked(self._week_offset == 0)
        self.b_last.setChecked(self._week_offset == 1)
        self.render_journey()

    def _on_pick_date(self, iso: str) -> None:
        """手动挑某一天：落到那一天所在的那一周。"""
        try:
            d = datetime.date.fromisoformat(str(iso))
        except Exception:
            return
        today = datetime.date.today()
        mon_this = today - datetime.timedelta(days=today.weekday())
        mon_pick = d - datetime.timedelta(days=d.weekday())
        self.set_week(max(0, int((mon_this - mon_pick).days / 7)))

    def _week_days(self) -> list:
        today = datetime.date.today()
        mon = today - datetime.timedelta(days=today.weekday())
        mon = mon - datetime.timedelta(days=7 * self._week_offset)
        return [mon + datetime.timedelta(days=i) for i in range(7)]

    def _day_state(self, day: str, habits: list, log: dict) -> str:
        """一天里打卡的整体状态（2026.12.18 定的基准口径，网页端向这里对齐）。

        · all  = 当天打卡项全部到目标（met == len(habits)）
        · soft = 点过，但没打满（touched > 0 且 met < len(habits)）
        · none = 一项都没点
        · blank = 这天没有打卡项

        【2026.12.18 定稿】用户原话「按照桌面端的（全部打满才算达标，用颜色深浅表示
        状态）」，所以这里是基准：全打满才是深色实心；打了但没打满（哪怕只差一项）
        落 soft，浅底带一枚淡点；一点没点留空洞。网页 modules/life/app.js 的
        renderJourney 按同一条改（ok = hit >= total），两端逐字对应。
        """
        if not habits:
            return "blank"
        met = touched = 0
        for h in habits:
            tgt = max(1, int(h.get("target", 1) or 1))
            c = habit_count_on(h, day, log)
            if c >= tgt:
                met += 1
            if c > 0:
                touched += 1
        if met >= len(habits):
            return "all"
        if touched > 0:
            return "soft"
        return "none"

    def render_journey(self) -> None:
        d = self.ctx.data
        today = today_str()
        habits = d.get("checkins") or []
        log = d.get("checkinLog") or {}
        todos = d.get("todos") or []
        mood_map = d.get("mood") or {}
        days = self._week_days()
        day_s = [x.isoformat() for x in days]

        # 已经过去的天数：本周只算到今天，上周全算
        if self._week_offset == 0:
            elapsed = sum(1 for s in day_s if s <= today)
        else:
            elapsed = 7
        self.jour_span.setText("%s · %s → %s" % (
            "本周" if self._week_offset == 0 else "上周",
            "%d.%d" % (days[0].month, days[0].day),
            "今天" if self._week_offset == 0 else "%d.%d" % (days[-1].month, days[-1].day)))

        # ---- 打卡 ----
        states = [self._day_state(s, habits, log) for s in day_s]
        past = states[:elapsed]
        # 2026.12.18：all / soft 都算「这天动过」，用来数 met_days 与连击
        met_days = sum(1 for s in past if s in ("all", "soft"))
        # 今天还没打不算断：从昨天往前数。否则每天早上一睁眼，昨日还连着 5 天的
        # 记录会先变成「还没接上」，得等今天打完才回来，读起来像断了。
        streak = 0
        i = len(past) - 1
        if self._week_offset == 0 and i >= 0 and day_s[i] == today and past[i] not in ("all", "soft"):
            i -= 1
        while i >= 0 and past[i] in ("all", "soft"):
            streak += 1
            i -= 1
        big, sub = self.val_check
        big.setText("%d/%d" % (met_days, elapsed) if elapsed else "—")
        sub.setText(("连着 %d 天" % streak) if streak else ("还没开始" if not met_days else "最近断了"))
        self.bar_check.set_items(
            [{"kind": ("done" if s in ("all", "soft") else "undone")} for s in past[:elapsed]])

        # ---- 待办 ----
        week_todos = [t for t in todos if str(t.get("date") or "") in day_s]
        done_n = sum(1 for t in week_todos if t.get("done"))
        left = len(week_todos) - done_n
        big, sub = self.val_todo
        big.setText("%d/%d" % (done_n, len(week_todos)))
        sub.setText(("还挂着 %d 条" % left) if left else "干干净净")
        self.bar_todo.set_items(
            [{"kind": ("done" if t.get("done") else "undone")} for t in week_todos[:12]])

        # ---- 心情 ----
        mood_days = [s for s in day_s[:elapsed] if self._has_mood(mood_map.get(s))]
        last_word = ""
        for s in reversed(mood_days):
            last_word = mood_words.word_of_entry(mood_map.get(s))
            if last_word:
                break
        big, sub = self.val_mood
        big.setText("%d/%d" % (len(mood_days), elapsed) if elapsed else "—")
        sub.setText(last_word or "还没记")
        self.mood_dots.setText(self._dots_html(days, mood_map, mood_words))

        # ---- 7 天链条 ----
        self.chain.set_items([{
            "kind": states[i],
            "label": WEEKDAY_CN[i],
            "today": day_s[i] == today,
            "outline": day_s[i] == today and states[i] == "none",
        } for i in range(7)])

        # ---- 心情条 ----
        strip = []
        for i, s in enumerate(day_s):
            e = mood_map.get(s) or {}
            if not self._has_mood(e):
                strip.append({"kind": "mood-none"})
                continue
            w = mood_words.word_of_entry(e)
            val = (mood_words.pick_info(w).get("valence") or e.get("valence") or "")
            strip.append({"kind": {"好": "mood-good", "中": "mood-plain", "差": "mood-bad"}.get(
                val, "mood-plain")})
        self.mood_strip.set_items(strip)

        self.jour_note.setText(self._conclusion(days, day_s, states, habits, log, mood_map))

    def _conclusion(self, days, day_s, states, habits, log, mood_map) -> str:
        """一句人话结论：今天差哪一项、连着几天、上周断在哪天。"""
        today = today_str()
        if self._week_offset == 0 and today in day_s:
            i = day_s.index(today)
            miss = [h for h in habits
                    if habit_count_on(h, today, log) < max(1, int(h.get("target", 1) or 1))]
            before = states[:i]
            streak = 0
            for s in reversed(before):
                if s in ("all", "soft"):
                    streak += 1
                else:
                    break
            head = "今天（周%s）" % WEEKDAY_CN[days[i].weekday()]
            if not habits:
                return head + "还没有打卡项，去「习惯打卡」加一个。"
            if not miss:
                return head + "的打卡都打完了" + ("，连着 %d 天。" % (streak + 1) if streak else "。")
            names = "、".join("「%s」" % str(h.get("name") or "") for h in miss[:2])
            if streak:
                return head + "还没打 %s，前 %d 天一直连着。" % (names, streak)
            return head + "还没打 %s。" % names

        # 上周（或挑到过去某周）：说断在哪、接了几段
        if not habits:
            return "这周没有打卡项。"
        breaks = [i for i, s in enumerate(states) if s == "none"]
        longest = cur = 0
        for s in states:
            cur = cur + 1 if s in ("all", "soft") else 0
            longest = max(longest, cur)
        if not breaks:
            return "这一周七天都接上了，最长连着 %d 天。" % longest
        return "断在周%s，最长连着 %d 天。" % (WEEKDAY_CN[breaks[0]], longest)

    @staticmethod
    def _dots_html(days, mood_map, mw) -> str:
        """七个小圆点：记了的心情按效价上色，没记的留空心。

        效价取法和下面那条心情条同一套：先查词表，查不到退回当天存的
        valence（老数据只存了词、没存效价）；两样都没有就算「记了没分类」，
        给中性蓝，不能跟「没记」一样是空的——否则点数和上面「3/7」对不上。
        """
        colors = {"好": "#8FD0B0", "中": "#9DB8D6", "差": "#E3AFAF"}
        out = []
        for d in days:
            e = mood_map.get(d) or {}
            w = mw.word_of_entry(e) if isinstance(e, dict) else ""
            val = (mw.pick_info(w).get("valence") if w else "") or (
                e.get("valence") if isinstance(e, dict) else "") or ""
            c = colors.get(val, "")
            if not c and HomePage._has_mood(e):
                c = colors["中"]
            if not c:
                c = "#DFE6EF"
            out.append('<span style="color:%s">●</span>' % c)
        return " ".join(out)

    @staticmethod
    def _has_mood(mood) -> bool:
        """今天算不算记过心情：词、旧 emoji、备注任一非空都算，避免升级后老记录被判成没记。"""
        if not isinstance(mood, dict):
            return False
        for k in ("word", "emoji", "note"):
            if str(mood.get(k) or "").strip():
                return True
        return False

    # ---------- 刷新 ----------
    def refresh(self) -> None:
        d = self.ctx.data
        self.quote_label.setText(self._current_quote())

        notes = d.get("notes") or {}
        text = notes.get(today_str(), "")
        if self.note.toPlainText() != text:
            self.note.blockSignals(True)
            self.note.setPlainText(text)
            self.note.blockSignals(False)
        self._fit_note()

        # 问候卡里的两句提示
        mood = (d.get("mood") or {}).get(today_str()) or {}
        self.hint_mood.setText(
            "今天还没记录心情 · 去记一条" if not self._has_mood(mood) else
            "今天记过心情：%s" % (mood_words.word_of_entry(mood) or mood_words.emoji_of_entry(mood)))

        due = [t for t in (d.get("todos") or [])
               if not t.get("done")
               and str(t.get("date") or "")
               and str(t.get("date")) <= today_str()]
        if due:
            due.sort(key=lambda t: str(t.get("date")))
            first = str(due[0].get("text") or "")
            if len(first) > 24:
                first = first[:24] + "…"
            self.hint_todo.setText("待办逾期 %d 条，最近一条「%s」" % (len(due), first))
            self.hint_todo.setVisible(True)
        else:
            self.hint_todo.setVisible(False)

        self.render_journey()
