# -*- coding: utf-8 -*-
"""公共小控件。

2026.12.02 新增 DateField（台账 R08）：待办页原来用 QDateEdit，
年份只能一年一年点箭头翻，也改不了键盘输入。这里换成「中文标签 +
点击弹日历 + 双击直接敲」的组合：
  · 中文标签始终带年份，跨年不会看错
  · 弹出的日历自带年份跳转（导航栏点年份即出年份表）
  · 双击标签变输入框，一次敲完整串（2026-12-02 / 2026年12月2日 /
    12-02 都认，只给「月-日」时按当年算）
"""
import datetime

from PySide6.QtCore import QDate, QPoint, QRect, Qt, Signal, QEvent, QTimer
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QApplication, QWidget, QGridLayout, QPushButton, QLineEdit, QDialog,
    QVBoxLayout, QHBoxLayout, QComboBox, QFormLayout, QLabel,
    QSpinBox, QFrame,
)


def iso_of(qd: QDate) -> str:
    return "%04d-%02d-%02d" % (qd.year(), qd.month(), qd.day())


def today_iso() -> str:
    return datetime.date.today().strftime("%Y-%m-%d")


class DateField(QWidget):
    """一个日期框：显示中文日期，点击开日历，双击直接输入。"""

    changed = Signal(str)          # 值变化时发出 YYYY-MM-DD

    def __init__(self, parent=None):
        super().__init__(parent)
        self._iso = today_iso()

        lay = QGridLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        self.btn = QPushButton(self._label())
        self.btn.setObjectName("DateField")
        self.btn.setCursor(Qt.PointingHandCursor)
        self.btn.setMinimumWidth(132)
        self.btn.setToolTip("单击选日期，双击直接输入（如 2026-12-02）")
        self.btn.clicked.connect(self.open_calendar)
        self.btn.installEventFilter(self)
        lay.addWidget(self.btn, 0, 0)

        self.edit = QLineEdit(self._iso)
        self.edit.setObjectName("DateFieldEdit")
        self.edit.setMinimumWidth(132)
        self.edit.setVisible(False)
        self.edit.installEventFilter(self)
        self.edit.returnPressed.connect(self._commit_text)
        # 失焦即提交；_commit_text 自带「不在编辑态就跳过」的保护，不会重复触发
        self.edit.editingFinished.connect(self._commit_text)
        lay.addWidget(self.edit, 0, 0)

    # ---------- 对外 ----------
    def date(self) -> str:
        return self._iso

    def set_date(self, iso: str, emit: bool = True) -> None:
        iso = str(iso or "").strip()
        if not iso:
            return
        changed = iso != self._iso
        self._iso = iso
        self.btn.setText(self._label())
        if changed and emit:
            self.changed.emit(iso)

    # ---------- 显示 ----------
    def _label(self) -> str:
        try:
            y, m, d = [int(x) for x in self._iso.split("-")]
            return "%d年%d月%d日" % (y, m, d)
        except Exception:
            return self._iso

    # ---------- 编辑态 ----------
    def eventFilter(self, obj, ev):
        # 注意：控件刚 addWidget 时就会收到事件，那时 self.edit 还没建出来，
        # 这里必须用 getattr 兜一下，否则构造函数直接抛 AttributeError
        edit = getattr(self, "edit", None)
        if obj is self.btn and ev.type() == QEvent.MouseButtonDblClick:
            self._start_edit()
            return True
        if edit is not None and obj is edit and isinstance(ev, QKeyEvent) and ev.key() == Qt.Key_Escape:
            self._end_edit()
            return True
        return super().eventFilter(obj, ev)

    def _start_edit(self) -> None:
        self.edit.setText(self._iso)
        self.btn.setVisible(False)
        self.edit.setVisible(True)
        self.edit.setFocus()
        self.edit.selectAll()

    def _end_edit(self) -> None:
        self.edit.setVisible(False)
        self.btn.setVisible(True)
        self.btn.setText(self._label())

    def _commit_text(self) -> None:
        if not self.edit.isVisible():
            return
        iso = self.parse(self.edit.text())
        if not iso:
            # 认不出来就还原，不弹窗打断——日期框天天在用，别为一次手滑挡路
            self._end_edit()
            return
        self._end_edit()
        self.set_date(iso)

    @staticmethod
    def parse(text: str) -> str:
        """把各种写法归一成 YYYY-MM-DD，认不出返回空串。"""
        s = (text or "").strip()
        if not s:
            return ""
        s = (s.replace("年", "-").replace("月", "-").replace("日", "")
              .replace("/", "-").replace(".", "-").replace(" ", ""))
        parts = [p for p in s.split("-") if p != ""]
        try:
            if len(parts) == 3:
                y, m, d = int(parts[0]), int(parts[1]), int(parts[2])
            elif len(parts) == 2:
                y, m, d = datetime.date.today().year, int(parts[0]), int(parts[1])
            elif len(parts) == 1 and len(parts[0]) == 8:
                y, m, d = int(parts[0][:4]), int(parts[0][4:6]), int(parts[0][6:])
            else:
                return ""
            return datetime.date(y, m, d).strftime("%Y-%m-%d")
        except Exception:
            return ""

    # ---------- 日历 ----------
    def open_calendar(self) -> None:
        """弹出日历浮层。

        2026.12.02 改（台账 R36）：原来是 QDialog + QCalendarWidget，整块原生
        Windows 皮肤（导航栏「十二月、2026」年份在后、表头红字、方角按钮），
        跟冉星的浅色圆角卡片不是一路。换成自绘的 CalendarPop，浮在日期框下方。

        浮层按日期框缓存一份：每次都新建再 deleteLater 会在事件处理中销毁握着
        焦点的 QLineEdit，本机实测抛 0x8001010d 直接崩进程；复用只改状态不重建。
        延迟导入是因为 calpop 里解析手输年月日时要回头用 DateField.parse。
        """
        from ui.calpop import CalendarPop
        pop = getattr(self, "_pop", None)
        if pop is None:
            pop = CalendarPop(self.window(), self._iso)
            pop.picked.connect(self.set_date)
            self._pop = pop
        else:
            pop.reset(self._iso)
        pop.open_near(self.btn)

    def hideEvent(self, ev) -> None:
        # 切页 / 关窗时把日历收掉，否则浮层会挂在窗口上跑到别的页面
        pop = getattr(self, "_pop", None)
        if pop is not None and pop.isVisible():
            pop.close_pop()
        super().hideEvent(ev)


# ---------------- 习惯打卡项的新增 / 编辑（台账 R04，2026.12.02） ----------------

# 与网页端 app.js 的 HI_EMOJIS 逐字一致：两端点同一个图标库，用户换端不会看到陌生图标
HABIT_EMOJIS = ["⭐", "💧", "🏃", "📚", "😴", "🧘", "🥗", "🎯", "🎵", "💪", "🌱", "🛏️"]


class HabitDialog(QDialog):
    """新建 / 编辑一个打卡项。

    只管「定义类」字段：name / emoji / target / category / planDays，
    打卡数（count / countDate / streak / lastDate）不在这里动，
    否则从编辑框保存一次就把历史记录覆盖了。
    字段名与网页端 addCheckin() 写入的完全一致，导出的 data.json 两端互通。
    """

    def __init__(self, cats, item=None, parent=None):
        super().__init__(parent)
        item = item or {}
        self.setWindowTitle("编辑打卡项" if item else "新建打卡项")
        self.setModal(True)
        self.setMinimumWidth(330)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 14, 16, 14)
        outer.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        self.name_edit = QLineEdit(str(item.get("name") or ""))
        self.name_edit.setMaxLength(12)
        self.name_edit.setPlaceholderText("如：早起、背单词")
        form.addRow(QLabel("名称"), self.name_edit)

        self.emoji_box = QComboBox()
        self.emoji_box.addItems(HABIT_EMOJIS)
        cur_emoji = str(item.get("emoji") or "")
        if cur_emoji and cur_emoji not in HABIT_EMOJIS:
            # 用户在网页端选过别的图标：保留它，别在桌面编辑一次就被改成默认
            self.emoji_box.addItem(cur_emoji)
        self.emoji_box.setCurrentText(cur_emoji or HABIT_EMOJIS[0])
        form.addRow(QLabel("图标"), self.emoji_box)

        self.target_box = QSpinBox()
        self.target_box.setRange(1, 99)
        try:
            self.target_box.setValue(max(1, int(item.get("target") or 1)))
        except Exception:
            self.target_box.setValue(1)
        form.addRow(QLabel("每天目标"), self.target_box)

        self.cat_box = QComboBox()
        self.cat_box.addItems([str(c) for c in (cats or [])] or ["生活"])
        cur_cat = str(item.get("category") or "")
        if cur_cat and cur_cat not in [str(c) for c in (cats or [])]:
            self.cat_box.addItem(cur_cat)
        self.cat_box.setCurrentText(cur_cat or self.cat_box.itemText(0))
        form.addRow(QLabel("分类"), self.cat_box)

        self.plan_box = QSpinBox()
        self.plan_box.setRange(0, 365)
        self.plan_box.setSpecialValueText("不设限")
        try:
            self.plan_box.setValue(max(0, int(item.get("planDays") or 0)))
        except Exception:
            self.plan_box.setValue(0)
        form.addRow(QLabel("计划天数"), self.plan_box)

        outer.addLayout(form)

        tip = QLabel("计划天数填 0 表示长期习惯，不设截止。")
        tip.setObjectName("Dim")
        tip.setWordWrap(True)
        outer.addWidget(tip)

        row = QHBoxLayout()
        row.addStretch(1)
        b_cancel = QPushButton("取消")
        b_ok = QPushButton("保存")
        b_ok.setObjectName("Primary")
        for b in (b_cancel, b_ok):
            b.setCursor(Qt.PointingHandCursor)
        row.addWidget(b_cancel)
        row.addWidget(b_ok)
        outer.addLayout(row)

        b_cancel.clicked.connect(self.reject)
        b_ok.clicked.connect(self._accept)
        self.name_edit.returnPressed.connect(self._accept)

    def _accept(self) -> None:
        if not self.name_edit.text().strip():
            self.name_edit.setFocus()
            return
        self.accept()

    def value(self) -> dict:
        return {
            "name": self.name_edit.text().strip(),
            "emoji": self.emoji_box.currentText() or HABIT_EMOJIS[0],
            "target": int(self.target_box.value()),
            "category": self.cat_box.currentText() or "生活",
            "planDays": int(self.plan_box.value()),
        }


class HelpPop(QWidget):
    """右上角「!」：鼠标停在按钮 0.5 秒弹出模型说明，移开按钮与浮层就收。

    为什么不用 QToolTip：tooltip 的延迟由系统主题定（约 0.7s 且不可控），
    也不支持鼠标移进浮层继续看、点不到里面的链接。

    2026.12.02 修（用户反馈「感叹号一直闪、显示不稳定」）：
      前两版把浮层做成独立窗口（先是 Qt.Popup，后改 Qt.Tool），坑是一样的——
      新窗口一 show，原窗口就收到一次 Leave，hover 状态被重置；定时看门狗
      随即判「不在按钮也不在浮层」，160ms 后把自己收掉。鼠标其实一动没动，
      于是又 Enter、又 0.5s 弹出，看到的就是一直闪。独立窗口还有第二个坑：
      QCursor.pos() 在窗口切换那一瞬可能读到别的坐标，判断更不可靠。
      现在改成 **同窗口子控件**：
        · 浮层挂在顶层窗口上，绝对定位 + raise_()，不产生新窗口，hover 不断；
        · 弹出后才装一个应用级鼠标移动 / 点击过滤器，用事件自带的全局坐标
          判断「在按钮矩形或浮层矩形内」，穿过中间 8px 空隙留 320ms 缓冲；
        · 浮层宽度不超过窗口，贴近底部时自动向上翻。
    """

    SHOW_MS = 500     # 悬停多久弹出（2026-11-30 定的 0.5 秒）
    HIDE_MS = 320     # 离开按钮与浮层多久收起（够慢速跨过中间 8px 空隙）

    def __init__(self, parent=None, title: str = "模型说明", px: int = 12):
        super().__init__(parent)
        self._px = px
        self._pop = None
        self._lab = None
        self._watching = False

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        self.btn = QPushButton("!")
        self.btn.setObjectName("HelpQ")
        self.btn.setFixedSize(26, 26)
        self.btn.setCursor(Qt.PointingHandCursor)
        self.btn.setToolTip(title)
        self.btn.setFocusPolicy(Qt.NoFocus)
        self.btn.clicked.connect(self.toggle)
        self.btn.installEventFilter(self)
        lay.addWidget(self.btn)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(self.SHOW_MS)
        self._timer.timeout.connect(self._show_pop)

        self._away = QTimer(self)
        self._away.setSingleShot(True)
        self._away.setInterval(self.HIDE_MS)
        self._away.timeout.connect(self.hide_pop)

    # ---------- 事件 ----------
    def eventFilter(self, obj, ev):
        t = ev.type()
        if obj is self.btn:
            if t == QEvent.Enter:
                self._away.stop()
                if not self._pop_visible():
                    self._timer.start()
            elif t == QEvent.Leave:
                self._timer.stop()
            return False
        if self._watching:
            if t == QEvent.MouseMove:
                if self._hit(ev.globalPosition().toPoint()):
                    self._away.stop()
                elif self._pop_visible() and not self._away.isActive():
                    self._away.start()
            elif t == QEvent.MouseButtonPress:
                if not self._hit(ev.globalPosition().toPoint()):
                    self.hide_pop()
            elif t == QEvent.WindowDeactivate and obj is self.window():
                self.hide_pop()
        return False

    def hideEvent(self, ev):
        self.hide_pop()
        super().hideEvent(ev)

    # ---------- 判定 ----------
    def _pop_visible(self) -> bool:
        return bool(self._pop is not None and self._pop.isVisible())

    def _hit(self, gp) -> bool:
        """全局坐标是否落在按钮或已展开的浮层里。"""
        if self.btn.isVisible():
            r = QRect(self.btn.mapToGlobal(QPoint(0, 0)), self.btn.size())
            if r.contains(gp):
                return True
        if self._pop_visible():
            r = QRect(self._pop.mapToGlobal(QPoint(0, 0)), self._pop.size())
            if r.contains(gp):
                return True
        return False

    def _watch_app(self, on: bool):
        app = QApplication.instance()
        if app is None:
            return
        if on and not self._watching:
            app.installEventFilter(self)
            self._watching = True
        elif not on and self._watching:
            app.removeEventFilter(self)
            self._watching = False

    # ---------- 浮层 ----------
    def _build_pop(self):
        from core import models
        # 同窗口子控件，不是顶层窗口：顶层窗口一 show 就会重置 hover（见类注释）
        pop = QFrame(self.window())
        pop.setObjectName("HelpPop")
        pop.hide()
        lay = QVBoxLayout(pop)
        lay.setContentsMargins(14, 12, 14, 12)
        lab = QLabel(models.rich_html(self._px))
        lab.setTextFormat(Qt.RichText)
        lab.setWordWrap(True)
        lab.setTextInteractionFlags(Qt.TextBrowserInteraction)
        lab.setOpenExternalLinks(True)
        lay.addWidget(lab)
        self._lab = lab
        return pop

    def _show_pop(self):
        if self._pop is None:
            self._pop = self._build_pop()
        win = self.window()
        pw = max(360, min(590, win.width() - 32))
        self._pop.setFixedWidth(pw)
        if self._lab is not None:
            self._lab.setFixedWidth(pw - 28)
        self._pop.adjustSize()
        pt = self.btn.mapTo(win, self.btn.rect().bottomRight())
        x = pt.x() - self._pop.width()
        y = pt.y() + 8
        x = max(8, min(x, win.width() - self._pop.width() - 8))
        if y + self._pop.height() > win.height() - 8:
            top = self.btn.mapTo(win, self.btn.rect().topLeft())
            y = max(8, top.y() - self._pop.height() - 8)
        self._pop.move(x, y)
        self._pop.show()
        self._pop.raise_()
        self._away.stop()
        self._watch_app(True)

    def hide_pop(self):
        self._timer.stop()
        self._away.stop()
        if self._pop is not None:
            self._pop.hide()
        self._watch_app(False)

    def toggle(self):
        if self._pop_visible():
            self.hide_pop()
        else:
            self._timer.stop()
            self._show_pop()
