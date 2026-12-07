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
                      and empty.get("ok") is False and bool(empty.get("reason")))
            lines.append("召唤师档案 %s（本方 %d 席可点 / 对方 %d 席不接 / 逐场 %d 行 / 翻页 %d→%d→%d）" % (
                "可用" if okprof else "不符预期",
                sum(1 for w in bp.rows[CS.SIDE_BLUE] if w._open),
                sum(1 for w in bp.rows[CS.SIDE_RED] if w._open),
                bp.pf_table.rowCount(), idx_open, 0, idx_back))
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
        okall = (okbp and not bad and okjs and okpay and okscore
                 and oksettings and okcs and okprof and okarch)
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
