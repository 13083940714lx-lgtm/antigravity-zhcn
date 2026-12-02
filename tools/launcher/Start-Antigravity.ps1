# Antigravity 代理启动 + 自动汉化
# 双击桌面「Antigravity（代理启动）」时执行：
#   1) 检查 v2rayN 本地代理
#   2) 检查汉化状态，官方升级后自动重新打补丁（幂等）
#   3) 带代理启动 Antigravity
# 日志：%LOCALAPPDATA%\AntigravityProxyLauncher\launcher.log
# 强制重装汉化：set AGY_ZH_FORCE=1

$ErrorActionPreference = 'Stop'

$AppPath    = Join-Path $env:LOCALAPPDATA 'Programs\antigravity\Antigravity.exe'
$ProjectDir = 'D:\agent-project\dsh-project\test-4\agy-zh'
$InstallPy  = Join-Path $ProjectDir 'install.py'
$ProxyHost  = '127.0.0.1'
$ProxyPort  = 10808
$LogDir     = Join-Path $env:LOCALAPPDATA 'AntigravityProxyLauncher'
$LogPath    = Join-Path $LogDir 'launcher.log'

New-Item -ItemType Directory -Path $LogDir -Force | Out-Null

function Write-Log([string]$Message) {
    $line = ('[{0}] {1}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Message)
    try { Add-Content -LiteralPath $LogPath -Value $line -Encoding UTF8 } catch { }
}

function Show-Message([string]$Message) {
    try {
        Add-Type -AssemblyName PresentationFramework
        [System.Windows.MessageBox]::Show($Message, 'Antigravity 启动器') | Out-Null
    } catch { }
}

function Show-Transient([string]$Message, [int]$Seconds = 3) {
    # 自动消失的轻提示，不阻塞后续流程
    try {
        $ws = New-Object -ComObject WScript.Shell
        $ws.Popup($Message, $Seconds, 'Antigravity 启动器', 64) | Out-Null
    } catch { }
}

function Resolve-Python {
    foreach ($name in @('python', 'py')) {
        $cmd = Get-Command $name -ErrorAction SilentlyContinue
        if ($cmd) { return $cmd.Source }
    }
    $runtime = Join-Path $env:USERPROFILE '.dsh\dsh-runtimes'
    if (Test-Path -LiteralPath $runtime) {
        $exe = Get-ChildItem -LiteralPath $runtime -Recurse -Filter 'python.exe' -ErrorAction SilentlyContinue |
            Select-Object -First 1
        if ($exe) { return $exe.FullName }
    }
    return $null
}

try {
    if (-not (Test-Path -LiteralPath $AppPath)) {
        throw "Antigravity is not installed at the expected location: $AppPath"
    }

    # --- 1. 代理探测 ---
    $probe = New-Object System.Net.Sockets.TcpClient
    try {
        $connection = $probe.ConnectAsync($ProxyHost, $ProxyPort)
        if (-not $connection.Wait(3000) -or -not $probe.Connected) {
            throw '请先启动 v2rayN（本地代理需监听 127.0.0.1:10808）。'
        }
    } finally {
        $probe.Dispose()
    }
    Write-Log 'proxy 10808 OK'

    # --- 2. 已在运行则提示退出（无法继承新代理，也无法安全改文件）---
    $running = Get-Process -Name Antigravity -ErrorAction SilentlyContinue |
        Where-Object { $_.Path -eq $AppPath } | Select-Object -First 1
    if ($running) {
        Write-Log 'Antigravity already running, activating window'
        try {
            $ws = New-Object -ComObject WScript.Shell
            [void]$ws.AppActivate([int]$running.Id)
        } catch { }
        Show-Transient 'Antigravity 已在运行。如需同步汉化，请先完全退出（含托盘）再双击本快捷方式。' 3
        exit 0
    }

    # --- 3. 汉化同步 ---
    if (Test-Path -LiteralPath $InstallPy) {
        $python = Resolve-Python
        if (-not $python) {
            Write-Log 'python not found, skip localization'
            Show-Message '未找到 Python，已跳过汉化，直接启动 Antigravity。'
        } else {
            $env:PYTHONIOENCODING = 'utf-8'
            $env:PYTHONUTF8 = '1'
            $raw = & $python $InstallPy status --json 2>$null | Out-String
            $state = $null
            try { $state = $raw | ConvertFrom-Json } catch { Write-Log "status json parse failed: $raw" }

            if ($state) {
                Write-Log ("status: app={0} localized={1} dict={2}" -f $state.appVersion, $state.localized, $state.dictEntries)
                $force = ($env:AGY_ZH_FORCE -eq '1')
                if (-not $state.localized -or $force) {
                    $reason = if ($force) { 'force reinstall' } else { 'not localized yet (official update?)' }
                    Write-Log "localization needed: $reason"
                    Show-Transient '正在同步汉化 Antigravity，请稍候（约 30-60 秒）…' 3
                    $out = & $python $InstallPy install --close 2>&1 | Out-String
                    $code = $LASTEXITCODE
                    Write-Log "install exit=$code`r`n$out"
                    if ($code -ne 0) {
                        Show-Message "汉化未成功（退出码 $code），已按原样启动 Antigravity。`r`n日志：$LogPath"
                    }
                } else {
                    Write-Log 'already localized, skip install'
                }
            }
        }
    } else {
        Write-Log "install.py not found: $InstallPy"
    }

    # --- 4. 带代理启动 ---
    $env:HTTP_PROXY = "http://${ProxyHost}:$ProxyPort"
    $env:HTTPS_PROXY = $env:HTTP_PROXY
    $env:ALL_PROXY = $env:HTTP_PROXY
    $env:NO_PROXY = 'localhost,127.0.0.1,::1'
    Remove-Item Env:ELECTRON_RUN_AS_NODE -ErrorAction SilentlyContinue

    Start-Process -FilePath $AppPath -WorkingDirectory (Split-Path -Parent $AppPath) `
        -ArgumentList "--proxy-server=http://${ProxyHost}:$ProxyPort", '--proxy-bypass-list=localhost;127.0.0.1;[::1]', '--remote-debugging-port=0'
    Write-Log 'Antigravity started with proxy'
} catch {
    Write-Log "ERROR: $($_.Exception.Message)"
    Show-Message $_.Exception.Message
    exit 1
}
