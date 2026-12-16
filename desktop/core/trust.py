# -*- coding: utf-8 -*-
"""本机信任列表（2026.12.16 新增，方案 C2-1）。

一份报告签出来了，导入端要判断「这台签名的机器是不是本人」：
  known    在名单里、没被标过「永不信任」——认，弹框里只说一句来源；
  stranger 从没见过——提示陌生，问一句要不要加进名单；
  denied   被显式标成「永不信任」——直接拒，连确认都不给。

存在哪：数据目录下的 trustlist.json，跟数据走、不跟程序走；换机器就重新认识，
换回来还是同一份名单。里面只有公钥指纹、名字和时间，没有私钥材料，所以明文存。

为什么不加密：这份文件被改，最多把一台陌生机器写成「认识」——签名照样要过
ECDSA 校验，验签还是安全的那道门。加密反而会让「数据目录被拷走就认不出自己人」。

淘汰：名单上限 16 台。加第 17 台时按最近一次使用时间淘汰最旧的那台，
这跟文档里「上限 16 台，超出按最近一次使用淘汰」一致。
"""
import json
import os
import time

FILE_NAME = "trustlist.json"
MAX_DEVICES = 16

KNOWN = "known"
STRANGER = "stranger"
DENIED = "denied"


def path_of(data_dir: str) -> str:
    d = str(data_dir or "")
    if not d:
        return ""
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, FILE_NAME)


def _blank() -> dict:
    return {"v": 1, "devices": {}}


def load(data_dir: str) -> dict:
    """读名单。文件坏了就当空名单——不拦着人用，只是所有签名机都算陌生。"""
    p = path_of(data_dir)
    if not p or not os.path.isfile(p):
        return _blank()
    try:
        with open(p, "r", encoding="utf-8") as f:
            obj = json.load(f)
        if not isinstance(obj, dict) or not isinstance(obj.get("devices"), dict):
            return _blank()
        obj.setdefault("v", 1)
        return obj
    except Exception:
        return _blank()


def save(data_dir: str, obj: dict) -> bool:
    """整份写回：先写 .tmp 再替换，写一半断电也不会留半个 JSON。"""
    p = path_of(data_dir)
    if not p:
        return False
    tmp = p + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)
        os.replace(tmp, p)
        return True
    except Exception:
        try:
            if os.path.isfile(tmp):
                os.remove(tmp)
        except Exception:
            pass
        return False


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def state(fp: str, data_dir: str) -> tuple:
    """三态 + 记录本身。fp 空（没签名）一律按陌生。"""
    key = str(fp or "").upper()
    obj = load(data_dir)
    rec = obj.get("devices", {}).get(key)
    if not rec:
        return STRANGER, {}
    if rec.get("deny"):
        return DENIED, rec
    return KNOWN, rec


def _trim(devices: dict) -> None:
    """超过上限就按最近一次使用淘汰最旧的，本机自己那条永远不淘汰。"""
    if len(devices) <= MAX_DEVICES:
        return
    mine = {k: v for k, v in devices.items() if v.get("self")}
    others = {k: v for k, v in devices.items() if not v.get("self")}
    for k, _ in sorted(others.items(), key=lambda kv: str(kv[1].get("used") or ""))[
            :max(0, len(devices) - MAX_DEVICES)]:
        devices.pop(k, None)


def add(fp: str, name: str = "", data_dir: str = "", note: str = "",
        self_device: bool = False, platform: str = "", by: str = "") -> bool:
    key = str(fp or "").upper()
    if not key:
        return False
    obj = load(data_dir)
    devs = obj.setdefault("devices", {})
    rec = devs.get(key) or {}
    rec.update({"fp": key, "name": str(name or rec.get("name") or "陌生设备"),
                "note": str(note or rec.get("note") or ""),
                "used": _now(), "deny": False})
    if self_device:
        rec["self"] = True
    if platform:
        rec["platform"] = str(platform)
    if by:
        rec["by"] = str(by)
    rec.setdefault("added", _now())
    devs[key] = rec
    _trim(devs)
    return save(data_dir, obj)


def deny(fp: str, data_dir: str, name: str = "") -> bool:
    key = str(fp or "").upper()
    if not key:
        return False
    obj = load(data_dir)
    devs = obj.setdefault("devices", {})
    rec = devs.get(key) or {"fp": key, "name": str(name or "陌生设备"), "added": _now()}
    rec["deny"] = True
    rec["used"] = _now()
    devs[key] = rec
    return save(data_dir, obj)


def remove(fp: str, data_dir: str) -> bool:
    """删掉一条：下次再来就重新当陌生处理（C2-2 用）。"""
    key = str(fp or "").upper()
    obj = load(data_dir)
    if key in (obj.get("devices") or {}):
        obj["devices"].pop(key, None)
        return save(data_dir, obj)
    return False


def rename(fp: str, name: str, data_dir: str) -> bool:
    key = str(fp or "").upper()
    obj = load(data_dir)
    rec = (obj.get("devices") or {}).get(key)
    if not rec:
        return False
    rec["name"] = str(name or rec.get("name") or "")
    rec["used"] = _now()
    return save(data_dir, obj)


def touch(fp: str, data_dir: str) -> None:
    """认过一次就记一下时间，淘汰时用它排序。"""
    key = str(fp or "").upper()
    obj = load(data_dir)
    rec = (obj.get("devices") or {}).get(key)
    if rec:
        rec["used"] = _now()
        save(data_dir, obj)


def label(rec: dict) -> str:
    """弹框里显示的名字：只认名字，没名字就说「未命名设备」。"""
    rec = rec or {}
    name = str(rec.get("name") or "").strip()
    return name or "未命名设备"


def dev_id(fp: str) -> str:
    """设备清单里的 id：公钥指纹前 8 位（对应方案 15.2「前 8 位、4-4 分组」）。"""
    return str(fp or "").strip().upper()[:8]


def dev_id_display(fp_or_id: str) -> str:
    """把 8 位 id 写成 4-4 两组，给界面用。"""
    s = dev_id(fp_or_id)
    return (s[:4] + "-" + s[4:]) if len(s) == 8 else s


PLATFORM_DESKTOP = "桌面"


def _os_tag() -> str:
    import platform as _plat
    sysname = _plat.system() or ""
    return {"Windows": "Windows", "Darwin": "Mac", "Linux": "Linux"}.get(sysname, sysname or "未知")


def self_form() -> str:
    """平台那一格（方案 15.3）：桌面 / 网页 / 小程序 / APP。"""
    return PLATFORM_DESKTOP


def self_platform() -> str:
    """默认设备名，按「形态-平台」给（方案 15.2）。"""
    return PLATFORM_DESKTOP + "-" + _os_tag()


def ensure_self(fp: str, data_dir: str = "", name: str = "", platform: str = "") -> dict:
    """本机这一条：首次导出时登记（方案 15.2 设备名在首次导出时生成）。

    存在的就不动名字，只补平台与首次时间；名字改过就一直是改后的那个。
    """
    key = str(fp or "").upper()
    if not key:
        return {}
    obj = load(data_dir)
    devs = obj.setdefault("devices", {})
    rec = devs.get(key) or {}
    rec.setdefault("fp", key)
    rec.setdefault("name", str(name or self_platform()))
    rec.setdefault("platform", str(platform or self_form()))
    rec.setdefault("added", _now())
    rec.setdefault("by", "本机")
    rec["self"] = True
    rec.setdefault("deny", False)
    rec["used"] = _now()
    devs[key] = rec
    _trim(devs)
    save(data_dir, obj)
    return rec


def listing(data_dir: str = "") -> list:
    """报告里带的设备清单（方案 15.3 表 22 字段）。

    只列已信任设备，不列「永不信任」那条；导出端自己标 role=export；
    上限 16 台，超出按最近一次使用淘汰——和名单本身同一套口径。
    """
    obj = load(data_dir)
    rows = []
    for k, v in (obj.get("devices") or {}).items():
        v = v or {}
        if v.get("deny"):
            continue
        rows.append({
            "id": dev_id(k),
            "name": str(v.get("name") or "未命名设备"),
            "platform": str(v.get("platform") or ""),
            "first_seen": str(v.get("added") or ""),
            "endorsed_by": str(v.get("by") or ("本机" if v.get("self") else "")),
            "last_seen": str(v.get("used") or ""),
            "role": "export" if v.get("self") else "known",
        })
    rows.sort(key=lambda r: str(r.get("last_seen") or ""), reverse=True)
    rows.sort(key=lambda r: 0 if r.get("role") == "export" else 1)
    return rows[:MAX_DEVICES]


def devices(data_dir: str) -> list:
    """给设置页用：按最近使用倒序，本机自己排最前。"""
    obj = load(data_dir)
    rows = []
    for k, v in (obj.get("devices") or {}).items():
        v = dict(v)
        v.setdefault("fp", k)
        rows.append(v)
    rows.sort(key=lambda r: str(r.get("used") or ""), reverse=True)   # 最近的在前
    rows.sort(key=lambda r: 0 if r.get("self") else 1)                 # 本机永远排第一
    return rows
