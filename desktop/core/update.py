# -*- coding: utf-8 -*-
"""自动更新检查。

设计前提：冉星没有服务器，更新源就是一份静态 JSON（叫它「清单」），
放 GitHub Pages、对象存储、自建后端都行——出厂默认写的是
https://si00008.github.io/Novarise/release/update.json ，想换地方在设置页改。
关掉联网检查请关设置页的「启动时自动检查」，别用清空地址的办法（空串会被补回出厂地址）。

清单长这样（字段只有 version 和 url 是必需的）：

    {
      "version": "1.0.3",
      "url": "https://…/冉星安装包_1.0.3.exe",
      "notes": "这次改了什么",
      "sha256": "可选的整包校验值，给了就必须对上",
      "size": 34645829,
      "min_version": "1.0.0",
      "channel": "stable",
      "forced": false
    }

为什么要 sha256 可选但强烈建议：下载下来的东西是要被执行的，校验不上就不装，
比「装完发现下坏了」体面。

只用标准库：桌面版要打包成 exe，多一个依赖就多几十 MB 的风险。
所有网络异常都转成 (False, 人话)，不往上抛。
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request

UA = "NovariseDesktop-Update/1.0"
MAX_MANIFEST_BYTES = 256 * 1024          # 清单不该超过这个量级
CHUNK = 256 * 1024


def _safe_url(url: str) -> str:
    """把中文 / 空格 / 中文文件名转成百分号编码。

    urllib 只接受 ASCII 请求行，而我们的安装包就叫「冉星安装包_1.0.3.exe」，
    清单里填的是给人看的原文——这里统一编码，用户不用自己算 %E5%86%89。
    """
    parts = urllib.parse.urlsplit(url.strip())
    path = urllib.parse.quote(parts.path, safe="/%:@&=+$,~()!*'")
    query = urllib.parse.quote(parts.query, safe="=&%:@+,~()!*'")
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, path, query, ""))


# ---------- 版本号 ----------

def parse_version(text: str) -> tuple:
    """"1.0.10" / "v1.0.10" / "1.0.3-beta" 都转成可比较的元组。

    规则：数字段逐段比；不足三段补 0；最后一位是「正式版标记」，
    正式版给 1、带 -beta/-rc 这类后缀给 0——这样 1.0.3-beta < 1.0.3。
    解析不出来的段当 0，不抛异常。
    """
    s = (text or "").strip().lstrip("vV")
    if not s:
        return ()
    main, _, suffix = s.partition("-")
    nums = []
    for part in main.split("."):
        digits = ""
        for ch in part:
            if ch.isdigit():
                digits += ch
            else:
                break
        nums.append(int(digits) if digits else 0)
    while len(nums) < 3:
        nums.append(0)
    nums.append(0 if suffix else 1)
    return tuple(nums)


def is_newer(remote: str, local: str) -> bool:
    """remote 是否比 local 新。空值一律当作「不比」。"""
    if not remote or not local:
        return False
    return parse_version(remote) > parse_version(local)


# ---------- 清单 ----------

def normalize_manifest(obj) -> tuple:
    """校验清单字段，返回 (ok, dict 或 错误文本)。"""
    if not isinstance(obj, dict):
        return False, "清单不是一个 JSON 对象"
    ver = str(obj.get("version") or "").strip()
    url = str(obj.get("url") or "").strip()
    if not ver:
        return False, "清单缺 version"
    if not url:
        return False, "清单缺 url"
    if urllib.parse.urlparse(url).scheme not in ("http", "https"):
        return False, "清单里的 url 不是 http/https：%s" % url
    return True, {
        "version": ver,
        "url": url,
        "notes": str(obj.get("notes") or "").strip(),
        "sha256": str(obj.get("sha256") or "").strip().lower(),
        "size": int(obj.get("size") or 0),
        "min_version": str(obj.get("min_version") or "").strip(),
        "channel": str(obj.get("channel") or "stable").strip(),
        "forced": bool(obj.get("forced")),
    }


def fetch_manifest(url: str, timeout: int = 10) -> tuple:
    """拉清单，返回 (ok, dict 或 错误文本)。"""
    url = (url or "").strip()
    if not url:
        return False, "还没填更新地址"
    if urllib.parse.urlparse(url).scheme not in ("http", "https"):
        return False, "更新地址必须是 http/https"
    req = urllib.request.Request(_safe_url(url), headers={"User-Agent": UA, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(MAX_MANIFEST_BYTES + 1)
        if len(raw) > MAX_MANIFEST_BYTES:
            return False, "清单太大（超过 256 KB），不像版本清单"
        try:
            # utf-8-sig：Windows 记事本另存过的 JSON 带 BOM，去掉才解析得了
            obj = json.loads(raw.decode("utf-8-sig", "replace"))
        except json.JSONDecodeError as e:
            return False, "清单不是合法 JSON：%s" % e
        return normalize_manifest(obj)
    except urllib.error.HTTPError as e:
        return False, "HTTP %s %s" % (e.code, e.reason)
    except urllib.error.URLError as e:
        return False, "连不上更新地址：%s" % getattr(e, "reason", e)
    except Exception as e:
        return False, "%s: %s" % (type(e).__name__, e)


# ---------- 下载 ----------

def download(url: str, dest: str, sha256: str = "", on_progress=None, timeout: int = 60) -> tuple:
    """下载安装包到 dest，边下边算 sha256。

    on_progress(已下字节, 总字节) 可选，总字节未知时给 0。
    返回 (ok, dest 或 错误文本)。失败时把半截文件删掉，不留垃圾。
    """
    url = (url or "").strip()
    if urllib.parse.urlparse(url).scheme not in ("http", "https"):
        return False, "下载地址必须是 http/https"
    tmp = dest + ".part"
    os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
    h = hashlib.sha256()
    got = 0
    try:
        req = urllib.request.Request(_safe_url(url), headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            total = int(resp.headers.get("Content-Length") or 0)
            with open(tmp, "wb") as f:
                while True:
                    buf = resp.read(CHUNK)
                    if not buf:
                        break
                    f.write(buf)
                    h.update(buf)
                    got += len(buf)
                    if on_progress:
                        try:
                            on_progress(got, total)
                        except Exception:
                            pass
        if got <= 0:
            raise IOError("下载到 0 字节")
        digest = h.hexdigest()
        if sha256 and digest != sha256.lower():
            raise IOError("校验不通过：期望 %s…，实际 %s…" % (sha256[:12], digest[:12]))
        os.replace(tmp, dest)
        return True, dest
    except Exception as e:
        for p in (tmp,):
            try:
                if os.path.exists(p):
                    os.remove(p)
            except Exception:
                pass
        return False, "%s: %s" % (type(e).__name__, e)


# ---------- 安装 ----------

def current_install_dir() -> str:
    """打包后的安装目录；开发态（python.exe 跑源码）返回空串，表示不该自动安装。"""
    if not getattr(sys, "frozen", False):
        return ""
    return os.path.dirname(os.path.abspath(sys.executable))


def run_installer(path: str, install_dir: str = "", silent: bool = True) -> tuple:
    """拉起安装包。silent 时用户只看到进度条，装完自动是新版。

    为什么带 /DIR：冉星允许装到非默认盘（本机就在 D \\Programs\\Novarise），
    不带这个参数会静默装回 C 盘，变成两份。
    """
    if not os.path.exists(path):
        return False, "安装包不在：%s" % path
    args = [path]
    if silent:
        # 2026.12.02 改（台账 R05）：原来用 /SILENT（留进度窗），本机实测在
        # 「冉星还开着」的场景下会卡住不往下走，180 秒都没覆盖完。改成 /VERYSILENT
        # 全静默 + /CLOSEAPPLICATIONS 明确要求安装器关掉占用文件的程序。
        args += ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"]
    if install_dir:
        # 2026.12.02 修（台账 R05）：这里原来写 /DIR="路径"，subprocess 用列表传参
        # 时会把引号转义成 /DIR=\"路径\"，Inno 解析出的目录名里带引号，直接报
        # 「文件夹名称不能包含下列任何字符」并以退出码 3 结束——安装根本没开始。
        # 引号交给 subprocess 自己按需添加。
        args.append("/DIR=%s" % install_dir)
    try:
        subprocess.Popen(args, close_fds=True)
        return True, ""
    except Exception as e:
        return False, "%s: %s" % (type(e).__name__, e)


def run_installer_delayed(path: str, install_dir: str = "", delay: int = 2) -> tuple:
    """延迟几秒再拉起安装包，好让冉星自己先退出。

    为什么需要：安装器要覆盖正在运行的 Novarise.exe，本进程不先退，覆盖时就会
    撞上占用（实测 /SILENT 下安装器直接卡住）。交给 cmd 先等一会儿再 start，
    本函数立刻返回，调用方紧接着 QApplication.quit() 即可。

    这里走的是 cmd 命令行，所以 /DIR 要自己带引号（subprocess 列表形式才会转义）。
    等待用 ping 而不是 timeout：timeout 在没有交互输入句柄时会直接报错退出。
    """
    if not os.path.exists(path):
        return False, "安装包不在：%s" % path
    flags = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"]
    if install_dir:
        flags.append('/DIR="%s"' % install_dir)
    # ping -n (N+1) 大约等 N 秒
    line = 'ping -n %d 127.0.0.1 >nul & start "" "%s" %s' % (max(1, int(delay)) + 1, path, " ".join(flags))
    try:
        subprocess.Popen(line, shell=True, close_fds=True,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return True, ""
    except Exception as e:
        return False, "%s: %s" % (type(e).__name__, e)


def relaunch_script(installer: str, install_dir: str = "", exe: str = "",
                    delay: int = 2) -> str:
    """生成「装完自动把冉星拉回来」的批处理文本（纯字符串，自检里直接断言）。

    2026.12.21 为什么要它：本机覆盖装 1.0.1075 时，安装器的 /CLOSEAPPLICATIONS
    把还开着的冉星直接关了，而 iss 里 RestartApplications=no、[Run] 又 skipifsilent，
    结果就是「更新了一下，程序自己没了，还得手动重开」。这里让安装器一结束
    就把 exe 拉起来，用户看到的是「闪一下又回来」，而不是「被整没了」。

    顺序不能反：先 start /wait 安装器（等它退出），再 start 冉星；
    安装器没退出就启动冉星，飞出去的是旧版进程，还会再把文件占住。
    """
    if not installer:
        return ""
    flags = "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS"
    line_flags = flags
    if install_dir:
        line_flags += ' /DIR="%s"' % install_dir
    lines = [
        "@echo off",
        "rem 冉星自动更新：等 %d 秒让冉星自己先退出，再静默安装，装完把冉星拉回来。" % max(1, int(delay)),
        "ping -n %d 127.0.0.1 >nul" % (max(1, int(delay)) + 1),
        'start "" /wait "%s" %s' % (installer, line_flags),
    ]
    if exe:
        lines.append('start "" "%s"' % exe)
    lines.append('del "%~f0"')
    return "\r\n".join(lines) + "\r\n"


def run_installer_relaunch(path: str, install_dir: str = "", delay: int = 2,
                           exe: str = "") -> tuple:
    """把上一步的批处理写到临时目录并detached拉起；本函数立刻返回。

    调用方紧接着 QApplication.quit()，批处理会在冉星退出后接着装。
    exe 默认取安装目录里的 Novarise.exe——所以装完是新版自己回来，不用用户点。
    """
    if not os.path.exists(path):
        return False, "安装包不在：%s" % path
    if not exe:
        d = install_dir or current_install_dir()
        exe = os.path.join(d, "Novarise.exe") if d else ""
    text = relaunch_script(path, install_dir, exe, delay)
    if not text:
        return False, "没拿到安装包路径"
    folder = os.path.join(tempfile.gettempdir(), "novarise_update")
    try:
        os.makedirs(folder, exist_ok=True)
        bat = os.path.join(folder, "install_and_relaunch.bat")
        with open(bat, "w", encoding="utf-8", newline="\r\n") as f:
            f.write(text)
        subprocess.Popen(['cmd', "/c", bat], close_fds=True,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return True, ""
    except Exception as e:
        return False, "%s: %s" % (type(e).__name__, e)


def human_size(n: int) -> str:
    n = int(n or 0)
    if n <= 0:
        return "未知大小"
    if n < 1024 * 1024:
        return "%.0f KB" % (n / 1024.0)
    return "%.1f MB" % (n / 1024.0 / 1024.0)
