# -*- coding: utf-8 -*-
"""设置页：数据的进出口、本机配置、快照回滚、错误记录。

这一页的存在意义是「出事了有地方查、换机了有地方搬」，不是装饰。
"""
import os
import subprocess
import sys
import tempfile
import urllib.parse

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QLabel, QLineEdit, QComboBox, QCheckBox, QColorDialog, QFileDialog, QListWidget,
    QListWidgetItem, QHBoxLayout, QVBoxLayout, QMessageBox, QWidget, QInputDialog,
    QDialog, QTextBrowser, QApplication, QRadioButton, QPushButton,
)

from ui.base import BasePage
from ui.pages.todo_page import clear_layout
from core.appinfo import VERSION, DATA_VERSION, BUILD_DATE, data_home
from core.api import health
from core.update import (
    fetch_manifest, is_newer, download, human_size, run_installer,
    run_installer_delayed, current_install_dir,
)
from ui.async_task import run_async

# 2026.12.06 新增（台账 R26）：主题色原来是六个 #RRGGBB 直接摆在选择框里，
# 没人记得住 #7C9CBF 是哪种蓝。改成「美术色名 + 色值」，末尾挂一个「调色盘…」
# 放开全色域——想要的颜色挑不出来时不必改代码。
ART_COLORS = [
    ("晴空蓝", "#6CB4EE"),
    ("远山蓝", "#5B8FF9"),
    ("雾霭蓝", "#7C9CBF"),
    ("藕荷紫", "#8E7CC3"),
    ("苔痕绿", "#5FB878"),
    ("陶土橘", "#E08A6A"),
    ("胭脂粉", "#D98BA6"),
    ("墨玉灰", "#4A5262"),
]
PICK_SENTINEL = "__pick__"


class SettingsPage(BasePage):
    title = "设置"

    def build(self):
        self._build_profile()
        self._build_data()
        self._build_snapshot()
        self._build_backend()
        self._build_link()
        self._build_errors()
        self._build_about()

    # ---------- 个人 ----------
    def _build_profile(self):
        _, lay = self.card("个人")
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(QLabel("昵称"))
        self.nick = QLineEdit()
        self.nick.setMaximumWidth(180)
        self.nick.editingFinished.connect(self._save_nick)
        row.addWidget(self.nick)

        row.addWidget(QLabel("主题色"))
        self.swatch = QLabel("")
        self.swatch.setFixedSize(18, 18)
        self.swatch.setStyleSheet("border-radius: 5px; border: 1px solid #D8DEE8;")
        self.color = QComboBox()
        self.color.setMinimumWidth(150)
        self._fill_colors()
        self.color.currentIndexChanged.connect(self._save_color)
        row.addWidget(self.color)
        row.addWidget(self.swatch)

        self.dark = QCheckBox("深色模式")
        self.dark.stateChanged.connect(self._save_dark)
        row.addWidget(self.dark)
        row.addStretch(1)
        lay.addLayout(row)

    # ---------- 主题色 ----------
    def _fill_colors(self):
        self.color.blockSignals(True)
        self.color.clear()
        for name, hexv in ART_COLORS:
            self.color.addItem("%s  %s" % (name, hexv), hexv)
        self.color.addItem("调色盘…", PICK_SENTINEL)
        self.color.blockSignals(False)

    def _select_color(self, hexv: str) -> None:
        """按色值选中；不在预设表里（自己挑的）就临时插一条「自定义」。"""
        hexv = str(hexv or "").strip().upper()
        if not hexv:
            return
        idx = -1
        for i in range(self.color.count()):
            if str(self.color.itemData(i) or "").upper() == hexv:
                idx = i
                break
        if idx < 0:
            idx = self.color.count() - 1        # 插在「调色盘…」前面
            self.color.insertItem(idx, "自定义  %s" % hexv, hexv)
        self.color.blockSignals(True)
        self.color.setCurrentIndex(idx)
        self.color.blockSignals(False)
        self._paint_swatch(hexv)

    def _paint_swatch(self, hexv: str) -> None:
        self.swatch.setStyleSheet(
            "border-radius: 5px; border: 1px solid #D8DEE8; background: %s;" % (hexv or "#6CB4EE"))

    def _save_color(self, _idx: int = 0):
        val = str(self.color.currentData() or "")
        if val == PICK_SENTINEL:
            self._open_picker()
            return
        if not val:
            return
        self.ctx.config.set("theme_color", val)
        self._paint_swatch(val)
        self._apply_theme()

    def _open_picker(self):
        """调色盘：全色域挑一个，挑完记成「自定义」并立刻生效。"""
        cur = QColor(str(self.ctx.config.get("theme_color") or "#6CB4EE"))
        c = QColorDialog.getColor(cur, self, "选一个主题色")
        if not c.isValid():
            # 取消就退回当前生效的那个，不能停在「调色盘…」这一项上
            self._select_color(str(self.ctx.config.get("theme_color") or "#6CB4EE"))
            return
        hexv = c.name().upper()
        self._select_color(hexv)
        self.ctx.config.set("theme_color", hexv)
        self._apply_theme()
        self.ctx.toast("主题色已改为 %s" % hexv)

    def _save_nick(self):
        text = self.nick.text().strip() or "小伙伴"
        self.ctx.data["nickname"] = text
        self.ctx.mark()
        self.ctx.toast("昵称已保存")

    def _save_dark(self):
        self.ctx.config.set("dark", self.dark.isChecked())
        self._apply_theme()

    def _apply_theme(self):
        fn = getattr(self.ctx, "apply_theme_fn", None)
        if fn:
            fn()

    # ---------- 数据 ----------
    def _build_data(self):
        _, lay = self.card("数据")
        lay.addWidget(self.muted(
            "跟网页端同一套：一颗「导出报告」，一颗「导入报告」。"
            "报告 .html 两端互相都读得懂，导入前会自动留快照。"))

        # 数据目录（R11）：可以指到别的盘或同步盘，改的时候把现有数据一起搬过去
        dir_row = QHBoxLayout()
        dir_row.setSpacing(8)
        dir_row.addWidget(QLabel("数据目录"))
        self.dir_label = QLineEdit()
        self.dir_label.setReadOnly(True)
        self.dir_label.setPlaceholderText("默认位置")
        dir_row.addWidget(self.dir_label, 1)
        b_pick = self.ghost_btn("更改…")
        b_pick.clicked.connect(self.change_data_dir)
        dir_row.addWidget(b_pick)
        b_open = self.ghost_btn("打开")
        b_open.clicked.connect(self.open_data_dir)
        dir_row.addWidget(b_open)
        lay.addLayout(dir_row)

        # 2026.12.06 改（A90 / 长期口径）：三颗按钮收成两颗，导出走两版制弹窗
        row = QHBoxLayout()
        b_rep = self.primary_btn("📤 导出报告")
        b_rep.clicked.connect(self.do_export_report)
        row.addWidget(b_rep)
        b_imp = self.primary_btn("📥 导入报告")
        b_imp.clicked.connect(self.do_import)
        row.addWidget(b_imp)
        row.addStretch(1)
        lay.addLayout(row)

        self.data_state = QLabel("")
        self.data_state.setObjectName("Dim")
        lay.addWidget(self.data_state)

        # 2026.12.16 增（C1-3 恢复码）：搬运版报告的信封 B 段用这串码封，
        # 换机器 / 换账户打不开报告时输它。码存在数据目录的 recover.json（DPAPI 加密），
        # 平时只显示指纹，点按钮才解密显示原码。
        self.code_state = QLabel("")
        self.code_state.setObjectName("Dim")
        lay.addWidget(self.code_state)
        row2 = QHBoxLayout()
        b_show = self.ghost_btn("查看恢复码")
        b_show.clicked.connect(self.show_recover_code)
        row2.addWidget(b_show)
        b_reset = self.ghost_btn("重设恢复码")
        b_reset.clicked.connect(self.reset_recover_code)
        row2.addWidget(b_reset)
        row2.addStretch(1)
        lay.addLayout(row2)

        # 2026.12.16 增（C2-1 / C2-2 信任列表）：认过的签名机，导入时只报名字；
        # 没认过的会提示陌生，标了「永不信任」的连确认都不给。名字随时能改。
        lay.addSpacing(10)
        tt = QLabel("信任的设备")
        lay.addWidget(tt)
        self.trust_state = QLabel("")
        self.trust_state.setObjectName("Dim")
        self.trust_state.setWordWrap(True)
        lay.addWidget(self.trust_state)
        self.trust_box = QVBoxLayout()
        self.trust_box.setContentsMargins(0, 0, 0, 0)
        self.trust_box.setSpacing(6)
        lay.addLayout(self.trust_box)

    def show_recover_code(self):
        from core import recover
        try:
            code = recover.load_code(self.ctx.store.dir)
            fp = recover.load_fp(self.ctx.store.dir)
        except Exception as e:
            QMessageBox.warning(self, "恢复码", str(e))
            return
        if not code:
            ret = QMessageBox.question(
                self, "恢复码",
                "本机还没有恢复码。现在生成一份？\n\n"
                "生成后请抄下来存好：换机器、换账户打开搬运版报告要靠它。",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
            if ret != QMessageBox.Yes:
                return
            try:
                code, fp = recover.ensure_code(self.ctx.store.dir)
            except Exception as e:
                QMessageBox.warning(self, "恢复码", "生成失败：" + str(e))
                return
        QMessageBox.information(
            self, "恢复码",
            "恢复码（指纹 %s）：\n\n%s\n\n换机器或换账户打不开报告时，输这串就行。"
            "大小写、连字符都不计较。" % (fp, code))
        self.refresh()

    def reset_recover_code(self):
        from core import recover
        ret = QMessageBox.question(
            self, "重设恢复码",
            "会换一份新码。之后导出的报告用新码，\n"
            "但以前导出的报告还是只能用旧码打开（不会回头改封）。\n继续？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if ret != QMessageBox.Yes:
            return
        old_fp = recover.load_fp(self.ctx.store.dir)
        try:
            code, fp = recover.reset_code(self.ctx.store.dir)
        except Exception as e:
            QMessageBox.warning(self, "恢复码", "重设失败：" + str(e))
            return
        QMessageBox.information(
            self, "恢复码",
            "已重设（旧指纹 %s → 新指纹 %s）：\n\n%s\n\n旧报告还是用旧码。" % (old_fp or "-", fp, code))
        self.refresh()

    def refresh_trust(self):
        """按名单重建「信任的设备」那几行（C2-1 / C2-2）。

        每行一台：名字 + 指纹前八位 + 状态，右边三颗小按钮——改名、移出、永不相信。
        没有设备时只说一句「还空着」，不摆空表格。
        """
        from core import trust
        while self.trust_box.count():
            item = self.trust_box.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        rows = trust.devices(self.ctx.store.dir)
        self.trust_state.setText(
            ("认过 %d 台：它们导出的报告只报名字，没认过的会提示陌生" % len(rows)) if rows else
            "还空着：第一次导入别人的报告时会问一句要不要认这台机器")
        for rec in rows:
            fp = str(rec.get("fp") or "")
            box = QWidget()
            h = QHBoxLayout(box)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(8)
            state = ("永不信任" if rec.get("deny") else ("本机" if rec.get("self") else "已信任"))
            used = str(rec.get("used") or "").replace("T", " ")[:16]
            # 2026.12.16 增（方案 15.2）：平台上屏，让人一眼分出桌面/网页两条
            plat = str(rec.get("platform") or "").strip()
            lab = QLabel("%s　%s%s%s" % (rec.get("name") or "未命名",
                                        ("·" + plat + "　") if plat else "　",
                                        state,
                                        ("　" + used) if used else ""))
            lab.setObjectName("Dim" if rec.get("deny") else "")
            h.addWidget(lab, 1)
            b_rename = self.ghost_btn("改名")
            b_rename.clicked.connect(lambda _=False, f=fp: self.trust_rename(f))
            h.addWidget(b_rename)
            b_del = self.ghost_btn("移出")
            b_del.clicked.connect(lambda _=False, f=fp: self.trust_remove(f))
            h.addWidget(b_del)
            b_deny = self.ghost_btn("恢复信任" if rec.get("deny") else "永不相信")
            b_deny.clicked.connect(lambda _=False, f=fp, d=bool(rec.get("deny")): self.trust_toggle(f, d))
            h.addWidget(b_deny)
            self.trust_box.addWidget(box)

    def trust_rename(self, fp: str):
        from core import trust
        old = ""
        for rec in trust.devices(self.ctx.store.dir):
            if str(rec.get("fp")) == fp:
                old = str(rec.get("name") or "")
        name, okk = QInputDialog.getText(self, "改名", "给这台设备起个名字：",
                                         QLineEdit.Normal, old)
        if not okk or not str(name).strip():
            return
        if trust.rename(fp, str(name).strip(), self.ctx.store.dir):
            self.refresh_trust()

    def trust_remove(self, fp: str):
        from core import trust
        ret = QMessageBox.question(
            self, "移出信任列表",
            "移出之后，这台机器再导出报告会被当成陌生设备重新提示。\n继续？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if ret != QMessageBox.Yes:
            return
        trust.remove(fp, self.ctx.store.dir)
        self.refresh_trust()

    def trust_toggle(self, fp: str, denied: bool):
        from core import trust
        if denied:
            trust.add(fp, "", self.ctx.store.dir, note="恢复信任")
            self.refresh_trust()
            return
        ret = QMessageBox.question(
            self, "标为永不信任",
            "这台机器以后导出的报告会被直接拒收，连确认框都不给。\n"
            "（它自己的数据不受影响，只是本机不收。）继续？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if ret != QMessageBox.Yes:
            return
        name = ""
        for rec in trust.devices(self.ctx.store.dir):
            if str(rec.get("fp")) == fp:
                name = str(rec.get("name") or "")
        trust.deny(fp, self.ctx.store.dir, name)
        self.refresh_trust()

    def change_data_dir(self):
        path = QFileDialog.getExistingDirectory(self, "选择数据目录", self.ctx.store.dir)
        if not path:
            return
        ret = QMessageBox.question(
            self, "更改数据目录",
            "会把当前的 data.json、备份和快照复制到：\n%s\n\n"
            "旧目录不会删除，确认没问题后你自己清理。继续？" % path,
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if ret != QMessageBox.Yes:
            return
        ok, msg = self.ctx.store.relocate(path)
        if ok:
            self.ctx.config.set("data_dir", path)
            self.refresh()
        QMessageBox.information(self, "数据目录", msg)

    def do_export_report(self):
        from core import report_html
        dlg = ReportDialog(self, str(self.ctx.data.get("nickname") or "小伙伴"))
        if dlg.exec() != QDialog.Accepted:
            return
        mode, purpose, cats = dlg.result_opts()
        default = os.path.join(os.path.expanduser("~"), report_html.file_name(mode))
        path, _ = QFileDialog.getSaveFileName(self, "导出报告", default, "HTML (*.html)")
        if not path:
            return
        # 2026.12.06 增（设置随报告同步）：桌面真正的设置存在 config 里
        # （theme_color / dark），data 里那两个字段只是默认值。导出前把 config 的
        # 现状盖进副本，报告带的才是用户当前的设置，不是出厂灰。
        data = dict(self.ctx.data)
        data["themeColor"] = str(self.ctx.config.get("theme_color") or "#6CB4EE")
        data["darkMode"] = bool(self.ctx.config.get("dark"))
        # 【2026.12.16 新增】带上数据目录：签名密钥就存在那（report_key.json）
        ok, msg = report_html.write(path, data,
                                    str(self.ctx.data.get("nickname") or ""),
                                    mode=mode, purpose=purpose, cats=cats,
                                    data_dir=getattr(self.ctx.store, "dir", ""))
        self.data_state.setText(msg)
        self.ctx.toast(msg if ok else "导出失败")

    def do_import(self):
        # 2026.12.06 改（A90）：报告 .html 与老 .json 备份都能导入，按后缀分流
        path, _ = QFileDialog.getOpenFileName(
            self, "导入报告", "",
            "冉星报告 / 备份 (*.html *.htm *.json);;所有文件 (*)")
        if not path:
            return
        # 2026.12.16 改（C1-4）：风险说明与确认统一由 ctx.apply_import 的体检弹框来问
        ok, msg = self.ctx.apply_import(path, parent=self)
        self.data_state.setText(msg)
        if ok:
            self.refresh()
        QMessageBox.information(self, "导入", msg)

    def open_data_dir(self):
        try:
            if sys.platform == "win32":
                os.startfile(data_home())
            else:
                subprocess.Popen(["explorer", data_home()])
        except Exception as e:
            self.ctx.toast("打不开目录：" + str(e))

    # ---------- 快照 ----------
    def _build_snapshot(self):
        _, lay = self.card("数据快照")
        lay.addWidget(self.muted("每天第一份自动留档，保留最近 7 份。回滚前会先把现状存一份，所以回滚本身也可退。"))
        self.snap_list = QListWidget()
        self.snap_list.setMaximumHeight(120)
        self.snap_list.setCursor(Qt.PointingHandCursor)
        lay.addWidget(self.snap_list)
        row = QHBoxLayout()
        row.addStretch(1)
        b_refresh = self.ghost_btn("刷新列表")
        b_refresh.clicked.connect(self.refresh_snapshots)
        row.addWidget(b_refresh)
        b_restore = self.ghost_btn("回滚到选中")
        b_restore.clicked.connect(self.do_restore)
        row.addWidget(b_restore)
        lay.addLayout(row)

    def refresh_snapshots(self):
        self.snap_list.clear()
        items = self.ctx.store.list_snapshots()
        if not items:
            QListWidgetItem("（还没有快照，保存过一次数据就会自动生成）", self.snap_list)
            return
        for it in items:
            QListWidgetItem("%s    %s" % (it["day"], it["ts"] or ""), self.snap_list)

    def do_restore(self):
        cur = self.snap_list.currentItem()
        if not cur:
            return
        day = cur.text().split("    ")[0].strip()
        ret = QMessageBox.question(self, "确认回滚",
                                   "用 %s 的快照覆盖当前数据？\n当前数据会先存进今天的快照。" % day,
                                   QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if ret != QMessageBox.Yes:
            return
        ok, msg = self.ctx.store.restore(day)
        if ok:
            reload_all = getattr(self.ctx, "reload_all_fn", None)
            if reload_all:
                reload_all()
        QMessageBox.information(self, "回滚", msg)

    # ---------- 后端 ----------
    def _build_backend(self):
        _, lay = self.card("后端与凭证")
        row = QHBoxLayout()
        row.addWidget(QLabel("后端地址"))
        self.api_base = QLineEdit()
        self.api_base.setPlaceholderText("https://… 或 http://127.0.0.1:8080")
        row.addWidget(self.api_base, 1)
        b_test = self.ghost_btn("测试连通")
        b_test.clicked.connect(self.test_backend)
        row.addWidget(b_test)
        lay.addLayout(row)
        self.api_state = QLabel("")
        self.api_state.setObjectName("Dim")
        lay.addWidget(self.api_state)

        row2 = QHBoxLayout()
        row2.addWidget(QLabel("舞萌 Token"))
        self.mm_token = QLineEdit()
        self.mm_token.setPlaceholderText("水鱼查分器的 import token")
        row2.addWidget(self.mm_token, 1)
        lay.addLayout(row2)

        row3 = QHBoxLayout()
        row3.addWidget(QLabel("舞立方 Token"))
        self.dc_token = QLineEdit()
        row3.addWidget(self.dc_token, 1)
        row3.addWidget(QLabel("UserID"))
        self.dc_uid = QLineEdit()
        self.dc_uid.setMaximumWidth(140)
        row3.addWidget(self.dc_uid)
        lay.addLayout(row3)

        row4 = QHBoxLayout()
        row4.addStretch(1)
        b_save = self.primary_btn("保存")
        b_save.clicked.connect(self.save_backend)
        row4.addWidget(b_save)
        lay.addLayout(row4)

    def save_backend(self):
        cfg = self.ctx.config
        cfg.set("api_base", self.api_base.text().strip())
        cfg.set("maimai_token", self.mm_token.text().strip())
        cfg.set("dc_token", self.dc_token.text().strip())
        cfg.set("dc_user_id", self.dc_uid.text().strip())
        self.ctx.toast("已保存")

    def test_backend(self):
        base = self.api_base.text().strip()
        if not base:
            self.api_state.setText("先填地址")
            return
        self.api_state.setText("正在测…")
        run_async(lambda: health(base),
                  lambda obj: self.api_state.setText("通了：%s" % str(obj)[:120]),
                  lambda err: self.api_state.setText("不通：" + err))

    # ---------- 联动 ----------
    def _build_link(self):
        _, lay = self.card("英雄联盟联动")
        lay.addWidget(self.muted(
            "勾选后，开机时会在后台留一个小尾巴：它不占窗口，只盯着英雄联盟客户端，"
            "你一开游戏，它就把冉星拉起来并直接跳到「游戏数据 › 英雄联盟」。"))
        self.auto_lol = QCheckBox("启动英雄联盟时自动打开冉星")
        self.auto_lol.stateChanged.connect(self._toggle_autostart)
        lay.addWidget(self.auto_lol)

    def _toggle_autostart(self):
        from core import autostart
        want = self.auto_lol.isChecked()
        ok = autostart.enable() if want else autostart.disable()
        if not ok:
            self.auto_lol.blockSignals(True)
            self.auto_lol.setChecked(not want)
            self.auto_lol.blockSignals(False)
            self.ctx.toast("设置失败，可能被安全软件拦了")
        else:
            self.ctx.toast("已开启，开机后自动待命" if want else "已关闭")

    # ---------- 错误 ----------
    def _build_errors(self):
        _, lay = self.card("最近错误")
        lay.addWidget(self.muted("只要页面里出错，这里就会留下最近 5 条，顶部黄条也会亮一次。"))
        self.err_box = QVBoxLayout()
        self.err_box.setSpacing(4)
        lay.addLayout(self.err_box)
        row = QHBoxLayout()
        row.addStretch(1)
        b_log = self.ghost_btn("打开运行日志")
        b_log.clicked.connect(self.open_log)
        row.addWidget(b_log)
        b_clear = self.ghost_btn("清空记录")
        b_clear.clicked.connect(self.clear_errors)
        row.addWidget(b_clear)
        lay.addLayout(row)

    def render_errors(self):
        clear_layout(self.err_box)
        items = self.ctx.hub.list_recent()
        if not items:
            self.err_box.addWidget(self.dim("没有记录"))
            return
        for it in items:
            lab = QLabel("[%s] %s  %s" % (it.get("k", ""), it.get("t", ""), str(it.get("m", ""))[:80]))
            lab.setWordWrap(True)
            lab.setObjectName("Muted")
            self.err_box.addWidget(lab)

    def clear_errors(self):
        self.ctx.hub.clear()
        self.render_errors()
        self.ctx.toast("已清空错误记录")

    def open_log(self):
        try:
            os.startfile(self.ctx.hub.log_path)
        except Exception as e:
            self.ctx.toast("打不开日志：" + str(e))

    # ---------- 关于 ----------
    def _build_about(self):
        _, lay = self.card("关于")
        lab = QLabel("冉星 Novarise 桌面版   v%s\n构建日期 %s   数据结构版本 %s\n"
                     "数据目录 %s" % (VERSION, BUILD_DATE, DATA_VERSION, data_home()))
        lab.setObjectName("Muted")
        lab.setWordWrap(True)
        lay.addWidget(lab)

        self.log_brief = QLabel("")
        self.log_brief.setObjectName("Dim")
        self.log_brief.setWordWrap(True)
        lay.addWidget(self.log_brief)

        row = QHBoxLayout()
        row.addStretch(1)
        b = self.ghost_btn("看更新日志")
        b.clicked.connect(self.show_changelog)
        row.addWidget(b)
        lay.addLayout(row)

        self._build_update(lay)

    # ---------- 更新 ----------
    def _build_update(self, parent_lay):
        """更新这一块单独一层：源地址、自动检查、检查按钮、下载并安装。

        更新源是一份静态 JSON（格式见 core/update.py 顶部注释），
        没服务器也能用——往 GitHub Pages 放一个文件就行。
        """
        from PySide6.QtWidgets import QFrame
        line = QFrame()
        line.setObjectName("Sep")          # 主题里已有的 1px 分隔线
        parent_lay.addWidget(line)

        head = QLabel("软件更新")
        head.setObjectName("H2")
        parent_lay.addWidget(head)

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(QLabel("更新源"))
        self.update_url = QLineEdit()
        self.update_url.setPlaceholderText("https://…/update.json（留空会恢复出厂地址）")
        row.addWidget(self.update_url, 1)
        self.auto_update = QCheckBox("启动时自动检查")
        row.addWidget(self.auto_update)
        parent_lay.addLayout(row)

        self.update_state = QLabel("")
        self.update_state.setObjectName("Dim")
        self.update_state.setWordWrap(True)
        parent_lay.addWidget(self.update_state)

        row2 = QHBoxLayout()
        row2.addStretch(1)
        self.btn_check = self.ghost_btn("检查更新")
        self.btn_check.clicked.connect(self.check_update)
        row2.addWidget(self.btn_check)
        self.btn_install = self.primary_btn("下载并安装")
        self.btn_install.setVisible(False)
        self.btn_install.clicked.connect(self.install_update)
        row2.addWidget(self.btn_install)
        parent_lay.addLayout(row2)

        self._manifest = None
        self._dl_dest = ""
        # 下载进度靠轮询 .part 文件大小，不跨线程碰控件
        self._dl_timer = QTimer(self)
        self._dl_timer.setInterval(600)
        self._dl_timer.timeout.connect(self._tick_download)

    def save_update(self):
        cfg = self.ctx.config
        cfg.set("update_url", self.update_url.text().strip())
        cfg.set("auto_update_check", bool(self.auto_update.isChecked()))

    def check_update(self, silent: bool = False):
        self.save_update()
        url = self.update_url.text().strip()
        if not url:
            self.update_state.setText("没填更新源，检查不了。填完点一次「检查更新」。")
            self.btn_install.setVisible(False)
            return
        self.btn_check.setEnabled(False)
        self.btn_install.setVisible(False)
        self.update_state.setText("正在检查…")
        run_async(lambda: fetch_manifest(url), self._on_manifest, self._on_manifest_fail)

    def _on_manifest(self, m):
        from core.appinfo import VERSION as cur
        self.btn_check.setEnabled(True)
        self._manifest = m
        if not is_newer(m["version"], cur):
            self.update_state.setText("已是最新（当前 v%s，更新源最新 v%s）。" % (cur, m["version"]))
            self.btn_install.setVisible(False)
            return
        bits = ["发现新版本 v%s（当前 v%s）" % (m["version"], cur)]
        if m["size"]:
            bits.append("大小 %s" % human_size(m["size"]))
        if not m["sha256"]:
            bits.append("清单未给校验值，下载后无法校验")
        if m["notes"]:
            bits.append(m["notes"])
        self.update_state.setText("；".join(bits))
        self.btn_install.setVisible(True)

    def _on_manifest_fail(self, err: str):
        self.btn_check.setEnabled(True)
        self.update_state.setText("检查失败：" + err)

    def install_update(self):
        m = getattr(self, "_manifest", None)
        if not m:
            return
        from core.appinfo import VERSION as cur
        if not is_newer(m["version"], cur):
            self.update_state.setText("已经是最新版了。")
            return
        inst_dir = current_install_dir()
        if not inst_dir:
            QMessageBox.information(self, "开发态不自动装",
                                    "现在是源码态运行（没有打包成 exe），更新包装不进来。\n"
                                    "打包后的程序才会走「下载 → 校验 → 静默安装」。")
            return
        ret = QMessageBox.question(
            self, "安装 v%s" % m["version"],
            "会下载 %s 并静默安装到：\n%s\n\n装完冉星会自己关掉，重开就是新版本。继续？"
            % (human_size(m["size"]), inst_dir))
        if ret != QMessageBox.Yes:
            return

        name = os.path.basename(urllib.parse.urlparse(m["url"]).path) or ("novarise_%s.exe" % m["version"])
        dest = os.path.join(tempfile.gettempdir(), "novarise_update", name)
        self.btn_install.setEnabled(False)
        self.btn_check.setEnabled(False)
        self._dl_dest = dest
        self._dl_total = int(m["size"] or 0)
        self.update_state.setText("正在下载…")
        self._dl_timer.start()

        run_async(lambda: download(m["url"], dest, sha256=m["sha256"]),
                  lambda path: self._on_downloaded(path, m, inst_dir),
                  lambda err: self._on_download_fail(err))

    def _tick_download(self):
        part = self._dl_dest + ".part"
        try:
            got = os.path.getsize(part) if os.path.exists(part) else 0
        except OSError:
            got = 0
        if self._dl_total:
            self.update_state.setText("正在下载 %s / %s（%d%%）"
                                      % (human_size(got), human_size(self._dl_total),
                                         int(got * 100 / self._dl_total)))
        else:
            self.update_state.setText("正在下载 %s" % human_size(got))

    def _on_download_fail(self, err: str):
        self._dl_timer.stop()
        self.btn_install.setEnabled(True)
        self.btn_check.setEnabled(True)
        self.update_state.setText("下载失败：" + err)

    def _on_downloaded(self, path: str, m: dict, inst_dir: str):
        self._dl_timer.stop()
        self.update_state.setText("下载完成，正在准备安装…")
        # 2026.12.02 改（台账 R05）：原来先起安装器再 quit，安装器常常先撞上
        # 还在运行的 Novarise.exe，本机实测 180 秒都没覆盖成。改成让安装器延后
        # 2 秒启动、本程序立刻退出，覆盖时就没有占用。
        ok, err = run_installer_delayed(path, inst_dir, delay=2)
        if not ok:
            self.btn_install.setEnabled(True)
            self.btn_check.setEnabled(True)
            self.update_state.setText("准备安装失败：" + err)
            return
        QMessageBox.information(self, "准备安装",
                                "冉星会立刻关掉，约两秒后自动开始安装，全程无需点击。\n"
                                "装完从桌面重新打开就是 v%s。" % m["version"])
        QApplication.instance().quit()

    def show_changelog(self):
        """软件自己的版本日志，独立于台账。"""
        from core.changelog import read_text
        dlg = QDialog(self)
        dlg.setWindowTitle("冉星 更新日志")
        dlg.resize(560, 480)
        v = QVBoxLayout(dlg)
        box = QTextBrowser()
        box.setPlainText(read_text())
        v.addWidget(box)
        dlg.exec()

    def _refresh_log_brief(self):
        from core.changelog import latest_block
        self.log_brief.setText("最近更新：\n" + latest_block(3))

    # ---------- 刷新 ----------
    def refresh(self):
        self.nick.setText(str(self.ctx.data.get("nickname", "")))
        self.dir_label.setText(self.ctx.store.dir)
        self.dir_label.setToolTip(self.ctx.store.dir)
        self._select_color(str(self.ctx.config.get("theme_color") or "#6CB4EE"))
        self.dark.setChecked(bool(self.ctx.config.get("dark")))
        self.api_base.setText(str(self.ctx.config.get("api_base")))
        self.mm_token.setText(str(self.ctx.config.get("maimai_token")))
        self.dc_token.setText(str(self.ctx.config.get("dc_token")))
        self.dc_uid.setText(str(self.ctx.config.get("dc_user_id")))
        from core import autostart
        self.auto_lol.blockSignals(True)
        self.auto_lol.setChecked(autostart.is_enabled())
        self.auto_lol.blockSignals(False)
        self.update_url.setText(str(self.ctx.config.get("update_url") or ""))
        self.auto_update.setChecked(bool(self.ctx.config.get("auto_update_check")))
        self.refresh_snapshots()
        self.render_errors()
        self._refresh_log_brief()
        self.data_state.setText("待办 %d 条 · 打卡 %d 项 · 心情记录 %d 天" % (
            len(self.ctx.data.get("todos", [])),
            len(self.ctx.data.get("checkins", [])),
            len(self.ctx.data.get("mood", {})),
        ))
        from core import recover
        fp = recover.load_fp(self.ctx.store.dir)
        self.code_state.setText(
            ("恢复码指纹 %s（换机器开报告时输码）" % fp) if fp else
            "还没有恢复码：导出搬运版时会自动生成一份，请在「查看恢复码」里抄下存好")
        self.refresh_trust()


class ReportDialog(QDialog):
    """导出报告的两版制弹窗（与网页端 #rptSeg 那套一一对应，台账 A90）。

    搬运版：全部内容，只选用途（仅存放备份 / 传输到另一台设备）
    外发版：六类里勾要哪几类，其余记为省略，导入时不动
    """

    def __init__(self, parent=None, nickname: str = "小伙伴"):
        super().__init__(parent)
        from core import report_html
        self._cats = report_html.CATS
        self.setWindowTitle("导出报告")
        self.setMinimumWidth(430)

        v = QVBoxLayout(self)
        v.setSpacing(8)
        v.addWidget(QLabel("报告里显示：<b>%s</b>" % nickname))

        tip = QLabel("两个版本格式、版式完全一样，差别只在收了哪几类。文件自带数据段，"
                     "另一台设备/另一端导入这份 .html 就能接着用。")
        tip.setWordWrap(True)
        tip.setObjectName("Dim")
        v.addWidget(tip)

        v.addWidget(QLabel("版本"))
        self.rb_move = QRadioButton("搬运版 · 全部内容")
        self.rb_out = QRadioButton("外发版 · 只含勾选的类")
        self.rb_move.setChecked(True)
        v.addWidget(self.rb_move)
        v.addWidget(self.rb_out)

        self.move_box = QVBoxLayout()
        self.move_box.setContentsMargins(22, 0, 0, 0)
        self.rb_backup = QRadioButton("仅存放备份")
        self.rb_device = QRadioButton("传输到另一台设备")
        self.rb_backup.setChecked(True)
        self.move_box.addWidget(self.rb_backup)
        self.move_box.addWidget(self.rb_device)
        v.addLayout(self.move_box)

        self.out_box = QVBoxLayout()
        self.out_box.setContentsMargins(22, 0, 0, 0)
        self.out_cbs = []
        for cid, label, desc in self._cats:
            cb = QCheckBox("%s —— %s" % (label, desc))
            cb.setChecked(True)
            cb.toggled.connect(self._sync_hint)
            self.out_cbs.append((cid, cb))
            self.out_box.addWidget(cb)
        v.addLayout(self.out_box)

        self.hint = QLabel("")
        self.hint.setObjectName("Dim")
        self.hint.setWordWrap(True)
        v.addWidget(self.hint)

        row = QHBoxLayout()
        row.addStretch(1)
        b_cancel = QPushButton("取消")
        b_cancel.clicked.connect(self.reject)
        row.addWidget(b_cancel)
        self.b_ok = QPushButton("导出这一份")
        self.b_ok.setDefault(True)
        self.b_ok.clicked.connect(self._ok)
        row.addWidget(self.b_ok)
        v.addLayout(row)

        self.rb_move.toggled.connect(self._sync_mode)
        self._sync_mode()

    def _sync_mode(self):
        moving = self.rb_move.isChecked()
        self.move_box.setEnabled(moving)
        # 外发版才让勾类；搬运版全收，勾选框置灰但仍显示，免得用户以为丢了
        for _, cb in self.out_cbs:
            cb.setEnabled(not moving)
            if moving:
                cb.setChecked(True)
        self._sync_hint()

    def _sync_hint(self):
        if self.rb_move.isChecked():
            self.hint.setText("搬运版 = 全部六类，文件名带「搬运版」。")
        else:
            n = sum(1 for _, cb in self.out_cbs if cb.isChecked())
            self.hint.setText("外发版 = 勾了 %d 类，导入时没勾的类保持原样。文件名带「外发版」。" % n)
        self.b_ok.setEnabled(self.rb_move.isChecked() or any(cb.isChecked() for _, cb in self.out_cbs))

    def _ok(self):
        if self.rb_out.isChecked() and not any(cb.isChecked() for _, cb in self.out_cbs):
            QMessageBox.information(self, "导出报告", "外发版至少留一类，不然后面什么都没有。")
            return
        self.accept()

    def result_opts(self):
        from core import report_html
        if self.rb_move.isChecked():
            return ("move", "device" if self.rb_device.isChecked() else "backup",
                    list(report_html.CAT_IDS))
        cats = [cid for cid, cb in self.out_cbs if cb.isChecked()]
        return ("out", "backup", cats)