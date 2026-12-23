# -*- coding: utf-8 -*-
"""工作代理页：先选工作分类，再选具体事项。

为什么照「游戏数据」那套做两级：分类是稳定的，事项会长出来。一上来把
七八个事项平铺在下拉里，找起来费劲，后面再加就更乱。

数据源只认三种：
  local —— 读本机文件 / 本机已有数据，不联网、不要凭证
  api   —— 走后端接口
  todo  —— 已排期、还没接入，按钮直接禁用，绝不假装能拉

2026-12-23 加（R233）：商业版剥掉游戏模块后，同一位置换成这一页；分类与
事项按方案 V0.3 表 22 落。此刻是壳——页面、两级选择、数据源标注先定死，
具体功能按 P0 顺序接，所以按钮一律禁用并写明「待接入」，不给假数据。
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QLabel, QHBoxLayout, QVBoxLayout, QWidget

from ui.base import BasePage


# 分类顺序就是界面上的顺序，新分类加在这里即可
CATEGORY_ORDER = ["质量与台账", "设计出图", "测量与数据", "文档与报告", "知识检索"]

# (事项 id, 显示名, 数据源, 说明)
CATALOG = {
    "质量与台账": [
        ("r8d", "8D 报告", "local", "本机编辑与归档，不联网"),
        ("why5", "5WHY 分析", "local", "同上，挂在同一份问题记录下"),
        ("fai", "全尺寸检验报告", "local", "读本机测量数据出报告"),
        ("apqp", "APQP 台账", "local", "读本机台账与清单"),
    ],
    "设计出图": [
        ("hub", "轮毂建模", "local", "参数化出图，P0 先做这一件"),
        ("sheet", "钣金件建模", "todo", "已排期，尚未接入"),
    ],
    "测量与数据": [
        ("measure", "测量数据填入", "todo", "已排期，尚未接入"),
    ],
    "文档与报告": [
        ("report", "报告生成与保护", "local", "导出一份 HTML，带签名"),
    ],
    "知识检索": [
        ("kb", "标准与资料查询", "todo", "已排期，尚未接入"),
    ],
}

# 数据源 → 人话
SRC_LABEL = {
    "local": "本机数据，不联网",
    "api": "走后端接口",
    "todo": "已排期，还没接入",
}


class WorkPage(BasePage):
    title = "工作代理"

    def build(self):
        # ---- 两级选择 ----
        _, top = self.card("选择事项")
        row = QHBoxLayout()
        row.setSpacing(8)

        self.cat_box = QComboBox()
        self.cat_box.setMinimumWidth(120)
        for c in CATEGORY_ORDER:
            self.cat_box.addItem(c, c)
        row.addWidget(self.cat_box)

        self.item_box = QComboBox()
        self.item_box.setMinimumWidth(170)
        row.addWidget(self.item_box)

        self.open_btn = self.primary_btn("待接入")
        self.open_btn.setEnabled(False)
        row.addWidget(self.open_btn)

        row.addStretch(1)
        self.state = QLabel("")
        self.state.setObjectName("Muted")
        row.addWidget(self.state)
        top.addLayout(row)

        self.note = self.dim("")
        top.addWidget(self.note)

        # ---- 状态卡：选中项的四行 ----
        _, info = self.card("当前选中")
        self.kv = {}
        for key, name in (("cat", "分类"), ("item", "事项"),
                          ("src", "数据源"), ("state", "状态")):
            r = QHBoxLayout()
            r.setSpacing(10)
            k = QLabel(name)
            k.setObjectName("Dim")
            k.setFixedWidth(60)
            v = self.muted("")
            v.setTextInteractionFlags(Qt.TextSelectableByMouse)
            r.addWidget(k)
            r.addWidget(v, 1)
            info.addLayout(r)
            self.kv[key] = v

        # ---- 落地说明 ----
        _, tip = self.card("这一页现在是什么")
        tip.addWidget(self.muted(
            "骨架已就位：页面、两级选择、每个事项的数据源都按方案 V0.3 表 22 定下来了。\n"
            "具体功能一个都还没接，所以上面那颗按钮写着「待接入」并禁用——"
            "不会给你一个点了没反应、或者弹出假数据的按钮。\n"
            "接入顺序按 P0 走：轮毂建模 → 8D／5WHY／全尺寸 → APQP 台账 → 报告生成与保护 → 其余。"))

        self.cat_box.currentIndexChanged.connect(self._on_cat)
        self.item_box.currentIndexChanged.connect(self._on_item)
        self._on_cat(0)

    # ---------- 联动 ----------
    def _on_cat(self, _idx):
        cat = self.cat_box.currentData()
        self.item_box.blockSignals(True)
        self.item_box.clear()
        for iid, name, src, note in CATALOG.get(cat, []):
            self.item_box.addItem(name, (iid, src, note))
        self.item_box.blockSignals(False)
        if self.item_box.count():
            self._on_item(0)

    def _on_item(self, _idx):
        data = self.item_box.currentData()
        if not data:
            return
        iid, src, note = data
        self.note.setText(note)
        self.state.setText("")
        self.open_btn.setText("待接入")
        self.open_btn.setEnabled(False)

        self.kv["cat"].setText(str(self.cat_box.currentData() or ""))
        self.kv["item"].setText(self.item_box.currentText())
        self.kv["src"].setText("%s（%s）" % (src, SRC_LABEL.get(src, "")))
        self.kv["state"].setText("未接入 · 骨架阶段")

    # ---------- 对外 ----------
    def select_item(self, iid: str) -> bool:
        """按事项 id 选中（--goto=hub 走这里）。找不到返回 False。"""
        for ci, cat in enumerate(CATEGORY_ORDER):
            for ii, (i, _n, _s, _note) in enumerate(CATALOG.get(cat, [])):
                if i == iid:
                    self.cat_box.setCurrentIndex(ci)
                    self.item_box.setCurrentIndex(ii)
                    return True
        return False

    def refresh(self):
        pass
