# -*- coding: utf-8 -*-
"""LCU 探针 · 单文件版（2026-11-30）

为什么要有这一份：原 _lc_check.py 靠 `from core import lcu` 才能跑，
必须把整个 桌面版\0.0.0 一起搬过去。这份不依赖项目任何代码，也不需要 psutil，
单个 .py 拷到任何一台装了 Python 的电脑就能跑。

跑法：
    python _lc_probe.py              # 只探测，打印结果
    python _lc_probe.py --dump       # 探测 + 把原始 JSON 存到 ./lcu_dump_时间戳/
    python _lc_probe.py --dump D:\\抓包  # 指定落盘目录

它回答三个问题：
    1. 本机有没有 LeagueClientUx，端口和令牌是多少
    2. 自写 Python 进程能不能连上这个端口（这是本次最关键的未知项）
    3. 七个接口各自能不能读到、读到多少条

注意：只读，不写客户端文件、不注入进程、不上传任何东西。
"""

import base64
import json
import os
import re
import socket
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request

UX_NAMES = {"leagueclientux.exe", "leagueclientuxrender.exe"}
TIMEOUT = 8.0


# ---------------------------------------------------------------- 输出

def say(s=""):
    try:
        print(s)
    except UnicodeEncodeError:
        print(str(s).encode("gbk", "replace").decode("gbk"))


def head(title):
    say("")
    say("=" * 62)
    say(title)
    say("=" * 62)


# ---------------------------------------------------------------- 找实例

def _pick(args, key):
    m = re.search(re.escape(key) + r"=([^\s\"]+)", args or "")
    return m.group(1) if m else None


def _cmdlines_psutil():
    try:
        import psutil  # 有就用，最省事
    except Exception:
        return None
    out = []
    for p in psutil.process_iter(["name", "cmdline", "pid"]):
        try:
            name = (p.info.get("name") or "").lower()
            if name not in UX_NAMES:
                continue
            out.append((" ".join(p.info.get("cmdline") or []), p.info.get("pid")))
        except Exception:
            continue
    return out


def _decode_out(raw):
    """中文 Windows 上 PowerShell/wmic 的管道输出通常是 GBK，不是 UTF-8。

    解码错了只会让路径里的中文变乱码，端口与令牌是 ASCII 不受影响，
    但乱码会让「命令行示例」看不出是哪套安装，所以两种都试一次。
    """
    if not raw:
        return ""
    try:
        s = raw.decode("utf-8")
        if "\ufffd" not in s:
            return s
    except UnicodeDecodeError:
        pass
    return raw.decode("gbk", "replace")


def _cmdlines_powershell():
    """不装 psutil 时走 WMI/CIM，拿进程命令行。"""
    # 过滤器由 UX_NAMES 生成，渲染进程 LeagueClientUxRender.exe 也带同一套端口参数，
    # 写死只查一个名字在某些版本上会一个实例都取不到
    flt = " or ".join("name='%s'" % n for n in sorted(UX_NAMES))
    ps = ("$ErrorActionPreference='SilentlyContinue';"
          "Get-CimInstance Win32_Process -Filter \"%s\" |"
          " Select-Object ProcessId,CommandLine | ConvertTo-Json -Compress") % flt
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                           capture_output=True, timeout=25)
    except Exception as e:
        say("  [!] 调 PowerShell 失败：%s" % e)
        return []
    txt = _decode_out(r.stdout).strip()
    if not txt:
        return []
    try:
        data = json.loads(txt)
    except Exception:
        return []
    if isinstance(data, dict):
        data = [data]
    out = []
    for it in data:
        if isinstance(it, dict):
            out.append((it.get("CommandLine") or "", it.get("ProcessId")))
    return out


def _cmdlines_wmic():
    flt = " or ".join("name='%s'" % n for n in sorted(UX_NAMES))
    try:
        r = subprocess.run(["wmic", "process", "where", flt, "get",
                            "CommandLine,ProcessId", "/format:list"],
                           capture_output=True, timeout=20)
    except Exception:
        return []
    txt = _decode_out(r.stdout)
    out, cmd = [], ""
    for line in txt.splitlines():
        line = line.strip()
        if line.startswith("CommandLine="):
            cmd = line[len("CommandLine="):]
        elif line.startswith("ProcessId=") and cmd:
            out.append((cmd, line[len("ProcessId="):]))
            cmd = ""
    return out


def _from_lockfiles():
    """最后兜底：Lockfile 里就是 port:token:pid:protocol:... 四段。

    网吧机实测过 0 字节空文件，所以只能当兜底，不能当主力。
    """
    import glob
    cands = []
    for drv in "CDEFGH":
        base = drv + ":\\"
        if not os.path.isdir(base):
            continue
        for pat in ("Riot Games\\League of Legends\\lockfile",
                    "WeGameApps\\*\\LeagueClient\\lockfile",
                    "WeGameApps\\*\\lockfile",
                    "腾讯游戏\\*\\LeagueClient\\lockfile",
                    "Games\\*\\LeagueClient\\lockfile"):
            cands.extend(glob.glob(os.path.join(base, pat)))
    cands.append(os.path.join(os.environ.get("LOCALAPPDATA", ""),
                              "Riot Games", "lockfile"))
    out = []
    for c in cands:
        try:
            if not os.path.isfile(c) or os.path.getsize(c) < 10:
                continue
            with open(c, encoding="utf-8", errors="replace") as f:
                parts = f.read().strip().split(":")
            if len(parts) >= 3 and parts[0].isdigit():
                out.append(("lockfile:%s" % c, parts[2], int(parts[0]), parts[1]))
        except Exception:
            continue
    return out


def find_instances():
    """返回 [(port, token, pid, 来源)]"""
    rows = []
    via = None
    for name, fn in (("psutil", _cmdlines_psutil),
                     ("PowerShell CIM", _cmdlines_powershell),
                     ("wmic", _cmdlines_wmic)):
        got = fn()
        if got:
            via = name
            for cmd, pid in got:
                port = _pick(cmd, "--app-port")
                token = _pick(cmd, "--remoting-auth-token")
                if port and token:
                    try:
                        rows.append((int(port), token, pid, name))
                    except ValueError:
                        pass
            break
    if not rows:
        for src, pid, port, token in _from_lockfiles():
            rows.append((port, token, pid, src))
            via = via or "lockfile"
    say("  取命令行通道：%s" % (via or "全部失败"))
    return rows


# ---------------------------------------------------------------- 连

def tcp_ok(port, timeout=3.0):
    try:
        s = socket.create_connection(("127.0.0.1", port), timeout=timeout)
        s.close()
        return True, ""
    except Exception as e:
        return False, "%s: %s" % (type(e).__name__, e)


def get(port, token, path, timeout=TIMEOUT):
    """返回 (状态码或异常类型, 解析后的数据或 None, 原始字节长度)"""
    url = "https://127.0.0.1:%d%s" % (port, path)
    req = urllib.request.Request(url)
    auth = base64.b64encode(("riot:" + token).encode()).decode()
    req.add_header("Authorization", "Basic " + auth)
    req.add_header("Accept", "application/json")
    ctx = ssl._create_unverified_context()  # 客户端是自签证书，必须跳过校验
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
            raw = r.read()
            code = r.getcode()
    except urllib.error.HTTPError as e:
        return "HTTP %d" % e.code, None, 0
    except Exception as e:
        return "%s: %s" % (type(e).__name__, e), None, 0
    if not raw:
        return code, None, 0
    try:
        return code, json.loads(raw.decode("utf-8", "replace")), len(raw)
    except Exception:
        return code, None, len(raw)


# ---------------------------------------------------------------- 字段解析（就地演示，页面照这个来）

def account_of(d):
    if not isinstance(d, dict):
        return "", ""
    nm = d.get("displayName") or d.get("gameName") or d.get("name") or ""
    tag = d.get("tagLine") or d.get("gameTag") or ""
    return nm, tag


def ranked_list(d):
    """queueMap 字典与 queues 数组两种形态都得接，否则段位恒空。"""
    qs = d.get("queues") if isinstance(d, dict) else None
    if not isinstance(qs, list):
        qm = d.get("queueMap") if isinstance(d, dict) else None
        qs = []
        if isinstance(qm, dict):
            for k, v in qm.items():
                if isinstance(v, dict):
                    v = dict(v)
                    v.setdefault("queueType", k)
                    qs.append(v)
    out = []
    for q in qs or []:
        if not isinstance(q, dict):
            continue
        tier = str(q.get("tier") or "").upper()
        if not tier or tier == "NONE":
            continue
        out.append({"queue": q.get("queueType") or "", "tier": tier,
                    "div": q.get("division") or "", "lp": q.get("leaguePoints") or 0,
                    "w": q.get("wins") or 0, "l": q.get("losses") or 0})
    return out


def my_game(g, puuid):
    my_pid = None
    for it in (g.get("participantIdentities") or []):
        if ((it or {}).get("player") or {}).get("puuid") == puuid:
            my_pid = it.get("participantId")
            break
    parts = g.get("participants") or []
    me = None
    if my_pid is not None:
        me = next((p for p in parts if isinstance(p, dict)
                   and p.get("participantId") == my_pid), None)
    if me is None and parts:
        me = parts[0] if isinstance(parts[0], dict) else None
    me = me or {}
    st = me.get("stats") or {}
    return {"champ": me.get("championId"), "k": st.get("kills"),
            "d": st.get("deaths"), "a": st.get("assists"),
            "win": st.get("win"), "people": len(parts)}


# ---------------------------------------------------------------- 主流程

def main():
    dump_dir = None
    args = [a for a in sys.argv[1:]]
    if "--dump" in args:
        i = args.index("--dump")
        nxt = args[i + 1] if len(args) > i + 1 else ""
        dump_dir = nxt if (nxt and not nxt.startswith("-")) else os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "lcu_dump_" + time.strftime("%Y%m%d_%H%M%S"))

    head("0 · 环境")
    say("  Python %s" % sys.version.split()[0])
    say("  主机 %s / 用户 %s" % (os.environ.get("COMPUTERNAME"), os.environ.get("USERNAME")))
    if dump_dir:
        say("  抓包目录 %s" % dump_dir)

    head("1 · 找客户端实例")
    inst = find_instances()
    if not inst:
        say("  [!] 没找到 LeagueClientUx.exe 的端口与令牌")
        say("      要么客户端没开，要么客户端在别的账号下运行（换管理员身份再跑一次）")
        say("")
        say("  结论：本轮探不到实例，后面的接口一项都没测")
        return 2
    for port, token, pid, src in inst:
        say("  实例 pid=%s 端口=%s 令牌=%s…（%s）"
            % (pid, port, (token[:9] + "***") if len(token) > 9 else "***", src))

    port, token, pid, src = inst[0]

    head("2 · 端口能不能连（本次最关键）")
    ok, err = tcp_ok(port)
    if ok:
        say("  TCP 127.0.0.1:%d 连接成功 —— 自写 Python 进程没有被拦" % port)
    else:
        say("  TCP 连接失败：%s" % err)
        say("  判定：端口层被拦，与令牌无关；浏览器以外的进程读不到 LCU")
        say("")
        say("  结论：通道不可用（Python 被进程白名单拦下）")
        return 3

    def call(path, tag, save=True):
        code, data, size = get(port, token, path)
        note = ""
        if isinstance(data, (dict, list)):
            note = "对象" if isinstance(data, dict) else "数组 %d 条" % len(data)
        say("  %-8s %-58s -> %s %s" % ("OK" if code == 200 else "!!", tag,
                                       code, ("(%s, %d B)" % (note, size)) if size else ""))
        if dump_dir and save and data is not None:
            try:
                os.makedirs(dump_dir, exist_ok=True)
                fn = re.sub(r"[^\w.-]+", "_", path.split("?")[0].strip("/"))[-80:]
                if fn.endswith(".json"):
                    fn = fn[:-5]
                with open(os.path.join(dump_dir, fn + ".json"), "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=1)
            except Exception as e:
                say("     [!] 落盘失败：%s" % e)
        return code, data

    head("3 · 接口逐个测")
    code, me = call("/lol-summoner/v1/current-summoner", "账号")
    name, tagline = account_of(me)
    puuid = (me or {}).get("puuid") if isinstance(me, dict) else None
    if name:
        say("           名字 %s%s  等级 %s  头像 %s"
            % (name, ("#" + tagline) if tagline else "",
               (me or {}).get("summonerLevel"), (me or {}).get("profileIconId")))
        if not (me or {}).get("displayName"):
            say("           注意 displayName 是空的，名字只能从 gameName+tagLine 拼")

    code, rk = call("/lol-ranked/v1/current-ranked-stats", "段位")
    if isinstance(rk, dict):
        say("           返回形态：%s" % ("queueMap 字典" if isinstance(rk.get("queueMap"), dict)
                                        else "queues 数组" if isinstance(rk.get("queues"), list)
                                        else "都不是"))
        for q in ranked_list(rk)[:6]:
            say("           %-26s %s %s %dLP %d胜%d负"
                % (q["queue"], q["tier"], q["div"], q["lp"], q["w"], q["l"]))

    # 英雄字典先取，后面把 championId 翻成名字，输出才看得懂
    code, cm = call("/lol-game-data/assets/v1/champion-summary.json", "英雄字典")
    champ = {}
    if isinstance(cm, list):
        for x in cm:
            if isinstance(x, dict) and x.get("id") not in (None, -1):
                champ[x.get("id")] = x.get("name") or ""
        say("           英雄 %d 个（用来把 id 翻成名字）" % len(champ))

    def cn(cid):
        nm = champ.get(cid)
        return ("%s %s" % (cid, nm)) if nm else str(cid)

    code, ms = call("/lol-match-history/v1/products/lol/%s/matches?begIndex=0&endIndex=20"
                    % (puuid or ""), "战绩列表")
    games = ((ms or {}).get("games") or {}).get("games") if isinstance(ms, dict) else None
    games = games if isinstance(games, list) else []
    if games:
        say("           共 %d 场（接口上限约 21 场，不给翻页）" % len(games))
        for g in games[:5]:
            info = my_game(g, puuid)
            say("           %s  %-10s %s/%s/%s  %s  participants=%d"
                % (time.strftime("%m-%d %H:%M", time.localtime(
                    (g.get("gameCreation") or 0) / 1000)),
                   cn(info["champ"]), info["k"], info["d"], info["a"],
                   "胜" if info["win"] else "负", info["people"]))
        gid = games[0].get("gameId")
        if gid:
            code, dt = call("/lol-match-history/v1/games/%s" % gid, "单场详情")
            if isinstance(dt, dict):
                n = len(((dt.get("participants") or [])))
                say("           单场详情 participants = %d 条（满编 10 才说明能画 5v5）" % n)

    code, msy = call("/lol-champion-mastery/v1/local-player/champion-mastery", "熟练度")
    if isinstance(msy, list) and msy:
        say("           共 %d 条" % len(msy))
        top = sorted([x for x in msy if isinstance(x, dict)],
                     key=lambda x: x.get("championPoints") or 0, reverse=True)[:5]
        for x in top:
            say("           %-10s Lv%-3s %s 分"
                % (cn(x.get("championId")), x.get("championLevel"), x.get("championPoints")))

    code, ph = call("/lol-gameflow/v1/gameflow-phase", "当前阶段")
    say("           阶段值 %r（是带引号的字符串，不是对象）" % (ph,))


    head("4 · 结论")
    say("  通道：可用（Python 直连 LCU 成功）")
    say("  实例：%d 个，用的端口 %s" % (len(inst), port))
    if name:
        say("  账号：%s%s" % (name, ("#" + tagline) if tagline else ""))
    say("  战绩：%d 场" % len(games))
    if dump_dir:
        say("  原始数据：%s" % dump_dir)
        say("           拷回家里那台，页面照这些字段做，不用再问接口长什么样")
    say("")
    say("  把这一屏截图发回去，就够判断下一步了")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        say("\n已中断")
        sys.exit(1)
