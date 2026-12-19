# -*- coding: utf-8 -*-
"""冉星 · 桌面版入口。

启动顺序：单实例锁 → Qt 应用 → 主窗口。
单实例是必要的：两个实例同时写 data.json 会互相覆盖。
"""
import os
import subprocess
import sys
import tempfile

# 保证从任意目录双击都能 import 到同目录的 core / ui
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QLockFile, Qt, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from core.appinfo import APP_NAME, APP_EN, APP_TITLE


def _arg(name: str):
    """读命令行参数：--goto=lol 或 --goto lol 都认。"""
    for a in sys.argv[1:]:
        if a == "--" + name:
            return ""
        if a.startswith("--%s=" % name):
            return a.split("=", 1)[1]
    return None


def _launch_main(goto: str = "") -> None:
    """另起一个冉星主进程（守望模式用）。"""
    if getattr(sys, "frozen", False):
        cmd = [sys.executable]
    else:
        cmd = [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "main.py")]
    if goto:
        cmd.append("--goto=" + goto)
    subprocess.Popen(cmd, close_fds=True)


def _main_running() -> bool:
    """主程序是否已经在跑：靠它自己那把单实例锁判断。"""
    lock = QLockFile(os.path.join(tempfile.gettempdir(), "novarise_desktop.lock"))
    if lock.tryLock(0):
        lock.unlock()
        return False
    return True


def watch() -> int:
    """后台守望：不占窗口，每 3 秒看一眼英雄联盟客户端，出现就把主程序拉起来。

    这是「打开 LOL，冉星自己起来并跳到游戏数据 › 英雄联盟」的实现。
    只读进程列表，不注入、不改客户端。
    """
    app = QApplication(sys.argv)
    app.setApplicationName(APP_EN)
    app.setOrganizationName("Si00008")

    lock = QLockFile(os.path.join(tempfile.gettempdir(), "novarise_watch.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(200):
        return 0                      # 已经有一个守望在跑

    from core import lcu

    timer = QTimer()
    timer.setInterval(3000)

    def tick():
        try:
            if lcu.is_running() and not _main_running():
                _launch_main("lol")
        except Exception:
            pass

    timer.timeout.connect(tick)
    timer.start()
    try:
        return app.exec()
    finally:
        lock.unlock()


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_EN)
    # 故意不设 setApplicationDisplayName：Windows 会把它拼在窗口标题后面，
    # 变成「冉星 Novarise  1.0.0 - 冉星 Novarise」这种重复。
    app.setOrganizationName("Si00008")

    # 单实例：同一台电脑只允许开一个冉星
    lock_path = os.path.join(tempfile.gettempdir(), "novarise_desktop.lock")
    lock = QLockFile(lock_path)
    lock.setStaleLockTime(0)
    if not lock.tryLock(200):
        QMessageBox.information(None, APP_NAME, "冉星已经在运行了，切到那个窗口就行。")
        return 0

    try:
        from ui.main_window import MainWindow
        win = MainWindow()
        target = _arg("goto") or ""
        if target and not win.goto(target):
            win.toast("没有叫 %s 的页面" % target)
        win.show()
        return app.exec()
    except Exception as e:
        import traceback
        QMessageBox.critical(None, APP_NAME + " 启动失败",
                             "启动时出错：\n%s\n\n详情已写入日志。\n%s" % (e, traceback.format_exc(limit=3)))
        return 1
    finally:
        lock.unlock()


def selftest() -> int:
    """打包后自证：八个页面是否都装上了，有没有一页变成「加载失败」。

    为什么需要这个：页面是按字符串动态导入的，打包工具容易漏包；
    漏了程序照样能起，只是悄悄少几页——不主动检查是看不出来的。
    用法： Novarise.exe --selftest
    结果同时打印到标准输出并写入 %TEMP%\novarise_selftest.txt
    """
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    lines = []
    code = 1
    try:
        app = QApplication.instance() or QApplication([])
        from core.appinfo import VERSION, BUILD_DATE   # 2026.12.02 加（R05）：自检要能读出当前版本
        from ui.main_window import MainWindow, PAGE_REGISTRY, PlaceholderPage
        win = MainWindow()
        n = win.stack.count()
        bad = [getattr(win.stack.widget(i), "title", "?")
               for i in range(n) if isinstance(win.stack.widget(i), PlaceholderPage)]
        lines.append("版本 %s（构建 %s）" % (VERSION, BUILD_DATE))
        lines.append("页面数 %d / 注册表 %d" % (n, len(PAGE_REGISTRY)))
        # 2026.12.06（A97 加）：对局视图只进栈不进导航。三件事都得成立：
        # ① 栈比注册表多一页；② 导航行数与注册表一致（不能多出「对局」）；
        # ③ 进/回两个回调都挂上了，否则按钮点了没反应。
        okbp = (n == len(PAGE_REGISTRY) + 1
                and win.nav.count() == len(PAGE_REGISTRY)
                and getattr(win, "bp_page", None) is not None
                and callable(getattr(win.ctx, "open_bp", None))
                and callable(getattr(win.ctx, "open_game", None))
                and win._open_bp() is True and win._open_game() is True)
        lines.append("对局视图 %s（栈 %d 页 / 导航 %d 行）" % (
            "可开可回" if okbp else "异常", n, win.nav.count()))
        if win.nav.count():
            win.nav.setCurrentRow(0)
        lines.append("加载失败的页面: %s" % (bad if bad else "无"))
        # 2026.12.06（1.0.1019 加）：报告模板有没有打进包、数据段能不能回读
        # 报告改成「只出数据 + 内嵌网页版模板」，模板漏包时程序照跑、导出才炸，
        # 所以这里主动查一遍：模板在不在、导出 → 读回 → 数据对不对。
        from core import report_html as R
        js = R.web_js()
        okjs = len(js) > 20000 and "NvReport" in js
        lines.append("报告模板 %d B %s" % (len(js), "可用" if okjs else "缺失/过短"))
        okpay = False
        if okjs:
            sample = {"version": "2.4.12",
                      "todos": [{"id": "t1", "text": "自检", "done": False,
                                 "date": "2026-01-01", "type": "工作"}],
                      "quote": {"currentIdx": 0, "favorites": [{"text": "自检句"}]}}
            try:
                page = R.build_html(sample, "自检", mode="out", cats=["todo"])
                got = R.read_payload(page) or {}
                okpay = (got.get("schema") == R.RPT_SCHEMA
                         and isinstance(got.get("data"), dict)
                         and len(got["data"].get("todos") or []) == 1
                         and got.get("omitted"))
                lines.append("报告数据段 %s（%d B，省略 %d 类）" % (
                    "可回读" if okpay else "回读失败", len(page), len(got.get("omitted") or [])))
            except Exception as e:
                lines.append("报告数据段 异常: %r" % e)
            # 2026.12.16 增（C2-3）：信封必须在签名范围内。
            # 除了「正常导出要过」，还得故意把信封段抠掉——必须判不过，
            # 不然这条自检本身就是摆设。
            try:
                import re as _re
                import shutil as _sh
                _d = tempfile.mkdtemp(prefix="nv_env_")
                try:
                    _p = os.path.join(_d, "s.html")
                    _okk, _m = R.write(_p, sample, nickname="自检", mode="move", data_dir=_d)
                    with open(_p, "r", encoding="utf-8") as _f:
                        _h = _f.read()
                    _ok1, _w1 = R.check_scoped(_h, _d)
                    _cut = _re.sub(r'<script[^>]*id="%s"[^>]*>[\s\S]*?</script>' % R.ENV_ID,
                                   "", _h)
                    _ok2, _w2 = R.check_scoped(_cut, _d)
                    # 2026.12.16 增（方案 15.3）：设备清单也要在签名范围内。
                    # 同上，抠掉清单必须判不过，否则这条自检就是摆设。
                    _dev = R.read_dev(_h)
                    _cutd = _re.sub(r'<script[^>]*id="%s"[^>]*>[\s\S]*?</script>' % R.DEV_ID,
                                    "", _h)
                    _ok3, _w3 = R.check_scoped(_cutd, _d)
                    lines.append("信封在签名范围内 %s（正常导出=%s / 抠掉信封=%s）" % (
                        "可用" if (_okk and _ok1 and not _ok2) else "异常", _ok1, _ok2))
                    lines.append("设备清单在签名范围内 %s（本机「%s」·%d 台 / 抠掉清单=%s）" % (
                        "可用" if (isinstance(_dev, dict) and _ok1 and not _ok3) else "异常",
                        (str((_dev or {}).get("self", {}).get("name") or "-") if isinstance(_dev, dict) else "-"),
                        len([x for x in ((_dev or {}).get("list") or []) if isinstance(x, dict)]) if isinstance(_dev, dict) else 0,
                        _ok3))
                finally:
                    _sh.rmtree(_d, ignore_errors=True)
            except Exception as e:
                lines.append("信封在签名范围内 异常: %r" % e)
            # 【2026.12.19 增，方案 V7 表 23 / 15.4 引荐入伙】A 签凭证给 B，B 能用、别人不能用；
            # 改一个字段必须验不过（不然「凭证」就等于一张空白条）。
            try:
                import shutil as _sh2
                from core import invite as INV
                _root = tempfile.mkdtemp(prefix="nv_inv_")
                try:
                    _A = os.path.join(_root, "A")
                    _B = os.path.join(_root, "B")
                    _C = os.path.join(_root, "C")
                    for _x in (_A, _B, _C):
                        os.makedirs(_x, exist_ok=True)
                    from core import sign as _SG
                    _fa = _SG.identity(_A)["fp"]
                    _req, _e1 = INV.request_code(_B, name="自检-B", platform="桌面")
                    _tok, _e2 = INV.issue(_A, _req)
                    _okB, _mB = INV.accept(_tok, _B)
                    _okC, _mC = INV.accept(_tok, _C)
                    _env = __import__("json").loads(
                        INV._unb64u(_tok[len(INV.PREFIX_INVITE):]).decode("utf-8"))
                    _env["p"]["name"] = "改过的名字"
                    _bad = INV.PREFIX_INVITE + INV._b64u(
                        __import__("json").dumps(_env, ensure_ascii=False,
                                                 separators=(",", ":"), sort_keys=True).encode("utf-8"))
                    _okBad, _mBad = INV.accept(_bad, _B)
                    lines.append("引荐入伙 %s（本机入伙=%s / 别人凭证=%s / 改过名字=%s）" % (
                        "可用" if (_token_ok := (not _e1 and not _e2 and _okB and not _okC and not _okBad)) else "异常",
                        _okB, _okC, _okBad))
                finally:
                    _sh2.rmtree(_root, ignore_errors=True)
            except Exception as e:
                lines.append("引荐入伙 异常: %r" % e)
        # 2026.12.06（A53 加）：单场评分纯函数。分数只影响「看趋势」，算错了界面不会报错，
        # 所以把边界场次写死在这里：满分局必须 10.0/S，空场必须 0.0/C，
        # 没有时长的一场不能被 0 除拖成 C，脏数据（字符串/None）不能抛异常。
        from core import lcu_score as SC
        c_full = SC.score_match({"kills": 10, "deaths": 0, "assists": 20, "cs": 240,
                                 "damage": 30000, "duration_min": 30, "win": True})
        c_zero = SC.score_match({"kills": 0, "deaths": 0, "assists": 0, "cs": 0,
                                 "damage": 0, "duration_min": 0, "win": False})
        c_notime = SC.score_match({"kills": 3, "deaths": 1, "assists": 0, "cs": 200,
                                   "damage": 20000, "duration_min": 0, "win": True})
        c_norm = SC.score_match({"kills": 5, "deaths": 5, "assists": 5, "cs": 180,
                                 "damage": 18000, "duration_min": 30, "win": True})
        c_dirty = SC.score_match({"kills": "7", "deaths": None, "assists": 3, "cs": "150",
                                  "damage": None, "duration_min": 25, "win": 1})
        okscore = (c_full["score"] == 10.0 and c_full["grade"] == "S"
                   and c_zero["score"] == 0.0 and c_zero["grade"] == "C"
                   and c_notime["parts"]["has_time"] is False and c_notime["score"] == 3.5
                   and c_norm["grade"] == "B" and c_norm["score"] == 5.4
                   and c_dirty["score"] == 7.5 and c_dirty["grade"] == "A"
                   and c_full["note"] == SC.NOTE)
        lines.append("单场评分 %s（满分 %.1f/%s，空场 %.1f/%s，一般局 %.1f/%s，无时长 %.1f）" % (
            "可用" if okscore else "不符预期", c_full["score"], c_full["grade"],
            c_zero["score"], c_zero["grade"], c_norm["score"], c_norm["grade"],
            c_notime["score"]))
        # 2026.12.06（本轮设置随报告同步加）：四项设置只准在搬运版里出现。
        # 搬错方向就是隐私事故（外发版把头像/主题色带出去），所以写死三个断言：
        # 搬运版必须带、外发版必须没有、导入回读能拿到同一份值。
        oksettings = False
        try:
            s_sample = {"version": "2.4.12", "themeColor": "#F06292",
                        "darkMode": True, "avatar": "🐰",
                        "modules": {"todo": True, "habit": False}}
            mv = R.read_payload(R.build_html(s_sample, "自检", mode="move", cats=["todo"])) or {}
            out = R.read_payload(R.build_html(s_sample, "自检", mode="out", cats=["todo"])) or {}
            mv_life = (mv.get("data") or {})
            out_life = (out.get("data") or {})
            oksettings = (mv_life.get("themeColor") == "#F06292"
                          and mv_life.get("darkMode") is True
                          and (mv_life.get("modules") or {}).get("habit") is False
                          and "themeColor" not in out_life
                          and "darkMode" not in out_life
                          and "modules" not in out_life
                          and "avatar" not in out_life)
            lines.append("设置随报告 %s（搬运版带 %d 项，外发版 %d 项）" % (
                "可用" if oksettings else "不符预期",
                len([k for k in ("avatar", "themeColor", "darkMode", "modules") if k in mv_life]),
                len([k for k in ("avatar", "themeColor", "darkMode", "modules") if k in out_life])))
        except Exception as e:
            lines.append("设置随报告 异常: %r" % e)
        # 2026.12.06（本轮 A45/A46/A50/A56 加）：选人快照的纯函数。这些判断只在
        # 真机选人那几十秒里出现，错过就复现不了，所以把一份合成 session 写死在这里：
        # 席位归位（0-4 蓝 / 5-9 红）、三态（空/预选/锁定）、正在选的人、ban、倒计时，
        # 以及「对方只回 3 人」必须画出 5 行且缺的两行标 absent，不许补人。
        okcs = False
        try:
            from core import champ_select as CS
            from core import lcu_reason as RS
            from core import lcu
            sess = {
                "localPlayerCellId": 2,
                "timer": {"phase": "BAN_PICK", "adjustedTimeLeftInPhase": 27500,
                          "totalTimeInPhase": 30000},
                "myTeam": [
                    {"cellId": 0, "puuid": "p0", "summonerId": 10, "assignedPosition": "top",
                     "championPickIntent": 86},
                    {"cellId": 1, "puuid": "p1", "summonerId": 11, "assignedPosition": "",
                     "championPickIntent": 0},
                    {"cellId": 2, "puuid": "p2", "summonerId": 12, "assignedPosition": "middle",
                     "championPickIntent": 103},
                    {"cellId": 3, "puuid": "p3", "summonerId": 13, "assignedPosition": "bottom",
                     "championPickIntent": 0},
                    {"cellId": 4, "puuid": "p4", "summonerId": 14, "assignedPosition": "utility",
                     "championPickIntent": 0},
                ],
                "theirTeam": [
                    {"cellId": 5, "puuid": "e0", "summonerId": 20, "assignedPosition": "top"},
                    {"cellId": 6, "puuid": "e1", "summonerId": 21, "assignedPosition": "jungle"},
                    {"cellId": 7, "puuid": "e2", "summonerId": 22, "assignedPosition": "middle"},
                ],
                "actions": [
                    [{"actorCellId": 0, "type": "ban", "championId": 1, "completed": True},
                     {"actorCellId": 5, "type": "ban", "championId": 2, "completed": True}],
                    [{"actorCellId": 0, "type": "pick", "championId": 86, "completed": True},
                     {"actorCellId": 2, "type": "pick", "championId": 103, "completed": False,
                      "isInProgress": True},
                     {"actorCellId": 5, "type": "pick", "championId": 0, "completed": False},
                     {"actorCellId": 6, "type": "pick", "championId": 64, "completed": True}],
                ],
            }
            champs = {86: "青钢影", 103: "诡术妖姬", 64: "盲僧", 1: "黑暗之女", 2: "寒冰射手"}
            snap = CS.normalize(sess, champs=champs, names={"p0": "甲", "p1": "乙"},
                                party_puuids={"p1"})
            blue, red = snap["blue"], snap["red"]
            okcs = (
                snap["ok"] and snap["phase_label"] == "选人阶段" and snap["left"] == 28
                and len(blue) == 5 and len(red) == 5                      # A46：两列各 5 行
                and blue[0]["champion"] == "青钢影" and blue[0]["locked"]  # A50：已锁定
                and blue[2]["picking"] and snap["acting"] == 2             # A50：正在选
                and blue[0]["pos"] == "上单" and blue[1]["pos"] == "P2"    # A46：分路空→席位号
                and blue[2]["me"] and blue[1]["party"] and not blue[3]["party"]  # A49
                and blue[0]["name"] == "甲"
                and len(red) == 5 and red[3]["reason"]["code"] == RS.ABSENT   # A41/A56：缺人不补
                and red[0]["reason"] is None
                and [b["id"] for b in snap["bans"]["blue"]] == [1]        # A50：ban 逐个填
                and [b["id"] for b in snap["bans"]["red"]] == [2]
            )
            # A56：正常态不进错误日志；error 要带原始片段；offline 本机必现（没装客户端）
            okrs = (RS.is_normal(RS.make(RS.OUT_OF_PHASE)) and RS.is_normal(RS.make(RS.ABSENT))
                    and not RS.is_normal(RS.make(RS.ERROR))
                    and "HTTP 500" in RS.text(RS.make(RS.ERROR, "服务端报错", "HTTP 500"))
                    and "未公开" in RS.text(RS.make(RS.PRIVATE)))
            live = CS.fetch_snapshot()
            okoff = live.get("ok") is False and (live.get("reason") or {}).get("code") in (
                RS.OFFLINE, RS.OUT_OF_PHASE)
            # 本机没装客户端时必须是 offline——不能把「没开客户端」说成「不在选人」
            if okoff and not lcu.is_running():
                okoff = (live.get("reason") or {}).get("code") == RS.OFFLINE
            okcs = okcs and okrs and okoff
            lines.append("选人快照 %s（两列 %d/%d 行，锁定 %s，正在选 cell=%s，缺人标 %s，本机取数 %s）" % (
                "可用" if okcs else "不符预期", len(blue), len(red), blue[0]["locked"],
                snap["acting"], red[3]["reason"]["code"], (live.get("reason") or {}).get("code")))
        except Exception as e:
            lines.append("选人快照 异常: %r" % e)
        # 2026.12.07（A43 / A51 / A52 加）：队友档案页。选人那几十秒里才出现，
        # 错过就复现不了，所以拿上面那份合成快照再验四件事：只有本方席位挂点击、
        # 点进能翻到档案页、返回能回席位图、取不到数据只给原因不抛异常。
        okprof = False
        try:
            from core import lcu_extra as LX
            import ui.pages.bp_page as BPM

            bp = win.bp_page
            bp._paint(snap)                      # 我在 cell=2，属蓝方
            old_fn = BPM.lcu_extra.fetch_player_matches
            BPM.lcu_extra.fetch_player_matches = lambda *a, **k: {
                "ok": False, "games": [], "reason": "自检不打接口"}
            try:
                opened = bp._open_profile("p1", 11, "乙")
            finally:
                BPM.lcu_extra.fetch_player_matches = old_fn
            idx_open = bp._stack.currentIndex()
            back = bp._close_profile()
            idx_back = bp._stack.currentIndex()
            bp._show_profile({"ok": True, "games": [
                {"champion": "阿狸", "win": True, "kills": 9, "deaths": 2, "assists": 11,
                 "cs": 210, "duration_min": 31, "score": 8.4, "grade": "A",
                 "time": 1765000000000},
                {"champion": "卡牌", "win": False, "kills": 2, "deaths": 6, "assists": 5,
                 "cs": 160, "duration_min": 28, "score": 3.1, "grade": "C",
                 "time": 1764900000000}]})
            empty = LX.fetch_player_matches("", None, 10)
            # 2026.12.07（A44 补齐）：胜负整行铺底。验三件——7 列全铺、胜负不同底、
            # 底色确实取自 theme 的 win_bg / lose_bg（不是页面自己写死的色值）。
            pal = bp._pal
            b0 = bp.pf_table.item(0, 0).background().color().name().lower()
            b1 = bp.pf_table.item(1, 0).background().color().name().lower()
            full = all(bp.pf_table.item(0, c).background().color().name().lower() == b0
                       for c in range(bp.pf_table.columnCount()))
            # 【2026.12.18 R201】底色加深后补两条：胜负两字取自 win / lose（不是页面写死），
            # 且两字压在整行底色上的对比度 >= 4.5（AA 正文线）。压深底色最容易踩的坑
            # 就是字和底一起变深、看着糊，所以用算的，不靠眼睛。
            from ui import theme as _TH
            f0 = bp.pf_table.item(0, 1).foreground().color().name().lower()
            f1 = bp.pf_table.item(1, 1).foreground().color().name().lower()
            ct0 = _TH.contrast_ratio(f0, b0)
            ct1 = _TH.contrast_ratio(f1, b1)
            okcontrast = (f0 == str(pal["win"]).lower() and f1 == str(pal["lose"]).lower()
                          and ct0 >= 4.5 and ct1 >= 4.5)
            okprof = (bp._stack.count() == 2
                      and bp._my_side == CS.SIDE_BLUE
                      and bp.rows["blue"][2]._open is not None      # 我的席位：可点
                      and bp.rows["blue"][1]._open is not None      # 队友：可点
                      and bp.rows["red"][0]._open is None           # 对手：不接（下一版）
                      and opened is True and idx_open == 1
                      and back is True and idx_back == 0
                      and bp.pf_table.rowCount() == 2               # 逐场两张都画出来
                      and bp.pf_table.item(0, 5).text() == "A 8.4"
                      and "近 2 场" in bp.pf_sum.text()
                      and empty.get("ok") is False and bool(empty.get("reason"))
                      and full and b0 != b1
                      and b0 == str(pal["win_bg"]).lower()
                      and b1 == str(pal["lose_bg"]).lower()
                      and okcontrast)
            lines.append("召唤师档案 %s（本方 %d 席可点 / 对方 %d 席不接 / 逐场 %d 行 / 翻页 %d→%d→%d / 铺底 %d 列 %s·%s / 对比 %.2f·%.2f）" % (
                "可用" if okprof else "不符预期",
                sum(1 for w in bp.rows[CS.SIDE_BLUE] if w._open),
                sum(1 for w in bp.rows[CS.SIDE_RED] if w._open),
                bp.pf_table.rowCount(), idx_open, 0, idx_back,
                bp.pf_table.columnCount(), b0, b1, ct0, ct1))
        except Exception as e:
            lines.append("召唤师档案 异常: %r" % e)
        # 2026.12.07（A41 / A54 加）：本局快照落档 + 不在选人时回看最近一局。
        # 选人一过 session 就 404，这份 10 人名单只能当时存；所以验四件事：
        # 同一局反复写不翻倍、缺人不算齐、离线时把最近一局画回来、名字跟着存档走。
        # 全程只往临时目录写，绝不碰用户真实数据目录（自检数据不落用户档）。
        okarch = False
        try:
            import shutil as _sh
            import tempfile as _tf

            from core import bp_archive as BAS
            from core import lcu_reason as RSAR

            real_dir = bp.ctx.store.dir
            tmpd = _tf.mkdtemp(prefix="nr_self_")
            old_brief = bp._ensure_briefs
            bp._ensure_briefs = lambda s: None
            try:
                bp.ctx.store.dir = tmpd
                bp._on_snap(snap)                 # 合成快照：蓝 5 人、红 3 人
                n1 = BAS.snap_count(tmpd)
                bp._on_snap(snap)                 # 同一局再写一次：覆盖，不新增
                n2 = BAS.snap_count(tmpd)
                rec = BAS.recent_snap(tmpd) or {}
                np_ = sum(1 for s in ("blue", "red") for r in (rec.get(s) or []) if r.get("puuid"))
                bp._on_snap({"ok": False, "blue": [], "red": [],
                             "reason": RSAR.make(RSAR.OUT_OF_PHASE, "不在选人阶段")})
                tip = bp.reason.text()
                nm = bp.rows[CS.SIDE_BLUE][0].name.text()
            finally:
                bp.ctx.store.dir = real_dir
                bp._ensure_briefs = old_brief
                _sh.rmtree(tmpd, ignore_errors=True)
            okarch = (n1 == 1 and n2 == 1
                      and rec.get("complete") is False          # 红方只回 3 人，不算齐
                      and np_ == 8
                      and "最近存下的一局" in tip and "没凑齐" in tip
                      and nm == "甲")
            lines.append("本局快照 %s（同局 %d→%d 条，存档 %d 人，回看取名字 %s）" % (
                "可用" if okarch else "不符预期", n1, n2, np_, nm))
        except Exception as e:
            lines.append("本局快照 异常: %r" % e)
        # 2026.12.08（A98 加）：进游戏后仍能看到队友的战绩。选人一过 session 就 404，
        # 队友 puuid 拿不到、接口也没入口，所以只能在选人这几十秒里主动存一份。
        # 验四件：本方 5 席各抓一次就落档、同一局不重复抓、回看历史局点席位先吃存档
        # 不打接口、实时读不到时用存档顶上并写明「本地存下的」（不冒充实时）。
        oksave = False
        try:
            import shutil as _sh2
            import tempfile as _tf2
            from core import bp_archive as BAPS

            bps = win.bp_page
            rd2 = bps.ctx.store.dir
            tmd = _tf2.mkdtemp(prefix="nr_cache_")
            calls = {"n": 0}
            oldm = BPM.lcu_extra.fetch_player_matches
            oldeb = bps._ensure_briefs

            def _fake_fetch(p, s=None, k=10):
                calls["n"] += 1
                return {"ok": True, "games": [
                    {"champion": "盲僧", "win": True, "kills": 8, "deaths": 3, "assists": 12,
                     "cs": 190, "duration_min": 29, "score": 7.6, "grade": "A",
                     "time": 1765000000000}]}

            try:
                bps.ctx.store.dir = tmd
                bps._ensure_briefs = lambda s: None
                BPM.lcu_extra.fetch_player_matches = _fake_fetch
                bps._paint(snap)
                bps._warm_done = set()
                bps._warm_busy = False
                sid = BAPS.snap_id(snap)
                tg = [(str(r["puuid"]), r.get("summoner_id"), str(r.get("name") or ""))
                      for r in snap[CS.SIDE_BLUE]]
                out = bps._warm_work(tg)                # 本方 5 席各抓一次
                bps._on_warm(sid, out)
                pc = BAPS.profile_count(tmd)
                n_after = calls["n"]
                bps._warm_profiles(snap)                # 同一局再来一次：不该重抓
                guard = (calls["n"] == n_after and bps._warm_busy is False)
                bps._open_profile("p0", 10, "甲", True)  # 回看那一局：先吃存档
                rows_past = bps.pf_table.rowCount()
                hint_past = bps.pf_hint.text()
                n_past = calls["n"]
                bps._prof_key = "p1"                    # 实时读不到：存档顶上
                bps._on_profile("p1", {"ok": False, "games": [], "reason": "HTTP 404"})
                rows_fb = bps.pf_table.rowCount()
                hint_fb = bps.pf_hint.text()
                sum_fb = bps.pf_sum.text()
                bps._show_profile({"ok": False, "games": [], "reason": "HTTP 404"})
                empty_rows = bps.pf_table.rowCount()    # 没存过的人：不许编数据
            finally:
                bps.ctx.store.dir = rd2
                bps._ensure_briefs = oldeb
                BPM.lcu_extra.fetch_player_matches = oldm
                _sh2.rmtree(tmd, ignore_errors=True)
            oksave = (pc == 5 and n_after == 5 and guard
                      and "已存下本方 5 人" in bps._warm_tip
                      and rows_past == 1 and n_past == n_after
                      and "本地存下" in hint_past
                      and rows_fb == 1 and "本地存下" in hint_fb and "近 1 场" in sum_fb
                      and empty_rows == 0)
            lines.append("战绩存档 %s（抓 %d 人落 %d 份 / 同局不重抓 %s / 回看不打接口 %s / 读不到用存档 %d 行）" % (
                "可用" if oksave else "不符预期", len(out or []), pc, guard,
                n_past == n_after, rows_fb))
        except Exception as e:
            lines.append("战绩存档 异常: %r" % e)
        # 2026.12.08（1.0.1037 加，台账 R164）：打卡推送右键与记录浮窗。
        # 这块全是界面层动作，最怕「点下去没反应、记录没落盘」还看不出来，
        # 所以写死几条：菜单项齐不齐、记一条落不落盘、同一条同一种不重复记、
        # 多推是否真补了同类、不喜欢是否按来源整批撤、收起后小标数字对不对。
        okmark = False
        try:
            from core import checkin_kb as CKB
            from ui.pages import habit_page as HP
            hp = None
            for i in range(win.stack.count()):
                w = win.stack.widget(i)
                if getattr(w, "title", "") == "习惯打卡":
                    hp = w
                    break
            if hp is None:
                raise RuntimeError("没找到习惯打卡页")

            base = dict(CKB.ARTICLES[0])
            batch = CKB.more_like(base, seen={base["id"]}, limit=3)
            same_tag = all(set(a.get("tags") or []) & set(base.get("tags") or []) for a in batch)
            no_self = all(a["id"] != base["id"] for a in batch)

            old_dir = hp.ctx.store.dir
            old_path = hp.ctx.store.path           # 只换 dir 不够：path 是 init 时算死的，自动保存仍会写回真数据
            old_marks = hp.ctx.data.get("ckMarks")
            marks0 = hp.marks_total()        # 真机上可能已经有用户自己的记录，收尾得按这个数回去
            tmk = tempfile.mkdtemp(prefix="nv_ckmark_")
            try:
                hp.ctx.store.dir = tmk
                hp.ctx.store.path = os.path.join(tmk, "data.json")   # 自检只在临时目录落盘，绝不碰用户数据
                hp.ctx.data["ckMarks"] = []
                card = HP.KbCard(base, hp)
                menu = hp.kb_menu(card)
                mtexts = [a.text() for a in menu.actions()]
                sub = [m for m in menu.actions() if m.menu()]
                subtexts = [a.text() for a in sub[0].menu().actions()] if sub else []
                menu.close()

                hp.mark_push(card, "喜欢")
                n_like = hp.marks_total()
                hp.mark_push(card, "喜欢")          # 同一条同一种：不许再记
                n_dup = hp.marks_total()
                cells0 = hp._kb_cells
                hp.mark_push(card, "多推")
                n_multi = hp.marks_total()
                grew = hp._kb_cells - cells0
                kinds = [str(m.get("kind") or "") for m in hp.marks_list()]
                # 2026.12.08 三次改（1.0.1039）：再点一次「多推」必须还能推出东西来
                # （原来按历史集合去重，第二次就永远 0 条），且同一条不能在页面上出现两次
                more2 = hp.push_more(base)
                ids_now = [str(c.art.get("id") or "") for c in hp._kb_cards]
                uniq_now = len(set(ids_now)) == len(ids_now)
                p = hp._mk_panel
                need_h = p.PAD_T + p.PAD_B + 18 + 6 + 2 * p.ROW_H + 4 + 6 + 14
                rlabs = [p.rows.itemAt(i).widget() for i in range(p.rows.count())]
                urls_ok = all((m.get("url") or "") and (m.get("id") or "") and (m.get("ts") or "")
                              for m in hp.marks_list() if isinstance(m, dict))
                fits = (p.height() == need_h
                        and all(w.height() == p.ROW_H for w in rlabs)
                        and all(w.title.text() and w.link.text() and "http" in w.link.toolTip()
                                and not w.link.text().startswith("http") for w in rlabs)
                        and p.count.text() == "2")
                p_w, p_h = p.width(), p.height()
                m_open = hp.body.contentsMargins().right()

                hp.kb_open(card, "copy")
                clip_ok = QApplication.clipboard().text() == str(base.get("url") or "")

                hp.set_marks_open(False)
                m_closed = hp.body.contentsMargins().right()
                tab_text = hp._mk_tab.text()
                panel_hidden = hp._mk_panel.isHidden()
                tab_shown = not hp._mk_tab.isHidden()
                hp.set_marks_open(True)
                panel_back = not hp._mk_panel.isHidden()

                # 不喜欢：同来源整批撤
                target = hp._kb_cards[0] if hp._kb_cards else card
                src = str(target.art.get("src") or "")
                n_same = len([w for w in hp._kb_cards if str(w.art.get("src") or "") == src])
                before_cards = len(hp._kb_cards)
                hp.kb_dismiss(target, same_src=True)
                after_cards = len(hp._kb_cards)
                removed = before_cards - after_cards

                # 记录里能删：删掉「多推」那条，剩 1 条「喜欢」
                rec_del = [m for m in hp.marks_list() if isinstance(m, dict) and m.get("kind") == "多推"]
                hp.marks_remove(rec_del[-1])
                n_after_del = hp.marks_total()
                count_after_del = hp._mk_panel.count.text()

                # 报告里不许带 ckMarks（链接只在桌面记录里，不进导出报告的数据段）
                import json as _json
                from core import storage as ST
                from core import report_html as RH
                pay = RH.payload(hp.ctx.data)
                nocm = "ckMarks" not in _json.dumps(pay, ensure_ascii=False)

                # 落盘再读回：ckMarks 必须是 data.json 里活着的字段（不能被 migrate 抹掉）
                dpath = os.path.join(tmk, "data.json")
                raw_obj = _json.loads(_json.dumps(hp.ctx.data, ensure_ascii=False))
                mig = ST.migrate_data(raw_obj)
                kept = len([m for m in (mig.get("ckMarks") or []) if isinstance(m, dict)])
                with open(dpath, "w", encoding="utf-8") as f:
                    f.write(_json.dumps(hp.ctx.data, ensure_ascii=False, indent=2))
                reread = ST.Store(data_dir=tmk)
                n_reread = len(reread.data.get("ckMarks") or [])
                n_reread2 = len(mig.get("ckMarks") or [])
            finally:
                hp.ctx.store.dir = old_dir
                hp.ctx.store.path = old_path
                hp.ctx.data["ckMarks"] = old_marks if isinstance(old_marks, list) else []
                hp.marks_refresh()
                m_zero = hp.body.contentsMargins().right()
                marks_back = hp.marks_total()   # 用户自己的记录条数必须原样回来
                import shutil as _shm
                _shm.rmtree(tmk, ignore_errors=True)

            okmark = (len(batch) >= 2 and same_tag and no_self
                      and mtexts[:4] == ["＋  多推", "★  喜欢", "－  不喜欢", "○  不感兴趣"]
                      and subtexts == ["默认浏览器打开", "复制链接"]
                      and n_like == 1 and n_dup == 1 and n_multi == 2
                      and kinds == ["喜欢", "多推"] and urls_ok
                      and grew >= 1 and more2 >= 1 and uniq_now
                      and fits and nocm
                      and m_open == 268 and m_closed == 88
                      and m_zero == (0 if marks0 == 0 else 268) and marks_back == marks0
                      and clip_ok
                      and panel_hidden and tab_shown and tab_text == "★ 2"
                      and panel_back
                      and n_same >= 1 and removed >= n_same
                      and n_after_del == 1 and count_after_del == "1"
                      and kept == 1 and n_reread == 1 and n_reread2 == 1)
            lines.append("打卡推送右键 %s（菜单 %d 项 + 子菜单 %d 项 / 同类 %d 条 / 记录 %d→%d→%d / 多推 %d+%d 张唯一 %s / 不喜欢撤 %d 张 / 删一条后 %d / 浮窗 %dx%d 行高 %d / 让位 %d→%d→%d / 报告不含 ckMarks %s / 存盘读回 %d 条）" % (
                "可用" if okmark else "不符预期", len(mtexts), len(subtexts),
                len(batch), n_like, n_dup, n_multi, grew, more2, uniq_now, removed, n_after_del,
                p_w, p_h, p.ROW_H, m_open, m_closed, m_zero, nocm, n_reread))
        except Exception as e:
            lines.append("打卡推送右键 异常: %r" % e)
        okall = (okbp and not bad and okjs and okpay and okscore
                 and oksettings and okcs and okprof and okarch and oksave and okmark)
        lines.append("结论: " + ("通过" if okall else "不通过"))
        code = 0 if okall else 1
        win.close()
    except Exception as e:
        import traceback
        lines.append("异常: %r" % e)
        lines.append(traceback.format_exc())
    text = "\n".join(lines)
    path = os.path.join(tempfile.gettempdir(), "novarise_selftest.txt")
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    except Exception:
        pass
    print(text)
    return code


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    if "--watch" in sys.argv:
        sys.exit(watch())
    sys.exit(main())
