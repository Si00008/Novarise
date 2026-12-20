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
# 【2026.12.16 新增】签名段，与网页 core/report.js 的 SIGN_ID 同名
SIGN_ID = "nv-report-sign"
# 【2026.12.16 新增】信封段（搬运版整段加密），与网页端的 ENV_ID 同名
ENV_ID = "nv-report-env"
# 【2026.12.16 新增】设备清单段（方案 15.3 表 22），与网页端的 DEV_ID 同名
DEV_ID = "nv-report-dev"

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
        # 【2026.12.18 增】按天标的情况也要搬：不加这一行，桌面导出的报告数据段里
        # 就没有「情况」，导回网页后那几天的标注全丢（网页端 report.js 是带的，两端要对齐）。
        life["checkinNote"] = d.get("checkinNote") or {}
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


# ---------------- 搬运版的投影与信封（2026.12.16 新增，18.5 的 C1-2） ----------------

def preview_payload(pay):
    """搬运版正文用的骨架（2026.12.21 改，R216）：正文一个数据字段都不放。

    正文是明文（双击就能看），所以只留封面要用的几个字段；全量一律进信封，
    导入时装回去。与网页端 report.js 的 previewPayload 同一口径。
    """
    p = pay or {}
    d = p.get("data") if isinstance(p.get("data"), dict) else {}
    return {
        "schema": p.get("schema"),
        "version": p.get("version"),
        "mode": p.get("mode"),
        "purpose": p.get("purpose"),
        "cats": [],
        "omitted": [],
        "appVersion": p.get("appVersion"),
        "dataVersion": p.get("dataVersion"),
        "exportedAt": p.get("exportedAt"),
        "source": p.get("source"),
        "data": {"nickname": d.get("nickname") or "", "version": d.get("version") or ""},
        "archive": None,
    }


def _kek_path(data_dir):
    return os.path.join(str(data_dir), "report_kek.json")


def load_kek(data_dir):
    """读本机信封 KEK；没有返回 None。KEK 用 DPAPI 加密存盘，换账户即失效。"""
    if not data_dir:
        return None
    p = _kek_path(data_dir)
    if not os.path.exists(p):
        return None
    from core.sign import _unprotect, unb64u
    try:
        with open(p, "r", encoding="utf-8") as f:
            rec = json.load(f)
        raw = _unprotect(unb64u(rec.get("k_enc")))
    except Exception as e:
        raise RuntimeError("本机信封钥匙读不出来：%s" % e)
    if len(raw) != 32:
        raise RuntimeError("本机信封钥匙长度不对（%d 字节）" % len(raw))
    return raw


def load_or_create_kek(data_dir):
    raw = load_kek(data_dir)
    if raw:
        return raw
    import secrets
    from core.sign import _protect, _unprotect, b64u, unb64u
    k = secrets.token_bytes(32)
    body = {"v": 1, "enc": "dpapi", "k_enc": b64u(_protect(k)), "madeAt": _now()}
    p = _kek_path(data_dir)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(body, f, ensure_ascii=False, indent=2)
    # 回读校验：解得回来才替换，免得写出一把谁都开不了的钥匙
    with open(tmp, "r", encoding="utf-8") as f:
        rec = json.load(f)
    if _unprotect(unb64u(rec.get("k_enc"))) != k:
        try:
            os.remove(tmp)
        except Exception:
            pass
        raise RuntimeError("本机信封钥匙写入后校验不一致，已放弃覆盖")
    os.replace(tmp, p)
    return k


def write_env(pay, data_dir):
    """把全量数据段封成信封段（搬运版才有）。

    A 段用本机 KEK（同机自动解），B 段用恢复码（换机器/换账户时解）。
    信封里只记恢复码的指纹 codeFp，不记码本身。
    """
    from core import envelope, recover
    text = json.dumps(pay, ensure_ascii=False)
    code, cfp = "", ""
    try:
        code, cfp = recover.ensure_code(data_dir)
    except Exception:
        # 恢复码存不下不拦导出：这时只剩 A 段，同机照样能解
        code, cfp = "", ""
    env, _k = envelope.make_env(text, local_kek=load_or_create_kek(data_dir),
                                recover_code=code or None)
    env["codeFp"] = cfp
    return env


def read_env(text):
    return _json_block(text, ENV_ID)


def open_env(env, data_dir, code=""):
    """解信封段，返回全量 payload。解不开抛 RuntimeError，消息直接给人看。

    顺序：先本机 A 段（有就用，快且不用输码），再恢复码 B 段（给了码才走）。
    """
    from core import envelope
    kek = load_kek(data_dir) if data_dir else None
    if kek:
        try:
            k = envelope.env_k_with_local(env, kek)
            return json.loads(envelope.env_decrypt(env, k))
        except envelope.EnvelopeError as e:
            if not (code and (env.get("k") or {}).get("b")):
                if (env.get("k") or {}).get("b"):
                    raise RuntimeError("本机钥匙开不了：%s。可以改用恢复码打开" % e)
                raise RuntimeError("本机钥匙开不了：%s" % e)
    if code:
        return open_env_with_code(env, code)
    raise RuntimeError("本机没有这份报告的信封钥匙（换过账户或换过机器），得用恢复码打开")


def open_env_with_code(env, code):
    """只用恢复码解信封段（不给本机钥匙机会，跨端、换机时用）。"""
    from core import envelope, recover
    if not recover.norm(code):
        raise RuntimeError("恢复码是空的")
    b = (env.get("k") or {}).get("b")
    if not b:
        raise RuntimeError("这份报告里没有恢复码信封，只能在本机打开")
    cfp = str(env.get("codeFp") or "").upper()
    if cfp and recover.fp_of(code) != cfp:
        raise RuntimeError("恢复码不对：和这份报告记的指纹对不上")
    try:
        k = envelope.env_k_with_code(env, code)
    except envelope.EnvelopeError:
        raise RuntimeError("恢复码不对：信封解不开")
    return json.loads(envelope.env_decrypt(env, k))


# ---------------- 导入前的体检（2026.12.16 新增，18.5 的 C1-4） ----------------
# 只读不写：告诉人「这是份什么报告、能不能开、导入之后会发生什么」。
# 口径：能开的不拦人，只把后果说清；开不了的当场拦住，别让人导一半才发现。

def diagnose(text, data_dir="", code=""):
    """体检一份报告。返回 dict，字段固定：

      kind        report-enc / report-plain / legacy-json / unknown
      level       safe / warn / risk / block
      title       一句话结论
      lines       逐条后果说明（人话，直接展示）
      need_code   True 表示缺恢复码，问一句再试（此时一个字没写）
      importable  能不能继续导入
      mode        move / out
      sig_state   ok / nosig / bad
      cats        正文里带着的类
    """
    r = {"kind": "unknown", "level": "block", "title": "", "lines": [],
         "need_code": False, "importable": False, "mode": "", "sig_state": "nosig",
         "cats": []}
    raw = str(text or "")
    pay = read_payload(raw)
    env = read_env(raw)
    sig = read_sig(raw)
    dev = read_dev(raw)

    if not pay and not env:
        low = raw.lower()
        if "<html" in low or "<!doctype" in low:
            r["title"] = "这是一份只有展示、没有数据段的旧报告"
            r["lines"].append("HTML 里没有 #nv-report-data，读不回来任何数据。")
        else:
            r["title"] = "认不出这个文件"
            r["lines"].append("既不是冉星报告，也不是旧版备份。")
        return r

    # 旧版 JSON 备份 / 档案：明文、无签名
    if pay and pay.get("schema") != RPT_SCHEMA and (
            pay.get("todos") is not None or pay.get("checkins") is not None
            or pay.get("mood") is not None):
        r.update({"kind": "legacy-json", "level": "risk", "importable": True, "mode": "move",
                  "title": "旧版 JSON 备份（明文、无签名）"})
        r["lines"].append("早期备份格式，整份覆盖当前数据，不是按类合并。")
        r["lines"].append("没有签名也没有信封：谁拿到都能读，也看不出有没有被改过。")
        r["lines"].append("导入前会自动留一份快照，导错了可回滚。")
        return r

    if pay and pay.get("schema") == "novarise.archive":
        r.update({"kind": "legacy-json", "level": "warn", "importable": True, "mode": "move",
                  "title": "旧版游戏档案（明文、无签名）"})
        r["lines"].append("只会并进游戏档案，不动生活数据。")
        r["lines"].append("没有签名：内容有没有被改过看不出来。")
        return r

    if pay and pay.get("schema") != RPT_SCHEMA:
        r["title"] = "不是冉星报告（schema=%s）" % pay.get("schema")
        r["lines"].append("数据段自述格式对不上，不敢往库里写。")
        return r

    # 永不信任的机器：连信封都不用解，门都不开（2026.12.16 增，C2-1）
    from core import trust as _t0
    _fp0 = str((sig or {}).get("fp") or "").upper() if isinstance(sig, dict) else ""
    if _fp0 and data_dir:
        _st0, _rec0 = _t0.state(_fp0, data_dir)
        if _st0 == _t0.DENIED:
            r.update({"level": "block", "importable": False, "signer_fp": _fp0,
                      "signer": str((sig or {}).get("signer") or ""), "trust": _st0,
                      "title": "这台签名机被你标过「永不信任」"})
            r["lines"].append("来源：%s" % _t0.label(_rec0))
            r["lines"].append("名单里写着永不信任，签名再对也不收。要改主意就去设置页删掉这一条。")
            return r

    # 有信封：先把全量解出来。签名盖的是全量那份，拿投影去验必然对不上。
    if env:
        r["kind"] = "report-enc"
        ver = env.get("v")
        alg = str(env.get("alg") or "")
        if ver not in (1, None) or alg not in ("A256GCM+A256KW", ""):
            r["title"] = "信封版本不认识（v=%s / %s）" % (ver, alg or "无算法")
            r["lines"].append("用更新版本的冉星打开，或让对方重导一份。")
            return r
        try:
            pay2 = open_env(env, data_dir, code=code) if code else open_env(env, data_dir)
        except RuntimeError as e:
            if (env.get("k") or {}).get("b"):
                r.update({"need_code": True, "level": "warn",
                          "title": "加密搬运版，要一把钥匙（本机钥匙或恢复码）"})
                r["lines"].append("正文只有封面，一个数据字段都没有：全量封在信封里，现在看不到。")
                r["lines"].append("本机钥匙打不开：%s。" % str(e))
                r["lines"].append("输对钥匙即把这台设备记为已授权，之后正常导入不再问；"
                                  "被本机拉黑的设备输什么都不收。")
                return r
            r["title"] = "加密搬运版，但这台机器打不开"
            r["lines"].append(str(e))
            r["lines"].append("信封里没有恢复码那段，只能在导出的那台机器上开。")
            return r
        pay = pay2

    if not isinstance(pay, dict):
        r["title"] = "数据段解出来不是对象，读不了"
        return r

    # 签名：用最终这份数据段验
    if sig is None:
        r["sig_state"] = "nosig"
    elif sig.get("broken"):
        r["sig_state"] = "bad"
        r["_sig_note"] = "签名段读不出来，文件八成被改过"
    else:
        st, note = verify_report(pay, sig, env=env, dev=dev)
        r["sig_state"] = st if st in ("ok", "bad") else "nosig"
        r["_sig_note"] = note

    if r["sig_state"] == "bad":
        r.update({"level": "block", "importable": False, "title": "签名对不上，导入被拒"})
        r["lines"].append(str(r.get("_sig_note") or "数据段和签名不一致。"))
        r["lines"].append("改过的数据一旦写进库里就收不回来，所以这里直接停。")
        return r

    # 【2026.12.17 增】报告一律要签名：没有签名段也算不能认（来源、完整性都无从判断）。
    # 只限「报告」，旧版 JSON 备份与游戏档案是另一条路（storage.peek_import 的 legacy 分支）。
    if r["sig_state"] == "nosig":
        r.update({"level": "block", "importable": False, "title": "没有签名，导入被拒"})
        r["lines"].append("这份报告没有签名段：谁做的、签完之后有没有被改，都无从判断。")
        r["lines"].append("口径是「报告必须有签名」，所以这里直接停，一个字都不写。")
        r["lines"].append("要用这份数据，就在当时那台设备上用新版重新导出一次，再拿新的来导。")
        return r

    # 设备清单（2026.12.16 增，方案 15.3）：先确认它自称的设备和签名对得上
    from core import trust as _trust
    fp = str(sig.get("fp") or "").upper() if isinstance(sig, dict) else ""
    r["signer_fp"] = fp
    r["signer"] = str((sig or {}).get("signer") or "") if isinstance(sig, dict) else ""
    r["dev_name"] = ""
    r["dev_platform"] = ""
    r["dev_count"] = 0
    self_dev = {}
    if isinstance(dev, dict):
        self_dev = dev.get("self") if isinstance(dev.get("self"), dict) else {}
        r["dev_name"] = str(self_dev.get("name") or "")
        r["dev_platform"] = str(self_dev.get("platform") or "")
        r["dev_count"] = len([x for x in (dev.get("list") or []) if isinstance(x, dict)])
        if fp and str(self_dev.get("id") or "").upper() not in ("", fp[:8]):
            r.update({"level": "block", "importable": False,
                      "title": "清单自称的设备和签名对不上"})
            r["lines"].append("清单写的是「%s」（%s），签名机却是 %s——两处打架，这份不能认。"
                              % (r["dev_name"] or "未命名", str(self_dev.get("id") or ""),
                                 _trust.dev_id_display(fp)))
            return r

    # 信任列表（2026.12.16 增，C2-1）：签名机是不是自己人。三态：已知 / 陌生 / 永不信任
    r["trust"] = ""
    if fp and r["sig_state"] == "ok" and data_dir:
        tst, rec = _trust.state(fp, data_dir)
        r["trust"] = tst
        if tst == _trust.DENIED:
            r.update({"level": "block", "importable": False,
                      "title": "这台签名机被你标过「永不信任」"})
            r["lines"].append("来源：%s" % _trust.label(rec))
            r["lines"].append("名单里写着永不信任，签名再对也不收。要改主意就去设置页删掉这一条。")
            return r
        if tst == _trust.KNOWN:
            r["lines"].append("来源：%s（本机信任列表里认过）" % _trust.label(rec))
        elif code:
            # 【2026.12.21 改（R216）】钥匙验过就算授权：不再问「要不要认这台」，
            # 直接记成已授权，以后它导出的报告只报名字。
            nm = r["dev_name"] or ("%s · %s" % (r.get("dev_platform") or "设备", _today()[5:]))
            _trust.add(fp, name=nm, data_dir=data_dir, note="钥匙授权",
                       platform=r["dev_platform"] or _trust.self_form())
            r["trust"] = _trust.KNOWN
            r["lines"].append("来源：%s（首次导入，钥匙验过，已记为已授权）" % nm)
        elif r["dev_name"]:
            # 名字在签名范围内，改不了；但陌生设备的名字只是它自己报的，认过以名单为准
            r["lines"].append("来源：陌生设备「%s」（报告里自己报的名字，还没认过）"
                              % r["dev_name"])
            r["lines"].append("陌生不等于坏，只说明这台机器你还没认过；认过之后就只报名字。")
        else:
            r["lines"].append("来源：陌生设备，不在本机信任列表里")
            r["lines"].append("陌生不等于坏，只说明这台机器你还没认过；认过之后就只报名字。")

    if r["dev_count"]:
        r["lines"].append("这份报告带了设备清单（%d 台，随签名一起，改一台就验不过）。"
                          % r["dev_count"])
    elif isinstance(dev, dict) and "dev" not in str((sig or {}).get("scope") or ""):
        r["lines"].append("注意：这份里的设备清单不在签名范围内，只能作参考，不能当凭证。")

    if env:
        r["importable"] = True
        r["level"] = "safe" if r["sig_state"] == "ok" else "warn"
        r["title"] = ("加密搬运版（签名通过）" if r["sig_state"] == "ok"
                      else "加密搬运版（没有签名）")
        r["lines"].append("已解开：便签原文与心情备注会一起写回。")
        if r["sig_state"] != "ok":
            r["lines"].append("信封能开，但没有签名段：内容有没有被改过无从判断。")
    else:
        r["kind"] = "report-plain"
        r["importable"] = True
        if r["sig_state"] == "ok":
            r.update({"level": "warn", "title": "明文搬运版（签名通过）"})
            r["lines"].append("这份没有信封：便签原文、心情备注、凭据在正文里都是明文，"
                              "谁拿到文件都能直接看。")
            r["lines"].append("签名只证明「签完之后没被改」，盖不住内容本身是明文。")
        else:
            r.update({"level": "risk", "title": "明文搬运版（无签名）"})
            r["lines"].append("既没有信封也没有签名：内容明文，被改过也看不出来。")
            r["lines"].append("只建议导入自己导出的文件；别人发来的先问清来源。")

    mode = pay.get("mode") or "move"
    r["mode"] = mode
    cats = [c for c in (pay.get("cats") or []) if isinstance(c, str)]
    r["cats"] = cats
    labels = {c[0]: c[1] for c in CATS}
    if mode == "out":
        r["lines"].append("这是外发版：只带 %d 类（%s）。省略的类导入后保持原样，不能当完整恢复用。"
                          % (len(cats), "、".join(labels.get(c, c) for c in cats) or "无"))
        r["lines"].append("外发版本来就不带凭据与部分设置，导进来也不会补上。")
    else:
        arc = pay.get("archive") if isinstance(pay.get("archive"), dict) else None
        panels = (arc or {}).get("panels")
        n_panel = len(panels) if isinstance(panels, dict) else 0
        r["lines"].append("搬运版按类合并：文件里带了的类覆盖本机，没带的保持不动。")
        if n_panel:
            r["lines"].append("游戏档案带 %d 个板块，会并进本机（同名板块以这份为准）。" % n_panel)

    # 换过恢复码：旧报告会开不了，提前说一声
    if env and code and str(env.get("codeFp") or ""):
        from core import recover
        if recover.fp_of(code) != str(env.get("codeFp")).upper():
            r["lines"].append("注意：现在这串码和报告记的指纹不一样，"
                              "旧报告得用当时那份码。")

    if not r["title"]:
        r["title"] = "冉星报告"
    r["importable"] = True
    return r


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
    root = os.path.dirname(os.path.dirname(here))          # 源码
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


# ---------------- 某天事实取数（与网页共用同一份 dayfacts.js，2026.12.18） ----------------
# 报告里的「某天某习惯打卡几次」必须和页面用同一套口径，否则页面修好了报告还是旧算法。

_FACTS_JS_CACHE = None


def _facts_candidates():
    base = getattr(sys, "_MEIPASS", None)
    if base:
        yield os.path.join(base, "core", "dayfacts.js")
        yield os.path.join(base, "dayfacts.js")
    here = os.path.dirname(os.path.abspath(__file__))
    yield os.path.join(here, "dayfacts.js")
    # 开发态直接从网页版取
    root = os.path.dirname(os.path.dirname(here))
    proj = os.path.dirname(os.path.dirname(root))
    yield os.path.join(proj, "网页版", "2.8-多端上架", "core", "dayfacts.js")


def facts_js() -> str:
    """必须排在 report_web.js 之前内联：后者的 habitCountOn 会转调 NvDayFacts。"""
    global _FACTS_JS_CACHE
    if _FACTS_JS_CACHE is not None:
        return _FACTS_JS_CACHE
    for p in _facts_candidates():
        try:
            if p and os.path.exists(p):
                with open(p, "r", encoding="utf-8") as f:
                    src = f.read()
                if "NvDayFacts" not in src:
                    continue
                _FACTS_JS_CACHE = src.replace("</script", "<\\/script")
                return _FACTS_JS_CACHE
        except Exception:
            continue
    _FACTS_JS_CACHE = ""
    return ""


def has_web_js() -> bool:
    return bool(web_js())


def build_html(data, nickname="", mode="move", purpose="backup", cats=None,
               app_version=None, exported_at=None, sign_block=None,
               pay=None, view_payload=None, env_block=None, dev_block=None) -> str:
    """导出用的自包含 HTML：数据段 + 网页 report.js + 渲染引导。

    view_payload：正文段用哪份数据渲染（搬运版传投影，便签/心情原文已清空）
    env_block：信封段（搬运版才有），全量数据在它里面
    """
    d = data or {}
    name = nickname or d.get("nickname") or "未设置"
    if pay is None:
        pay = payload(d, nickname=name, mode=mode, purpose=purpose, cats=cats,
                      app_version=app_version, exported_at=exported_at)
    view = view_payload if view_payload is not None else pay
    # < 一律转义，避免数据里出现 </script> 把文档截断（与网页端一致）
    blob = json.dumps(view, ensure_ascii=False).replace("<", "\\u003c")
    js = web_js()
    if not js:
        raise RuntimeError("找不到网页版 report.js（core/report_web.js），先重新打包")

    boot = (
        "(function(){var el=document.getElementById('%s');if(!el)return;"
        "var P=JSON.parse(el.textContent);"
        "var rep={mode:P.mode,purpose:P.purpose,cats:P.cats,omitted:P.omitted,"
        "life:P.data||{},archive:P.archive||null,stub:%s,"
        "meta:{appVersion:P.appVersion,dataVersion:P.dataVersion,"
        "exportedAt:P.exportedAt,source:P.source}};"
        "var h=window.NvReport.buildHTML(rep);"
        "document.open();document.write(h);document.close();"
        "})();" % (DATA_ID, "true" if env_block else "false")
    )

    sig_html = ""
    if sign_block:
        sig_html = ('<script type="application/json" id="%s">%s</script>'
                    % (SIGN_ID, json.dumps(sign_block, ensure_ascii=False).replace("<", "\\u003c")))

    env_html = ""
    if env_block:
        env_html = ('<script type="application/json" id="%s">%s</script>'
                    % (ENV_ID, json.dumps(env_block, ensure_ascii=False).replace("<", "\\u003c")))

    dev_html = ""
    if dev_block:
        dev_html = ('<script type="application/json" id="%s">%s</script>'
                    % (DEV_ID, json.dumps(dev_block, ensure_ascii=False).replace("<", "\\u003c")))

    return (
        '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
        '<title>冉星报告 · %s · %s</title></head><body>'
        '<script type="application/json" id="%s">%s</script>'
        '%s'
        '%s'
        '%s'
        '<script>%s</script>'
        '<script>%s</script>'
        '<script>%s</script>'
        '</body></html>'
    ) % (esc(name), esc(_date_of(pay)), DATA_ID, blob, sig_html, env_html, dev_html,
         facts_js(), js, boot)


def _date_of(pay: dict) -> str:
    return str(pay.get("exportedAt") or "")[:10]


def file_name(mode="move", day="") -> str:
    tag = "外发版" if mode == "out" else "搬运版"
    return "冉星报告-%s-%s.html" % (day or _today(), tag)


def read_payload(text: str):
    """从导出的 HTML 里取数据段。取不到返回 None（旧版报告没有数据段）。"""
    return _json_block(text, DATA_ID)


def read_sig(text: str):
    """取签名段。没有返回 None；有但读坏了返回 {"broken": True}。"""
    obj = _json_block(text, SIGN_ID)
    if obj is None:
        # 区分「没有这一段」和「有但空/坏」
        key = 'id="%s"' % SIGN_ID
        if key in text or ("id='%s'" % SIGN_ID) in text:
            return {"broken": True}
        return None
    return obj


def read_dev(text: str):
    """取设备清单段。没有返回 None；有但读坏了也返回 None（清单坏了按被拆过处理）。"""
    obj = _json_block(text, DEV_ID)
    if obj is None or not isinstance(obj.get("self"), dict):
        return None
    return obj


def device_block(fp: str = "", data_dir: str = "", platform: str = "", name: str = ""):
    """构造报告里带的设备清单（方案 15.3 表 22）。

    只列已信任设备、不含「永不信任」；导出端自己排第一并标 role=export；
    名字与平台都进签名范围，改一个字节就验不过。
    """
    from core import trust
    key = str(fp or "").strip().upper()
    if not key:
        return None
    plat = str(platform or trust.self_form())
    rec = trust.ensure_self(key, data_dir, name=name, platform=plat)
    me = {
        "id": trust.dev_id(key),
        "name": str((rec or {}).get("name") or name or plat),
        "platform": str((rec or {}).get("platform") or plat),
        "first_seen": str((rec or {}).get("added") or ""),
        "endorsed_by": str((rec or {}).get("by") or "本机"),
        "last_seen": str((rec or {}).get("used") or ""),
        "role": "export",
    }
    others = [r for r in trust.listing(data_dir) if str(r.get("id")) != me["id"]]
    return {"v": 1, "max": trust.MAX_DEVICES, "self": me, "list": [me] + others}


def _json_block(text: str, block_id: str):
    key = 'id="%s"' % block_id
    i = text.find(key)
    if i < 0:
        key2 = "id='%s'" % block_id
        i = text.find(key2)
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


def sign_for(data, nickname="", mode="move", purpose="backup", cats=None,
             app_version=None, exported_at=None, data_dir="", pay=None, env=None,
             dev=None) -> tuple:
    """签这份报告。返回 (签名段 or None, 没签成的原因 or None)。

    签的对象必须和网页端一模一样。2026.12.16 起先后纳入信封与设备清单：
      {"pay": <整份 pay>, "env": <信封段>, "dev": <设备清单>}
    换掉/移走任何一段都会验不过（C2-3 的验收 + 方案 15.3 的清单签名）。
    """
    if not data_dir:
        return None, "没有数据目录，密钥没处放"
    from core import canonical, sign  # 放函数里，避免模块级循环引用
    if pay is None:
        pay = payload(data or {}, nickname=nickname, mode=mode, purpose=purpose, cats=cats,
                      app_version=app_version, exported_at=exported_at)
    target = {"pay": pay}
    parts = ["pay"]
    if env:
        target["env"] = env
        parts.append("env")
    if dev:
        target["dev"] = dev
        parts.append("dev")
    target = target if len(parts) > 1 else pay
    try:
        sg = sign.sign_text(canonical.canonical(target), data_dir)
        sg["dataFp"] = canonical.fingerprint(pay)
        sg["scope"] = "+".join(parts)
        sg["appVersion"] = str(pay.get("appVersion") or "")
        return sg, None
    except Exception as e:
        return None, str(e)


def verify_report(pay, sig, env=None, dev=None) -> tuple:
    """验报告。返回 (state, 人话)：state ∈ ok / nosig / bad。

    签名范围按 scope 逐段核对：写了 env 就必须有信封段，写了 dev 就必须有清单段，
    少一段直接判 bad——这正是 C2-3 与方案 15.3 要的「拆一段就验不过」。
    旧报告 scope 为空或只有 pay，仍按老口径验，不追溯。
    """
    if not sig:
        return "nosig", "来源未验证：这份没有签名段（旧版报告，或导出时没签成）"
    if sig.get("broken"):
        return "bad", "签名段读不出来，文件八成被改过"
    from core import canonical, sign
    scope = str(sig.get("scope") or "")
    target = {"pay": pay}
    parts = ["pay"]
    if "env" in scope:
        if env is None:
            return "bad", "信封段不见了，但签名写的是「数据段 + 信封」——这份被拆过，不能认"
        target["env"] = env
        parts.append("env")
    if "dev" in scope:
        if dev is None:
            return "bad", "设备清单不见了，但签名写的是「数据段 + 信封 + 清单」——这份被拆过，不能认"
        target["dev"] = dev
        parts.append("dev")
    target = target if len(parts) > 1 else pay
    try:
        text = canonical.canonical(target)
    except Exception as e:
        return "bad", "数据段结构异常，连规范化都做不了：%s" % e
    try:
        ok = sign.verify_text(text, sig.get("sig"), sig.get("pub"))
    except Exception as e:
        return "bad", "验签出错：%s" % e
    if ok:
        when = str(sig.get("signedAt") or "")[:16].replace("T", " ")
        note = "签名校验通过%s" % ((" · " + when) if when else "")
        if "env" in scope:
            note += " · 信封在签名范围内"
        if "dev" in scope:
            note += " · 设备清单在签名范围内"
        if sig.get("ephemeral"):
            note += "。签名方用的是临时密钥（每次开会换一把），能证明内容没被改，认不了是谁签的"
        return "ok", note
    return "bad", "签名校验不通过：数据段和签名对不上 —— 内容被改过，或者签名机不认识"


def check_scoped(html: str, data_dir: str = "") -> tuple:
    """导出自检的一条：信封与设备清单都得在签名范围内。返回 (ok, 人话)。

    签的是「数据段 + 信封 + 清单」，所以验的时候要先把信封解开（导出端本机有钥匙）。
    解不开就不算过——一份自己都开不了的报告，等于没签。
    """
    sig = read_sig(html)
    env = read_env(html)
    dev = read_dev(html)
    scope = str((sig or {}).get("scope") or "")

    if dev is not None and "dev" not in scope:
        return False, "设备清单在文件里，但不在签名范围内（可被换掉）"
    if "dev" in scope and dev is None:
        return False, "签名写的是「含设备清单」，但文件里没有清单段——清单被移走了"

    if env is None:
        # 签名说含信封、文件里却没有 → 信封被拆掉了，这条也算不过
        if "env" in scope:
            return False, "签名写的是「数据段 + 信封」，但文件里没有信封段——信封被移走了"
        return True, "没有信封段，这项不适用"
    if not sig or sig.get("broken"):
        return False, "有信封但没有签名段，信封不在签名范围内"
    if "env" not in scope:
        return False, "签名只盖了数据段，信封可被替换"
    try:
        pay = open_env(env, data_dir) if data_dir else read_payload(html)
    except Exception as e:
        return False, "信封解不开，没法联验：%s" % e
    try:
        st, note = verify_report(pay, sig, env=env, dev=dev)
    except Exception as e:
        return False, "联验出错：%s" % e
    if st != "ok":
        return False, note
    return True, note


def check_env_scoped(html: str, data_dir: str = "") -> tuple:
    """旧名保留：调用方还认这个名字，行为已扩到含设备清单。"""
    return check_scoped(html, data_dir)


def write(path, data, nickname="", mode="move", purpose="backup", cats=None,
          data_dir="") -> tuple:
    name = nickname or (data or {}).get("nickname") or "未设置"
    # 整份数据段只算一次：签名和正文用的是同一份，导出时间不会跨分钟对不上
    pay = payload(data or {}, nickname=name, mode=mode, purpose=purpose, cats=cats)
    # 2026.12.16 改（C2-3）：先信封、后签名。签的对象是「数据段 + 信封」，
    # 所以信封得先站好位置，不能像原来那样签完再补——那样签不到它。
    env = None
    view = None
    env_note = ""
    if mode != "out":
        # 搬运版：全量进信封，正文只放投影（便签原文与心情备注已清空）
        if not data_dir:
            env_note = "；没有数据目录，正文只能写明文"
        else:
            try:
                env = write_env(pay, data_dir)
                view = preview_payload(pay)
            except Exception as e:
                return False, "导出失败：信封封不起来（%s）" % e
    # 【2026.12.16 增（方案 15.3）】设备清单：首次导出时给本机起名，随报告一起签
    dev = None
    dev_note = ""
    if data_dir:
        try:
            from core import sign as _sign
            fp = str(_sign.identity(data_dir).get("fp") or "")
            dev = device_block(fp, data_dir=data_dir)
        except Exception as e:
            dev = None
            dev_note = "；没有带上设备清单（%s）" % e
    sig, err = sign_for(data, nickname=name, mode=mode, purpose=purpose, cats=cats,
                        data_dir=data_dir, pay=pay, env=env, dev=dev)
    # 【2026.12.21 改（R216）】搬运版必须带签名：没签名就认不出是哪台设备，
    # 导入端只能拒收；签不成就不出文件，别导出自己都打不开的东西。
    if not sig and mode != "out":
        return False, "导出失败：搬运版没签成（%s）。这份发出去导不回来，先重启冉星再试" % err
    try:
        html = build_html(data, nickname=name, mode=mode, purpose=purpose, cats=cats,
                          sign_block=sig, pay=pay, view_payload=view, env_block=env,
                          dev_block=dev)
        # 2026.12.16 增（C2-3 / 15.3 导出前自检）：信封与清单都必须在签名范围内。
        # 这一条不过就不落盘——能被替身的一段，签了等于没签。
        ok_env, why_env = check_scoped(html, data_dir)
        if not ok_env:
            return False, "导出失败：自检没过（信封/清单不在签名范围内：%s）" % why_env
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(html)
        note = "；已签名" if sig else ("；未签名（%s）" % err)
        if dev:
            n = len(dev.get("list") or [])
            note += "；设备清单 %d 台（本机「%s」排第一，随签名一起）" % (n, dev["self"]["name"])
        note += dev_note
        if env:
            note += "；正文只有封面（一个数据字段都不留），全量在信封里（同机自动解）；信封在签名范围内"
        return True, "已导出报告到 " + path + note + env_note
    except Exception as e:
        return False, "导出失败：" + str(e)
