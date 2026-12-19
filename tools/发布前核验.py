# -*- coding: utf-8 -*-
"""发布前一致性核验（R12 闸门）· 只读，不改任何文件

用途：一次把所有「版本号 / 清单 / 安装包 / 下载页 / 更新日志」的对应关系核一遍，
任何一处对不上就报阻塞、退出码 1，不许发布。解决 V7 表33 的 R12「版本与发布清单顺序错乱」：
先改清单后传包、先改下载页后换包、网页版号改了但 index.html 的 ?v= 没改，这几种都会被拦下。

用法：python 发布前核验.py
      退出码 0 = 可以发布；1 = 有阻塞项，看输出里 [阻塞] 那几行。

不含清单签名：清单签名算法（P-256 还是 Ed25519）尚未拍板，V7 16.2 挂着，
        所以这里只核「清单内容与实际文件是否一致」，不验签。签名落地后再加一条验签。
"""
import hashlib
import json
import os
import re
import sys

ROOT = r"E:\leisure\agent\Novarise"
SRC = os.path.join(ROOT, "网页版", "2.8-多端上架")
REPO = r"E:\leisure\agent\_推送"


def read(p):
    with open(p, "rb") as f:
        return f.read().decode("utf-8", "replace")


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def vkey(s):
    return [int(x) for x in s.split(".")]


block, note = [], []
rows = []


def check(no, name, cond, expect, actual, hard=True):
    rows.append((no, name, "通过" if cond else ("阻塞" if hard else "提示"), expect, actual))
    if not cond:
        (block if hard else note).append("%s %s（期望 %s，实际 %s）" % (no, name, expect, actual))
    return cond


# ---------- 网页版 ----------
appjs = read(os.path.join(SRC, "modules", "life", "app.js"))
m = re.search(r"APP_VERSION\s*=\s*'([^']+)'", appjs)
webv = m.group(1) if m else ""
check("G1", "网页版号可读", bool(webv), "app.js 有 APP_VERSION", webv or "未找到")

idx = read(os.path.join(SRC, "index.html"))
scripts = re.findall(r'<script src="([^"?]+)(?:\?v=([0-9.]+))?"', idx)
miss = [a for a, b in scripts if not b]
diff = sorted({b for a, b in scripts if b and b != webv})
check("G2", "index.html 的 ?v= 全部对齐", bool(webv) and not miss and not diff,
      "15 个 script 都带 ?v=%s" % webv,
      ("缺 %d 个、不一致 %s" % (len(miss), diff)) if (miss or diff) else "全部对齐")

dl_src = read(os.path.join(SRC, "download.html"))
m = re.search(r"网页版\s*([0-9]+(?:\.[0-9]+)+)", dl_src)
check("G3", "源 download.html 的网页版号", m and m.group(1) == webv,
      webv, (m.group(1) if m else "未找到"))

logw = read(os.path.join(ROOT, "0.0-用户数据", "更新日志-网页版.md"))
check("G4", "网页版更新日志有本版条目", bool(webv) and webv in logw,
      "日志里能找到 v%s" % webv, "找到" if webv and webv in logw else "没有这一版")

# ---------- 桌面版 ----------
appinfo = read(os.path.join(ROOT, "桌面版", "源码", "core", "appinfo.py"))
m = re.search(r'VERSION\s*=\s*"([^"]+)"', appinfo)
deskv = m.group(1) if m else ""

inst_dir = os.path.join(ROOT, "桌面版", "安装包")
pkgs = []
if os.path.isdir(inst_dir):
    for f in os.listdir(inst_dir):
        mm = re.match(r"冉星安装包_([0-9.]+)\.exe$", f)
        if mm:
            p = os.path.join(inst_dir, f)
            pkgs.append((mm.group(1), p))
pkgs.sort(key=lambda x: vkey(x[0]))
topv = pkgs[-1][0] if pkgs else ""
check("G5", "源码版本 = 最新安装包版本", bool(deskv) and deskv == topv,
      "appinfo %s" % deskv, "安装包目录最大 %s" % topv)

desk_pkg = pkgs[-1][1] if pkgs else ""
desk_sha = sha256(desk_pkg) if desk_pkg else ""
desk_size = os.path.getsize(desk_pkg) if desk_pkg else 0

m = re.search(r"64 位\s*·\s*[0-9.]+\s*MB\s*·\s*([0-9]+(?:\.[0-9]+)+)", dl_src)
dl_ver = m.group(1) if m else ""
check("G6", "源 download.html 的电脑版号", bool(deskv) and dl_ver == deskv,
      deskv, dl_ver or "未找到")

m = re.search(r"release/(Novarise-setup_[0-9.]+\.exe)", dl_src)
dl_pkg = m.group(1) if m else ""
check("G7", "download.html 指向的包名", dl_pkg == ("Novarise-setup_%s.exe" % deskv),
      "Novarise-setup_%s.exe" % deskv, dl_pkg or "未找到")

m = re.search(r"安装包 SHA256：<code>([0-9a-f]{64})</code>", dl_src)
dl_sha = m.group(1) if m else ""
check("G8", "download.html 的 SHA256 = 安装包实际", bool(dl_sha) and dl_sha == desk_sha,
      desk_sha[:16] + "…", (dl_sha[:16] + "…") if dl_sha else "未找到")

rel_dir = os.path.join(REPO, "release")
rel_pkg = os.path.join(rel_dir, "Novarise-setup_%s.exe" % deskv)
check("G9", "release/ 里有本版安装包", os.path.exists(rel_pkg),
      "Novarise-setup_%s.exe 存在" % deskv,
      "存在 %.1f MB" % (os.path.getsize(rel_pkg) / 1048576) if os.path.exists(rel_pkg) else "缺失")

rel_sha = sha256(rel_pkg) if os.path.exists(rel_pkg) else ""
check("G10", "release 里的包与本地包同一份", bool(rel_sha) and rel_sha == desk_sha,
      desk_sha[:16] + "…", (rel_sha[:16] + "…") if rel_sha else "包不存在")

up = os.path.join(rel_dir, "update.json")
obj = {}
if os.path.exists(up):
    try:
        obj = json.loads(read(up))
    except Exception as e:
        obj = {"_err": str(e)}
check("G11", "update.json 可解析", "_err" not in obj, "合法 JSON",
      obj.get("_err", "OK"))
check("G12", "update.json 的版本", obj.get("version") == deskv, deskv, str(obj.get("version")))
check("G13", "update.json 的 sha256 = 包实际", obj.get("sha256") == desk_sha,
      desk_sha[:16] + "…", str(obj.get("sha256"))[:16] + "…")
check("G14", "update.json 的 size = 包实际", obj.get("size") == desk_size,
      str(desk_size), str(obj.get("size")))
check("G15", "update.json 的 url 指向本版包",
      (obj.get("url") or "").endswith("/release/Novarise-setup_%s.exe" % deskv),
      "…/release/Novarise-setup_%s.exe" % deskv, str(obj.get("url")))

logd = read(os.path.join(ROOT, "0.0-用户数据", "更新日志-桌面版.md"))
check("G16", "桌面版更新日志有本版段", bool(deskv) and deskv in logd,
      "日志里有 %s" % deskv, "有" if deskv and deskv in logd else "没有这一版")

# ---------- 同步状态（不作为阻塞） ----------
dl_repo_p = os.path.join(REPO, "download.html")
if os.path.exists(dl_repo_p):
    same = read(dl_repo_p) == dl_src
    check("S1", "仓库 download.html 与本地一致", same, "逐字节相同",
          "相同" if same else "不同（本地已改、仓库还旧，属推送前正常态）", hard=False)
else:
    check("S1", "仓库 download.html 存在", False, "存在", "缺失", hard=False)

# ---------- 输出 ----------
W = (6, 30, 6, 34, 40)
print("发布前一致性核验 · " + " / ".join([SRC, REPO]))
print("-" * 122)
print("%-6s%-30s%-6s%-34s%s" % ("编号", "核什么", "结果", "期望", "实际"))
print("-" * 122)
for no, name, res, exp, act in rows:
    print("%-6s%-30s%-6s%-34s%s" % (no, name[:28], res, str(exp)[:32], str(act)[:38]))
print("-" * 122)
print("网页版 %s ｜ 桌面版 %s ｜ 安装包 %.1f MB" % (webv or "?", deskv or "?", desk_size / 1048576))

if block:
    print("\n[阻塞] %d 项，不许发布：" % len(block))
    for b in block:
        print("   · " + b)
if note:
    print("\n[提示] %d 项（不算阻塞）：" % len(note))
    for n in note:
        print("   · " + n)
if not block:
    print("\n结论：可以发布（%d 项全过）%s" % (
        len([r for r in rows if r[2] == "通过"]),
        "" if not note else "；提示项推完再跑一遍会转通过"))
sys.exit(0 if not block else 1)
