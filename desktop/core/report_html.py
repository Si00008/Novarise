# -*- coding: utf-8 -*-
"""导出报告 HTML（台账 R12 / R64 / R65 / R86 / R88 / A90 / A91）。

【2026.12.06 重做（A90 + 长期口径「各端导入导出方式完全一致」）】
桌面端不再自己实现一套版式，改成「只做数据、版式用网页端那份」：

  1. 桌面按网页 core/report.js 的 payloadOf 结构生成数据段
     {schema:'novarise.report', version:'1.1', mode, purpose, cats, omitted,
      appVersion, dataVersion, exportedAt, source:'desktop',
      data:{nickname,version,todos,checkins,checkinLog,mood,notes,quote},
      archive:{schema,version,owner,panels} | null}
  2. 导出的 .html = 数据段 + 网页 report.js（打包时从网页版同步过来）+ 一句引导脚本
     → 浏览器打开时由 report.js 自己渲染，所以桌面导出的报告与网页端逐像素同一套
  3. 这份 .html 自带 #nv-report-data，网页端「导入报告」能直接读回来；
     桌面端 store.import_from 也认 .html（见 core/storage.py）

刻意不做的事：
  · 不写任何 Token / 后端地址（settings.json 里的东西一概不进报告）
  · 不做历史快照，只用当前 data
"""
import datetime
import html as _html
import json
import os
import sys

from core.appinfo import VERSION, DATA_VERSION

RPT_SCHEMA = "novarise.report"
RPT_VERSION = "1.1"
DATA_ID = "nv-report-data"

# 与网页 core/report.js 的 CATS 逐项一致（id 和顺序都不能改，导入是按 id 认的）
CATS = [
    ("todo", "待办", "全部待办，含已完成（最多 300 条）"),
    ("checkin", "习惯打卡", "打卡项与最近 6 周打卡链条"),
    ("mood", "心情与备注", "最近 6 周，含每天备注原文"),
    ("note", "每日便签", "最近 30 天原文与改动状态"),
    ("quote", "每日一句", "当前这句与收藏夹"),
    ("games", "游戏数据", "所有游戏的最新一份，含 rating 与战绩"),
]
CAT_IDS = [c[0] for c in CATS]


def esc(s) -> str:
    return _html.escape("" if s is None else str(s), quote=True)


def _today() -> str:
    return datetime.date.today().strftime("%Y-%m-%d")


def _now() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M")


def cats_norm(cats) -> list:
    """外发版勾了哪几类。没传或传空 = 全部（搬运版的含义）。"""
    if not cats:
        return list(CAT_IDS)
    out = [c for c in CAT_IDS if c in set(cats)]
    return out or list(CAT_IDS)


def _panels(data: dict) -> dict:
    """取游戏板块。两种来路都认：顶层 panels / gamePanels，或 archive.panels。"""
    for key in ("panels", "gamePanels"):
        obj = data.get(key)
        if isinstance(obj, dict) and obj:
            return obj
    arc = data.get("archive")
    if isinstance(arc, dict) and isinstance(arc.get("panels"), dict):
        return arc["panels"]
    return {}


def _quote_list():
    """桌面端句库在 ui/pages/home_page.py 的 QUOTES 里；这里只读不改它。"""
    try:
        from ui.pages.home_page import QUOTES
        return list(QUOTES)
    except Exception:
        return []


def _quote_with_text(q: dict) -> dict:
    """报告里要显示「当前这句」的原文。

    网页端能直接调 app.js 的 currentQuoteText()，桌面只交数据段，所以这里把
    currentIdx 解析成文字一起带上（report.js 优先读 customText，其次 currentText）。
    """
    q = dict(q or {})
    if not str(q.get("customText") or "").strip():
        Q = _quote_list()
        if Q:
            try:
                q["currentText"] = Q[int(q.get("currentIdx", 0) or 0) % len(Q)]
            except Exception:
                pass
    return q


def payload(data, nickname="", mode="move", purpose="backup", cats=None,
            app_version=None, exported_at=None) -> dict:
    """按网页 payloadOf 的结构出数据段。字段名一个都不能改。"""
    d = data or {}
    on = set(cats_norm(cats))
    life = {
        "nickname": nickname or d.get("nickname") or "",
        "version": d.get("version") or DATA_VERSION,
    }
    # 2026.12.06 改（本轮设置随报告同步）：四项设置只在「搬运版」里带，
    # 外发版剔干净——报告是给外人看的，头像/主题色/深色/模块开关属于个人配置，
    # 不外发。搬回自己另一台机器时才有意义，导入端据此回写并立刻刷界面。
    if mode != "out":
        life.update({
            "avatar": d.get("avatar") or "",
            "themeColor": d.get("themeColor") or "",
            "darkMode": bool(d.get("darkMode")),
            "modules": d.get("modules") if isinstance(d.get("modules"), dict) else {},
        })
    if "todo" in on:
        life["todos"] = d.get("todos") or []
    if "checkin" in on:
        life["checkins"] = d.get("checkins") or []
        life["checkinLog"] = d.get("checkinLog") or {}
    if "mood" in on:
        life["mood"] = d.get("mood") or {}
    if "note" in on:
        life["notes"] = d.get("notes") or {}
    if "quote" in on:
        life["quote"] = _quote_with_text(d.get("quote") or {})

    archive = None
    if "games" in on:
        panels = {k: v for k, v in _panels(d).items()
                  if isinstance(v, dict) and isinstance(v.get("panel"), dict)}
        if panels:
            archive = {"schema": "novarise.archive", "version": "1.0",
                       "owner": {}, "panels": panels}

    return {
        "schema": RPT_SCHEMA,
        "version": RPT_VERSION,
        "mode": "out" if mode == "out" else "move",
        "purpose": "device" if purpose == "device" else "backup",
        "cats": [c for c in CAT_IDS if c in on],
        "omitted": [c for c in CAT_IDS if c not in on],
        "appVersion": app_version or VERSION,
        "dataVersion": d.get("version") or DATA_VERSION,
        "exportedAt": exported_at or _now(),
        "source": "desktop",
        "data": life,
        "archive": archive,
    }


# ---------------- 网页版 report.js（打包时同步，运行时不依赖网页版目录） ----------------

_WEB_JS_CACHE = None


def _candidates():
    base = getattr(sys, "_MEIPASS", None)
    if base:
        yield os.path.join(base, "core", "report_web.js")
        yield os.path.join(base, "report_web.js")
    here = os.path.dirname(os.path.abspath(__file__))
    yield os.path.join(here, "report_web.js")
    # 开发态直接从网页版取，省得每天手动复制
    root = os.path.dirname(os.path.dirname(here))          # 0.0.0
    proj = os.path.dirname(os.path.dirname(root))          # Novarise
    yield os.path.join(proj, "网页版", "2.8-多端上架", "core", "report.js")


def web_js() -> str:
    global _WEB_JS_CACHE
    if _WEB_JS_CACHE is not None:
        return _WEB_JS_CACHE
    for p in _candidates():
        try:
            if p and os.path.exists(p):
                with open(p, "r", encoding="utf-8") as f:
                    src = f.read()
                if "NvReport" not in src:
                    continue
                # 整段内联进 <script>，字面量里的 </script> 会提前截断标签
                _WEB_JS_CACHE = src.replace("</script", "<\\/script")
                return _WEB_JS_CACHE
        except Exception:
            continue
    _WEB_JS_CACHE = ""
    return ""


def has_web_js() -> bool:
    return bool(web_js())


def build_html(data, nickname="", mode="move", purpose="backup", cats=None,
               app_version=None, exported_at=None) -> str:
    """导出用的自包含 HTML：数据段 + 网页 report.js + 渲染引导。"""
    d = data or {}
    name = nickname or d.get("nickname") or "未设置"
    pay = payload(d, nickname=name, mode=mode, purpose=purpose, cats=cats,
                  app_version=app_version, exported_at=exported_at)
    # < 一律转义，避免数据里出现 </script> 把文档截断（与网页端一致）
    blob = json.dumps(pay, ensure_ascii=False).replace("<", "\\u003c")
    js = web_js()
    if not js:
        raise RuntimeError("找不到网页版 report.js（core/report_web.js），先重新打包")

    boot = (
        "(function(){var el=document.getElementById('%s');if(!el)return;"
        "var P=JSON.parse(el.textContent);"
        "var rep={mode:P.mode,purpose:P.purpose,cats:P.cats,omitted:P.omitted,"
        "life:P.data||{},archive:P.archive||null,"
        "meta:{appVersion:P.appVersion,dataVersion:P.dataVersion,"
        "exportedAt:P.exportedAt,source:P.source}};"
        "var h=window.NvReport.buildHTML(rep);"
        "document.open();document.write(h);document.close();"
        "})();" % DATA_ID
    )

    return (
        '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
        '<title>冉星报告 · %s · %s</title></head><body>'
        '<script type="application/json" id="%s">%s</script>'
        '<script>%s</script>'
        '<script>%s</script>'
        '</body></html>'
    ) % (esc(name), esc(_date_of(pay)), DATA_ID, blob, js, boot)


def _date_of(pay: dict) -> str:
    return str(pay.get("exportedAt") or "")[:10]


def file_name(mode="move", day="") -> str:
    tag = "外发版" if mode == "out" else "搬运版"
    return "冉星报告-%s-%s.html" % (day or _today(), tag)


def read_payload(text: str):
    """从导出的 HTML 里取数据段。取不到返回 None（旧版报告没有数据段）。"""
    key = 'id="%s"' % DATA_ID
    i = text.find(key)
    if i < 0:
        return None
    j = text.find(">", i)
    k = text.find("</script>", j)
    if j < 0 or k < 0:
        return None
    raw = text[j + 1:k].strip()
    try:
        obj = json.loads(raw)
    except Exception:
        return None
    return obj if isinstance(obj, dict) else None


def write(path, data, nickname="", mode="move", purpose="backup", cats=None) -> tuple:
    try:
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(build_html(data, nickname, mode=mode, purpose=purpose, cats=cats))
        return True, "已导出报告到 " + path
    except Exception as e:
        return False, "导出失败：" + str(e)
