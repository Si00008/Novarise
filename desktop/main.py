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
    """打包后自证：七个页面是否都装上了，有没有一页变成「加载失败」。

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
        # 【2026.12.21 R224】更新装完自动把冉星拉回来：批处理是纯字符串，直接断言。
        # 验四件——始终 /NORESTART（绝不拿重启电脑当兜底）、先 wait 安装器再 start 冉星
        # （顺序反了就是旧进程占文件）、/DIR 带引号、没有重启系统的命令。
        okrelaunch = False
        try:
            from core import update as UP
            bat = UP.relaunch_script(r"C:\tmp\冉星安装包_1.0.1076.exe",
                                     r"D:\Programs\Novarise", r"D:\Programs\Novarise\Novarise.exe", 2)
            idx_inst = bat.find("/wait")
            idx_exe = bat.rfind('start ""')
            okrelaunch = ("/NORESTART" in bat
                          and 'start "" /wait' in bat
                          and '/DIR="D:\\Programs\\Novarise"' in bat
                          and idx_inst >= 0 and idx_exe > idx_inst
                          and 'shutdown' not in bat.lower()
                          and 'del "%~f0"' in bat)
            lines.append("更新后自动回来 %s（先等安装器退=%s / 再起新版=%s / 带 /NORESTART=%s / 无重启命令=%s）" % (
                "可用" if okrelaunch else "不符预期",
                idx_inst >= 0, idx_exe > idx_inst,
                "/NORESTART" in bat, "shutdown" not in bat.lower()))
        except Exception as e:
            lines.append("更新后自动回来 异常: %r" % e)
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
            # 2026.12.22（R226）：标题叫「收藏」，且一进页面就收起（浮窗不显示、只留「★ N」小标）
            title_ok = (hp._mk_panel.title.text() == "收藏")
            dflt_ok = (hp._marks_open is False) and hp._mk_panel.isHidden()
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
                # 2026.12.22（R226）：默认收起，测「展开态让位 268」前先手动展开一次
                hp.set_marks_open(True)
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
                      and kept == 1 and n_reread == 1 and n_reread2 == 1
                      and title_ok and dflt_ok)
            lines.append("打卡推送右键 %s（标题「%s」%s / 默认收起 %s / 菜单 %d 项 + 子菜单 %d 项 / 同类 %d 条 / 记录 %d→%d→%d / 多推 %d+%d 张唯一 %s / 不喜欢撤 %d 张 / 删一条后 %d / 浮窗 %dx%d 行高 %d / 让位 %d→%d→%d / 报告不含 ckMarks %s / 存盘读回 %d 条）" % (
                "可用" if okmark else "不符预期",
                hp._mk_panel.title.text(), "对" if title_ok else "错",
                "是" if dflt_ok else "否",
                len(mtexts), len(subtexts),
                len(batch), n_like, n_dup, n_multi, grew, more2, uniq_now, removed, n_after_del,
                p_w, p_h, p.ROW_H, m_open, m_closed, m_zero, nocm, n_reread))
        except Exception as e:
            lines.append("打卡推送右键 异常: %r" % e)
        # 2026-12-23 改（R233）：okbp / okscore / okcs / okprof / okarch / oksave
        # 这六条随游戏模块一起删了，剩下的仍是打包必过项。
        okall = (not bad and okjs and okpay
                 and oksettings and okmark and okrelaunch)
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
    sys.exit(main())
