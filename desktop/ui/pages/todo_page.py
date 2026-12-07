# -*- coding: utf-8 -*-
"""待办页。

2026.12.07 改（台账 R149 / 用户 12-07「选择待办・方案 A：照搬网页版来做」）：
  原来这页是「单日视图 + 全部待办/只看未完成两个勾选」，勾掉就等于换了一份列表，
  和网页版对不上。现在照网页版 modules\\life\\app.js 的 renderByDate()（第 804 行）
  搬过来：
    · 一次铺全部待办，按日期分组，组头带「已完成/总数」徽标与折叠箭头；
    · 组内再按 # 分类 分小节，分类顺序跟随设置页里的分类列表；
    · 已完成不再挪到最后，留在原位、标题划线；
    · 日期框从「筛选」改成「新增落哪天」，跟着添加行走。
  删掉的两个勾选就是「全部待办」「只看未完成」——列表本身就是全部，已完成又不挪位，
  这两个开关没有意义了（用户 12-07 截图圈出这两个）。
  「不要单独做滑条」：整页只有基类 QScrollArea 那一条，组内不套滚动区。
  与网页版唯一的有意偏差：分组按日期**倒序**（今天在最上）。网页版是升序，
  但桌面是一整页滚动，刚加的待办若排到最底下，用户会以为没加上。

2026.12.07 二次改（用户 12-07「桌面端待办勾选不了啊，勾了会掉到底部，
两端都检查下」）：
  _toggle() 原来勾一下就调 render_list()，clear_layout() 把所有卡片
  setParent(None)+deleteLater，整页控件全部重建。两个后果：
    · 滚动区内容一瞬间塌成 0，QScrollArea 的 value 被钳到 0，重建后停在顶上；
    · 被点掉的勾选框销毁，Qt 把焦点派给下一个控件并 ensureWidgetVisible，
      于是滚到底部——用户看到的「掉到底部」就是这个。
  现在改成局部更新：只重画被点的那张卡（划线/颜色/逾期字），再改一次
  所在组的「已完成/总数」徽标，控件不销毁，滚动条与焦点都不动。
  兜底：万一找不到卡片引用（比如搜索态下数据被外部改过），才退回整页重排。
"""
import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QLineEdit, QComboBox, QCheckBox, QFrame, QLabel, QHBoxLayout, QPushButton, QVBoxLayout,
    QWidget,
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
        # 折叠状态：日期 -> 是否展开。只活在内存里，不写进数据文件
        self._open = {}
        # 2026.12.07 加：勾选时局部更新用的引用表。
        # id -> 条目卡；date -> (组头徽标 QLabel, 该组 items 列表)。
        # 只在 render_list() 里重建，别的任何时候都不用整页重排。
        self._card_by_id = {}
        self._groups = {}

        # ---- 添加行（日期跟着走，不再是筛选） ----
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

        self.date_edit = DateField()
        add_row.addWidget(self.date_edit)

        btn = self.primary_btn("添加")
        btn.clicked.connect(self.add_todo)
        add_row.addWidget(btn)
        add_lay.addLayout(add_row)

        # ---- 搜索行（跨日期） ----
        _, flt_lay = self.card()
        flt_row = QHBoxLayout()
        flt_row.setSpacing(10)
        flt_row.addWidget(QLabel("搜索"))
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索待办…")
        self.search.setMaximumWidth(220)
        self.search.textChanged.connect(lambda *_: self.render_list())
        flt_row.addWidget(self.search)
        flt_row.addStretch(1)
        self.hint = QLabel("")
        self.hint.setObjectName("Dim")
        flt_row.addWidget(self.hint)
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

        # ---- 列表（整页一条滚动条，这里不再套滚动区） ----
        self.list_frame, self.list_lay = self.card()
        self.list_lay.setSpacing(10)

    # ---------- 数据 ----------
    def _cats(self) -> list:
        cats = self.ctx.data.get("todoCats")
        return cats if isinstance(cats, list) and cats else ["工作", "生活", "学习", "效率", "项目", "其他"]

    def _current_date(self) -> str:
        return self.date_edit.date()

    def _visible(self) -> list:
        """全部日期的待办，只被搜索框过滤。"""
        todos = [t for t in self.ctx.data.get("todos", []) if isinstance(t, dict)]
        kw = self.search.text().strip()
        if kw:
            todos = [t for t in todos if kw in str(t.get("text", ""))]
        return todos

    def add_todo(self) -> None:
        text = self.inp.text().strip()
        if not text:
            self.ctx.toast("先写点什么")
            return
        ds = self._current_date()
        self.ctx.data.setdefault("todos", []).append({
            "id": "t" + str(int(time.time() * 1000)),
            "text": text,
            "done": False,
            "date": ds,
            "type": self.type_box.currentText(),
        })
        self.inp.clear()
        self._open[ds] = True          # 新加的那天自动展开，不然看不见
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
        # 2026.12.02 加确认（台账 R38）：点一下就直接删、删完没法撤销。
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
        """勾选/取消勾选：只改这一张卡，不重排整页（滚动条与焦点都别动）。

        2026.12.07 改：原先是 self.render_list()，见文件头「二次改」。
        """
        todo["done"] = bool(checked)
        self.ctx.mark()
        card = self._card_by_id.get(str(todo.get("id")))
        if card is None:
            # 兜底：引用表里没有（例如数据被别处换过），只能整页重画
            self.render_list()
            return
        self._paint(card, todo)
        self._refresh_group_badge(str(todo.get("date") or ""))
        self.stat_label.setText(self._stat_text())

    def _delete(self, todo: dict) -> None:
        # 2026.12.02 加确认（台账 R39）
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

    # ---------- 渲染 ----------
    def render_list(self) -> None:
        clear_layout(self.list_lay)
        self._card_by_id = {}       # 旧卡已销毁，引用必须一起清掉
        self._groups = {}
        vis = self._visible()

        if not vis:
            empty = QLabel("还没有待办，先加一条" if not self.search.text().strip()
                           else "没有匹配的待办")
            empty.setObjectName("Dim")
            self.list_lay.addWidget(empty)
            self.stat_label.setText(self._stat_text())
            self.hint.setText("")
            return

        by_date = {}
        for t in vis:
            by_date.setdefault(str(t.get("date") or ""), []).append(t)

        today = today_str()
        for date in sorted(by_date.keys(), reverse=True):
            self.list_lay.addWidget(self._group_card(date, by_date[date], today))

        self.stat_label.setText(self._stat_text())
        days = len(by_date)
        self.hint.setText("共 %d 天" % days if days > 1 else "")

    def _group_card(self, date: str, items: list, today: str) -> QFrame:
        done_n = sum(1 for t in items if t.get("done"))
        opened = self._open.get(date)
        if opened is None:
            opened = (date == today)     # 默认只展开今天

        frame = QFrame()
        frame.setObjectName("TodoGroup")
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(6)

        head = QHBoxLayout()
        head.setSpacing(8)
        if not date:
            label = "未标日期"
        elif date == today:
            label = "📅 今天"
        else:
            label = "📅 " + self._cn_date(date)
        t_lab = QLabel(label)
        t_lab.setObjectName("H2")
        head.addWidget(t_lab)
        if date and date != today:
            d_lab = QLabel(date)
            d_lab.setObjectName("Dim")
            head.addWidget(d_lab)
        head.addStretch(1)

        badge = QLabel("%d/%d" % (done_n, len(items)))
        badge.setObjectName("Muted")
        head.addWidget(badge)
        # 2026.12.07 加：记下徽标与该组条目，勾选时原地改数字，不用重排整页
        self._groups[date] = (badge, items)

        arrow = QPushButton("▾" if opened else "▸")
        arrow.setObjectName("Ghost")
        arrow.setCursor(Qt.PointingHandCursor)
        arrow.setFixedWidth(26)
        head.addWidget(arrow)
        lay.addLayout(head)

        # 组体单独放一个 widget，折叠时一次隐藏
        body_w = QWidget()
        body = QVBoxLayout(body_w)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(4)

        # 组内按分类分小节，分类顺序跟随设置页
        by_type = {}
        for t in items:
            by_type.setdefault(str(t.get("type") or "").strip() or "未分类", []).append(t)
        cats = self._cats()
        order = cats + [k for k in by_type.keys() if k not in cats]
        for type_name in order:
            group = by_type.get(type_name)
            if not group:
                continue
            sub = QLabel("# " + type_name)
            sub.setObjectName("Dim")
            sub.setContentsMargins(2, 4, 0, 0)
            body.addWidget(sub)
            for t in group:
                body.addWidget(self._item_card(t))

        body_w.setVisible(opened)
        lay.addWidget(body_w)

        arrow.clicked.connect(lambda *_, k=date, w=body_w, a=arrow: self._fold(k, w, a))
        return frame

    def _fold(self, date: str, body_w: QWidget, arrow: QPushButton) -> None:
        now_open = not body_w.isVisible()
        body_w.setVisible(now_open)
        arrow.setText("▾" if now_open else "▸")
        self._open[date] = now_open

    @staticmethod
    def _cn_date(date: str) -> str:
        try:
            y, m, d = date.split("-")
            return "%d年%d月%d日" % (int(y), int(m), int(d))
        except Exception:
            return date

    def _item_card(self, t: dict) -> QFrame:
        """一条待办一张卡：第一层标题（勾选框 + 可换行文字），第二层类型、日期、删除。

        2026.12.07 改：原来把标题塞进 QCheckBox 的文字里，两个毛病——
        QCheckBox 不换行（长标题被截），QSS 的 text-decoration 对 QCheckBox 无效
        （勾了也没有划线，与网页版不一致）。现在勾选框只留方框，
        文字换成 QLabel，完成时用 QFont.setStrikeOut() 真划线。

        2026.12.07 二次改：样式统一由 _paint() 刷，card 上挂 _txt/_meta 两个引用，
        并登记到 _card_by_id，勾选时可以直接改这一张，不必整页重画。
        """
        done = bool(t.get("done"))
        frame = QFrame()
        frame.setObjectName("TodoCard")
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(11, 7, 7, 7)
        lay.setSpacing(1)

        top = QHBoxLayout()
        top.setSpacing(6)
        cb = QCheckBox()
        cb.setChecked(done)          # 先设状态再连信号，建卡时不会回调 _toggle
        cb.setCursor(Qt.PointingHandCursor)
        # 2026.12.07 修：原来是 stateChanged + `state == Qt.Checked`。
        # PySide6 的 stateChanged 传的是 int，跟 Qt.CheckState 枚举比恒不相等，
        # 于是「勾了」被当成「取消勾选」写回去——数据没变、划线不出现、徽标也不动，
        # 用户看到的就是「勾选不了」。改用 toggled(bool)，没有枚举坑。
        cb.toggled.connect(lambda checked, tt=t: self._toggle(tt, checked))
        top.addWidget(cb, 0, Qt.AlignTop)

        txt = QLabel(str(t.get("text", "")))
        txt.setWordWrap(True)
        top.addWidget(txt, 1)

        dele = self.ghost_btn("删除")
        dele.clicked.connect(lambda *_, tt=t: self._delete(tt))
        top.addWidget(dele, 0, Qt.AlignTop)
        lay.addLayout(top)

        meta = QLabel("")
        meta.setObjectName("Dim")
        # 与勾选框文字对齐：勾选框 15px 宽 + 6px 间距
        meta.setContentsMargins(21, 0, 0, 0)
        lay.addWidget(meta)

        frame._txt = txt
        frame._meta = meta
        self._card_by_id[str(t.get("id"))] = frame
        self._paint(frame, t)
        return frame

    @staticmethod
    def _meta_text(t: dict) -> tuple:
        """副信息一行（类型 · 日期），逾期追一句红字。返回 (文字, 是否逾期)。

        建卡和勾选后都走这里，两处口径不会分叉。
        """
        day = str(t.get("date", "") or "")
        met = []
        if str(t.get("type") or "").strip():
            met.append(str(t.get("type")))
        if day:
            met.append(day)
        text = " · ".join(met) or "—"
        overdue = bool(day) and not bool(t.get("done")) and day < today_str()
        if overdue:
            text += "  ·  已逾期"
        return text, overdue

    def _paint(self, frame: QFrame, t: dict) -> None:
        """按 done 状态刷一张卡：划线、灰字、完成底板、逾期提示。

        只改控件属性，不动布局、不重建控件——滚动条位置和焦点因此保持原样。
        """
        done = bool(t.get("done"))
        txt = frame._txt
        f = txt.font()
        f.setStrikeOut(done)
        txt.setFont(f)
        txt.setStyleSheet("color: #9CA3AF;" if done else "")

        text, overdue = self._meta_text(t)
        meta = frame._meta
        meta.setText(text)
        meta.setStyleSheet("color: #C0453E; font-size: 12px;" if overdue else "")

        frame.setProperty("done", "true" if done else "false")
        # QSS 里有 QFrame#TodoCard[done="true"]，改完属性必须重套样式才生效
        frame.style().unpolish(frame)
        frame.style().polish(frame)

    def _refresh_group_badge(self, date: str) -> None:
        """改所在组头的「已完成/总数」。items 与 _card_by_id 里的 todo 是同一批 dict。"""
        hit = self._groups.get(date)
        if not hit:
            return
        badge, items = hit
        done_n = sum(1 for t in items if t.get("done"))
        badge.setText("%d/%d" % (done_n, len(items)))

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
