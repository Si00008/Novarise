# -*- coding: utf-8 -*-
"""习惯打卡页。

规则与网页版一致：
  · 只有「今天」能加减，历史日期只读（避免改坏历史记录）
  · 每次改动同时写 count / countDate / checkinLog[今天][习惯id]
  · 连续天数：昨天有记录就在原基础上 +1，断了就重置为 1
"""
import datetime
import time

from PySide6.QtCore import Qt, QUrl, QEvent
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QLabel, QComboBox, QHBoxLayout, QProgressBar, QPushButton, QVBoxLayout,
    QDialog, QFrame, QGridLayout, QSizePolicy,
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

    def __init__(self, art: dict, parent=None):
        super().__init__(parent)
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
        self._kb_done = False    # 池子给完了
        self._kb_last_src = ""   # 上一批最后一条的发布主体，防跨批相邻同源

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

    def _kb_load(self, reset: bool = False) -> None:
        if reset:
            clear_layout(self.kb_grid)
            self._kb_seen.clear()
            self._kb_rows = 0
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

        for i, art in enumerate(batch):
            self._kb_seen.add(art["id"])
            card = KbCard(art)
            r = self._kb_rows + i // 2
            self.kb_grid.addWidget(card, r, i % 2)
        self._kb_rows += (len(batch) + 1) // 2
        self._kb_last_src = batch[-1]["src"]

        if len(batch) < 6 or len(self._kb_seen) >= checkin_kb.total():
            self._kb_done = True
            self.kb_tip.setText("已经到底了 · 共 %d 条，内容库随版本追加" % checkin_kb.total())
        else:
            self.kb_tip.setText("往下滑，接着给你 · 已看 %d 条" % len(self._kb_seen))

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

        # 打卡项变了才重排常识流（新增「早睡」后，睡眠类应该往上浮）。
        # 首屏 seen 为空时也强制来一次，否则空数据时这块会是空的。
        names = [str(c.get("name") or "") for c in self.ctx.data.get("checkins", [])]
        if names != self._kb_names or not self._kb_seen:
            self._kb_names = names
            self._kb_load(reset=True)
