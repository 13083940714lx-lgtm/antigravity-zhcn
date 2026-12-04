# Antigravity 多代理自动启动 + 自动汉化启动器
# 特性：
#   1) 兼容任意代理软件（Clash Verge / Mihomo / v2rayN / NekoBox / Sing-box / Hiddify / Shadowsocks / 系统代理 / TUN 等）
#   2) 自动按 6 级优先级探测代理，并用 HTTP CONNECT / SOCKS5 本地握手排除非代理端口（如 Clash 9090 API）
#   3) 启动前检查汉化与词典指纹，官方升级或词库更新后自动重新打补丁（幂等）
#   4) 已运行且无需更新时直接原生唤起托盘/后台窗口；需同步汉化时友好询问是否重启
# 日志：%LOCALAPPDATA%\AntigravityProxyLauncher\launcher.log
# 配置：%LOCALAPPDATA%\AntigravityProxyLauncher\config.json
# 环境变量：
#   AGY_PROXY=http://127.0.0.1:7897 | socks5://127.0.0.1:10808 | direct
#   AGY_ZH_FORCE=1   强制重新同步汉化

param(
    [switch]$ProbeOnly,
    [switch]$Configure,
    [switch]$SkipLocalize,
    [switch]$ForceLocalize,
    [switch]$PostUpdateWatch,
    [switch]$RepairShortcuts,
    [int]$ParentPid = 0,
    [string]$Proxy = '',
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$PassThruArgs = @()
)

$ErrorActionPreference = 'Stop'

$LauncherDir = Join-Path $env:LOCALAPPDATA 'AntigravityProxyLauncher'
$ConfigPath  = Join-Path $LauncherDir 'config.json'
$LogPath     = Join-Path $LauncherDir 'launcher.log'
$RuntimeDir  = Join-Path $LauncherDir 'runtime'

New-Item -ItemType Directory -Path $LauncherDir -Force | Out-Null

function Write-Log([string]$Message) {
    $line = ('[{0}] {1}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Message)
    try {
        [System.IO.File]::AppendAllText($LogPath, $line + "`r`n", [System.Text.UTF8Encoding]::new($false))
    } catch { }
}

function Show-Message([string]$Message, [string]$Title = 'Antigravity 启动器') {
    try {
        Add-Type -AssemblyName PresentationFramework -ErrorAction SilentlyContinue
        [System.Windows.MessageBox]::Show($Message, $Title) | Out-Null
    } catch { }
}

function Show-YesNo([string]$Message, [string]$Title = 'Antigravity 启动器') {
    try {
        Add-Type -AssemblyName PresentationFramework -ErrorAction SilentlyContinue
        $res = [System.Windows.MessageBox]::Show(
            $Message,
            $Title,
            [System.Windows.MessageBoxButton]::YesNo,
            [System.Windows.MessageBoxImage]::Question
        )
        return ($res -eq [System.Windows.MessageBoxResult]::Yes)
    } catch {
        return $false
    }
}

function Show-Transient([string]$Message, [int]$Seconds = 3) {
    try {
        $ws = New-Object -ComObject WScript.Shell
        $ws.Popup($Message, $Seconds, 'Antigravity 启动器', 64) | Out-Null
    } catch { }
}

function Load-Config {
    $cfg = [ordered]@{
        proxyMode              = 'auto'
        proxyUrl               = ''
        lastWorkingProxy       = ''
        proxyBypass            = 'localhost;127.0.0.1;[::1];<local>'
        appPath                = ''
        sourceDir              = ''
        runtimeDir             = $RuntimeDir
        pythonPath             = ''
        autoLocalize           = $true
        extraArgs              = @('--remote-debugging-port=0')
        tempSystemProxyBackup  = $null
    }
    if (Test-Path -LiteralPath $ConfigPath) {
        try {
            $raw = [System.IO.File]::ReadAllText($ConfigPath, [System.Text.Encoding]::UTF8)
            $loaded = $raw | ConvertFrom-Json
            foreach ($k in @($cfg.Keys)) {
                if ($null -ne $loaded.PSObject.Properties[$k]) {
                    $cfg[$k] = $loaded.$k
                }
            }
        } catch {
            Write-Log "config parse failed: $($_.Exception.Message)"
        }
    }
    return $cfg
}

function Save-Config($Cfg) {
    try {
        $json = ($Cfg | ConvertTo-Json -Depth 5) + "`r`n"
        [System.IO.File]::WriteAllText($ConfigPath, $json, [System.Text.UTF8Encoding]::new($false))
    } catch {
        Write-Log "config save failed: $($_.Exception.Message)"
    }
}

function Resolve-AppPath($Cfg) {
    $candidates = New-Object System.Collections.Generic.List[string]
    if ($Cfg.appPath) { $candidates.Add([string]$Cfg.appPath) }
    $candidates.Add((Join-Path $env:LOCALAPPDATA 'Programs\antigravity\Antigravity.exe'))
    $candidates.Add((Join-Path $env:ProgramFiles 'Antigravity\Antigravity.exe'))

    $guid = '121a0be4-63bd-531e-acf8-fc3924c7e984'
    $regKeys = @(
        "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\$guid",
        "HKCU:\Software\$guid",
        "HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\$guid",
        "HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\$guid"
    )
    foreach ($rk in $regKeys) {
        try {
            $item = Get-ItemProperty -LiteralPath $rk -ErrorAction SilentlyContinue
            if ($item -and $item.InstallLocation) {
                $loc = [string]$item.InstallLocation
                $loc = $loc.Trim().Trim('"')
                if ($loc) { $candidates.Add((Join-Path $loc 'Antigravity.exe')) }
            }
        } catch { }
    }

    foreach ($p in $candidates) {
        if ($p -and (Test-Path -LiteralPath $p -PathType Leaf)) {
            return $p
        }
    }
    return $null
}

function Resolve-InstallPy($Cfg) {
    $candidates = New-Object System.Collections.Generic.List[string]
    if ($Cfg.runtimeDir) {
        $candidates.Add((Join-Path ([string]$Cfg.runtimeDir) 'install.py'))
    }
    $candidates.Add((Join-Path $RuntimeDir 'install.py'))
    if ($Cfg.sourceDir) {
        $candidates.Add((Join-Path ([string]$Cfg.sourceDir) 'install.py'))
    }
    if ($PSScriptRoot) {
        $candidates.Add((Join-Path $PSScriptRoot 'runtime\install.py'))
        $candidates.Add((Join-Path $PSScriptRoot '..\..\install.py'))
    }
    $bestPath = $null
    $bestTime = [datetime]::MinValue
    foreach ($p in $candidates) {
        try {
            if ($p -and (Test-Path -LiteralPath $p -PathType Leaf)) {
                $rp = (Resolve-Path -LiteralPath $p).Path
                $wt = (Get-Item -LiteralPath $rp).LastWriteTimeUtc
                if (-not $bestPath -or $wt -gt $bestTime) {
                    $bestPath = $rp
                    $bestTime = $wt
                }
            }
        } catch { }
    }
    return $bestPath
}

function Test-RealPython([string]$ExePath) {
    if (-not $ExePath) { return $false }
    if (-not (Test-Path -LiteralPath $ExePath -PathType Leaf)) { return $false }
    # 跳过 Microsoft Store 占位符，避免意外拉起应用商店
    if ($ExePath -match '\\Microsoft\\WindowsApps\\') { return $false }
    return $true
}

function Resolve-Python($Cfg) {
    # 优先使用内置免安装便携 Python（即使未装系统 Python，也能永久自动同步汉化）
    $portablePy = Join-Path $LauncherDir 'python\python.exe'
    if (Test-RealPython $portablePy) {
        return $portablePy
    }
    if ($Cfg.pythonPath -and (Test-RealPython ([string]$Cfg.pythonPath))) {
        return [string]$Cfg.pythonPath
    }
    foreach ($name in @('python', 'python3')) {
        $cmds = Get-Command $name -All -ErrorAction SilentlyContinue
        foreach ($cmd in $cmds) {
            if ($cmd.Source -and (Test-RealPython $cmd.Source)) {
                return $cmd.Source
            }
        }
    }
    $globs = @(
        (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python*\python.exe'),
        (Join-Path $env:LOCALAPPDATA 'Python\pythoncore-*\python.exe'),
        'C:\Python*\python.exe',
        (Join-Path $env:USERPROFILE '.dsh\dsh-runtimes\*\*\python.exe'),
        (Join-Path $env:USERPROFILE '.dsh\dsh-runtimes\*\python.exe')
    )
    foreach ($pattern in $globs) {
        $hit = Get-ChildItem -Path $pattern -ErrorAction SilentlyContinue |
            Sort-Object FullName -Descending | Select-Object -First 1
        if ($hit -and (Test-RealPython $hit.FullName)) {
            return $hit.FullName
        }
    }
    $runtime = Join-Path $env:USERPROFILE '.dsh\dsh-runtimes'
    if (Test-Path -LiteralPath $runtime) {
        $exe = Get-ChildItem -LiteralPath $runtime -Recurse -Filter 'python.exe' -ErrorAction SilentlyContinue |
            Select-Object -First 1
        if ($exe -and (Test-RealPython $exe.FullName)) { return $exe.FullName }
    }
    return $null
}

function Parse-ProxyUri([string]$Raw) {
    if (-not $Raw) { return $null }
    $s = $Raw.Trim()
    if (-not $s) { return $null }
    if ($s -match '^(?i)(direct|none|off)$') {
        return [pscustomobject]@{ Scheme = 'direct'; Host = ''; Port = 0; Url = ''; Auth = '' }
    }
    $scheme = ''
    if ($s -match '^(?i)(https?|socks5h?|socks4a?|socks)://(.+)$') {
        $scheme = $Matches[1].ToLowerInvariant()
        $rest = $Matches[2].TrimEnd('/')
    } else {
        $rest = $s.TrimEnd('/')
    }
    if ($scheme -eq 'socks' -or $scheme -eq 'socks5h') { $scheme = 'socks5' }
    if ($scheme -eq 'socks4a') { $scheme = 'socks4' }

    $auth = ''
    if ($rest -match '^([^/@]+)@(.+)$') {
        $auth = $Matches[1]
        $rest = $Matches[2]
    }

    $hostPart = ''
    $portPart = 0
    if ($rest -match '^\[([^\]]+)\]:(\d+)$') {
        $hostPart = $Matches[1]
        $portPart = [int]$Matches[2]
    } elseif ($rest -match '^([^:/]+):(\d+)(?:/.*)?$') {
        $hostPart = $Matches[1]
        $portPart = [int]$Matches[2]
    } else {
        return $null
    }
    if ($portPart -lt 1 -or $portPart -gt 65535) { return $null }
    if ($hostPart -eq '0.0.0.0' -or $hostPart -eq '::' -or $hostPart -eq 'localhost') {
        $hostPart = '127.0.0.1'
    }

    $effScheme = if ($scheme) { $scheme } else { 'http' }
    $prefix = if ($auth) { "${auth}@" } else { '' }
    $hostFmt = if ($hostPart -match ':') { "[$hostPart]" } else { $hostPart }
    return [pscustomobject]@{
        Scheme         = $effScheme
        ExplicitScheme = $scheme
        Host           = $hostPart
        Port           = $portPart
        Auth           = $auth
        Url            = "${effScheme}://${prefix}${hostFmt}:${portPart}"
    }
}

function Test-TcpOpen([string]$HostAddr, [int]$Port, [int]$TimeoutMs = 200) {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $iar = $client.BeginConnect($HostAddr, $Port, $null, $null)
        if (-not $iar.AsyncWaitHandle.WaitOne($TimeoutMs, $false)) { return $false }
        $client.EndConnect($iar)
        return $true
    } catch {
        return $false
    } finally {
        try { $client.Close() } catch { }
        try { $client.Dispose() } catch { }
    }
}

function Test-HttpConnectProxy([string]$HostAddr, [int]$Port, [int]$TimeoutMs = 260) {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $iar = $client.BeginConnect($HostAddr, $Port, $null, $null)
        if (-not $iar.AsyncWaitHandle.WaitOne($TimeoutMs, $false)) { return $false }
        $client.EndConnect($iar)
        $client.SendTimeout = $TimeoutMs
        $client.ReceiveTimeout = $TimeoutMs
        $stream = $client.GetStream()
        $reqBytes = [System.Text.Encoding]::ASCII.GetBytes("CONNECT 127.0.0.1:1 HTTP/1.1`r`nHost: 127.0.0.1:1`r`n`r`n")
        $stream.Write($reqBytes, 0, $reqBytes.Length)
        $stream.Flush()
        $buf = New-Object byte[] 128
        $n = $stream.Read($buf, 0, $buf.Length)
        if ($n -lt 12) { return $false }
        $resp = [System.Text.Encoding]::ASCII.GetString($buf, 0, $n)
        if ($resp -match '^HTTP/1\.[01]\s+(\d{3})') {
            $code = [int]$Matches[1]
            # 排除普通 Web 服务器/API（如 Clash Controller 9090）返回的 400/401/404/405/501
            return ($code -in @(200, 403, 407, 502, 503, 504))
        }
        return $false
    } catch {
        return $false
    } finally {
        try { $client.Close() } catch { }
        try { $client.Dispose() } catch { }
    }
}

function Test-Socks5Proxy([string]$HostAddr, [int]$Port, [int]$TimeoutMs = 220) {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $iar = $client.BeginConnect($HostAddr, $Port, $null, $null)
        if (-not $iar.AsyncWaitHandle.WaitOne($TimeoutMs, $false)) { return $false }
        $client.EndConnect($iar)
        $client.SendTimeout = $TimeoutMs
        $client.ReceiveTimeout = $TimeoutMs
        $stream = $client.GetStream()
        $hello = [byte[]]@(0x05, 0x01, 0x00)
        $stream.Write($hello, 0, 3)
        $stream.Flush()
        $buf = New-Object byte[] 8
        $n = $stream.Read($buf, 0, $buf.Length)
        return ($n -ge 2 -and $buf[0] -eq 0x05 -and ($buf[1] -eq 0x00 -or $buf[1] -eq 0x02))
    } catch {
        return $false
    } finally {
        try { $client.Close() } catch { }
        try { $client.Dispose() } catch { }
    }
}

function Probe-ProxyPort([string]$HostAddr, [int]$Port, [int]$TimeoutMs = 220, [bool]$AllowTcpFallback = $false, [string]$HintScheme = '') {
    if (-not (Test-TcpOpen $HostAddr $Port $TimeoutMs)) { return $null }

    $isHttp = $false
    $isSocks5 = $false

    if ($HintScheme -eq 'socks5' -or $HintScheme -eq 'socks') {
        $isSocks5 = Test-Socks5Proxy $HostAddr $Port $TimeoutMs
        $isHttp = Test-HttpConnectProxy $HostAddr $Port $TimeoutMs
    } else {
        $isHttp = Test-HttpConnectProxy $HostAddr $Port $TimeoutMs
        if (-not $isHttp) {
            $isSocks5 = Test-Socks5Proxy $HostAddr $Port $TimeoutMs
        }
    }

    $hostFmt = if ($HostAddr -match ':') { "[$HostAddr]" } else { $HostAddr }
    if ($isHttp) {
        return [pscustomobject]@{
            Host     = $HostAddr
            Port     = $Port
            Scheme   = 'http'
            HttpUrl  = "http://${hostFmt}:${Port}"
            SocksUrl = if ($isSocks5) { "socks5://${hostFmt}:${Port}" } else { '' }
            Verified = 'http'
        }
    }
    if ($isSocks5) {
        return [pscustomobject]@{
            Host     = $HostAddr
            Port     = $Port
            Scheme   = 'socks5'
            HttpUrl  = ''
            SocksUrl = "socks5://${hostFmt}:${Port}"
            Verified = 'socks5'
        }
    }
    if ($AllowTcpFallback) {
        $sc = if ($HintScheme) { $HintScheme } else { 'http' }
        return [pscustomobject]@{
            Host     = $HostAddr
            Port     = $Port
            Scheme   = $sc
            HttpUrl  = if ($sc -like 'http*') { "${sc}://${hostFmt}:${Port}" } else { '' }
            SocksUrl = if ($sc -like 'socks*') { "${sc}://${hostFmt}:${Port}" } else { '' }
            Verified = 'tcp'
        }
    }
    return $null
}

function Build-ProxyResult([string]$Mode, [string]$Source, [string]$HttpUrl = '', [string]$SocksUrl = '', [string]$PrimaryUrl = '', [string]$Detail = '') {
    $primary = if ($PrimaryUrl) { $PrimaryUrl } elseif ($HttpUrl) { $HttpUrl } else { $SocksUrl }
    return [pscustomobject]@{
        mode       = $Mode
        source     = $Source
        primaryUrl = $primary
        httpUrl    = $HttpUrl
        socksUrl   = $SocksUrl
        detail     = $Detail
    }
}

function Resolve-FromParsedUri($Parsed, [string]$Source, [bool]$AllowTcpFallback = $true) {
    if (-not $Parsed) { return $null }
    if ($Parsed.Scheme -eq 'direct') {
        return Build-ProxyResult -Mode 'direct' -Source $Source -Detail 'explicit direct'
    }
    # 带认证信息的远端/本地代理，只验 TCP 可达后保留原 URL
    if ($Parsed.Auth) {
        if (Test-TcpOpen $Parsed.Host $Parsed.Port 400) {
            if ($Parsed.Scheme -like 'socks*') {
                return Build-ProxyResult -Mode 'proxy' -Source $Source -SocksUrl $Parsed.Url -PrimaryUrl $Parsed.Url -Detail 'tcp-auth'
            }
            return Build-ProxyResult -Mode 'proxy' -Source $Source -HttpUrl $Parsed.Url -PrimaryUrl $Parsed.Url -Detail 'tcp-auth'
        }
        return $null
    }
    $probe = Probe-ProxyPort -HostAddr $Parsed.Host -Port $Parsed.Port -TimeoutMs 320 -AllowTcpFallback $AllowTcpFallback -HintScheme $Parsed.ExplicitScheme
    if (-not $probe) { return $null }
    if ($probe.HttpUrl) {
        return Build-ProxyResult -Mode 'proxy' -Source $Source -HttpUrl $probe.HttpUrl -SocksUrl $probe.SocksUrl -PrimaryUrl $probe.HttpUrl -Detail $probe.Verified
    }
    return Build-ProxyResult -Mode 'proxy' -Source $Source -SocksUrl $probe.SocksUrl -PrimaryUrl $probe.SocksUrl -Detail $probe.Verified
}

function Resolve-WindowsSystemProxy {
    $regPath = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings'
    try {
        $inet = Get-ItemProperty -LiteralPath $regPath -ErrorAction Stop
    } catch {
        return $null
    }

    if ($inet.ProxyEnable -eq 1 -and $inet.ProxyServer) {
        $raw = ([string]$inet.ProxyServer).Trim()
        $httpSpec = ''
        $socksSpec = ''

        if ($raw -match '=') {
            foreach ($part in ($raw -split ';')) {
                $kv = $part.Trim()
                if (-not $kv) { continue }
                if ($kv -match '^(?i)https=(.+)$') {
                    $httpSpec = $Matches[1].Trim()
                } elseif ($kv -match '^(?i)http=(.+)$' -and -not $httpSpec) {
                    $httpSpec = $Matches[1].Trim()
                } elseif ($kv -match '^(?i)socks5?=(.+)$' -and -not $socksSpec) {
                    $socksSpec = 'socks5://' + ($Matches[1].Trim() -replace '^(?i)socks5?://', '')
                }
            }
        } else {
            $httpSpec = $raw
        }

        $httpRes = if ($httpSpec) { Resolve-FromParsedUri (Parse-ProxyUri $httpSpec) 'system-proxy' $true } else { $null }
        $socksRes = if ($socksSpec) { Resolve-FromParsedUri (Parse-ProxyUri $socksSpec) 'system-proxy' $true } else { $null }

        if ($httpRes -and $httpRes.httpUrl) {
            if ($socksRes -and $socksRes.socksUrl -and -not $httpRes.socksUrl) {
                $httpRes.socksUrl = $socksRes.socksUrl
            }
            return $httpRes
        }
        if ($socksRes) { return $socksRes }
        if ($httpRes) { return $httpRes }
    }

    # PAC 模式回退（例如 Clash / v2rayN PAC）
    if ($inet.AutoConfigURL) {
        $pacUrl = ([string]$inet.AutoConfigURL).Trim()
        try {
            $pacText = ''
            if ($pacUrl -match '^(?i)https?://') {
                $wc = New-Object System.Net.WebClient
                $wc.Proxy = $null
                $pacText = $wc.DownloadString($pacUrl)
            } elseif ($pacUrl -match '^(?i)file://') {
                $localPac = ([Uri]$pacUrl).LocalPath
                if (Test-Path -LiteralPath $localPac) {
                    $pacText = [System.IO.File]::ReadAllText($localPac)
                }
            }
            if ($pacText) {
                if ($pacText -match '(?i)\bPROXY\s+([A-Za-z0-9.\-\[\]:]+:\d+)') {
                    $r = Resolve-FromParsedUri (Parse-ProxyUri ('http://' + $Matches[1])) 'system-pac' $true
                    if ($r) { return $r }
                }
                if ($pacText -match '(?i)\bSOCKS5?\s+([A-Za-z0-9.\-\[\]:]+:\d+)') {
                    $r = Resolve-FromParsedUri (Parse-ProxyUri ('socks5://' + $Matches[1])) 'system-pac' $true
                    if ($r) { return $r }
                }
            }
        } catch { }
    }
    return $null
}

function Resolve-ProxyFromProcesses {
    $procPattern = '(?i)^(clash|mihomo|verge|flclash|v2ray|xray|sing-box|nekoray|nekobox|hiddify|karing|ss-local|shadowsocks|trojan|naive|hysteria|privoxy|lantern|ssr|v2raya|sparkle)'
    $excludedPorts = @(53, 5353, 9090, 9091, 9097, 9098, 9099, 10815)

    $procs = Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -match $procPattern }
    if (-not $procs) { return $null }

    $pidToName = @{}
    foreach ($p in $procs) { $pidToName[[int]$p.Id] = $p.ProcessName }

    $conns = Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue |
        Where-Object {
            $pidToName.ContainsKey([int]$_.OwningProcess) -and
            $_.LocalPort -ge 1024 -and $_.LocalPort -le 49151 -and
            ($_.LocalPort -notin $excludedPorts) -and
            ($_.LocalAddress -in @('127.0.0.1', '0.0.0.0', '::', '::1'))
        } | Sort-Object LocalPort -Unique

    if (-not $conns) { return $null }

    $bestHttp = $null
    $bestSocks = $null
    $bestProcName = ''

    foreach ($c in $conns) {
        $hostAddr = if ($c.LocalAddress -eq '::1') { '::1' } else { '127.0.0.1' }
        $probe = Probe-ProxyPort -HostAddr $hostAddr -Port ([int]$c.LocalPort) -TimeoutMs 180 -AllowTcpFallback $false
        if (-not $probe) { continue }
        $pname = $pidToName[[int]$c.OwningProcess]
        if ($probe.HttpUrl -and -not $bestHttp) {
            $bestHttp = $probe.HttpUrl
            $bestProcName = $pname
        }
        if ($probe.SocksUrl -and -not $bestSocks) {
            $bestSocks = $probe.SocksUrl
            if (-not $bestProcName) { $bestProcName = $pname }
        }
        if ($bestHttp -and $bestSocks) { break }
    }

    if ($bestHttp) {
        return Build-ProxyResult -Mode 'proxy' -Source ("process:$bestProcName") -HttpUrl $bestHttp -SocksUrl $bestSocks -PrimaryUrl $bestHttp -Detail 'process-probe'
    }
    if ($bestSocks) {
        return Build-ProxyResult -Mode 'proxy' -Source ("process:$bestProcName") -SocksUrl $bestSocks -PrimaryUrl $bestSocks -Detail 'process-probe'
    }
    return $null
}

function Resolve-ProxyFromCommonPorts {
    # 覆盖 Clash Verge / Mihomo / v2rayN / NekoBox / Sing-box / Hiddify / Karing / v2rayA / SS / Surge / Privoxy / Lantern 等
    $candidates = @(
        @{ Port = 7897; Label = 'Clash Verge/Mihomo' },
        @{ Port = 7890; Label = 'Clash/Mihomo' },
        @{ Port = 10808; Label = 'v2rayN/Xray' },
        @{ Port = 10809; Label = 'v2rayN HTTP' },
        @{ Port = 2080; Label = 'NekoBox/NekoRay' },
        @{ Port = 12334; Label = 'Hiddify' },
        @{ Port = 7898; Label = 'Clash/FlClash' },
        @{ Port = 7891; Label = 'Clash SOCKS' },
        @{ Port = 2081; Label = 'NekoBox HTTP' },
        @{ Port = 20171; Label = 'v2rayA HTTP' },
        @{ Port = 20170; Label = 'v2rayA SOCKS' },
        @{ Port = 20172; Label = 'v2rayA Mixed' },
        @{ Port = 10810; Label = 'v2rayN/Xray' },
        @{ Port = 3067; Label = 'Karing' },
        @{ Port = 2334; Label = 'Sing-box' },
        @{ Port = 1080; Label = 'Shadowsocks/SOCKS' },
        @{ Port = 1081; Label = 'Shadowsocks HTTP' },
        @{ Port = 6152; Label = 'Surge/ClashX' },
        @{ Port = 6153; Label = 'Surge SOCKS' },
        @{ Port = 8118; Label = 'Privoxy' },
        @{ Port = 4780; Label = 'Lantern' },
        @{ Port = 17890; Label = 'Clash Alt' },
        @{ Port = 8888; Label = 'Local HTTP Proxy' },
        @{ Port = 9910; Label = 'Local Proxy' }
    )

    $firstSocks = $null
    foreach ($item in $candidates) {
        $probe = Probe-ProxyPort -HostAddr '127.0.0.1' -Port $item.Port -TimeoutMs 120 -AllowTcpFallback $false
        if (-not $probe) { continue }
        if ($probe.HttpUrl) {
            return Build-ProxyResult -Mode 'proxy' -Source ("port:$($item.Port)($($item.Label))") -HttpUrl $probe.HttpUrl -SocksUrl $probe.SocksUrl -PrimaryUrl $probe.HttpUrl -Detail $probe.Verified
        }
        if ($probe.SocksUrl -and -not $firstSocks) {
            $firstSocks = Build-ProxyResult -Mode 'proxy' -Source ("port:$($item.Port)($($item.Label))") -SocksUrl $probe.SocksUrl -PrimaryUrl $probe.SocksUrl -Detail $probe.Verified
        }
    }
    return $firstSocks
}

function Find-ActiveTunAdapter {
    $tunPattern = '(?i)(Meta|Clash|Mihomo|sing-tun|wintun|utun|v2ray|nekobox|nekoray|hiddify|karing|FlClash|Sparkle|WireGuard|Tailscale|Shadowrocket)'
    try {
        $adapters = Get-NetAdapter -ErrorAction SilentlyContinue | Where-Object { $_.Status -eq 'Up' }
        foreach ($a in $adapters) {
            $desc = "$($a.Name) $($a.InterfaceDescription)"
            if ($desc -match $tunPattern) {
                return $a.Name
            }
        }
    } catch { }
    return $null
}

function Resolve-Proxy($Cfg, [string]$CliProxy = '') {
    # L1: CLI 参数或 AGY_PROXY 环境变量
    $explicit = if ($CliProxy) { $CliProxy } elseif ($env:AGY_PROXY) { $env:AGY_PROXY } else { '' }
    if ($explicit) {
        $p = Parse-ProxyUri $explicit
        $res = Resolve-FromParsedUri $p 'AGY_PROXY' $true
        if ($res) { return $res }
        return Build-ProxyResult -Mode 'failed' -Source 'AGY_PROXY' -PrimaryUrl $explicit -Detail "指定的代理不可达: $explicit"
    }

    # L2: 用户显式保存的模式（direct 或 manual）
    $mode = ([string]$Cfg.proxyMode).ToLowerInvariant()
    if ($mode -eq 'direct') {
        return Build-ProxyResult -Mode 'direct' -Source 'config:direct' -Detail '已配置直连/TUN 模式'
    }
    if ($mode -eq 'manual' -and $Cfg.proxyUrl) {
        $p = Parse-ProxyUri ([string]$Cfg.proxyUrl)
        $res = Resolve-FromParsedUri $p 'config:manual' $true
        if ($res) { return $res }
        return Build-ProxyResult -Mode 'failed' -Source 'config:manual' -PrimaryUrl ([string]$Cfg.proxyUrl) -Detail "已保存的固定代理未响应: $($Cfg.proxyUrl)"
    }

    # L3: Windows 系统代理（WinINET / PAC）
    $sysRes = Resolve-WindowsSystemProxy
    if ($sysRes) { return $sysRes }

    # L4: 进程/用户环境变量代理
    foreach ($envName in @('HTTPS_PROXY', 'HTTP_PROXY', 'ALL_PROXY')) {
        $val = [Environment]::GetEnvironmentVariable($envName)
        if ($val) {
            $r = Resolve-FromParsedUri (Parse-ProxyUri $val) "env:$envName" $true
            if ($r) { return $r }
        }
    }

    # L5a: 上次成功连上的代理（热路径，但必须严格握手通过；不通则自动向下探测）
    if ($Cfg.lastWorkingProxy) {
        $r = Resolve-FromParsedUri (Parse-ProxyUri ([string]$Cfg.lastWorkingProxy)) 'last-working' $false
        if ($r) { return $r }
    }

    # L5b: 运行中的代理进程监听端口反查（支持任意自定义端口）
    $procRes = Resolve-ProxyFromProcesses
    if ($procRes) { return $procRes }

    # L5c: 常见代理软件端口扫描
    $portRes = Resolve-ProxyFromCommonPorts
    if ($portRes) { return $portRes }

    # L6: TUN / 虚拟网卡检测
    $tun = Find-ActiveTunAdapter
    if ($tun) {
        return Build-ProxyResult -Mode 'direct' -Source "tun:$tun" -Detail "检测到活跃 TUN 网卡: $tun"
    }

    return Build-ProxyResult -Mode 'missing' -Source 'none' -Detail '未检测到系统代理、常见本地代理端口或 TUN 网卡'
}

function Show-ProxyDialog($Cfg, [string]$ReasonText, [bool]$IsConfigMode = $false) {
    Add-Type -AssemblyName System.Windows.Forms
    Add-Type -AssemblyName System.Drawing
    [System.Windows.Forms.Application]::EnableVisualStyles()

    $form = New-Object System.Windows.Forms.Form
    $form.Text = if ($IsConfigMode) { 'Antigravity 代理配置' } else { 'Antigravity 代理启动器 - 未检测到代理' }
    $form.Size = New-Object System.Drawing.Size(520, 315)
    $form.StartPosition = 'CenterScreen'
    $form.FormBorderStyle = 'FixedDialog'
    $form.MaximizeBox = $false
    $form.MinimizeBox = $false
    $form.TopMost = $true
    $form.Font = New-Object System.Drawing.Font('Microsoft YaHei UI', 9)

    $lblInfo = New-Object System.Windows.Forms.Label
    $lblInfo.Location = New-Object System.Drawing.Point(18, 14)
    $lblInfo.Size = New-Object System.Drawing.Size(470, 74)
    $lblInfo.Text = $ReasonText
    $form.Controls.Add($lblInfo)

    $lblInput = New-Object System.Windows.Forms.Label
    $lblInput.Location = New-Object System.Drawing.Point(18, 95)
    $lblInput.Size = New-Object System.Drawing.Size(470, 22)
    $lblInput.Text = '自定义代理地址（支持 http / socks5，例：127.0.0.1:7897 或 socks5://127.0.0.1:10808）：'
    $form.Controls.Add($lblInput)

    $txtProxy = New-Object System.Windows.Forms.TextBox
    $txtProxy.Location = New-Object System.Drawing.Point(18, 120)
    $txtProxy.Size = New-Object System.Drawing.Size(468, 26)
    $txtProxy.Text = if ($Cfg.proxyUrl) { [string]$Cfg.proxyUrl } elseif ($Cfg.lastWorkingProxy) { [string]$Cfg.lastWorkingProxy } else { '127.0.0.1:7897' }
    $form.Controls.Add($txtProxy)

    $chkRemember = New-Object System.Windows.Forms.CheckBox
    $chkRemember.Location = New-Object System.Drawing.Point(18, 156)
    $chkRemember.Size = New-Object System.Drawing.Size(468, 24)
    $chkRemember.Text = '记住此选择（下次双击自动沿用；随时可运行「工具箱-配置代理与还原.bat」改回自动探测）'
    $chkRemember.Checked = $true
    $form.Controls.Add($chkRemember)

    $lblHint = New-Object System.Windows.Forms.Label
    $lblHint.Location = New-Object System.Drawing.Point(18, 184)
    $lblHint.Size = New-Object System.Drawing.Size(468, 24)
    $lblHint.ForeColor = [System.Drawing.Color]::DimGray
    $lblHint.Text = '兼容 Clash Verge / Mihomo / v2rayN / NekoBox / Sing-box / Hiddify / Shadowsocks / TUN'
    $form.Controls.Add($lblHint)

    $script:DialogChoice = @{ Action = 'cancel'; Proxy = ''; Remember = $false }

    $btnRetry = New-Object System.Windows.Forms.Button
    $btnRetry.Location = New-Object System.Drawing.Point(18, 224)
    $btnRetry.Size = New-Object System.Drawing.Size(112, 34)
    $btnRetry.Text = if ($IsConfigMode) { '恢复自动探测' } else { '重新自动探测' }
    $btnRetry.Add_Click({
        $script:DialogChoice = @{ Action = 'auto'; Proxy = ''; Remember = $true }
        $form.Close()
    })
    $form.Controls.Add($btnRetry)

    $btnUse = New-Object System.Windows.Forms.Button
    $btnUse.Location = New-Object System.Drawing.Point(138, 224)
    $btnUse.Size = New-Object System.Drawing.Size(124, 34)
    $btnUse.Text = if ($IsConfigMode) { '保存固定代理' } else { '用此代理启动' }
    $btnUse.Add_Click({
        $script:DialogChoice = @{ Action = 'manual'; Proxy = $txtProxy.Text.Trim(); Remember = $chkRemember.Checked }
        $form.Close()
    })
    $form.Controls.Add($btnUse)

    $btnDirect = New-Object System.Windows.Forms.Button
    $btnDirect.Location = New-Object System.Drawing.Point(270, 224)
    $btnDirect.Size = New-Object System.Drawing.Size(126, 34)
    $btnDirect.Text = if ($IsConfigMode) { '设为直连 / TUN' } else { '直连 / TUN 启动' }
    $btnDirect.Add_Click({
        $script:DialogChoice = @{ Action = 'direct'; Proxy = ''; Remember = $chkRemember.Checked }
        $form.Close()
    })
    $form.Controls.Add($btnDirect)

    $btnCancel = New-Object System.Windows.Forms.Button
    $btnCancel.Location = New-Object System.Drawing.Point(404, 224)
    $btnCancel.Size = New-Object System.Drawing.Size(82, 34)
    $btnCancel.Text = '取消'
    $btnCancel.Add_Click({
        $script:DialogChoice = @{ Action = 'cancel'; Proxy = ''; Remember = $false }
        $form.Close()
    })
    $form.Controls.Add($btnCancel)

    $form.AcceptButton = $btnUse
    $form.CancelButton = $btnCancel
    [void]$form.ShowDialog()
    $form.Dispose()
    return $script:DialogChoice
}

function Get-MainAntigravityProcess([string]$AppPath) {
    try {
        $procs = Get-CimInstance Win32_Process -Filter "Name='Antigravity.exe'" -ErrorAction SilentlyContinue
        foreach ($p in $procs) {
            if ($AppPath -and $p.ExecutablePath -and ($p.ExecutablePath -ine $AppPath)) { continue }
            $cmd = [string]$p.CommandLine
            # 排除 Chromium 渲染/GPU/插件子进程，以及 ELECTRON_RUN_AS_NODE 的 sidecar 子进程
            if ($cmd -match '(^|\s)--type=' -or $cmd -match '(^|\s)--import=') { continue }
            return $p
        }
    } catch { }
    return $null
}

function Invoke-PythonClean([string]$PythonExe, [string[]]$ArgumentList, [int]$TimeoutMs = 120000) {
    # 使用 System.Diagnostics.Process 捕获 UTF-8 输出，彻底规避 Windows PowerShell 5.1 下
    # $ErrorActionPreference='Stop' + 2>&1 把任意 stderr 提升为 NativeCommandError 终止异常的问题
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $PythonExe
    $quoted = foreach ($a in $ArgumentList) {
        if ($a -match '[\s"]') { '"' + ($a -replace '"', '\"') + '"' } else { $a }
    }
    $psi.Arguments = ($quoted -join ' ')
    $psi.WorkingDirectory = Split-Path -Parent $ArgumentList[0]
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [System.Text.Encoding]::UTF8
    $psi.StandardErrorEncoding = [System.Text.Encoding]::UTF8
    $psi.EnvironmentVariables['PYTHONIOENCODING'] = 'utf-8'
    $psi.EnvironmentVariables['PYTHONUTF8'] = '1'

    $proc = New-Object System.Diagnostics.Process
    $proc.StartInfo = $psi
    [void]$proc.Start()
    $stdoutTask = $proc.StandardOutput.ReadToEndAsync()
    $stderrTask = $proc.StandardError.ReadToEndAsync()
    if (-not $proc.WaitForExit($TimeoutMs)) {
        try { $proc.Kill() } catch { }
        return [pscustomobject]@{ ExitCode = 124; StdOut = ''; StdErr = 'timeout' }
    }
    $proc.WaitForExit()
    return [pscustomobject]@{
        ExitCode = [int]$proc.ExitCode
        StdOut   = [string]$stdoutTask.Result
        StdErr   = [string]$stderrTask.Result
    }
}

function Invoke-HealShortcuts {
    try {
        $vbs = Join-Path $LauncherDir 'Heal-Shortcuts.vbs'
        if (Test-Path -LiteralPath $vbs -PathType Leaf) {
            $wsExe = Join-Path $env:SystemRoot 'System32\wscript.exe'
            if (-not (Test-Path -LiteralPath $wsExe)) { $wsExe = 'wscript.exe' }
            $p = Start-Process -FilePath $wsExe -ArgumentList @('//B', '//NoLogo', "`"$vbs`"") -WindowStyle Hidden -PassThru
            [void]$p.WaitForExit(4000)
        }
    } catch { }
}

function Show-SyncBanner([string]$DetailText) {
    try {
        Add-Type -AssemblyName System.Windows.Forms -ErrorAction SilentlyContinue
        Add-Type -AssemblyName System.Drawing -ErrorAction SilentlyContinue
        $f = New-Object System.Windows.Forms.Form
        $f.Text = 'Antigravity 自动汉化同步'
        $f.Size = New-Object System.Drawing.Size(460, 118)
        $f.FormBorderStyle = [System.Windows.Forms.FormBorderStyle]::FixedDialog
        $f.StartPosition = [System.Windows.Forms.FormStartPosition]::CenterScreen
        $f.MaximizeBox = $false
        $f.MinimizeBox = $false
        $f.ControlBox = $false
        $f.TopMost = $true
        $f.BackColor = [System.Drawing.Color]::FromArgb(18, 25, 42)

        $lbl1 = New-Object System.Windows.Forms.Label
        $lbl1.Location = New-Object System.Drawing.Point(22, 20)
        $lbl1.Size = New-Object System.Drawing.Size(416, 28)
        $lbl1.Font = New-Object System.Drawing.Font('Microsoft YaHei UI', 11, [System.Drawing.FontStyle]::Bold)
        $lbl1.ForeColor = [System.Drawing.Color]::FromArgb(241, 245, 249)
        $lbl1.Text = '正在自动同步中文汉化与多账号组件…'
        $f.Controls.Add($lbl1)

        $lbl2 = New-Object System.Windows.Forms.Label
        $lbl2.Location = New-Object System.Drawing.Point(22, 54)
        $lbl2.Size = New-Object System.Drawing.Size(416, 40)
        $lbl2.Font = New-Object System.Drawing.Font('Microsoft YaHei UI', 9)
        $lbl2.ForeColor = [System.Drawing.Color]::FromArgb(148, 163, 184)
        $lbl2.Text = $DetailText
        $f.Controls.Add($lbl2)

        $f.Show()
        [System.Windows.Forms.Application]::DoEvents()
        return $f
    } catch {
        return $null
    }
}

function Close-SyncBanner($BannerForm) {
    if ($null -ne $BannerForm) {
        try {
            $BannerForm.Close()
            $BannerForm.Dispose()
        } catch { }
    }
}

function Stop-AntigravityClean([string]$AppPath) {
    $oldEap = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & taskkill.exe /IM Antigravity.exe /T /F 2>$null | Out-Null
        & taskkill.exe /IM language_server.exe /F 2>$null | Out-Null
    } catch { } finally {
        $ErrorActionPreference = $oldEap
    }
    for ($i = 0; $i -lt 25; $i++) {
        if (-not (Get-MainAntigravityProcess $AppPath)) { break }
        Start-Sleep -Milliseconds 200
    }
}

function Get-LocalizationState([string]$PythonExe, [string]$InstallPy) {
    if (-not $PythonExe -or -not $InstallPy) { return $null }
    try {
        $res = Invoke-PythonClean $PythonExe @($InstallPy, 'status', '--json') 25000
        if ($res.ExitCode -ne 0 -or -not $res.StdOut) { return $null }
        return ($res.StdOut | ConvertFrom-Json)
    } catch {
        Write-Log "status json parse failed: $($_.Exception.Message)"
        return $null
    }
}

function Invoke-SyncLocalization([string]$PythonExe, [string]$InstallPy, [string]$Reason) {
    Write-Log "localization needed: $Reason"
    $mutex = $null
    $hasHandle = $false
    $banner = $null
    try {
        $mutex = New-Object System.Threading.Mutex($false, 'Local\AntigravityProxyLauncherSyncMutex')
        try {
            $hasHandle = $mutex.WaitOne(90000)
        } catch [System.Threading.AbandonedMutexException] {
            $hasHandle = $true
        }
        # 若等待互斥锁期间已被前一次双击完成汉化，直接跳过避免重复打包
        $recheck = Get-LocalizationState $PythonExe $InstallPy
        if ($recheck -and [bool]$recheck.localized -and (-not ($recheck.PSObject.Properties['needsUpdate'] -and [bool]$recheck.needsUpdate)) -and $Reason -ne 'force reinstall') {
            Write-Log 'localization already completed by concurrent instance'
            Invoke-HealShortcuts
            return $true
        }

        $banner = Show-SyncBanner '检测到客户端版本更新或词库变更，正在打包写入（约 8~15 秒），完成后将自动启动…'
        $res = Invoke-PythonClean $PythonExe @($InstallPy, 'install', '--close', '--no-launcher') 150000
        Close-SyncBanner $banner
        $banner = $null

        $combined = ($res.StdOut + "`r`n" + $res.StdErr).Trim()
        Write-Log "install exit=$($res.ExitCode)`r`n$combined"
        Invoke-HealShortcuts
        if ($res.ExitCode -ne 0) {
            Show-Message "汉化未成功（退出码 $($res.ExitCode)），仍将启动 Antigravity。`r`n详细日志：$LogPath"
        }
        return ($res.ExitCode -eq 0)
    } finally {
        Close-SyncBanner $banner
        if ($hasHandle -and $null -ne $mutex) {
            try { $mutex.ReleaseMutex() } catch { }
        }
        if ($null -ne $mutex) {
            try { $mutex.Dispose() } catch { }
        }
    }
}

function Test-AntigravityLoggedIn {
    $userData = Join-Path $env:APPDATA 'Antigravity'
    $credFile = Join-Path $userData 'credential-user-scope'
    if (Test-Path -LiteralPath $credFile -PathType Leaf) {
        try {
            if ((Get-Item -LiteralPath $credFile).Length -gt 0) { return $true }
        } catch { }
    }
    $storageFile = Join-Path $userData 'app_storage.json'
    if (Test-Path -LiteralPath $storageFile -PathType Leaf) {
        try {
            $raw = [System.IO.File]::ReadAllText($storageFile, [System.Text.Encoding]::UTF8)
            $obj = $raw | ConvertFrom-Json
            $prop = $obj.PSObject.Properties['agy.onboarding.lastLoginUsername']
            if ($prop -and $prop.Value -and ([string]$prop.Value).Trim()) {
                return $true
            }
        } catch { }
    }
    return $false
}

function Test-LanguageServerPresent([string]$AppPath) {
    if (-not $AppPath) { return $false }
    $ls = Join-Path (Split-Path -Parent $AppPath) 'resources\bin\language_server.exe'
    return (Test-Path -LiteralPath $ls -PathType Leaf)
}

function Get-SystemProxyEnabled {
    try {
        $inet = Get-ItemProperty -LiteralPath 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings' -ErrorAction Stop
        return ($inet.ProxyEnable -eq 1 -and -not [string]::IsNullOrWhiteSpace([string]$inet.ProxyServer))
    } catch {
        return $false
    }
}

function Notify-WinInetProxyChanged {
    try {
        if (-not ('AgyWinInet' -as [type])) {
            Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class AgyWinInet {
    [DllImport("wininet.dll", SetLastError = true)]
    public static extern bool InternetSetOption(IntPtr hInternet, int dwOption, IntPtr lpBuffer, int dwBufferLength);
}
"@ -ErrorAction Stop
        }
        [void][AgyWinInet]::InternetSetOption([IntPtr]::Zero, 39, [IntPtr]::Zero, 0)
        [void][AgyWinInet]::InternetSetOption([IntPtr]::Zero, 37, [IntPtr]::Zero, 0)
    } catch { }
}

function Enable-TempSystemProxyForLogin($Cfg, [string]$ProxyHostPort) {
    $regPath = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings'
    try {
        $inet = Get-ItemProperty -LiteralPath $regPath -ErrorAction Stop
        if ($null -eq $Cfg.tempSystemProxyBackup) {
            $Cfg.tempSystemProxyBackup = [ordered]@{
                proxyEnable   = if ($null -ne $inet.ProxyEnable) { [int]$inet.ProxyEnable } else { 0 }
                proxyServer   = if ($null -ne $inet.ProxyServer) { [string]$inet.ProxyServer } else { '' }
                proxyOverride = if ($null -ne $inet.ProxyOverride) { [string]$inet.ProxyOverride } else { '' }
            }
            Save-Config $Cfg
        }
        $override = '<local>;localhost;127.*;[::1];10.*;172.16.*;192.168.*'
        Set-ItemProperty -LiteralPath $regPath -Name 'ProxyEnable' -Value 1 -Type DWord
        Set-ItemProperty -LiteralPath $regPath -Name 'ProxyServer' -Value $ProxyHostPort -Type String
        Set-ItemProperty -LiteralPath $regPath -Name 'ProxyOverride' -Value $override -Type String
        Notify-WinInetProxyChanged
        Write-Log "enabled temporary system proxy for first-time Google login: $ProxyHostPort"
        return $true
    } catch {
        Write-Log "failed to enable temp system proxy: $($_.Exception.Message)"
        return $false
    }
}

function Restore-TempSystemProxy($Cfg) {
    if ($null -eq $Cfg.tempSystemProxyBackup) { return $false }
    $regPath = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings'
    try {
        $bak = $Cfg.tempSystemProxyBackup
        Set-ItemProperty -LiteralPath $regPath -Name 'ProxyEnable' -Value ([int]$bak.proxyEnable) -Type DWord
        Set-ItemProperty -LiteralPath $regPath -Name 'ProxyServer' -Value ([string]$bak.proxyServer) -Type String
        if ([string]$bak.proxyOverride) {
            Set-ItemProperty -LiteralPath $regPath -Name 'ProxyOverride' -Value ([string]$bak.proxyOverride) -Type String
        }
        Notify-WinInetProxyChanged
        $Cfg.tempSystemProxyBackup = $null
        Save-Config $Cfg
        Write-Log 'restored original Windows system proxy after successful login'
        return $true
    } catch {
        Write-Log "failed to restore temp system proxy: $($_.Exception.Message)"
        return $false
    }
}

function Test-GoogleReachable([string]$ProxyUrl = '', [int]$TimeoutMs = 2500) {
    try {
        $req = [System.Net.HttpWebRequest]::Create('https://accounts.google.com/generate_204')
        $req.Method = 'HEAD'
        $req.Timeout = $TimeoutMs
        $req.ReadWriteTimeout = $TimeoutMs
        $req.AllowAutoRedirect = $false
        if ($ProxyUrl) {
            if ($ProxyUrl -match '^(?i)socks') {
                # .NET Framework HttpWebRequest 不支持 socks 代理，跳过以免误判
                return $null
            }
            $req.Proxy = New-Object System.Net.WebProxy($ProxyUrl)
        } else {
            $req.Proxy = [System.Net.GlobalProxySelection]::GetEmptyWebProxy()
        }
        $resp = $req.GetResponse()
        try {
            $code = [int]$resp.StatusCode
            return ($code -ge 200 -and $code -lt 400)
        } finally {
            $resp.Close()
        }
    } catch [System.Net.WebException] {
        if ($_.Exception.Response) {
            $code = [int]$_.Exception.Response.StatusCode
            $_.Exception.Response.Close()
            return ($code -ge 200 -and $code -lt 400)
        }
        return $false
    } catch {
        return $false
    }
}

function Ensure-FirstLoginBrowserProxy($Cfg, $ProxyRes) {
    # 仅在首次未登录 + 命中本地 HTTP 代理 + 系统代理未开启 + 非 TUN 时触发浏览器登录护航
    if ($ProxyRes.mode -ne 'proxy' -or -not $ProxyRes.httpUrl) { return }
    if ($ProxyRes.source -eq 'system-proxy' -or $ProxyRes.source -eq 'system-pac') { return }
    if (Get-SystemProxyEnabled) { return }
    if (Find-ActiveTunAdapter) { return }

    # 若直连就能打开 accounts.google.com（如软路由透明代理），无需干预
    if ((Test-GoogleReachable '' 1500) -eq $true) { return }

    $parsed = Parse-ProxyUri $ProxyRes.httpUrl
    if (-not $parsed) { return }
    $hostPort = if ($parsed.Host -match ':') { "[$($parsed.Host)]:$($parsed.Port)" } else { "$($parsed.Host):$($parsed.Port)" }

    $enableIt = Show-YesNo (
        "检测到这是首次登录 Antigravity，且当前未开启 Windows 系统代理。`r`n`r`n" +
        "Antigravity 登录时会调用系统默认浏览器打开 Google 登录页（accounts.google.com）；" +
        "如果浏览器未走代理，登录页会超时打不开。`r`n`r`n" +
        "是否临时开启系统代理（$hostPort，自动放行 localhost 回调）以协助完成 Google 登录？`r`n" +
        "• 点击【是】：临时开启系统代理并启动登录（登录成功后下次启动会自动恢复原设置）`r`n" +
        "• 点击【否】：不改系统代理，直接启动（适用于浏览器已配代理插件或手动切代理）"
    ) 'Antigravity 首次登录护航'

    if ($enableIt) {
        [void](Enable-TempSystemProxyForLogin $Cfg $hostPort)
    }
}

function Start-AntigravityWithProxy([string]$AppPath, $ProxyRes, $Cfg, [string[]]$ExtraPassThru = @()) {
    Remove-Item Env:ELECTRON_RUN_AS_NODE -ErrorAction SilentlyContinue
    $bypass = if ($Cfg.proxyBypass) { [string]$Cfg.proxyBypass } else { 'localhost;127.0.0.1;[::1];<local>' }
    $noProxy = 'localhost,127.0.0.1,::1'

    $argList = New-Object System.Collections.Generic.List[string]
    if ($ProxyRes.mode -eq 'proxy' -and $ProxyRes.primaryUrl) {
        if ($ProxyRes.httpUrl) {
            $env:HTTP_PROXY = $ProxyRes.httpUrl
            $env:HTTPS_PROXY = $ProxyRes.httpUrl
            $env:http_proxy = $ProxyRes.httpUrl
            $env:https_proxy = $ProxyRes.httpUrl
            $allUrl = if ($ProxyRes.socksUrl) { $ProxyRes.socksUrl } else { $ProxyRes.httpUrl }
            $env:ALL_PROXY = $allUrl
            $env:all_proxy = $allUrl
        } else {
            Remove-Item Env:HTTP_PROXY, Env:HTTPS_PROXY, Env:http_proxy, Env:https_proxy -ErrorAction SilentlyContinue
            $env:ALL_PROXY = $ProxyRes.socksUrl
            $env:all_proxy = $ProxyRes.socksUrl
        }
        $env:NO_PROXY = $noProxy
        $env:no_proxy = $noProxy
        $argList.Add("--proxy-server=$($ProxyRes.primaryUrl)")
        $argList.Add("--proxy-bypass-list=$bypass")
    } else {
        Remove-Item Env:HTTP_PROXY, Env:HTTPS_PROXY, Env:ALL_PROXY, Env:http_proxy, Env:https_proxy, Env:all_proxy -ErrorAction SilentlyContinue
    }

    if ($Cfg.extraArgs) {
        foreach ($a in $Cfg.extraArgs) {
            if ($a) { $argList.Add([string]$a) }
        }
    } else {
        $argList.Add('--remote-debugging-port=0')
    }

    if ($ExtraPassThru) {
        foreach ($a in $ExtraPassThru) {
            if ($null -ne $a -and $a -ne '') { $argList.Add([string]$a) }
        }
    }

    Start-Process -FilePath $AppPath -WorkingDirectory (Split-Path -Parent $AppPath) -ArgumentList $argList.ToArray()
    Write-Log ("Antigravity started: mode={0} source={1} proxy={2}" -f $ProxyRes.mode, $ProxyRes.source, $ProxyRes.primaryUrl)
}

# ================================ 主流程 ================================
try {
    $cfg = Load-Config
    $appPath = Resolve-AppPath $cfg
    $installPy = Resolve-InstallPy $cfg
    $python = Resolve-Python $cfg

    if ($RepairShortcuts) {
        Invoke-HealShortcuts
        exit 0
    }

    # 官方应用内自动更新接力模式：由旧版退出前自动唤起，等待 NSIS 安装完成后修复快捷方式并重打汉化
    if ($PostUpdateWatch) {
        Write-Log "post-update watcher started (parentPid=$ParentPid)"
        if ($ParentPid -gt 0) {
            for ($i = 0; $i -lt 90; $i++) {
                if (-not (Get-Process -Id $ParentPid -ErrorAction SilentlyContinue)) { break }
                Start-Sleep -Milliseconds 500
            }
        }
        $updaterDir = Join-Path $env:LOCALAPPDATA 'antigravity-updater'
        $updatedDetected = $false
        for ($i = 0; $i -lt 180; $i++) {
            Start-Sleep -Seconds 1
            # 等待 NSIS 安装程序退出
            $nsisBusy = $false
            try {
                $procs = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
                    Where-Object { $_.ExecutablePath -and ($_.ExecutablePath -like "$updaterDir*") }
                if ($procs) { $nsisBusy = $true }
            } catch { }
            if ($nsisBusy) { continue }

            $appPath = Resolve-AppPath $cfg
            if (-not $appPath -or -not (Test-Path -LiteralPath $appPath -PathType Leaf)) { continue }
            $st = Get-LocalizationState $python $installPy
            if ($st -and (-not [bool]$st.localized)) {
                $updatedDetected = $true
                break
            }
        }
        Invoke-HealShortcuts
        if (-not $updatedDetected) {
            Write-Log 'post-update watcher finished: no unlocalized update detected'
            exit 0
        }
        # 给 NSIS --force-run 拉起的新英文进程留出 2 秒启动窗口后统一关闭并汉化重启
        Start-Sleep -Seconds 2
        Stop-AntigravityClean $appPath
        if ($python -and $installPy) {
            [void](Invoke-SyncLocalization $python $installPy 'post official in-app update')
        }
        $proxyAfterUpdate = Resolve-Proxy $cfg ''
        if ($proxyAfterUpdate.mode -ne 'proxy' -and $proxyAfterUpdate.mode -ne 'direct') {
            $proxyAfterUpdate = Build-ProxyResult -Mode 'direct' -Source 'post-update:fallback' -Detail 'auto fallback'
        }
        Start-AntigravityWithProxy $appPath $proxyAfterUpdate $cfg @()
        exit 0
    }

    # 常规启动时顺手自愈一次被覆盖的快捷方式（<30ms）
    Invoke-HealShortcuts

    # 仅配置模式（例如双击「配置代理.bat」）
    if ($Configure) {
        $probeNow = Resolve-Proxy $cfg $Proxy
        $curDesc = if ($probeNow.mode -eq 'proxy') {
            "当前配置模式：$($cfg.proxyMode)`r`n实时探测结果：已检测到代理 $($probeNow.primaryUrl)（来源：$($probeNow.source)）`r`n一般保持「自动探测」即可无缝兼容各类代理软件。"
        } elseif ($probeNow.mode -eq 'direct') {
            "当前配置模式：$($cfg.proxyMode)`r`n实时探测结果：直连 / TUN 模式（来源：$($probeNow.source)）"
        } else {
            "当前配置模式：$($cfg.proxyMode)`r`n实时探测结果：未检测到可用代理（$($probeNow.detail)）。`r`n你可以开启代理软件后选自动探测，或在下方填入固定代理地址。"
        }

        $choice = Show-ProxyDialog $cfg $curDesc $true
        if ($choice.Action -eq 'auto') {
            $cfg.proxyMode = 'auto'
            $cfg.proxyUrl = ''
            Save-Config $cfg
            $re = Resolve-Proxy $cfg ''
            $msg = if ($re.mode -eq 'proxy') { "已恢复自动探测，当前命中：$($re.primaryUrl)（$($re.source)）" }
                   elseif ($re.mode -eq 'direct') { "已恢复自动探测，当前命中直连/TUN（$($re.source)）" }
                   else { '已恢复自动探测（启动时将自动检测你正在运行的代理软件）。' }
            Show-Message $msg 'Antigravity 代理配置'
        } elseif ($choice.Action -eq 'manual') {
            $parsed = Parse-ProxyUri $choice.Proxy
            if (-not $parsed -or $parsed.Scheme -eq 'direct') {
                Show-Message "代理地址格式无效：$($choice.Proxy)`r`n示例：127.0.0.1:7897 或 socks5://127.0.0.1:10808" 'Antigravity 代理配置'
                exit 1
            }
            $cfg.proxyMode = 'manual'
            $cfg.proxyUrl = $parsed.Url
            Save-Config $cfg
            $test = Resolve-FromParsedUri $parsed 'config:manual' $true
            $stateTxt = if ($test) { "连通性测试通过（$($test.primaryUrl)）" } else { "注意：当前未能连上 $($parsed.Url)，请确认代理软件已启动" }
            Show-Message "已保存固定代理：$($parsed.Url)`r`n$stateTxt" 'Antigravity 代理配置'
        } elseif ($choice.Action -eq 'direct') {
            $cfg.proxyMode = 'direct'
            $cfg.proxyUrl = ''
            Save-Config $cfg
            Show-Message '已切换为直连 / TUN 模式（双击 Antigravity 将不附加代理参数，仍自动保持中文汉化）。' 'Antigravity 代理配置'
        }
        exit 0
    }

    # 仅探测模式（供 CLI / 测试调用，输出 JSON）
    if ($ProbeOnly) {
        $proxyRes = Resolve-Proxy $cfg $Proxy
        $locState = Get-LocalizationState $python $installPy
        $mainProc = if ($appPath) { Get-MainAntigravityProcess $appPath } else { $null }
        $report = [ordered]@{
            appPath               = if ($appPath) { $appPath } else { '' }
            installPy             = if ($installPy) { $installPy } else { '' }
            python                = if ($python) { $python } else { '' }
            configPath            = $ConfigPath
            proxyMode             = $cfg.proxyMode
            proxy                 = $proxyRes
            loggedIn              = Test-AntigravityLoggedIn
            languageServerOk      = Test-LanguageServerPresent $appPath
            systemProxyEnabled    = Get-SystemProxyEnabled
            tempSystemProxyActive = ($null -ne $cfg.tempSystemProxyBackup)
            runningPid            = if ($mainProc) { [int]$mainProc.ProcessId } else { 0 }
            runningArgs           = if ($mainProc) { [string]$mainProc.CommandLine } else { '' }
            localization          = $locState
        }
        Write-Output ($report | ConvertTo-Json -Depth 6)
        exit 0
    }

    if (-not $appPath) {
        throw "未找到 Antigravity 安装目录（请先安装 Google Antigravity 桌面版）。"
    }

    # 检查登录状态：如果上次为首次登录临时开了系统代理，现已登录成功则自动无损还原
    $isLoggedIn = Test-AntigravityLoggedIn
    if ($isLoggedIn -and $null -ne $cfg.tempSystemProxyBackup) {
        [void](Restore-TempSystemProxy $cfg)
    }

    # 检测是否由 antigravity:// OAuth 深链回调触发（走零延迟快速通道，绝不阻塞登录回调）
    $isDeepLink = $false
    if ($PassThruArgs) {
        foreach ($a in $PassThruArgs) {
            if ($a -match '^(?i)antigravity://') { $isDeepLink = $true; break }
        }
    }
    if ($isDeepLink) {
        $existingForDeepLink = Get-MainAntigravityProcess $appPath
        if ($existingForDeepLink) {
            Write-Log 'deep-link callback forwarded immediately to running instance'
            Start-Process -FilePath $appPath -WorkingDirectory (Split-Path -Parent $appPath) -ArgumentList $PassThruArgs
            exit 0
        }
    }

    # --- 1. 多代理自动探测 + 交互兜底 ---
    $proxyRes = $null
    while ($true) {
        $proxyRes = Resolve-Proxy $cfg $Proxy
        if ($proxyRes.mode -eq 'proxy' -or $proxyRes.mode -eq 'direct') {
            break
        }
        $reason = if ($proxyRes.mode -eq 'failed') {
            "$($proxyRes.detail)。`r`n请启动对应代理软件后点击【重新自动探测】，或修改下方地址 / 切换直连。"
        } else {
            "未检测到正在运行的代理（已扫描 Windows 系统代理、Clash / v2rayN / NekoBox / Sing-box / Hiddify / Shadowsocks 等常见端口及 TUN 网卡）。`r`n请先开启代理软件再点【重新自动探测】，或直接输入自定义端口。"
        }
        $choice = Show-ProxyDialog $cfg $reason $false
        if ($choice.Action -eq 'cancel') {
            Write-Log 'user cancelled at proxy dialog'
            exit 0
        }
        if ($choice.Action -eq 'auto') {
            if ($cfg.proxyMode -ne 'auto') {
                $cfg.proxyMode = 'auto'
                $cfg.proxyUrl = ''
                Save-Config $cfg
            }
            $Proxy = ''
            continue
        }
        if ($choice.Action -eq 'direct') {
            if ($choice.Remember) {
                $cfg.proxyMode = 'direct'
                $cfg.proxyUrl = ''
                Save-Config $cfg
            }
            $proxyRes = Build-ProxyResult -Mode 'direct' -Source 'dialog:direct' -Detail '用户选择直连/TUN'
            break
        }
        if ($choice.Action -eq 'manual') {
            $parsed = Parse-ProxyUri $choice.Proxy
            if (-not $parsed) {
                Show-Message "代理地址格式无效：$($choice.Proxy)`r`n示例：127.0.0.1:7897 或 socks5://127.0.0.1:10808"
                continue
            }
            $tested = Resolve-FromParsedUri $parsed 'dialog:manual' $true
            if (-not $tested) {
                $forceUse = Show-YesNo "未能连接到 $($parsed.Url)，仍要按此代理启动吗？"
                if (-not $forceUse) { continue }
                if ($parsed.Scheme -like 'socks*') {
                    $tested = Build-ProxyResult -Mode 'proxy' -Source 'dialog:manual-forced' -SocksUrl $parsed.Url -PrimaryUrl $parsed.Url -Detail 'forced'
                } else {
                    $tested = Build-ProxyResult -Mode 'proxy' -Source 'dialog:manual-forced' -HttpUrl $parsed.Url -PrimaryUrl $parsed.Url -Detail 'forced'
                }
            }
            if ($choice.Remember) {
                $cfg.proxyMode = 'manual'
                $cfg.proxyUrl = $tested.primaryUrl
                Save-Config $cfg
            }
            $proxyRes = $tested
            break
        }
    }

    if ($proxyRes.mode -eq 'proxy' -and $proxyRes.primaryUrl -and $cfg.proxyMode -eq 'auto' -and $cfg.lastWorkingProxy -ne $proxyRes.primaryUrl) {
        $cfg.lastWorkingProxy = $proxyRes.primaryUrl
        Save-Config $cfg
    }
    Write-Log ("proxy resolved: mode={0} source={1} primary={2} detail={3}" -f $proxyRes.mode, $proxyRes.source, $proxyRes.primaryUrl, $proxyRes.detail)

    # --- 2. 检查汉化状态（深链 OAuth 回调时优先保证秒开不阻塞） ---
    $needLoc = $false
    $locReason = ''
    $force = ($ForceLocalize -or ($env:AGY_ZH_FORCE -eq '1'))
    $autoLoc = ($null -eq $cfg.autoLocalize -or [bool]$cfg.autoLocalize)

    if (-not $isDeepLink -and -not $SkipLocalize -and $autoLoc -and $installPy -and $python) {
        $state = Get-LocalizationState $python $installPy
        if ($state) {
            Write-Log ("status: app={0} localized={1} needsUpdate={2} dict={3}" -f $state.appVersion, $state.localized, $state.needsUpdate, $state.dictEntries)
            if ($force) {
                $needLoc = $true
                $locReason = 'force reinstall'
            } elseif (-not $state.localized) {
                $needLoc = $true
                $locReason = 'not localized yet (official update?)'
            } elseif ($state.PSObject.Properties['needsUpdate'] -and [bool]$state.needsUpdate) {
                $needLoc = $true
                $locReason = 'dictionary/patch fingerprint changed'
            }
        }
    } elseif (-not $isDeepLink -and -not $SkipLocalize -and $autoLoc) {
        Write-Log ("skip localization: installPy='{0}' python='{1}'" -f $installPy, $python)
    }

    # --- 3. 检查是否已在运行 ---
    $mainProc = Get-MainAntigravityProcess $appPath
    if ($mainProc) {
        $cmdLine = [string]$mainProc.CommandLine
        $needProxyRestart = ($proxyRes.mode -eq 'proxy' -and $proxyRes.primaryUrl -and ($cmdLine -notmatch '--proxy-server='))

        if (-not $needLoc -and -not $needProxyRestart) {
            Write-Log "Antigravity already running (pid=$($mainProc.ProcessId)), bringing window to front"
            if ($PassThruArgs -and $PassThruArgs.Count -gt 0) {
                Start-Process -FilePath $appPath -WorkingDirectory (Split-Path -Parent $appPath) -ArgumentList $PassThruArgs
            } else {
                Start-Process -FilePath $appPath -WorkingDirectory (Split-Path -Parent $appPath)
            }
            exit 0
        }

        $whyParts = New-Object System.Collections.Generic.List[string]
        if ($needLoc) { $whyParts.Add('同步最新中文汉化') }
        if ($needProxyRestart) { $whyParts.Add("启用代理 ($($proxyRes.primaryUrl))") }
        $whyText = $whyParts -join '并'

        $restartNow = Show-YesNo "Antigravity 正在运行，需要重启以$whyText。`r`n`r`n点击【是】：关闭当前实例并自动完成同步后重启`r`n点击【否】：保持现状并直接打开当前窗口"
        if (-not $restartNow) {
            Write-Log 'user chose to keep running instance'
            if ($PassThruArgs -and $PassThruArgs.Count -gt 0) {
                Start-Process -FilePath $appPath -WorkingDirectory (Split-Path -Parent $appPath) -ArgumentList $PassThruArgs
            } else {
                Start-Process -FilePath $appPath -WorkingDirectory (Split-Path -Parent $appPath)
            }
            exit 0
        }

        Write-Log "closing existing Antigravity to apply changes ($whyText)"
        Stop-AntigravityClean $appPath
        Start-Sleep -Milliseconds 400
    }

    # --- 4. 首次登录浏览器代理护航（仅在刚下载未登录且未开系统代理/TUN 时询问） ---
    if (-not $isLoggedIn -and -not $isDeepLink) {
        Write-Log 'first-time login state detected, verifying browser proxy readiness'
        Ensure-FirstLoginBrowserProxy $cfg $proxyRes
    }

    # --- 5. 执行汉化同步（如需要） ---
    if ($needLoc -and $python -and $installPy) {
        [void](Invoke-SyncLocalization $python $installPy $locReason)
    }

    # --- 6. 带代理启动 Antigravity ---
    Start-AntigravityWithProxy $appPath $proxyRes $cfg $PassThruArgs
} catch {
    Write-Log "ERROR: $($_.Exception.Message)"
    Show-Message $_.Exception.Message
    exit 1
}
