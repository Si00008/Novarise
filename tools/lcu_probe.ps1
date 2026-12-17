# LCU 探针（PowerShell 版，只读）
# 读：当前阶段 / 登录账号 / 双方阵容 / 对面五人的名字与段位 / 对面近 N 场战绩 / 对局中 2999 实时数据
# 全程只 GET，不改设置、不发操作指令。
#
# 用法：
#   powershell -NoProfile -ExecutionPolicy Bypass -File lcu_probe.ps1
#   powershell -NoProfile -ExecutionPolicy Bypass -File lcu_probe.ps1 -Json    # 只出 JSON
#   powershell -NoProfile -ExecutionPolicy Bypass -File lcu_probe.ps1 -Games 20  # 每人看近 20 场

param([switch]$Json, [int]$Games = 10)

$out = [ordered]@{ ok = $false; error = ""; port = 0; phase = ""; me = $null }
$posMap = @{ "TOP" = "上单"; "JUNGLE" = "打野"; "MIDDLE" = "中单"; "BOTTOM" = "下路"; "UTILITY" = "辅助" }
$tierMap = @{ "IRON" = "黑铁"; "BRONZE" = "青铜"; "SILVER" = "白银"; "GOLD" = "黄金";
              "PLATINUM" = "铂金"; "EMERALD" = "翡翠"; "DIAMOND" = "钻石";
              "MASTER" = "大师"; "GRANDMASTER" = "宗师"; "CHALLENGER" = "王者" }

function Emit-Fail($msg) {
    if ($Json) { ([ordered]@{ ok = $false; error = $msg } | ConvertTo-Json -Depth 6); exit 2 }
    Write-Output ("读不到：" + $msg)
    exit 2
}

# ---- 1. 找客户端：端口与 token 只在进程命令行里（lockfile 常是 0 字节）
$ux = Get-CimInstance Win32_Process -Filter "Name='LeagueClientUx.exe'" -ErrorAction SilentlyContinue |
      Select-Object -First 1
if (-not $ux) { Emit-Fail "没找到 LeagueClientUx.exe（客户端没开，或不在这一台）" }
$cl = [string]$ux.CommandLine
$port = [regex]::Match($cl, '--app-port=([^\s"]+)').Groups[1].Value
$tok  = [regex]::Match($cl, '--remoting-auth-token=([^\s"]+)').Groups[1].Value
if (-not $port -or -not $tok) { Emit-Fail "进程在，但命令行里没拿到端口或 token" }
$out.port = [int]$port
$auth = "riot:$tok"
$base = "https://127.0.0.1:$port"

function LcuGet($path, $timeout = 6) {
    $r = (& curl.exe -k -s -m $timeout --noproxy "*" -u $auth ($base + $path)) -join ""
    if (-not $r) { return $null }
    try { return ($r | ConvertFrom-Json) } catch { return $null }
}

# ---- 2. 阶段与账号
$out.phase = ((& curl.exe -k -s -m 6 --noproxy "*" -u $auth ($base + "/lol-gameflow/v1/gameflow-phase")) -join "").Trim('"')
$me = LcuGet "/lol-summoner/v1/current-summoner"
if ($me) {
    $out.me = [ordered]@{ name = ([string]$me.gameName + "#" + [string]$me.tagLine); level = $me.summonerLevel
                          summonerId = $me.summonerId; puuid = $me.puuid }
}

# ---- 3. 英雄名映射（客户端本地资产，不联网）
$names = LcuGet "/lol-game-data/assets/v1/champion-summary.json" 10
$champMap = @{}
if ($names) { foreach ($n in $names) { if ([int]$n.id -gt 0) { $champMap[[int]$n.id] = $n.name } } }

function Side($team) {
    $rows = @()
    foreach ($p in $team) {
        $cn = $champMap[[int]$p.championId]; if (-not $cn) { $cn = "id=" + $p.championId }
        $pos = $posMap[[string]$p.selectedPosition]; if (-not $pos) { $pos = "未定" }
        $rows += [ordered]@{ pos = $pos; champion = $cn; championId = $p.championId
                             summonerId = $p.summonerId; puuid = $p.puuid }
    }
    return $rows
}

# ---- 4. 阵容：选人走 champ-select，其余走 gameflow session 的 teamOne/teamTwo
$cs = LcuGet "/lol-champ-select/v1/session"
$sess = LcuGet "/lol-gameflow/v1/session"
if ($cs) {
    $out.myTeam = Side $cs.myTeam
    $out.theirTeam = Side $cs.theirTeam
    if ($cs.timer) { $out.timeLeft = [int]$cs.timer.adjustedTimeLeftInPhase }
} elseif ($sess -and $sess.gameData) {
    $mySid = [int64]$out.me.summonerId
    $inOne = @($sess.gameData.teamOne | Where-Object { [int64]$_.summonerId -eq $mySid }).Count -gt 0
    $out.queue = ([string]$sess.gameData.queue.id + " " + [string]$sess.gameData.queue.name)
    if ($inOne) { $out.myTeam = Side $sess.gameData.teamOne; $out.theirTeam = Side $sess.gameData.teamTwo }
    else        { $out.myTeam = Side $sess.gameData.teamTwo; $out.theirTeam = Side $sess.gameData.teamOne }
}

# ---- 5. 对面五人的战绩（名字 / 段位 / 近 N 场）
# 名字必须走 by-summonerId：实测 by-puuid 对陌生玩家会回空 gameName
function PlayerBrief($row) {
    $b = [ordered]@{ name = ""; level = 0; tier = ""; games = 0; wins = 0; kda = 0.0; cs = 0; rate = 0.0; note = "" }
    $sid = [int64]($row.summonerId); $puuid = [string]$row.puuid
    if ($sid -gt 0) {
        $d = LcuGet ("/lol-summoner/v1/summoners/" + $sid)
        if ($d) {
            $nm = [string]$d.gameName; $tag = [string]$d.tagLine
            if ($nm -and $tag) { $b.name = $nm + "#" + $tag } else { $b.name = $nm }
            $b.level = [int]$d.summonerLevel
            if (-not $puuid) { $puuid = [string]$d.puuid }
        }
    }
    if (-not $puuid) { $b.note = "客户端没给 puuid，查不了战绩"; return $b }

    $rk = LcuGet ("/lol-ranked/v1/ranked-stats/" + $puuid)
    $one = $null
    if ($rk -and $rk.queueMap) {
        foreach ($q in @("RANKED_SOLO_5x5", "RANKED_FLEX_SR")) {
            $v = $rk.queueMap.$q
            if ($v -and ([string]$v.tier).ToUpper() -notin @("", "NONE")) { $one = $v; break }
        }
        if (-not $one) {
            foreach ($p in $rk.queueMap.PSObject.Properties) {
                if ($p.Value -and ([string]$p.Value.tier).ToUpper() -notin @("", "NONE")) { $one = $p.Value; break }
            }
        }
        if ($one) {
            $t = $tierMap[([string]$one.tier).ToUpper()]; if (-not $t) { $t = [string]$one.tier }
            $b.tier = ($t + " " + [string]$one.division + " · " + [string]$one.leaguePoints + " LP")
        }
    }

    $m = LcuGet ("/lol-match-history/v1/products/lol/" + $puuid + "/matches?begIndex=0&endIndex=" + $Games) 8
    $games = $null
    if ($m -and $m.games -and $m.games.games) { $games = @($m.games.games) }
    if (-not $games -or $games.Count -eq 0) { $b.note = "查不到最近对局（隐私或本机没缓存）"; return $b }
    $games = @($games | Select-Object -First $Games)      # endIndex 含端点会多回一场，这里硬截
    $wk = 0; $dk = 0; $ak = 0; $wins = 0; $csSum = 0; $n = 0
    foreach ($g in $games) {
        $ps = @($g.participants)
        if ($ps.Count -eq 0) { continue }
        $st = $ps[0].stats
        if (-not $st) { continue }
        $wk += [int]$st.kills; $dk += [int]$st.deaths; $ak += [int]$st.assists
        if ($st.win) { $wins++ }
        $csSum += ([int]$st.totalMinionsKilled + [int]$st.neutralMinionsKilled)
        $n++
    }
    if ($n -eq 0) { $b.note = "对局记录里没有可用 stats"; return $b }
    $b.games = $n; $b.wins = $wins; $b.rate = [math]::Round(100.0 * $wins / $n, 0)
    $b.kda = [math]::Round(($wk + $ak) / [math]::Max(1, $dk), 2)
    $b.cs = [math]::Round($csSum / $n, 0)
    return $b
}

if ($out.theirTeam) {
    $their = @()
    foreach ($r in $out.theirTeam) {
        $b = PlayerBrief $r
        $their += [ordered]@{ pos = $r.pos; champion = $r.champion; name = $b.name; level = $b.level
                              tier = $b.tier; games = $b.games; wins = $b.wins; rate = $b.rate
                              kda = $b.kda; cs = $b.cs; note = $b.note }
    }
    $out.theirStats = $their
}

# ---- 6. 对局中再试 2999（实时 KDA；不通不影响上面）
if ($out.phase -eq "InProgress") {
    $live = (& curl.exe -s -m 6 --noproxy "*" "http://127.0.0.1:2999/liveclientdata/allgamedata") -join ""
    if ($live) {
        try {
            $lj = $live | ConvertFrom-Json
            $lv = @()
            foreach ($p in $lj.allPlayers) {
                $lv += [ordered]@{ team = $p.team; champion = $p.championName; level = $p.level
                                   k = $p.scores.kills; d = $p.scores.deaths; a = $p.scores.assists
                                   cs = $p.scores.creepScore; pos = $p.position }
            }
            $out.live = $lv
            $out.gameTime = [math]::Round($lj.gameData.gameTime / 60, 1)
        } catch { $out.liveError = "2999 返回不是 JSON" }
    } else { $out.liveError = "2999 连不上（端口在听但请求超时），没有实时 KDA" }
}

$out.ok = $true
if ($Json) { $out | ConvertTo-Json -Depth 8; exit 0 }

if ($out.me) { Write-Output ("账号：" + $out.me.name + "（Lv " + $out.me.level + "）") }
Write-Output ("阶段：" + $out.phase + "  端口 " + $out.port)
if ($out.queue) { Write-Output ("对局：" + $out.queue) }
if ($out.timeLeft) { Write-Output ("选人剩余：" + $out.timeLeft + " 秒") }

Write-Output "--- 我方"
foreach ($r in $out.myTeam) { Write-Output ("  {0,-4} {1}" -f $r.pos, $r.champion) }

Write-Output "--- 对面"
foreach ($r in $out.theirTeam) { Write-Output ("  {0,-4} {1}" -f $r.pos, $r.champion) }

Write-Output ("--- 对面战绩（每人近 " + $Games + " 场）")
foreach ($s in $out.theirStats) {
    $tag = $s.name; if (-not $tag) { $tag = "（名字未公开）" }
    if ($s.games -gt 0) {
        Write-Output ("  {0,-4} {1,-12} {2}  近{3}场 {4}胜 胜率{5}%  KDA {6}  场均{7}刀" -f `
            $s.pos, $s.champion, $tag, $s.games, $s.wins, $s.rate, $s.kda, $s.cs)
    } else {
        Write-Output ("  {0,-4} {1,-12} {2}  {3}" -f $s.pos, $s.champion, $tag, $s.note)
    }
    if ($s.tier) { Write-Output ("       段位 " + $s.tier) }
}

if ($out.live) {
    Write-Output ("--- 实时（" + $out.gameTime + " 分钟）")
    foreach ($p in $out.live) { Write-Output ("  {0,-6} {1,-16} Lv{2,-3} {3}/{4}/{5} 补刀{6}" -f $p.team, $p.champion, $p.level, $p.k, $p.d, $p.a, $p.cs) }
} elseif ($out.liveError) { Write-Output ("--- " + $out.liveError) }
