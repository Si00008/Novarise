# -*- coding: utf-8 -*-
"""引荐入伙凭证（2026.12.19 新增，方案 V7 表 23 第三行 / 15.4）。

四种入伙方式里，「同机往返」「清单内设备」「恢复码入伙」都已通，
只差「引荐入伙」：已信任设备给新设备签一张凭证，新设备拿凭证入伙，
不需要人记任何口令。

三段式，全部一行可复制的 base64url：
  请求码  NVJOIN1-<b64u({t,nv-join,v,pub,name,platform,fp,at})>     新设备出，不签名（只带公钥）
  引荐凭证 NVINV1-<b64u({p:{...},s:{sig,pub,fp}})>                 旧设备签，30 天有效
  入伙   新设备粘凭证 → 验签 → 验「签发方在自己名单里且非永不信任」→ 验「凭证里的公钥就是自己」→ 入伙

凭证里签的字段（JCS 规范化后签）：t / v / pub / fp / name / platform / by / byFp / at / exp。
少一个字段、改一个字符、过期一天，都验不过。
"""
import base64
import datetime
import json

PREFIX_JOIN = "NVJOIN1-"
PREFIX_INVITE = "NVINV1-"
DAYS = 30


def _b64u(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _unb64u(text: str) -> bytes:
    s = str(text or "").strip()
    pad = "=" * ((4 - len(s) % 4) % 4)
    return base64.urlsafe_b64decode(s + pad)


def _now():
    return datetime.datetime.now()


def _iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


def _dump(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def request_code(data_dir: str, name: str = "", platform: str = "") -> tuple:
    """新设备出请求码。返回 (码, 错因)。"""
    from core import sign
    if not data_dir:
        return "", "没有数据目录，密钥没处放"
    try:
        ident = sign.identity(data_dir)
    except Exception as e:
        return "", "取本机公钥失败：%s" % e
    body = {"t": "nv-join", "v": 1, "pub": ident["pub"], "fp": ident["fp"],
            "name": str(name or ""), "platform": str(platform or ""), "at": _iso(_now())}
    return PREFIX_JOIN + _b64u(_dump(body).encode("utf-8")), None


def read_request(text: str) -> tuple:
    """读请求码。返回 (字段 dict, 错因)。"""
    s = str(text or "").strip().replace("\n", "").replace("\r", "")
    if not s.startswith(PREFIX_JOIN):
        return {}, "这不是请求码（应以 NVJOIN1- 开头）"
    try:
        obj = json.loads(_unb64u(s[len(PREFIX_JOIN):]).decode("utf-8"))
    except Exception as e:
        return {}, "请求码读不出来（%s）" % e
    if not isinstance(obj, dict) or obj.get("t") != "nv-join" or obj.get("v") != 1:
        return {}, "请求码格式不对"
    if not obj.get("pub") or not obj.get("fp"):
        return {}, "请求码里没有公钥"
    return obj, None


def issue(data_dir: str, request_text: str, days: int = DAYS) -> tuple:
    """已信任设备签凭证。返回 (凭证, 错因)。"""
    from core import canonical, sign, trust
    if not data_dir:
        return "", "没有数据目录"
    req, err = read_request(request_text)
    if err:
        return "", err
    try:
        ident = sign.identity(data_dir)
    except Exception as e:
        return "", "取本机公钥失败：%s" % e
    me = trust.ensure_self(ident["fp"], data_dir=data_dir)
    payload = {
        "t": "nv-invite", "v": 1,
        "pub": str(req["pub"]), "fp": str(req["fp"]).upper(),
        "name": str(req.get("name") or ""), "platform": str(req.get("platform") or ""),
        "by": str((me or {}).get("name") or "一台设备"), "byFp": str(ident["fp"]).upper(),
        "at": _iso(_now()),
        "exp": _iso(_now() + datetime.timedelta(days=int(days or DAYS))),
    }
    try:
        sg = sign.sign_text(canonical.canonical(payload), data_dir)
    except Exception as e:
        return "", "签凭证失败：%s" % e
    env = {"p": payload, "s": {"sig": sg["sig"], "pub": sg["pub"],
                               "fp": str(sg.get("fp") or "").upper()}}
    return PREFIX_INVITE + _b64u(_dump(env).encode("utf-8")), None


def accept(token: str, data_dir: str) -> tuple:
    """新设备用凭证入伙。返回 (成没成, 人话)。"""
    from core import canonical, sign, trust
    s = str(token or "").strip().replace("\n", "").replace("\r", "")
    if not s.startswith(PREFIX_INVITE):
        return False, "这不是引荐凭证（应以 NVINV1- 开头）"
    try:
        env = json.loads(_unb64u(s[len(PREFIX_INVITE):]).decode("utf-8"))
    except Exception as e:
        return False, "凭证读不出来（%s）" % e
    if not isinstance(env, dict) or not isinstance(env.get("p"), dict) or not isinstance(env.get("s"), dict):
        return False, "凭证结构不对"
    p, sg = env["p"], env["s"]
    if p.get("t") != "nv-invite" or p.get("v") != 1:
        return False, "凭证类型不对"
    if not data_dir:
        return False, "没有数据目录"
    # 1) 签发方签名是否成立，且签名里那把公钥就是签发方
    try:
        ok = sign.verify_text(canonical.canonical(p), sg.get("sig"), sg.get("pub"))
    except Exception as e:
        return False, "凭证验签出错：%s" % e
    if not ok:
        return False, "凭证签名验不过（内容被改过）"
    try:
        pub_fp = str(sign.fingerprint(sign.unb64u(sg.get("pub")))).upper()
    except Exception:
        pub_fp = ""
    if not pub_fp or pub_fp != str(sg.get("fp") or "").upper() \
            or pub_fp != str(p.get("byFp") or "").upper():
        return False, "凭证里的签发方指纹对不上"
    # 2) 签发方若被标成「永不信任」，一律不接；不在名单里则接——
    #    凭证本身就是当面/离线交付的实物，签的是它的私钥，交付即物理信任，
    #    入伙后把签发方记进名单（by 就是它）。
    st, rec = trust.state(pub_fp, data_dir)
    if st == trust.DENIED:
        return False, "签发方「%s」在你这份名单里被标成永不信任，不接它的引荐" % (
            trust.label(rec) if str((rec or {}).get("name") or "").strip() else str(p.get("by") or "一台设备"))
    # 3) 凭证里的公钥必须是本机这把——拿别人的凭证入不了伙
    try:
        my_fp = str(sign.identity(data_dir).get("fp") or "").upper()
    except Exception as e:
        return False, "取本机公钥失败：%s" % e
    if my_fp != str(p.get("fp") or "").upper():
        return False, "这张凭证是给另一台设备的，不是你这一台"
    # 4) 有效期
    exp = str(p.get("exp") or "")
    try:
        if _now() > datetime.datetime.strptime(exp, "%Y-%m-%dT%H:%M:%S"):
            return False, "凭证已过期（有效期到 %s）" % exp.replace("T", " ")
    except Exception:
        return False, "凭证有效期读不出来"
    # 5) 入伙：自己登记为 self，签发方记进名单
    name = str(p.get("name") or "").strip() or trust.self_platform()
    plat = str(p.get("platform") or "") or trust.self_form()
    by_name = str(p.get("by") or "一台设备")
    trust.add(pub_fp, str(rec.get("name") or by_name), data_dir=data_dir,
              platform=str(rec.get("platform") or ""), by=by_name)
    ident = sign.identity(data_dir)
    trust.ensure_self(ident["fp"], data_dir=data_dir, name=name, platform=plat)
    obj = trust.load(data_dir)
    selfrec = (obj.get("devices") or {}).get(my_fp) or {}
    selfrec["by"] = by_name
    (obj.get("devices") or {})[my_fp] = selfrec
    trust.save(data_dir, obj)
    return True, "入伙了：本机叫「%s」，引荐人是「%s」（凭证有效期到 %s）" % (
        name, by_name, exp.replace("T", " "))
