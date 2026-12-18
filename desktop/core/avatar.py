# -*- coding: utf-8 -*-
"""头像处理：与网页端 modules/life/app.js 同一套口径（台账 R198 / R199）。

三条规矩（2026-12-18 拍定）：
  1) 不裁切 —— 任何缩放都按原比例，绝不取中心正方形；
     方框显示时按比例填满、多出来的只在框里裁掉看，原图一个像素不动；
  2) 本机原图不压 —— 用户选的图原样复制到 <数据目录>\\avatar\\，不缩不转码，
     体积不设线（本机上限就是磁盘）；
  3) 报告那份要压 —— 导出报告内嵌的是 ≤ AVATAR_LIMIT 的 dataURL，
     装得下就原样（与网页端一致），装不下才等比缩。报告不能跟着原图一起肥。
  4) 历史头像只在本机 —— 2026.12.18（台账 R200）：换下来的原图不删，
     记在 data.avatarHistory（最多 MAX_HISTORY 张），设置页可点回；
     报告与 data.avatar 只有当前这一张，网页端没有任何历史概念。

meta 字段与网页 data.avatarMeta 同名同义，便于两端对照：
  kept / w / h / bytes / origW / origH
"""
import base64
import datetime
import hashlib
import os
import secrets
import shutil
import sys

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QSize, Qt
from PySide6.QtGui import QImage, QImageReader, QPainter, QPixmap

AVATAR_LIMIT = int(round(1.1 * 1024 * 1024))   # 报告里 dataURL 字符数上限，同网页 AVATAR_LIMIT
AVATAR_MAX_SIDE = 1600                          # 报告那份的长边上限，缩也等比
MIN_SIDE = 240                                  # 缩到这个边长还超线就停手，不再往下糊

_MIME = {
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".png": "image/png", ".gif": "image/gif",
    ".webp": "image/webp", ".bmp": "image/bmp",
}


class AvatarError(Exception):
    """读不了 / 太大 / 不是图片。上层直接拿 str(e) 当提示语用。"""


def is_image(value) -> bool:
    """是不是一张「存在 data 里的图片」。emoji 与网页导来的 http 链接都算否。"""
    return isinstance(value, str) and value.startswith("data:image/")


def kb_of(chars: int) -> str:
    """dataURL 字符数换成给人看的大小。base64 比原字节多约 1/3，这里按字符数报。"""
    n = max(0, int(chars))
    if n < 1024:
        return "%d B" % n
    if n < 1024 * 1024:
        return "%d KB" % round(n / 1024)
    return "%.2f MB" % (n / (1024 * 1024))


def _mime_of(path: str) -> str:
    return _MIME.get(os.path.splitext(path)[1].lower(), "")


def _payload(url: str) -> str:
    """从 dataURL 里取出纯 base64 部分。"""
    head = url.find(",")
    if head < 0 or ";base64" not in url[:head]:
        raise AvatarError("这张图的编码方式读不出来")
    return url[head + 1:]


def _reader_of(url: str) -> tuple:
    """dataURL → (reader, buf)。

    缓冲对象必须活到 reader.read() 结束，所以一对一起返回，由调用方在同一
    作用域里同时持有；只返回 reader 的话 buf 会被回收，读出来是空图。
    """
    try:
        raw = base64.b64decode(_payload(url))
    except Exception:
        raise AvatarError("这张图片读不出来，换一张试试")
    buf = QBuffer()
    buf.setData(QByteArray(raw))
    if not buf.open(QIODevice.ReadOnly):
        raise AvatarError("这张图片读不出来，换一张试试")
    reader = QImageReader(buf)
    reader.setAutoTransform(True)      # 手机照片的 EXIF 方向要认，否则横竖是反的
    return reader, buf


def image_of(url: str) -> QImage:
    reader, _buf = _reader_of(url)
    img = reader.read()
    if img.isNull():
        raise AvatarError("这张图片读不出来，换一张试试")
    return img


def size_of(url: str) -> tuple:
    """只读头部拿尺寸，不整张解码。读不到就返回 (0, 0)。"""
    try:
        reader, _buf = _reader_of(url)
        s = reader.size()
        if s.isValid() and s.width() > 0 and s.height() > 0:
            return (s.width(), s.height())
        img = reader.read()
        if img.isNull():
            return (0, 0)
        return (img.width(), img.height())
    except AvatarError:
        return (0, 0)


# 侧栏每次 refresh_brand 都会要一次 pixmap。头像最长 1.1MB，重复解码没必要，
# 按「前 24 个字符 + 总长」认图，最多留 4 张。
_PIX_CACHE = {}


def pixmap_of(url: str) -> QPixmap:
    key = (url[:24], len(url))
    hit = _PIX_CACHE.get(key)
    if hit is not None:
        return hit
    pix = QPixmap.fromImage(image_of(url))
    if not pix.isNull():
        if len(_PIX_CACHE) >= 4:
            _PIX_CACHE.clear()
        _PIX_CACHE[key] = pix
    return pix


def _encode(img: QImage, quality: int) -> str:
    """按网页端的顺序试编码：优先 WEBP，写不出来再铺白底转 JPEG。

    透明区不能发黑，所以兜底前先铺一层白底（网页 encodeCanvas 也是这么兜的）。
    无论如何都不裁切——画布尺寸就是按等比算出来的那个。
    """
    ba = QByteArray()
    buf = QBuffer(ba)
    if buf.open(QIODevice.WriteOnly) and img.save(buf, "WEBP", quality):
        buf.close()
        if not ba.isEmpty():
            return "data:image/webp;base64," + base64.b64encode(bytes(ba)).decode("ascii")
    else:
        buf.close()

    flat = QImage(img.size(), QImage.Format_RGB32)
    flat.fill(Qt.white)
    painter = QPainter(flat)
    painter.drawImage(0, 0, img)
    painter.end()

    ba2 = QByteArray()
    buf2 = QBuffer(ba2)
    buf2.open(QIODevice.WriteOnly)
    ok = flat.save(buf2, "JPEG", quality)
    buf2.close()
    if not ok or ba2.isEmpty():
        raise AvatarError("这张图片读不出来，换一张试试")
    return "data:image/jpeg;base64," + base64.b64encode(bytes(ba2)).decode("ascii")


def _scaled(img: QImage, scale: float) -> QImage:
    """按同一个 scale 同时作用宽高——这就是「不裁切」在代码里的样子。"""
    w = max(1, int(round(img.width() * scale)))
    h = max(1, int(round(img.height() * scale)))
    return img.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)


def _fit_image(img: QImage, limit: int, orig_w: int, orig_h: int) -> dict:
    """把一张图收进体积线内：逐档「降质量 → 缩边」，全程等比（不裁切）。

    img 传进来时长边已不超过 AVATAR_MAX_SIDE（读文件时就按这个尺寸解的），
    所以第 0 档就是「1600 长边、质量 92」。
    """
    scale = 1.0
    last = None
    for _ in range(14):
        small = _scaled(img, scale)
        cw, ch = small.width(), small.height()
        for q in (92, 60):
            out = _encode(small, q)
            cand = {"url": out, "kept": False, "w": cw, "h": ch,
                    "bytes": len(out), "origW": orig_w, "origH": orig_h}
            if last is None or cand["bytes"] < last["bytes"]:
                last = cand
            if cand["bytes"] <= limit:
                return last
        if max(cw, ch) <= MIN_SIDE:
            break
        scale *= 0.82
    if last is None:
        raise AvatarError("这张图片读不出来，换一张试试")
    return last


def _image_from_file(path: str, max_side: int) -> QImage:
    """按 max_side 缩着解码，别把一张 8000×6000 整图抬进内存。

    报告那份最终长边就是 1600，按 1600 解已经够了。
    """
    reader = QImageReader(path)
    reader.setAutoTransform(True)
    s = reader.size()
    if s.isValid() and s.width() > 0 and s.height() > 0:
        long_side = max(s.width(), s.height())
        if long_side > max_side:
            scale = max_side / float(long_side)
            reader.setScaledSize(QSize(max(1, int(round(s.width() * scale))),
                                       max(1, int(round(s.height() * scale)))))
    img = reader.read()
    if img.isNull():
        raise AvatarError("这张图片读不出来，换一张试试")
    if max(img.width(), img.height()) > max_side:
        img = img.scaled(max_side, max_side, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return img


def _fit(url: str, limit: int) -> dict:
    """把一张 dataURL 收进体积线内（存量旧数据用；新选图走 prepare）。"""
    img = image_of(url)
    w0, h0 = img.width(), img.height()
    scale = min(1.0, AVATAR_MAX_SIDE / float(max(w0, h0)))
    if scale < 1.0:
        img = _scaled(img, scale)
    return _fit_image(img, limit, w0, h0)


# ===== 2026.12.18 增（台账 R199）：本机原图落盘 =====
#
# 用户口径：「桌面版不用压缩，多大的图都能装得下（存储空间）」，同时「只统一显示」——
# 方框按比例填满、多出来的只在显示时裁掉，原图一个像素都不动。
#
# 做法分两条腿：
#   1) 原图原样复制到 <数据目录>\avatar\，不缩、不转码、不设体积线——本机上限就是磁盘；
#   2) 另存一份 ≤ AVATAR_LIMIT 的 dataURL（prepare 的老规矩）只用于**导出报告**，
#      报告要跨设备搬、要能塞进网页 localStorage，不能跟着原图一起肥。
#
# 因此 data.avatar 仍然是「报告那份」，data.avatarFile 是本机原图的相对路径；
# 界面显示一律优先 avatarFile，报告导出仍走 avatar——报告结构与网页端不变。

AVATAR_DIR = "avatar"          # 数据目录下的子目录名
_PIX_FILE_CACHE = {}


def files_dir(data_dir: str) -> str:
    """数据目录下的头像目录（不存在就建）。"""
    folder = os.path.join(data_dir, AVATAR_DIR)
    try:
        os.makedirs(folder, exist_ok=True)
    except Exception:
        raise AvatarError("头像存不进去：数据目录没有写权限")
    return folder


def abs_of(rel: str, data_dir: str) -> str:
    """相对路径（avatar/a-xxx.jpg）→ 绝对路径；空值给空串。"""
    rel = str(rel or "").strip().replace("/", os.sep)
    if not rel:
        return ""
    return os.path.join(data_dir, rel)


def probe_file(path: str) -> tuple:
    """只读头部问两件事：这是不是一张能解的图、它多大。返回 (w, h)。

    **不整图解码**。一张 8000×6000 的图整解要一两百 MB 内存，选图时没必要为
    了拿尺寸付这份代价；QImageReader.size() 读 header 就够。少数格式报不出尺寸
    时才退回整图读一次。
    """
    if not os.path.isfile(path):
        raise AvatarError("这个文件找不到了，重新选一张")
    try:
        if os.path.getsize(path) <= 0:
            raise AvatarError("这个文件是空的，换一张试试")
    except OSError:
        raise AvatarError("这个文件读不出来，换一张试试")
    if not _mime_of(path):
        raise AvatarError("请选一张 PNG / JPG / GIF / WEBP / BMP 图片")
    reader = QImageReader(path)
    reader.setAutoTransform(True)
    if not reader.canRead():
        raise AvatarError("这张图片读不出来，换一张试试")
    s = reader.size()
    if s.isValid() and s.width() > 0 and s.height() > 0:
        return (s.width(), s.height())
    img = reader.read()
    if img.isNull():
        raise AvatarError("这张图片读不出来，换一张试试")
    return (img.width(), img.height())


def save_original(src_path: str, data_dir: str) -> dict:
    """把选中的图**原样**复制进数据目录。

    不缩、不压、不裁、不转码：复制过去的就是用户那张文件，字节一致。
    体积不设线（与网页端的 AVATAR_LIMIT 无关，那边是 localStorage 逼出来的），
    只拒绝「打不开、不是图片、空文件」。
    """
    w, h = probe_file(src_path)
    ext = os.path.splitext(src_path)[1].lower()
    folder = files_dir(data_dir)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    dst = ""
    for _ in range(50):
        name = "a-%s-%s%s" % (stamp, secrets.token_hex(3), ext)
        cand = os.path.join(folder, name)
        if not os.path.exists(cand):
            dst = cand
            break
    if not dst:
        raise AvatarError("头像存不进去，稍后再试一次")
    try:
        shutil.copy2(src_path, dst)
        size = os.path.getsize(dst)
    except OSError:
        raise AvatarError("头像存不进去：数据目录没有写权限")
    if size <= 0:
        try:
            os.remove(dst)
        except OSError:
            pass
        raise AvatarError("这个文件读不出来，换一张试试")
    return {"rel": AVATAR_DIR + "/" + os.path.basename(dst), "path": dst,
            "bytes": size, "w": w, "h": h, "ext": ext}


def remove(rel: str, data_dir: str) -> bool:
    """删掉不再用的原图文件。删不掉不算错（用户可能手动挪走了）。"""
    path = abs_of(rel, data_dir)
    if not path:
        return False
    try:
        if os.path.isfile(path):
            os.remove(path)
            _drop_cache(path)
            return True
    except OSError:
        pass
    return False


def _drop_cache(path: str) -> None:
    for k in [k for k in _PIX_FILE_CACHE if k[0] == path]:
        _PIX_FILE_CACHE.pop(k, None)


def pixmap_file(path: str, max_side: int = 2048) -> QPixmap:
    """读本机文件出 pixmap；大图按 max_side 缩着读，不把整张抬进内存。

    侧栏只要 40×40、设置页 64×64、大图预览 720，按目标尺寸解码即可。
    JPEG 的 setScaledSize 是解码期缩放（省内存）；个别格式不认，读完再补一刀。
    """
    if not path or not os.path.isfile(path):
        return QPixmap()
    try:
        stamp = os.path.getmtime(path)
    except OSError:
        return QPixmap()
    key = (path, round(stamp, 3), int(max_side))
    hit = _PIX_FILE_CACHE.get(key)
    if hit is not None:
        return hit

    reader = QImageReader(path)
    reader.setAutoTransform(True)
    s = reader.size()
    if s.isValid() and s.width() > 0 and s.height() > 0:
        long_side = max(s.width(), s.height())
        if long_side > max_side:
            scale = max_side / float(long_side)
            reader.setScaledSize(QSize(max(1, int(round(s.width() * scale))),
                                       max(1, int(round(s.height() * scale)))))
    img = reader.read()
    if img.isNull():
        return QPixmap()
    if max(img.width(), img.height()) > max_side:
        img = img.scaled(max_side, max_side, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    pix = QPixmap.fromImage(img)
    if not pix.isNull():
        if len(_PIX_FILE_CACHE) >= 8:
            _PIX_FILE_CACHE.clear()
        _PIX_FILE_CACHE[key] = pix
    return pix


# ===== 报告那一份（跨设备搬、要能塞进网页 localStorage） =====

def prepare(path: str, limit: int = AVATAR_LIMIT) -> dict:
    """选好的一张图 → 进报告用的 dataURL + 一份实情 meta。

    「线内原样」这条与网页端一模一样：base64 后装得下就一个字节都不动。
    装不下才缩——缩的是**报告那一份**，本机原图（save_original）不受影响。

    2026.12.18 改（R199）：不再有 20MB 硬门槛。原图多大都能存本机，
    这里只负责把报告那份缩到线上；解码时按 1600 长边缩着读，避免大图吃内存。
    """
    orig_w, orig_h = probe_file(path)          # 顺带把「是不是图、多大」验过
    try:
        size = os.path.getsize(path)
    except OSError:
        raise AvatarError("这个文件读不出来，换一张试试")
    mime = _mime_of(path)

    # 只有原文件本身就小到可能进线内，才值得整份读进来比一次
    if size <= limit * 3 // 4:
        try:
            with open(path, "rb") as f:
                raw = f.read()
        except OSError:
            raise AvatarError("这个文件读不出来，换一张试试")
        url = "data:%s;base64,%s" % (mime, base64.b64encode(raw).decode("ascii"))
        if len(url) <= limit:
            return {"url": url, "kept": True, "w": orig_w, "h": orig_h,
                    "bytes": len(url), "origW": orig_w, "origH": orig_h}

    img = _image_from_file(path, AVATAR_MAX_SIDE)
    return _fit_image(img, limit, orig_w, orig_h)


# ===== 2026.12.18 增（台账 R200）：历史头像 + 安装目录留一份 =====
#
# 用户口径：「上传自己的头像之后，程序自己在安装的地方找个位置，把头像原图保存下来；
# 还要能找得到历史头像，像 QQ 那种；网页端不要这个历史头像功能。」
#
# 由此定两条：
#   1) 历史头像只在本机（data.avatarHistory + 数据目录下的文件），**不进报告、不进 data.avatar**，
#      所以网页端完全感知不到，导入导出流程一分没变；
#   2) 「安装的地方」= 打包后 exe 所在目录（PyInstaller onedir 的 {app}），
#      那里固定放一份 current.<ext> 的镜像；正本永远在数据目录，卸载重装/换机不会因为
#      安装目录被清而真的丢图。

AVATAR_HISTORY_KEY = "avatarHistory"
MAX_HISTORY = 20               # 最多留 20 张；再多就淘汰最旧的那张（当前那张永远保住）
_MIRROR_NAME = "current"       # 安装目录里那份镜像的固定名（current.png / current.jpg …）


def install_dir() -> str:
    """装在哪：打包后取 exe 所在目录；跑源码时给空串，绝不往仓库里写东西。"""
    if not getattr(sys, "frozen", False):
        return ""
    try:
        base = os.path.dirname(os.path.abspath(sys.executable))
    except Exception:
        return ""
    return base if os.path.isdir(base) else ""


def mirror_folder() -> str:
    """安装目录下放镜像的文件夹；跑源码或没有写权限就给空串（不报错）。"""
    base = install_dir()
    if not base:
        return ""
    folder = os.path.join(base, AVATAR_DIR)
    try:
        os.makedirs(folder, exist_ok=True)
    except Exception:
        return ""
    return folder


def mirror_current(src_path: str) -> str:
    """把当前这张原图在安装目录留一份（固定名 current.<ext>，不累积）。

    只是镜像：写不进去就静默跳过，删了也不影响——正本在数据目录。
    返回落地路径，跳过时给空串。
    """
    folder = mirror_folder()
    if not folder or not os.path.isfile(src_path):
        return ""
    ext = os.path.splitext(src_path)[1].lower() or ".png"
    want = _MIRROR_NAME + ext
    try:
        for name in os.listdir(folder):
            if name.startswith(_MIRROR_NAME + ".") and name != want:
                try:
                    os.remove(os.path.join(folder, name))
                except OSError:
                    pass
        dst = os.path.join(folder, want)
        shutil.copy2(src_path, dst)
        return dst
    except Exception:
        return ""


def mirror_of(rel_name: str) -> str:
    """安装目录里那份镜像的路径（只有当前那张有镜像）；没有给空串。"""
    folder = mirror_folder()
    if not folder or not rel_name:
        return ""
    ext = os.path.splitext(rel_name)[1].lower()
    if not ext:
        return ""
    path = os.path.join(folder, _MIRROR_NAME + ext)
    return path if os.path.isfile(path) else ""


def sha_of(path: str) -> str:
    """文件指纹：同一张图重复上传时靠它认出「还是这张」，不重复占一份。"""
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
    except OSError:
        return ""
    return h.hexdigest()


def _int_of(value) -> int:
    """容错取非负整数：拿不到就给 0（历史里的 w/h/bytes 是给人看的，别因一个坏值整条丢掉）。"""
    try:
        n = int(value or 0)
    except (TypeError, ValueError):
        return 0
    return n if n > 0 else 0


def _norm_history(items) -> list:
    """把存下来的历史收拾成干净列表：只认带 rel 的字典，坏项丢掉。"""
    out = []
    if not isinstance(items, list):
        return out
    for it in items:
        if not isinstance(it, dict):
            continue
        rel = str(it.get("rel") or "").strip().replace("/", os.sep)
        if not rel or not rel.lower().startswith(AVATAR_DIR.lower() + os.sep):
            continue
        out.append({"rel": rel.replace(os.sep, "/"),
                    "w": _int_of(it.get("w")),
                    "h": _int_of(it.get("h")),
                    "bytes": _int_of(it.get("bytes")),
                    "at": str(it.get("at") or "")[:19],
                    "sha": str(it.get("sha") or "")[:64]})
    return out


def history_of(data: dict) -> list:
    """从 data 里取历史（已收拾过）；没有就给空列表。"""
    return _norm_history(data.get(AVATAR_HISTORY_KEY) if isinstance(data, dict) else None)


def _at_now() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M")


def add_to_history(data: dict, data_dir: str, src_path: str,
                   limit: int = MAX_HISTORY) -> dict:
    """把一张新选的原图记进历史，返回 {rel, history, dup, dropped, saved}。

    - 同一张图（sha256 相同）且文件还在：**不复制第二份**，把那一条提到最前；
    - 新图：save_original 原样落盘，记在最前；
    - 超过 limit：从尾部淘汰，并删掉被淘汰那张的文件；
      「当前头像」和「本次这张」两种 rel 永不淘汰（宁可多留一张，也不删正在用的）。
    """
    sha = sha_of(src_path)
    hist = history_of(data)
    rel_cur = str(data.get("avatarFile") or "").replace(os.sep, "/").strip()

    if sha:
        for it in hist:
            if it.get("sha") == sha and os.path.isfile(os.path.join(data_dir, it["rel"])):
                it["at"] = _at_now()
                hist.remove(it)
                hist.insert(0, it)
                return {"rel": it["rel"], "history": hist, "dup": True,
                        "dropped": [], "saved": {"rel": it["rel"], "path":
                        os.path.join(data_dir, it["rel"]), "w": it["w"],
                        "h": it["h"], "bytes": it["bytes"],
                        "ext": os.path.splitext(it["rel"])[1].lower()}}

    saved = save_original(src_path, data_dir)      # 失败抛 AvatarError，由上层提示
    hist.insert(0, {"rel": saved["rel"], "w": saved["w"], "h": saved["h"],
                    "bytes": saved["bytes"], "at": _at_now(), "sha": sha})
    dropped = prune(hist, data_dir, keep=(rel_cur, saved["rel"]), limit=limit)
    return {"rel": saved["rel"], "history": hist, "dup": False,
            "dropped": dropped, "saved": saved}


def prune(hist: list, data_dir: str, keep=(), limit: int = MAX_HISTORY) -> list:
    """超上限就从尾部淘汰并删文件；keep 里的 rel 不动。原地改 hist。"""
    dropped = []
    if len(hist) <= limit:
        return dropped
    kept = []
    for it in hist:
        rel = str(it.get("rel") or "")
        if len(kept) < limit or rel in keep:
            kept.append(it)
        else:
            dropped.append(it)
    hist[:] = kept
    for it in dropped:
        remove(str(it.get("rel") or ""), data_dir)
    return dropped


def drop_one(hist: list, rel: str) -> bool:
    """从历史里摘掉一条（只动列表，文件不删）。返回是否摘到。"""
    rel = str(rel or "").replace(os.sep, "/").strip()
    for i, it in enumerate(hist):
        if str(it.get("rel") or "") == rel:
            hist.pop(i)
            return True
    return False


def history_exists(rel: str, data_dir: str) -> bool:
    """某条历史对应的文件还在不在。"""
    path = os.path.join(data_dir, str(rel or "").replace("/", os.sep))
    return bool(rel) and os.path.isfile(path)

