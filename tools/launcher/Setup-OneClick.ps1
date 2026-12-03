# Antigravity 零依赖一键安装向导 + 工具箱（Windows）
# 特性：
#   1) 无需手动安装 Python：本机无 Python 3.8+ 时自动静默下载官方免安装便携版 Python（约 10.6 MB，不污染 PATH）
#   2) 自动检查 Antigravity 安装与语言服务器完整性
#   3) 一键完成：中文汉化 + 自包含多代理启动器部署 + 桌面/开始菜单图标接管
#   4) 安装完成后 3 秒自动通过多代理启动器拉起 Antigravity，全程只需双击一次鼠标
#   5) 附带 -Toolbox 菜单：图形配置代理 / 6 项登录诊断 / 查看状态 / 强制重汉化 / 一键还原英文

param(
    [switch]$NoLaunch,
    [switch]$Toolbox,
    [switch]$Restore,
    [switch]$Doctor
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONUTF8 = '1'

$ProjectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
$InstallPy   = Join-Path $ProjectRoot 'install.py'
$LauncherDir = Join-Path $env:LOCALAPPDATA 'AntigravityProxyLauncher'
$PortableDir = Join-Path $LauncherDir 'python'
$PortablePy  = Join-Path $PortableDir 'python.exe'
$DeployedPs1 = Join-Path $LauncherDir 'Start-Antigravity.ps1'
$LocalPs1    = Join-Path $PSScriptRoot 'Start-Antigravity.ps1'

function Write-Banner([string]$Title) {
    Write-Host ''
    Write-Host '============================================================' -ForegroundColor Cyan
    Write-Host "  $Title" -ForegroundColor White
    Write-Host '============================================================' -ForegroundColor Cyan
    Write-Host ''
}

function Find-AntigravityExe {
    $candidates = @(
        (Join-Path $env:LOCALAPPDATA 'Programs\antigravity\Antigravity.exe'),
        (Join-Path $env:ProgramFiles 'Antigravity\Antigravity.exe')
    )
    $guid = '121a0be4-63bd-531e-acf8-fc3924c7e984'
    foreach ($rk in @(
        "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\$guid",
        "HKCU:\Software\$guid",
        "HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\$guid",
        "HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\$guid"
    )) {
        try {
            $item = Get-ItemProperty -LiteralPath $rk -ErrorAction SilentlyContinue
            if ($item -and $item.InstallLocation) {
                $loc = ([string]$item.InstallLocation).Trim().Trim('"')
                if ($loc) { $candidates += (Join-Path $loc 'Antigravity.exe') }
            }
        } catch { }
    }
    foreach ($p in $candidates) {
        if ($p -and (Test-Path -LiteralPath $p -PathType Leaf)) { return $p }
    }
    return $null
}

function Test-UsablePython([string]$ExePath, [string[]]$PrefixArgs = @()) {
    if (-not $ExePath -or -not (Test-Path -LiteralPath $ExePath -PathType Leaf)) { return $false }
    if ($ExePath -match '\\Microsoft\\WindowsApps\\') { return $false }
    try {
        $ver = & $ExePath @PrefixArgs -c "import sys; print(f'{sys.version_info[0]}.{sys.version_info[1]}')" 2>$null
        if ($LASTEXITCODE -ne 0 -or -not $ver) { return $false }
        if ($ver.Trim() -match '^(\d+)\.(\d+)$') {
            $maj = [int]$Matches[1]; $min = [int]$Matches[2]
            return ($maj -gt 3 -or ($maj -eq 3 -and $min -ge 8))
        }
    } catch { }
    return $false
}

function Find-ExistingPython {
    if (Test-UsablePython $PortablePy) {
        return [pscustomobject]@{ Exe = $PortablePy; Args = @(); Source = '内置便携 Python' }
    }
    foreach ($name in @('python', 'python3')) {
        $cmds = Get-Command $name -All -ErrorAction SilentlyContinue
        foreach ($cmd in $cmds) {
            if (Test-UsablePython $cmd.Source) {
                return [pscustomobject]@{ Exe = $cmd.Source; Args = @(); Source = '系统 Python' }
            }
        }
    }
    $pyCmd = Get-Command 'py' -ErrorAction SilentlyContinue
    if ($pyCmd -and (Test-UsablePython $pyCmd.Source @('-3'))) {
        return [pscustomobject]@{ Exe = $pyCmd.Source; Args = @('-3'); Source = 'Python Launcher (py -3)' }
    }
    foreach ($pattern in @(
        (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python3*\python.exe'),
        (Join-Path $env:LOCALAPPDATA 'Python\pythoncore-*\python.exe'),
        'C:\Python3*\python.exe',
        (Join-Path $env:USERPROFILE '.dsh\dsh-runtimes\*\*\python.exe')
    )) {
        $hit = Get-ChildItem -Path $pattern -ErrorAction SilentlyContinue |
            Sort-Object FullName -Descending | Select-Object -First 1
        if ($hit -and (Test-UsablePython $hit.FullName)) {
            return [pscustomobject]@{ Exe = $hit.FullName; Args = @(); Source = '本机 Python' }
        }
    }
    return $null
}

function Ensure-Python {
    $found = Find-ExistingPython
    if ($found) {
        Write-Host "  ✓ 已检测到 $($found.Source): $($found.Exe)" -ForegroundColor Green
        return $found
    }

    Write-Host '  • 本机未安装 Python，正在自动下载官方免安装便携版 Python 3.12（约 10.6 MB）…' -ForegroundColor Yellow
    Write-Host '    （无需手动安装、不修改系统环境变量、不需要管理员权限）' -ForegroundColor DarkGray

    New-Item -ItemType Directory -Path $LauncherDir -Force | Out-Null
    $tmpZip = Join-Path ([System.IO.Path]::GetTempPath()) ("agy-python-3.12.10-" + [guid]::NewGuid().ToString('N').Substring(0, 8) + '.zip')
    $urls = @(
        'https://mirrors.huaweicloud.com/python/3.12.10/python-3.12.10-embed-amd64.zip',
        'https://registry.npmmirror.com/-/binary/python/3.12.10/python-3.12.10-embed-amd64.zip',
        'https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip'
    )

    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    } catch { }

    $downloaded = $false
    foreach ($u in $urls) {
        try {
            Write-Host "    正在下载: $u" -ForegroundColor DarkGray
            $ProgressPreference = 'SilentlyContinue'
            Invoke-WebRequest -Uri $u -OutFile $tmpZip -UseBasicParsing -TimeoutSec 45
            if ((Test-Path -LiteralPath $tmpZip) -and ((Get-Item -LiteralPath $tmpZip).Length -gt 8000000)) {
                $downloaded = $true
                break
            }
        } catch {
            Write-Host "    该线路不可达，自动切换备用镜像…" -ForegroundColor DarkYellow
        }
    }

    # 若直连全部受限，尝试借用本机已探测到的 HTTP 代理从 python.org 拉取
    if (-not $downloaded) {
        try {
            $ps1Probe = Get-ActiveLauncherPs1
            $pr = & (Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe') -NoProfile -ExecutionPolicy Bypass -File $ps1Probe -ProbeOnly 2>$null | Out-String
            if ($pr) {
                $po = $pr | ConvertFrom-Json
                if ($po.proxy -and $po.proxy.httpUrl) {
                    Write-Host "    尝试经由本机代理 ($($po.proxy.httpUrl)) 下载官方便携 Python…" -ForegroundColor DarkGray
                    $ProgressPreference = 'SilentlyContinue'
                    Invoke-WebRequest -Uri 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip' -Proxy $po.proxy.httpUrl -OutFile $tmpZip -UseBasicParsing -TimeoutSec 60
                    if ((Test-Path -LiteralPath $tmpZip) -and ((Get-Item -LiteralPath $tmpZip).Length -gt 8000000)) {
                        $downloaded = $true
                    }
                }
            }
        } catch { }
    }

    if (-not $downloaded) {
        throw "自动下载便携版 Python 失败（请检查网络连接或开启代理后重试，也可手动从 https://www.python.org/downloads/ 安装 Python 3.8+）。"
    }

    try {
        $stageDir = Join-Path $LauncherDir 'python_stage'
        if (Test-Path -LiteralPath $stageDir) { Remove-Item -LiteralPath $stageDir -Recurse -Force }
        New-Item -ItemType Directory -Path $stageDir -Force | Out-Null
        Expand-Archive -LiteralPath $tmpZip -DestinationPath $stageDir -Force

        # 确保 embeddable Python 允许导入脚本所在目录模块
        $pth = Get-ChildItem -LiteralPath $stageDir -Filter 'python*._pth' | Select-Object -First 1
        if ($pth) {
            $pthText = [System.IO.File]::ReadAllText($pth.FullName, [System.Text.Encoding]::UTF8)
            if ($pthText -notmatch '(?m)^\.$') {
                [System.IO.File]::AppendAllText($pth.FullName, "`r`n.`r`n", [System.Text.UTF8Encoding]::new($false))
            }
        }

        if (Test-Path -LiteralPath $PortableDir) { Remove-Item -LiteralPath $PortableDir -Recurse -Force }
        Move-Item -LiteralPath $stageDir -Destination $PortableDir
    } finally {
        if (Test-Path -LiteralPath $tmpZip) { Remove-Item -LiteralPath $tmpZip -Force -ErrorAction SilentlyContinue }
    }

    if (-not (Test-UsablePython $PortablePy)) {
        throw "便携版 Python 解压校验失败，请重试或手动安装 Python 3.8+。"
    }
    Write-Host "  ✓ 便携版 Python 准备就绪: $PortablePy" -ForegroundColor Green
    return [pscustomobject]@{ Exe = $PortablePy; Args = @(); Source = '内置便携 Python' }
}

function Get-ActiveLauncherPs1 {
    if (Test-Path -LiteralPath $DeployedPs1 -PathType Leaf) { return $DeployedPs1 }
    return $LocalPs1
}

function Invoke-OneClickInstall {
    Write-Banner 'Antigravity 一键安装并启动（多代理 + 自动汉化 + 多账号切换）'

    # [1/4] 检查 Antigravity
    Write-Host '[1/4] 检查 Google Antigravity 客户端…' -ForegroundColor Cyan
    $appExe = Find-AntigravityExe
    if (-not $appExe) {
        Write-Host '  ✗ 尚未检测到 Google Antigravity 桌面版。' -ForegroundColor Red
        Write-Host '    请先下载安装官方 Antigravity，安装完成后再重新双击本脚本即可。' -ForegroundColor Yellow
        $ans = Read-Host '    是否立即在浏览器打开官方下载页？[Y/n]（回车打开）'
        if ($ans -inotmatch '^n') {
            Start-Process 'https://antigravity.google/download'
        }
        return 2
    }
    Write-Host "  ✓ 已找到客户端: $appExe" -ForegroundColor Green
    $lsExe = Join-Path (Split-Path -Parent $appExe) 'resources\bin\language_server.exe'
    if (-not (Test-Path -LiteralPath $lsExe -PathType Leaf)) {
        Write-Host "  ! 提示：未检测到 $lsExe（可能被杀软隔离），安装后如启动报错请将其移出隔离区并加白名单。" -ForegroundColor Yellow
    }

    # [2/4] 自动准备 Python 运行环境
    Write-Host ''
    Write-Host '[2/4] 准备运行环境（无 Python 时自动配置免安装版）…' -ForegroundColor Cyan
    $py = Ensure-Python

    # [3/4] 一键汉化 + 启用多账号切换 + 部署自包含多代理启动器 + 接管桌面图标
    Write-Host ''
    Write-Host '[3/4] 正在汉化界面、启用左侧边栏多账号切换并部署多代理启动器…' -ForegroundColor Cyan
    & $py.Exe @($py.Args) $InstallPy install --close
    if ($LASTEXITCODE -ne 0) {
        throw "安装过程返回错误码 $LASTEXITCODE，请查看上方提示。"
    }

    # [4/4] 代理就绪概览 + 自动拉起 Antigravity
    Write-Host ''
    Write-Host '[4/4] 全部就绪，准备启动 Antigravity…' -ForegroundColor Cyan
    $ps1 = Get-ActiveLauncherPs1
    try {
        $probeRaw = & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $ps1 -ProbeOnly 2>$null | Out-String
        if ($probeRaw) {
            $probeObj = $probeRaw | ConvertFrom-Json
            $px = $probeObj.proxy
            if ($px.mode -eq 'proxy') {
                Write-Host "  ✓ 已自动识别代理: $($px.primaryUrl) [$($px.source)]" -ForegroundColor Green
            } elseif ($px.mode -eq 'direct') {
                Write-Host "  ✓ 已自动识别直连/TUN 模式 [$($px.source)]" -ForegroundColor Green
            } else {
                Write-Host '  • 当前未检测到代理软件，启动时将弹窗引导你自动探测或填写端口' -ForegroundColor Yellow
            }
            if (-not $probeObj.loggedIn) {
                Write-Host '  • 检测到首次使用：启动后直接点击「使用 Google 账号登录」走正常登录流程即可' -ForegroundColor Green
            }
        }
    } catch { }

    Write-Host ''
    Write-Host '============================================================' -ForegroundColor Green
    Write-Host '  安装成功！本解压文件夹用完可直接删除。' -ForegroundColor Green
    Write-Host '  以后只需直接双击桌面「Antigravity」图标，即可自动走代理、保持中文并在左侧边栏随时切号！' -ForegroundColor White
    Write-Host '============================================================' -ForegroundColor Green

    if (-not $NoLaunch) {
        Write-Host ''
        Write-Host '  3 秒后自动启动 Antigravity…' -ForegroundColor Cyan
        Start-Sleep -Seconds 3
        $psExe = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
        Start-Process -FilePath $psExe -WindowStyle Hidden `
            -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-WindowStyle', 'Hidden', '-File', "`"$ps1`""
    }
    return 0
}

function Invoke-ToolboxMenu {
    while ($true) {
        Write-Banner 'Antigravity 工具箱（代理配置 · 登录诊断 · 还原英文）'
        Write-Host '  [1] 图形化配置代理（自动探测 / 指定端口 / 直连或 TUN）'
        Write-Host '  [2] 首次 Google 登录与代理 6 项一键诊断'
        Write-Host '  [3] 查看当前汉化、代理与启动器状态'
        Write-Host '  [4] 强制重新汉化并刷新桌面快捷方式'
        Write-Host '  [5] 一键还原官方英文原版与原始快捷方式'
        Write-Host '  [6] 重置本地登录缓存 / 修复「Verify 验证卡死」死循环（保留对话与项目）'
        Write-Host '  [0] 退出'
        Write-Host ''
        $sel = (Read-Host '请输入数字并回车 [0-6]').Trim()
        if ($sel -eq '0' -or $sel -eq '') { return 0 }

        try {
            if ($sel -eq '1') {
                $ps1 = Get-ActiveLauncherPs1
                & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $ps1 -Configure
            } elseif ($sel -eq '2') {
                $py = Ensure-Python
                & $py.Exe @($py.Args) $InstallPy doctor
            } elseif ($sel -eq '3') {
                $py = Ensure-Python
                & $py.Exe @($py.Args) $InstallPy status
            } elseif ($sel -eq '4') {
                $py = Ensure-Python
                & $py.Exe @($py.Args) $InstallPy install --close
            } elseif ($sel -eq '5') {
                $py = Ensure-Python
                & $py.Exe @($py.Args) $InstallPy restore --close
            } elseif ($sel -eq '6') {
                $py = Ensure-Python
                & $py.Exe @($py.Args) $InstallPy reset-login --close
                $openPerm = Read-Host '是否在浏览器打开 Google 账号授权管理页（移除旧授权）？[y/N]'
                if ($openPerm -imatch '^y') {
                    Start-Process 'https://myaccount.google.com/permissions'
                }
            } else {
                Write-Host '无效选项，请输入 0 到 6 之间的数字。' -ForegroundColor Yellow
            }
        } catch {
            Write-Host "执行失败：$($_.Exception.Message)" -ForegroundColor Red
        }
        Write-Host ''
        [void](Read-Host '按回车返回工具箱菜单')
    }
}

try {
    if ($Doctor) {
        Write-Banner 'Antigravity 首次登录与多代理链路诊断'
        $py = Ensure-Python
        & $py.Exe @($py.Args) $InstallPy doctor
        exit $LASTEXITCODE
    }
    if ($Restore) {
        Write-Banner 'Antigravity - 还原官方英文原版与原始快捷方式'
        $py = Ensure-Python
        & $py.Exe @($py.Args) $InstallPy restore --close
        exit $LASTEXITCODE
    }
    if ($Toolbox) {
        exit (Invoke-ToolboxMenu)
    }
    $rc = Invoke-OneClickInstall
    if ($rc -ne 0) {
        Write-Host ''
        [void](Read-Host '按回车关闭窗口')
    }
    exit $rc
} catch {
    Write-Host ''
    Write-Host "✗ 出错了：$($_.Exception.Message)" -ForegroundColor Red
    Write-Host ''
    [void](Read-Host '按回车关闭窗口')
    exit 1
}
