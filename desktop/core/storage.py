# -*- coding: utf-8 -*-
"""数据层：与网页版同构的 JSON 存储。

网页版把整个数据对象放在 localStorage 的 Novarise_data 键里，
导出动作就是 JSON.stringify(data, null, 2)。

桌面版把同一个对象存成 %APPDATA%\\Novarise\\data.json，字段名、嵌套结构、
默认值全部对齐，所以：
  · 网页导出 → 软件导入：直接读
  · 软件导出 → 网页导入：网页的 migrateData 也认

三个可靠性动作（这部分是「不丢数据」的全部实现）：
  1. 原子写：先写 .tmp 再 os.replace，断电不会留下半个文件
  2. 上一份留 .bak：主文件读不出来时自动回落
  3. 按天快照：snapshots/YYYY-MM-DD.json，保留 7 份，可回滚
"""
import json
import os
import shutil
import datetime
from copy import deepcopy

from PySide6.QtCore import QObject, Signal, QTimer

from .appinfo import path_of, data_home, data_root, DATA_VERSION

# 与网页版 app.js 的常量逐字一致
DEFAULT_TODO_CATS = ["工作", "生活", "学习", "效率", "项目", "其他"]
DEFAULT_HABIT_CATS = ["健康", "学习", "工作", "生活", "成长", "兴趣"]
ALL_CAT = "全部"

SNAP_KEEP = 7          # 保留最近 7 份按天快照
BAK_SUFFIX = ".bak"


def today_str() -> str:
    return datetime.date.today().strftime("%Y-%m-%d")


def default_data() -> dict:
    """与网页版 defaultData() 字段完全一致。"""
    return {
        "version": DATA_VERSION,
        "nickname": "小伙伴",
        "avatar": "😊",
        "themeColor": "#6CB4EE",
        "darkMode": False,
        "modules": {"todo": True, "habit": True, "mood": True,
                    "checkin": True, "quote": True, "note": True, "journey": True},
        "todoViewMode": "date",
        "todoSearch": "",
        "todos": [],
        "checkins": [
            {"id": "c1", "name": "喝水", "emoji": "💧", "target": 8, "count": 0, "countDate": "", "streak": 0, "lastDate": "",
             "category": "健康", "planDays": 0},
            {"id": "c2", "name": "运动", "emoji": "🏃", "target": 1, "count": 0, "countDate": "", "streak": 0, "lastDate": "",
             "category": "健康", "planDays": 0},
            {"id": "c3", "name": "阅读", "emoji": "📚", "target": 1, "count": 0, "countDate": "", "streak": 0, "lastDate": "",
             "category": "学习", "planDays": 0},
            {"id": "c4", "name": "早睡", "emoji": "😴", "target": 1, "count": 0, "countDate": "", "streak": 0, "lastDate": "",
             "category": "健康", "planDays": 0},
        ],
        "checkinViewMode": "list",
        "checkinFilterCat": ALL_CAT,
        "checkinViewDate": "",
        "checkinLog": {},
        "todoCats": list(DEFAULT_TODO_CATS),
        "habitCats": list(DEFAULT_HABIT_CATS),
        "mood": {},
        "quote": {"currentIdx": 0, "favorites": [], "customText": "", "favFilter": ALL_CAT},
        "note": "",
        "notes": {},
        "noteDate": "",
        # 【2026.12.08 新增（R164）】打卡推送的「多推 / 喜欢」记录。
        # 桌面端独有字段：网页版没有这块，但 migrate_data 对未知字段原样保留，
        # 所以网页导出的报告进到这里不会被清掉，桌面存出去也不会让网页报错。
        # 每条：{id, t, url, src, ym, kind: "多推"|"喜欢", ts}
        "ckMarks": [],
    }


def _merge_dict(base: dict, incoming) -> dict:
    out = dict(base)
    if isinstance(incoming, dict):
        out.update(incoming)
    return out


def migrate_data(raw) -> dict:
    """旧存档 / 网页导出统一补齐字段。

    原则：只补缺失，不删也不改用户已有的值（未知字段原样保留，
    这样桌面版加了新字段、网页版也不会因为多出字段而报错）。
    """
    d = default_data()
    if not isinstance(raw, dict):
        return d

    # 某些导出会套一层 {data:{...}}，这里先拆掉
    if isinstance(raw.get("data"), dict) and "todos" not in raw:
        raw = raw["data"]

    out = dict(raw)
    for k, v in d.items():
        if k not in out or out[k] is None:
            out[k] = v

    out["modules"] = _merge_dict(d["modules"], out.get("modules"))
    out["quote"] = _merge_dict(d["quote"], out.get("quote"))

    for key in ("todos", "checkins", "todoCats", "habitCats", "favorites", "ckMarks"):
        if not isinstance(out.get(key), list):
            out[key] = d.get(key, [])
    for key in ("mood", "notes", "checkinLog"):
        if not isinstance(out.get(key), dict):
            out[key] = {}

    # 习惯项补齐网页端字段（台账 R04，2026.12.02）：
    #   网页端写的是 category + planDays，桌面老存档既缺这两个字段，
    #   又有早期版本留下的 cat。这里统一迁到 category，并把旧 cat 删掉，
    #   避免两端各写一份分类、互相看不见（桌面原来读 cat，网页的分类永远读不到）。
    cats = out.get("habitCats")
    if not isinstance(cats, list) or not cats:
        cats = d["habitCats"]
    fixed = []
    for idx, c in enumerate(out.get("checkins") or []):
        if not isinstance(c, dict):
            continue
        item = dict(c)
        cat = item.get("category")
        legacy = item.pop("cat", None)
        if not isinstance(cat, str) or not cat:
            cat = legacy if isinstance(legacy, str) else ""
        item["category"] = cat if cat in cats else "生活"
        try:
            item["planDays"] = max(0, int(item.get("planDays") or 0))
        except Exception:
            item["planDays"] = 0
        if not item.get("id"):
            item["id"] = "c%d%02d" % (int(datetime.datetime.now().timestamp()), idx)
        fixed.append(item)
    out["checkins"] = fixed

    # 网页靠近版本号判断是否需要回写；这里只做兜底
    out["version"] = DATA_VERSION
    return out


class NeedCode(Exception):
    """导入时缺恢复码：上层弹一句输入框，拿到码再重试一次。此时一个字都没写。"""


class Store(QObject):
    """一个数据对象 + 自动保存。所有页面共用一个实例。"""

    changed = Signal()          # 内存里的数据变了
    saved = Signal(str)         # 已落盘，参数是保存时刻
    failed = Signal(str)        # 保存失败，参数是原因

    def __init__(self, autosave_ms: int = 350, parent=None, data_dir: str = ""):
        super().__init__(parent)
        self.dir = data_dir or data_root()
        try:
            os.makedirs(self.dir, exist_ok=True)
        except Exception:
            # 选的目录后来被删/没权限盘符不在，不能让软件起不来，退回默认目录
            self.dir = data_home()
            os.makedirs(self.dir, exist_ok=True)
        self.path = os.path.join(self.dir, "data.json")
        self.bak_path = self.path + BAK_SUFFIX
        self.snap_dir = os.path.join(self.dir, "snapshots")
        os.makedirs(self.snap_dir, exist_ok=True)
        self.data = self._load()
        # 2026.12.06 增（设置随报告同步）：最近一次「导入报告」带回的设置项，
        # 只剩 theme_color / dark 两个键；设置页读它写回 config，别处不用。
        self.imported_settings = {}

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.save_now)
        self._delay = autosave_ms
        self._last_saved = ""

    # ---------- 读 ----------
    def _read_json(self, path: str):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _load(self) -> dict:
        for p in (self.path, self.bak_path):
            if not os.path.exists(p):
                continue
            try:
                return migrate_data(self._read_json(p))
            except Exception:
                continue
        return default_data()

    # ---------- 写 ----------
    def _atomic_write(self, path: str, text: str) -> None:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(tmp, path)

    def mark(self) -> None:
        """任何页面改了 data 之后调它，350ms 内的多次改动只落一次盘。"""
        self.changed.emit()
        self._timer.start(self._delay)

    def save_now(self) -> bool:
        try:
            # 覆盖主文件前，先把上一份留成 .bak，用于坏档回落
            if os.path.exists(self.path):
                try:
                    shutil.copy2(self.path, self.bak_path)
                except Exception:
                    pass
            self._atomic_write(self.path, json.dumps(self.data, ensure_ascii=False, indent=2))
            self._last_saved = datetime.datetime.now().strftime("%H:%M:%S")
            self.saved.emit(self._last_saved)
            return True
        except Exception as e:
            self.failed.emit(str(e))
            return False

    # ---------- 导入 / 导出 ----------
    def export_to(self, path: str) -> tuple:
        try:
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(self.data, ensure_ascii=False, indent=2))
            return True, "已导出到 " + path
        except Exception as e:
            return False, "导出失败：" + str(e)

    def peek_import(self, path: str, code: str = "") -> dict:
        """导入前的体检：这是什么文件、能不能开、开了会怎样。只读，一个字都不写。

        2026.12.16 新增（C1-4）：导入是不可逆动作，先把后果摊开再动手。
        """
        from core import report_html  # 放函数里，避免模块级循环引用
        p = str(path or "")
        blank = {"kind": "unknown", "level": "block", "title": "", "lines": [],
                 "need_code": False, "importable": False, "mode": "", "sig_state": "nosig",
                 "cats": []}
        if p.lower().endswith((".html", ".htm")):
            try:
                with open(p, "r", encoding="utf-8", errors="replace") as f:
                    text = f.read()
            except Exception as e:
                blank["title"] = "文件读不出来"
                blank["lines"] = [str(e)]
                return blank
            try:
                return report_html.diagnose(text, self.dir, code=code)
            except Exception as e:
                blank["title"] = "体检没跑起来"
                blank["lines"] = [str(e)]
                return blank

        # 其余后缀：按 JSON 备份看
        try:
            raw = self._read_json(p)
        except Exception as e:
            blank["title"] = "文件读不出来，可能不是 JSON"
            blank["lines"] = [str(e)]
            return blank
        if not isinstance(raw, dict):
            blank["title"] = "这个文件不是冉星的备份（顶层不是对象）"
            return blank
        if "todos" not in raw and "checkins" not in raw and "mood" not in raw:
            blank["title"] = "不像冉星备份（没有待办 / 打卡 / 心情字段）"
            blank["lines"] = ["导进去只会把现有数据冲乱，所以这里就停。"]
            return blank
        return {"kind": "legacy-json", "level": "risk", "importable": True, "mode": "move",
                "sig_state": "nosig", "cats": [], "need_code": False,
                "title": "旧版 JSON 备份（明文、无签名）",
                "lines": ["整份覆盖当前数据，不是按类合并。",
                          "没有签名也没有信封：谁拿到都能读，也看不出有没有被改过。",
                          "导入前会自动留一份快照，导错了可回滚。"]}

    def import_from(self, path: str, code: str = "") -> tuple:
        """导入。两种文件都认（台账 A90，口径：各端导入导出方式完全一致）：

          · 新版「冉星报告 .html」——先从 #nv-report-data 取数据段，按类合并
          · 老备份 .json / 网页旧备份 —— 整份覆盖（原来的行为不变）

        导入前先给现状留一份快照，可后悔。
        返回 (ok, msg, need_code)：need_code=True 时什么都没写，只等一句恢复码再试。
        """
        # HTML 报告：只改文件里带了的类，外发版省略的类保持现状
        if str(path).lower().endswith((".html", ".htm")):
            try:
                ok, msg = self._import_report_html(path, code=code)
            except NeedCode as e:
                return False, str(e), True
            return ok, msg, False

        try:
            raw = self._read_json(path)
        except Exception as e:
            return False, "文件读不出来，可能不是 JSON：" + str(e), False

        try:
            new_data = migrate_data(raw)
        except Exception as e:
            return False, "数据结构无法识别：" + str(e), False

        if not isinstance(raw, dict):
            return False, "这个文件不是冉星的备份（顶层不是对象）", False

        # 明显不像备份的，直接拒绝，别把用户数据冲掉
        if "todos" not in raw and "checkins" not in raw and "mood" not in raw:
            return False, "这个 JSON 里没有待办 / 打卡 / 心情字段，不像冉星备份，已拒绝导入", False

        self.snapshot(force=True, reason="导入前")
        self.data = new_data
        self.save_now()
        self.changed.emit()
        return True, "导入成功：%d 条待办、%d 个打卡项" % (
            len(self.data.get("todos", [])), len(self.data.get("checkins", [])), False)

    def _import_report_html(self, path: str, code: str = "") -> tuple:
        """导入新版报告 HTML：数据段在 #nv-report-data，按类回填。"""
        from core import report_html  # 放函数里，避免模块级循环引用
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                text = f.read()
        except Exception as e:
            return False, "文件读不出来：" + str(e)

        # 【2026.12.16 新增】搬运版正文只是投影，全量在信封段里：有信封段就必须解信封，
        # 解不开直接拒，绝不拿投影当全量导进去（那会把便签原文与心情备注清空）
        env = report_html.read_env(text)
        if env:
            try:
                pay = report_html.open_env(env, self.dir, code=code)
            except Exception as e:
                msg = "这份是加密搬运版，本机打不开：" + str(e)
                # 信封里有恢复码那段 = 输一句码就能开，交给上层弹输入框再试；
                # 没有那段就只能在本机开，直接拒
                if (env.get("k") or {}).get("b"):
                    raise NeedCode(msg)
                return False, msg
        else:
            pay = report_html.read_payload(text)
            if not pay:
                return False, ("这份 HTML 里没有数据段（旧版报告只含展示），"
                               "用新版导出的「冉星报告」再试")
        if pay.get("schema") != "novarise.report":
            return False, "不是冉星报告（schema=%s）" % pay.get("schema")

        # 【2026.12.16 新增】先验签再写；【2026.12.17 改】报告一律要签名——
        # 没有签名段也不再放行（来源与完整性都无从判断），验不过的直接拒
        # 2026.12.16 补（方案 15.3）：签的范围可能含设备清单，验的时候要一起带上，
        # 不然「清单被移走」会被误报成签名对不上。
        sig = report_html.read_sig(text)
        dev = report_html.read_dev(text)
        sig_state, sig_note = report_html.verify_report(pay, sig, env=env, dev=dev)
        if sig_state == "bad":
            return False, "导入被拒：" + sig_note
        if sig_state == "nosig":
            return False, ("导入被拒：这份报告没有签名段，来源和完整性都查不了。"
                           "要导就用当时那台设备上新版重新导出一次。")

        life = pay.get("data") if isinstance(pay.get("data"), dict) else {}
        keys = [k for k in ("todos", "checkins", "checkinLog", "mood", "notes", "quote")
                if k in life]
        arc = pay.get("archive") if isinstance(pay.get("archive"), dict) else None
        panels = (arc or {}).get("panels") if isinstance((arc or {}).get("panels"), dict) else {}
        sfields = [k for k in ("avatar", "themeColor", "darkMode", "modules") if k in life]
        if not keys and not panels and not sfields:
            return False, "这份报告里没有可写入的数据"

        mode = pay.get("mode") or "move"
        snap_ok = self.snapshot(force=True, reason="导入报告前")

        next_data = migrate_data(self.data)
        for k in keys:
            next_data[k] = life.get(k)
        merged_games = 0
        if panels:
            cur = next_data.get("panels")
            cur = dict(cur) if isinstance(cur, dict) else {}
            for gid, node in panels.items():
                if isinstance(node, dict) and isinstance(node.get("panel"), dict):
                    cur[gid] = node
                    merged_games += 1
            next_data["panels"] = cur
        # 昵称只在报告里带了且本机是空的才补，避免顺手改掉用户当前昵称
        if not str(next_data.get("nickname") or "").strip() and life.get("nickname"):
            next_data["nickname"] = life["nickname"]

        # 2026.12.06 增（设置随报告同步，与网页端 doImportFile 同语义）：
        # 搬运版报告里带 avatar/themeColor/darkMode/modules 四项，逐项校验后写回 data。
        # 桌面界面目前只有「主题色 / 深色」两项真设置（存在 config 里），所以这两项
        # 另记进 imported_settings，由设置页写回 config 并立刻 apply_theme；
        # 头像 / 模块开关桌面没有对应 UI，只落 data 供下次导出原样带回，不误导用户。
        # 外发版导出时四项已剔除，这里拿不到字段，本机设置保持不动；坏值一律不写。
        got_settings = []
        self.imported_settings = {}
        if mode != "out":
            th = life.get("themeColor")
            if (isinstance(th, str) and len(th) == 7 and th[0] == "#"
                    and all(c in "0123456789abcdefABCDEF" for c in th[1:])):
                next_data["themeColor"] = th
                self.imported_settings["theme_color"] = th
                got_settings.append("主题色")
            if isinstance(life.get("darkMode"), bool):
                next_data["darkMode"] = bool(life["darkMode"])
                self.imported_settings["dark"] = bool(life["darkMode"])
                got_settings.append("深色")
            av = life.get("avatar")
            if isinstance(av, str) and av.strip():
                next_data["avatar"] = av
                got_settings.append("头像")
            mods = life.get("modules")
            if isinstance(mods, dict) and mods:
                cur = next_data.get("modules")
                cur = dict(cur) if isinstance(cur, dict) else {}
                n_mod = 0
                for mk, mv in mods.items():
                    if isinstance(mv, bool):
                        cur[str(mk)] = mv
                        n_mod += 1
                if n_mod:
                    next_data["modules"] = cur
                    got_settings.append("模块开关 %d 项" % n_mod)

        self.data = next_data
        self.save_now()
        self.changed.emit()

        parts = []
        if keys:
            parts.append("生活数据 %d 项（%s）" % (len(keys), "、".join(keys)))
        if got_settings:
            parts.append("设置 %d 项（%s）" % (len(got_settings), "、".join(got_settings)))
        if merged_games:
            parts.append("游戏档案 %d 个板块" % merged_games)
        msg = "导入成功：" + "，".join(parts)
        if mode == "out":
            omitted = pay.get("omitted") or []
            if omitted:
                labels = {c[0]: c[1] for c in report_html.CATS}
                msg += "。外发版省略了 %d 类（%s），这些类保持原样" % (
                    len(omitted), "、".join(labels.get(x, x) for x in omitted))
        if not snap_ok:
            msg += "。注意：导入前的快照没写成功"
        msg += "。" + sig_note
        return True, msg

    # ---------- 换数据目录 ----------
    def relocate(self, new_dir: str) -> tuple:
        """把数据整体搬到新目录，旧目录原样保留不删。

        顺序是「先复制、再切路径」：复制哪一步失败就原样返回，
        不会出现「设置指向新目录、数据其实还在老目录」的半截状态。
        """
        new_dir = os.path.abspath(str(new_dir or "").strip())
        if not new_dir:
            return False, "没选目录"
        if os.path.abspath(self.dir) == new_dir:
            return False, "已经是这个目录了"
        try:
            os.makedirs(new_dir, exist_ok=True)
            self.save_now()
            dst = os.path.join(new_dir, "data.json")
            shutil.copy2(self.path, dst)
            if os.path.exists(self.bak_path):
                shutil.copy2(self.bak_path, dst + BAK_SUFFIX)
            snap_new = os.path.join(new_dir, "snapshots")
            os.makedirs(snap_new, exist_ok=True)
            for name in os.listdir(self.snap_dir):
                if name.endswith(".json"):
                    shutil.copy2(os.path.join(self.snap_dir, name),
                                 os.path.join(snap_new, name))
        except Exception as e:
            return False, "迁移失败：" + str(e)

        self.dir = new_dir
        self.path = os.path.join(new_dir, "data.json")
        self.bak_path = self.path + BAK_SUFFIX
        self.snap_dir = os.path.join(new_dir, "snapshots")
        self.save_now()
        return True, "数据目录已切到：" + new_dir

    # ---------- 快照 ----------
    def snap_path(self, day: str) -> str:
        return os.path.join(self.snap_dir, day + ".json")

    def snapshot(self, force: bool = False, reason: str = "自动") -> bool:
        try:
            day = today_str()
            p = self.snap_path(day)
            if os.path.exists(p) and not force:
                return True
            os.makedirs(self.snap_dir, exist_ok=True)
            payload = {"ts": datetime.datetime.now().isoformat(timespec="seconds"),
                       "reason": reason, "version": self.data.get("version"),
                       "data": deepcopy(self.data)}
            with open(p, "w", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(payload, ensure_ascii=False, indent=2))
            self.prune_snapshots()
            return True
        except Exception:
            return False

    def list_snapshots(self) -> list:
        out = []
        try:
            for name in os.listdir(self.snap_dir):
                if not name.endswith(".json") or len(name) != 15:
                    continue
                day = name[:-5]
                p = os.path.join(self.snap_dir, name)
                ts = ""
                try:
                    ts = self._read_json(p).get("ts", "")
                except Exception:
                    pass
                out.append({"day": day, "ts": ts, "size": os.path.getsize(p)})
        except Exception:
            pass
        out.sort(key=lambda x: x["day"], reverse=True)
        return out

    def prune_snapshots(self) -> None:
        items = self.list_snapshots()
        for it in items[SNAP_KEEP:]:
            try:
                os.remove(self.snap_path(it["day"]))
            except Exception:
                pass

    def restore(self, day: str) -> tuple:
        p = self.snap_path(day)
        if not os.path.exists(p):
            return False, "这份快照不存在"
        try:
            obj = self._read_json(p)
            data = migrate_data(obj.get("data"))
            self.snapshot(force=True, reason="回滚前")
            self.data = data
            self.save_now()
            self.changed.emit()
            return True, "已回滚到 " + day + " 的快照"
        except Exception as e:
            return False, "快照损坏：" + str(e)


# ---------- 业务小工具（页面共用） ----------
def habit_count_on(checkin: dict, day: str, log: dict) -> int:
    """某习惯在某天的次数：非今天优先读打卡日志，再回落 countDate 快照。

    与网页版一致：今天的实时计数在 checkin['count']，历史日期靠 checkinLog 补。
    """
    ds = day or today_str()
    if isinstance(log, dict):
        day_log = log.get(ds)
        if isinstance(day_log, dict):
            try:
                if checkin.get("id") in day_log:
                    return int(day_log[checkin["id"]])
            except (TypeError, ValueError):
                return 0
    if checkin.get("countDate") == ds:
        try:
            return int(checkin.get("count", 0))
        except (TypeError, ValueError):
            return 0
    return 0
