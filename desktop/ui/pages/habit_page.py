# -*- coding: utf-8 -*-
"""习惯打卡页。

规则与网页版一致：
  · 今天加减：改 count / countDate / 连击，并同步写 checkinLog[今天][习惯id]
  · 历史日期也能加减（补记）：只写 checkinLog[那天][习惯id]，
    不动 count / countDate / 连击——2026.12.18 起两端都支持，网页 11.24 先做
  · 按天可以标一条「情况」（补记 / 请假 / …），存在 data["checkinNote"][日期]，
    与网页端同名同形，导出报告会一起搬走
  · 连续天数：昨天有记录就在原基础上 +1，断了就重置为 1
"""
import datetime
import time

from PySide6.QtCore import Qt, QUrl, QEvent
from PySide6.QtGui import QDesktopServices, QAction, QFontMetrics, QColor
from PySide6.QtWidgets import (
    QLabel, QComboBox, QHBoxLayout, QProgressBar, QPushButton, QVBoxLayout,
    QDialog, QFrame, QGridLayout, QSizePolicy, QMenu, QApplication,
    QGraphicsDropShadowEffect,
)

from ui.base import BasePage
from ui.confirm import ConfirmDialog
from ui.pages.todo_page import clear_layout
from ui.widgets import DateField, HabitDialog
from core import checkin_kb
from core.storage import habit_count_on, today_str, ALL_CAT


class KbCard(QFrame):
    """一条「打卡常识」（R150，2026.12.07 新增）。

    整卡可点：点了用系统浏览器打开原文，卡片里只放标题、一句摘要、发布主体。
    为什么不内嵌正文——内嵌就等于把别人的文章镜像进本地，改版、撤稿都跟不上，
    也不算引用。只留指针，内容始终以原站为准。
    """

    def __init__(self, art: dict, page=None, parent=None):
        super().__init__(parent)
        self.art = dict(art)                      # 【R164】右键菜单要读标签 / 链接 / 标题
        self.page = page                          # 菜单与记录交给页面统一处理
        self.url = str(art.get("url") or "")
        self.setObjectName("KbCard")
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(112)
        # 两列网格里同一行的卡片要一样高，否则右列短一截、底边参差（首版截图就是这个毛病）
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 11)
        lay.setSpacing(5)

        title = QLabel(str(art.get("t") or ""))
        title.setObjectName("KbTitle")
        title.setWordWrap(True)
        lay.addWidget(title)

        summary = QLabel(str(art.get("s") or ""))
        summary.setObjectName("KbSum")
        summary.setWordWrap(True)
        lay.addWidget(summary)

        lay.addStretch(1)
        meta = QLabel("%s · %s" % (art.get("src") or "", _ym_text(art.get("ym"))))
        meta.setObjectName("KbMeta")
        meta.setWordWrap(True)
        lay.addWidget(meta)

    def mouseReleaseEvent(self, ev):
        if ev.button() == Qt.LeftButton and self.url:
            QDesktopServices.openUrl(QUrl(self.url))
            return
        super().mouseReleaseEvent(ev)

    def contextMenuEvent(self, ev):
        """【2026.12.08 新增（R164）】右键弹推送菜单。

        菜单不在这里拼，交给页面 build（一份菜单逻辑只写一处，
        以后加「屏蔽这个来源」这种项不用改卡片）。右键不触发左键的打开。
        """
        if self.page is not None:
            menu = self.page.kb_menu(self)
            if menu is not None:
                menu.exec(ev.globalPos())
                return
        super().contextMenuEvent(ev)


def _clip(text: str, n: int) -> str:
    """记录浮窗一行只放得下十来个字，超了截断加省略号。"""
    text = str(text or "").strip()
    return text if len(text) <= n else text[:n] + "…"


class MarkCard(QFrame):
    """浮窗里的一条记录（2026.12.08 三次改，1.0.1039）。

    一行不够用了：现在要同时给出「标题 + 链接 + 删除」。所以拆成两行：
    上行标题带 ＋/★ 记号，下行是链接（点一下用浏览器打开），右上角 ✕ 是删掉这条。
    删除只动 ckMarks 这一条，不影响已经推进来的卡片——记录是「我的表态」，
    撤表态不该顺手把内容也抽走。
    """

    ROW_H = 42

    def __init__(self, rec: dict, page, parent=None):
        super().__init__(parent)
        self.rec = dict(rec)
        self.page = page
        self.setObjectName("MarkCard")
        self.setFixedHeight(self.ROW_H)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        lay.setSpacing(6)

        kind = str(rec.get("kind") or "")
        glyph = QLabel("＋" if kind == "多推" else "★")
        glyph.setObjectName("MarkGlyph")
        glyph.setFixedWidth(12)
        lay.addWidget(glyph, 0, Qt.AlignTop)

        col = QVBoxLayout()
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(2)
        title = QLabel("")
        title.setObjectName("MarkRow")
        title.setFixedHeight(18)
        self.title = title
        self._title_text = str(rec.get("t") or "").strip() or "（没有标题）"
        title.setText(self._title_text)          # 先放整串，resizeEvent 里再按宽度截
        col.addWidget(title)
        self.link = QLabel("")
        self.link.setObjectName("MarkLink")
        self.link.setFixedHeight(16)
        self.link.setCursor(Qt.PointingHandCursor)
        self._url_text = self._shown_url(str(rec.get("url") or ""))
        self.link.setText(self._url_text)
        self.link.setToolTip("打开原文：" + str(rec.get("url") or "（无）"))
        self.link.mousePressEvent = self._open
        col.addWidget(self.link)
        lay.addLayout(col, 1)

        btn = QPushButton("✕")
        btn.setObjectName("MarkDel")
        btn.setCursor(Qt.PointingHandCursor)
        btn.setFixedSize(18, 18)
        btn.setToolTip("删掉这条「%s」记录" % kind)
        btn.clicked.connect(lambda: self.page.marks_remove(self.rec))
        lay.addWidget(btn, 0, Qt.AlignTop)

        self.setToolTip("%s · %s · %s" % (kind, str(rec.get("src") or ""), str(rec.get("ts") or "")))

    @staticmethod
    def _shown_url(url: str) -> str:
        """显示用去掉协议头，省出几个字给域名；完整链接留给 tooltip 和打开动作。"""
        u = url.strip()
        for pre in ("https://", "http://"):
            if u.startswith(pre):
                return u[len(pre):]
        return u or "（无链接）"

    def _open(self, ev):
        ev.accept()
        self.page.kb_open_url(self.rec.get("url"))

    def resizeEvent(self, ev):
        """按实际宽度做省略号：QLabel 不会自己截字，硬塞只会被裁掉半个字。"""
        super().resizeEvent(ev)
        fm = QFontMetrics(self.font())
        w = max(40, self.width() - 12 - 18 - 12)
        self.title.setText(fm.elidedText(self._title_text, Qt.ElideRight, w))
        self.link.setText(fm.elidedText(self._url_text, Qt.ElideRight, w))

    def mousePressEvent(self, ev):
        # 点在记录上（不是链接、不是 ✕）不要收起面板——否则想点链接先被收起来了
        ev.accept()


class MarkPanel(QFrame):
    """【2026.12.08 新增（R164）】「多推 / 喜欢」记录浮窗。

    位置：固定在打卡常识卡片右侧视口边上（跟着视口走，不随内容滚动）。
    收起：点头部和空白处收起成右侧一枚「★ N」小标，再点开。
    2026.12.08 三次改（1.0.1039）：每条记录带链接与删除；正文让位后浮窗独占右侧一栏，
    「点了记录就收起」的老毛病也一并掐掉（点在记录上不再当收起）。
    """

    ROW_H = MarkCard.ROW_H
    MAX_ROWS = 5     # 最多摊 5 条，多的写进「还有 N 条」
    WIDTH = 236
    PAD_X = 14
    PAD_T = 12
    PAD_B = 10

    def __init__(self, page=None, parent=None):
        super().__init__(parent if parent is not None else page.scroll.viewport())
        self.page = page
        self.setObjectName("MarkPanel")
        self.setAttribute(Qt.WA_StyledBackground, True)   # 有 QSS 底色才画得出圆角卡片
        self.setFixedWidth(self.WIDTH)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(self.PAD_X, self.PAD_T, self.PAD_X, self.PAD_B)
        lay.setSpacing(6)

        head = QHBoxLayout()
        head.setSpacing(6)
        # 2026.12.22（R226）：标题由「推送记录」改「收藏」——这块记的是用户收藏过的推送，
        # 叫记录容易被当成日志。名字一改，默认也要跟着收起，别一进打卡页就盖住内容。
        self.title = QLabel("收藏")
        self.title.setObjectName("MarkTitle")
        head.addWidget(self.title)
        head.addStretch(1)
        self.count = QLabel("0")
        self.count.setObjectName("MarkCount")
        self.count.setAlignment(Qt.AlignCenter)
        self.count.setFixedHeight(18)
        self.count.setMinimumWidth(22)
        head.addWidget(self.count)
        lay.addLayout(head)

        self.rows = QVBoxLayout()
        self.rows.setSpacing(4)
        lay.addLayout(self.rows)

        self.hint = QLabel("点头部收起")
        self.hint.setObjectName("MarkHint")
        lay.addWidget(self.hint)

        # 浮起来才像浮窗：淡投影往右下压一点，压在常识卡上也有层次
        eff = QGraphicsDropShadowEffect(self)
        eff.setBlurRadius(18)
        eff.setOffset(0, 4)
        eff.setColor(QColor(23, 43, 77, 45))
        self.setGraphicsEffect(eff)

        self.reload()

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self.page.set_marks_open(False)
            return
        super().mousePressEvent(ev)

    def reload(self) -> None:
        clear_layout(self.rows)
        total = self.page.marks_total() if self.page else 0
        recs = [r for r in self.page.marks_list() if isinstance(r, dict)][-self.MAX_ROWS:][::-1] if self.page else []
        if not recs:
            empty = QLabel("还没有记录")
            empty.setObjectName("MarkHint")
            empty.setFixedHeight(18)
            self.rows.addWidget(empty)
        for r in recs:
            self.rows.addWidget(MarkCard(r, self.page, self))
        self.count.setText(str(total))
        rest = total - len(recs)
        self.hint.setText("点头部收起" if rest <= 0 else "点头部收起 · 还有 %d 条" % rest)
        n = max(1, len(recs))
        self.setFixedHeight(self.PAD_T + self.PAD_B + 18 + 6
                            + n * self.ROW_H + (n - 1) * 4 + 6 + 14)


def _ym_text(ym: str) -> str:
    """"2026-08" → "2026年8月"；没有日期就直说，不编。"""
    try:
        y, m = str(ym).split("-")
        return "%s年%d月" % (y, int(m))
    except Exception:
        return "未标注日期"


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
        # 【2026.12.18 新增】按天标情况（补记 / 请假 / …）：与网页端同一套词、同一份字段
        self.note_btn = self.ghost_btn("情况")
        self.note_btn.setToolTip("标这一天的状态：补记 / 请假 / 生病 …（与网页端同一套）")
        self.note_btn.clicked.connect(self.pick_note)
        row.addWidget(self.note_btn)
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

        self._build_kb()

    # ---------- 打卡常识（R150，2026.12.07 新增） ----------
    def _build_kb(self) -> None:
        """打卡项下面接一条常识流。

        口径（与用户谈定）：
          · 两列卡片，左上角不挂打卡项角标——常识是按关键词关联来的，不只属于一项
          · 没有「换一批」，顺序是确定的，往下滑就接着给，滑到底给一张收束提示
          · 右侧悬浮「↑」一键回顶，只在滚过一屏半之后出现
        """
        self._kb_names = []      # 当前打卡项名快照，变了才重排
        self._kb_seen = set()    # 已推过的 id，做去重窗口
        self._kb_rows = 0        # 网格已用到第几行
        self._kb_cells = 0       # 网格已放入多少格（「多推」后要接着往后排）
        self._kb_cards = []      # 当前视图里的卡，右键「不喜欢」要按来源整批撤
        self._kb_done = False    # 池子给完了
        self._kb_last_src = ""   # 上一批最后一条的发布主体，防跨批相邻同源
        self._marks_open = False  # 记录浮窗展开态：2026.12.22（R226）默认收起，要用再点「★ N」

        frame, outer = self.card("")
        head = QHBoxLayout()
        head.setSpacing(8)
        t = QLabel("打卡常识")
        t.setObjectName("H2")
        head.addWidget(t)
        head.addStretch(1)
        head.addWidget(self.dim("点卡片看原文"))
        outer.addLayout(head)

        self.kb_grid = QGridLayout()
        self.kb_grid.setHorizontalSpacing(12)
        self.kb_grid.setVerticalSpacing(12)
        self.kb_grid.setColumnStretch(0, 1)
        self.kb_grid.setColumnStretch(1, 1)
        outer.addLayout(self.kb_grid)

        self.kb_tip = self.dim("往下滑，接着给你")
        outer.addWidget(self.kb_tip)

        # 触底加载：滚动条快到底就再补 6 条（3 行 × 2 列）
        self.scroll.verticalScrollBar().valueChanged.connect(self._on_scroll)
        self.scroll.verticalScrollBar().rangeChanged.connect(lambda *_: self._place_to_top())

        # 回顶按钮挂在 scroll 的 viewport 上，跟着视口右下角走
        self.to_top = QPushButton("↑", self.scroll.viewport())
        self.to_top.setObjectName("ToTop")
        self.to_top.setCursor(Qt.PointingHandCursor)
        self.to_top.setFixedSize(36, 36)
        self.to_top.setToolTip("回到顶部")
        self.to_top.clicked.connect(lambda: self.scroll.verticalScrollBar().setValue(0))
        self.to_top.hide()
        self.scroll.viewport().installEventFilter(self)

        # 【2026.12.08 新增（R164）】推送记录浮窗 + 收起后的「★ N」小标，
        # 都挂在视口上：跟着视口走，不随内容滚动。
        self._mk_panel = MarkPanel(self)
        self._mk_panel.hide()
        self._mk_tab = QPushButton("★ 0", self.scroll.viewport())
        self._mk_tab.setObjectName("MarkTab")
        self._mk_tab.setCursor(Qt.PointingHandCursor)
        self._mk_tab.setFixedHeight(28)
        self._mk_tab.setToolTip("打卡推送里收藏的「多推 / 喜欢」，点开")
        self._mk_tab.clicked.connect(lambda: self.set_marks_open(True))
        self._mk_tab.hide()
        self.marks_refresh()

    def _kb_load(self, reset: bool = False) -> None:
        if reset:
            clear_layout(self.kb_grid)
            self._kb_seen.clear()
            self._kb_rows = 0
            self._kb_cells = 0
            self._kb_cards = []
            self._kb_done = False
            self.kb_tip.setText("往下滑，接着给你")

        if self._kb_done:
            return

        names = [str(c.get("name") or "") for c in self.ctx.data.get("checkins", [])]
        batch = checkin_kb.feed(names, self._kb_seen, limit=6, last_src=self._kb_last_src)
        if not batch:
            self._kb_done = True
            self.kb_tip.setText("已经到底了 · 共 %d 条，内容库随版本追加" % checkin_kb.total())
            return

        for art in batch:
            self._kb_add(art)
        self._kb_last_src = batch[-1]["src"]

        if len(batch) < 6 or len(self._kb_seen) >= checkin_kb.total():
            self._kb_done = True
            self.kb_tip.setText("已经到底了 · 共 %d 条，内容库随版本追加" % checkin_kb.total())
        else:
            self.kb_tip.setText("往下滑，接着给你 · 已看 %d 条" % len(self._kb_seen))

    def _kb_add(self, art: dict) -> None:
        """放一张常识卡到网格末尾（两列，按已用格数顺排）。"""
        card = KbCard(art, self)
        self.kb_grid.addWidget(card, self._kb_cells // 2, self._kb_cells % 2)
        self._kb_cells += 1
        self._kb_rows = (self._kb_cells + 1) // 2
        self._kb_seen.add(art["id"])
        self._kb_cards.append(card)

    # ---------- 推送右键与记录（R164，2026.12.08 新增） ----------
    def marks_list(self) -> list:
        """读记录表，顺手把脏值清成 []（存进来的东西可能被手改过）。

        注意：这里必须返回 data["ckMarks"] 本身而不是切片出来的副本 ——
        记一条时要往这个列表里 append，返回副本等于写进了空气（1.0.1037 自检抓到过一次）。
        要过滤脏元素的地方，自己再筛。
        """
        marks = self.ctx.data.get("ckMarks")
        if not isinstance(marks, list):
            marks = []
            self.ctx.data["ckMarks"] = marks
        return marks

    def marks_total(self) -> int:
        return len([m for m in self.marks_list() if isinstance(m, dict)])

    def kb_menu(self, card) -> QMenu:
        """右键菜单：四项动作 + 「选择打开方式」子菜单（默认浏览器 / 复制链接）。

        字形前缀跟浮窗里的「＋ / ★」对齐：菜单和记录一眼能对上同一种符号，
        用户不用猜「多推」在记录里长什么样。配色全靠 theme.py 里的 QMenu 规则。
        """
        menu = QMenu(self)
        menu.setMinimumWidth(168)
        act_more = QAction("＋  多推", menu)
        act_like = QAction("★  喜欢", menu)
        act_dislike = QAction("－  不喜欢", menu)
        act_meh = QAction("○  不感兴趣", menu)
        menu.addAction(act_more)
        menu.addAction(act_like)
        menu.addAction(act_dislike)
        menu.addAction(act_meh)
        menu.addSeparator()
        sub = menu.addMenu("↗  选择打开方式")
        act_open = QAction("默认浏览器打开", sub)
        act_open = QAction("默认浏览器打开", sub)
        act_copy = QAction("复制链接", sub)
        sub.addAction(act_open)
        sub.addAction(act_copy)

        act_more.triggered.connect(lambda *_: self.mark_push(card, "多推"))
        act_like.triggered.connect(lambda *_: self.mark_push(card, "喜欢"))
        act_dislike.triggered.connect(lambda *_: self.kb_dismiss(card, same_src=True))
        act_meh.triggered.connect(lambda *_: self.kb_dismiss(card, same_src=False))
        act_open.triggered.connect(lambda *_: self.kb_open(card, "browser"))
        act_copy.triggered.connect(lambda *_: self.kb_open(card, "copy"))
        return menu

    def mark_push(self, card, kind: str) -> None:
        """「多推 / 喜欢」：记一条进 ckMarks，多推再顺手补几条同类。"""
        art = card.art
        recs = self.marks_list()
        aid = str(art.get("id") or "")
        if any(isinstance(m, dict) and str(m.get("id") or "") == aid and str(m.get("kind") or "") == kind
               for m in recs):
            self.ctx.toast("这条已经记过「%s」了" % kind)
        else:
            recs.append({
                "id": aid,
                "t": str(art.get("t") or ""),
                "url": str(art.get("url") or ""),
                "src": str(art.get("src") or ""),
                "ym": str(art.get("ym") or ""),
                "kind": kind,
                "ts": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
            })
            self.ctx.mark()
            self.ctx.toast("已记下「%s」" % kind)
        self.marks_refresh()
        if kind == "多推":
            self.push_more(art)

    def push_more(self, art: dict) -> int:
        """「多推」的同批补充：按标签再取 3 条，接在当前视图末尾。

        2026.12.08 三次改（1.0.1039）：去重口径从「历史推过的所有」改成「当前页面上有的」。
        原来按历史集合去重，第一次多推补齐后整批进了 seen，第二次点同一个「多推」就永远
        取不到东西、只弹「同类已经推完了」——用户看到的就是「多推重新推送失败」。
        现在只避开屏幕上已有的卡：撤下去的、还没推到的都能再进来；真的全在屏上时，
        提示也改成说清现状（%d 条同类都在下面），而不是假装推完了。
        """
        onscreen = {str(c.art.get("id") or "") for c in self._kb_cards}
        batch = checkin_kb.more_like(art, onscreen, limit=3)
        if not batch:
            same = [a for a in checkin_kb.ARTICLES
                    if a.get("id") != art.get("id")
                    and set(a.get("tags") or []) & set(art.get("tags") or [])]
            if same:
                self.ctx.toast("%d 条同类都已经在下面了" % len(same))
            else:
                self.ctx.toast("这条没有同类可推")
            return 0
        for one in batch:
            self._kb_add(one)
        self.ctx.toast("再推 %d 条同类" % len(batch))
        return len(batch)

    def kb_dismiss(self, card, same_src: bool) -> None:
        """不喜欢 / 不感兴趣：只在本页拿掉，不写进记录表。

        两者区别：不喜欢把同来源的整批一起撤（同一家号反复出现最烦人），
        不感兴趣只撤这一条。撤掉的 id 仍留在 _kb_seen，往下滑不会又冒回来。
        """
        src = str(card.art.get("src") or "")
        if same_src and src:
            targets = [w for w in self._kb_cards if str(w.art.get("src") or "") == src]
        else:
            targets = [card]
        if not targets:
            return
        for w in list(targets):
            self.kb_grid.removeWidget(w)
            w.setParent(None)
            w.deleteLater()
            if w in self._kb_cards:
                self._kb_cards.remove(w)
                self._kb_seen.add(str(w.art.get("id") or ""))
        # 撤完重排，避免网格里留空位
        for i, w in enumerate(self._kb_cards):
            self.kb_grid.removeWidget(w)
            self.kb_grid.addWidget(w, i // 2, i % 2)
        self._kb_cells = len(self._kb_cards)
        self._kb_rows = (self._kb_cells + 1) // 2
        self.ctx.toast("已撤下 %d 条" % len(targets))

    def kb_open(self, card, how: str) -> None:
        url = str(card.art.get("url") or "")
        if not url:
            self.ctx.toast("这条没有链接")
            return
        if how == "copy":
            QApplication.clipboard().setText(url)
            self.ctx.toast("链接已复制")
        else:
            QDesktopServices.openUrl(QUrl(url))

    def kb_open_url(self, url) -> None:
        """浮窗里点链接：直接开原文（记录里存的 url 字段就是干这个用的）。"""
        u = str(url or "").strip()
        if not u:
            self.ctx.toast("这条没有链接")
            return
        QDesktopServices.openUrl(QUrl(u))

    def marks_remove(self, rec: dict) -> None:
        """删掉一条记录（取消喜欢 / 取消多推），只动 ckMarks，不抽走已推进来的卡。

        按 (id, kind, ts) 认条：ts 精确到分钟，同一分钟里对同一条同一种再点一次
        会被去重挡住，所以这三项足以定位，不会误删别的记录。
        """
        if not isinstance(rec, dict):
            return
        key = (str(rec.get("id") or ""), str(rec.get("kind") or ""), str(rec.get("ts") or ""))
        marks = self.marks_list()
        hit = [i for i, m in enumerate(marks)
               if isinstance(m, dict)
               and (str(m.get("id") or ""), str(m.get("kind") or ""), str(m.get("ts") or "")) == key]
        if not hit:
            return
        kind = str(rec.get("kind") or "")
        del marks[hit[-1]]
        self.ctx.mark()
        self.ctx.toast("已取消「%s」" % kind if kind == "喜欢" else "已删掉这条「多推」记录")
        self.marks_refresh()

    def marks_refresh(self) -> None:
        """记录变了：刷新浮窗内容、小标数字与显隐。"""
        if not hasattr(self, "_mk_panel"):
            return
        self._mk_panel.reload()
        self._mk_tab.setText("★ %d" % self.marks_total())
        self.set_marks_open(self._marks_open)

    def set_marks_open(self, on: bool) -> None:
        self._marks_open = bool(on)
        has = self.marks_total() > 0
        self._mk_panel.setVisible(self._marks_open and has)
        self._mk_tab.setVisible((not self._marks_open) and has)
        # 右边让出一条道给浮窗：不然浮窗正好压在「打卡项」那几行的 0/1、连续天数、加减按钮上，
        # 看着就像字被盖掉。让位之后内容自己缩窄，浮窗永远不会压到正文。
        self._reserve_right(0 if not has else (268 if self._marks_open else 88))
        self._place_marks()

    def _reserve_right(self, px: int) -> None:
        m = self.body.contentsMargins()
        if m.right() != px:
            self.body.setContentsMargins(m.left(), m.top(), px, m.bottom())

    def _place_marks(self) -> None:
        """浮窗固定贴视口右侧（y 固定），改动窗口大小只挪 x。"""
        if not hasattr(self, "_mk_panel"):
            return
        vp = self.scroll.viewport()
        w = self._mk_panel.width() or 236
        self._mk_panel.move(max(8, vp.width() - w - 16), 56)
        self._mk_tab.move(max(8, vp.width() - 72), 56)
        self._mk_panel.raise_()
        self._mk_tab.raise_()

    def _on_scroll(self, *_):
        bar = self.scroll.verticalScrollBar()
        # 阈值不能写死像素、也不能按整屏算：内容只比视口高一屏多一点时
        # maximum 才几百，按视口高度判断永远不会亮（首版就是这么错的）。
        # 改成「内容确实够长，且已经滚过三分之一」。
        show = bar.maximum() > 200 and bar.value() > max(220, int(bar.maximum() * 0.33))
        self.to_top.setVisible(show)
        if bar.maximum() - bar.value() < 280:
            self._kb_load()

    def _place_to_top(self):
        vp = self.scroll.viewport()
        self.to_top.move(max(0, vp.width() - 52), max(0, vp.height() - 58))
        self.to_top.raise_()

    def eventFilter(self, obj, ev):
        if obj is self.scroll.viewport() and ev.type() == QEvent.Resize:
            self._place_to_top()
            self._place_marks()
        return super().eventFilter(obj, ev)

    # ---------- 数据 ----------
    def _day(self) -> str:
        return self.date_edit.date()

    def _cats(self) -> list:
        cats = self.ctx.data.get("habitCats")
        base = cats if isinstance(cats, list) and cats else ["健康", "学习", "工作", "生活", "成长", "兴趣"]
        return [ALL_CAT] + base

    def _count(self, item: dict) -> int:
        return habit_count_on(item, self._day(), self.ctx.data.get("checkinLog", {}))

    # ---------- 【2026.12.18 新增】按天的「情况」标注 ----------
    # 与网页 app.js 的 JV_NOTE_KINDS 同一套词，顺序也一样；两端存的都是
    # data["checkinNote"]["YYYY-MM-DD"] = {"kind": "..."}，导出报告会原样搬走。
    NOTE_KINDS = ("补记", "补做", "请假", "生病", "外出", "加班",
                  "出差", "太累", "忘了", "断了", "其他")

    def _note_of(self, day: str) -> str:
        m = self.ctx.data.get("checkinNote")
        node = m.get(day) if isinstance(m, dict) else None
        if isinstance(node, dict) and isinstance(node.get("kind"), str):
            return node["kind"]
        return ""

    def set_note(self, day: str, kind: str) -> None:
        m = self.ctx.data.get("checkinNote")
        if not isinstance(m, dict):
            m = self.ctx.data["checkinNote"] = {}
        if kind:
            m[day] = {"kind": kind}
        else:
            m.pop(day, None)
        self.ctx.mark()
        self.render_list()
        self.ctx.toast(("已标记：%s" % kind) if kind else "已清除情况")

    def pick_note(self) -> None:
        """点「情况」弹一列固定选项：按天标，不按习惯标。"""
        day = self._day()
        cur = self._note_of(day)
        menu = QMenu(self)
        for k in self.NOTE_KINDS:
            act = menu.addAction(k)
            act.setCheckable(True)
            act.setChecked(k == cur)
            act.triggered.connect(lambda *_, x=k: self.set_note(day, x))
        menu.addSeparator()
        clr = menu.addAction("清除")
        clr.setEnabled(bool(cur))
        clr.triggered.connect(lambda *_: self.set_note(day, ""))
        menu.exec(self.note_btn.mapToGlobal(self.note_btn.rect().bottomLeft()))

    def change(self, item: dict, delta: int) -> None:
        """加减一。今天：走原来的实时计数 + 连击；历史：只补写那天的日志。

        【2026.12.18 改】原来历史日期直接弹「只能看，不能改」，与网页端
        （11.24 起支持补记）不一致。现在两端同一套分流：
          · 今天 → 改 item.count / countDate，并同步写 checkinLog[今天]
          · 历史 → 只写 checkinLog[那天]，不动 count / countDate / 连击
        """
        day = self._day()
        today = today_str()
        if day != today:
            log = self.ctx.data.get("checkinLog")
            if not isinstance(log, dict):
                log = self.ctx.data["checkinLog"] = {}
            node = log.get(day)
            if not isinstance(node, dict):
                node = log[day] = {}
            cur = habit_count_on(item, day, log)
            new = max(0, cur + delta)
            node[item.get("id")] = new
            self.ctx.mark()
            self.render_list()
            self.ctx.toast("%s %s → %d 次" % (day, item.get("name", ""), new))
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
        # 【2026.12.18 改】历史日期不再只读：可以补记（只写那天的日志，不动今天）
        note = self._note_of(day)
        self.tip.setText(("今天，可以打卡" if is_today else "历史日期，可补记")
                         + (("　·　情况：" + note) if note else ""))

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

            # 【2026.12.18 改】历史日期也给加减：走 change() 的历史分支，只补写那天日志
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

        # 打卡项变了才重排常识流（新增「早睡」后，睡眠类应该往上浮）。
        # 首屏 seen 为空时也强制来一次，否则空数据时这块会是空的。
        names = [str(c.get("name") or "") for c in self.ctx.data.get("checkins", [])]
        if names != self._kb_names or not self._kb_seen:
            self._kb_names = names
            self._kb_load(reset=True)

        # 【2026.12.08 新增（R164）】导入 / 切换数据后记录浮窗也要跟着变
        self.marks_refresh()
