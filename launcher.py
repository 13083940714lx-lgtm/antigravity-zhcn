#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Antigravity 多代理自动启动 + 自动汉化启动器部署模块

职责：
  1. 在 Windows 上部署 %LOCALAPPDATA%\\AntigravityProxyLauncher\\Start-Antigravity.ps1 与自包含 runtime/
  2. 备份并接管桌面 / 开始菜单 / 任务栏的 Antigravity.lnk（保留官方图标），实现双击即走代理 + 自动汉化
  3. 还原快捷方式（restore 时无损恢复）
  4. 提供跨平台的 proxy 探测 / 配置 CLI 接口
"""
from __future__ import annotations

import base64
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

LAUNCHER_DIR_NAME = "AntigravityProxyLauncher"
LAUNCHER_SCRIPT_NAME = "Start-Antigravity.ps1"
HEAL_VBS_NAME = "Heal-Shortcuts.vbs"
SHORTCUT_STATE_NAME = "shortcuts.state"
HEAL_TASK_NAME = "AntigravityProxyLauncher-Heal"
CONFIG_NAME = "config.json"
SHORTCUT_BACKUP_NAME = "shortcuts.backup.json"


def launcher_dir() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
        return base / LAUNCHER_DIR_NAME
    return Path.home() / ".config" / "antigravity-proxy-launcher"


def config_path() -> Path:
    return launcher_dir() / CONFIG_NAME


def shortcut_backup_path() -> Path:
    return launcher_dir() / SHORTCUT_BACKUP_NAME


def runtime_dir() -> Path:
    return launcher_dir() / "runtime"


def launcher_script_path() -> Path:
    return launcher_dir() / LAUNCHER_SCRIPT_NAME


def load_config() -> dict[str, Any]:
    cfg: dict[str, Any] = {
        "proxyMode": "auto",
        "proxyUrl": "",
        "lastWorkingProxy": "",
        "proxyBypass": "localhost;127.0.0.1;[::1];<local>",
        "appPath": "",
        "sourceDir": "",
        "runtimeDir": str(runtime_dir()),
        "pythonPath": "",
        "autoLocalize": True,
        "extraArgs": ["--remote-debugging-port=0"],
    }
    p = config_path()
    if p.is_file():
        try:
            loaded = json.loads(p.read_text(encoding="utf-8-sig"))
            if isinstance(loaded, dict):
                cfg.update(loaded)
        except Exception:
            pass
    return cfg


def save_config(cfg: dict[str, Any]) -> Path:
    d = launcher_dir()
    d.mkdir(parents=True, exist_ok=True)
    p = config_path()
    p.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return p


def _write_ps1_with_bom(src: Path, dst: Path) -> None:
    """Windows PowerShell 5.1 需要 UTF-8 BOM 才能无误解析中文字符串与引号。"""
    text = src.read_text(encoding="utf-8-sig")
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\r\n")
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8"))


def _sync_runtime(root_dir: Path, dst_runtime: Path) -> None:
    """把运行期必需文件同步到固定目录，避免用户删掉下载解压包后自动汉化失效。"""
    dst_runtime.mkdir(parents=True, exist_ok=True)
    for fname in ("install.py", "launcher.py"):
        src = root_dir / fname
        if src.is_file():
            shutil.copy2(src, dst_runtime / fname)

    for sub in ("assets", "vendor"):
        src_dir = root_dir / sub
        if not src_dir.is_dir():
            continue
        for f in sorted(src_dir.rglob("*")):
            if not f.is_file() or "__pycache__" in f.parts or f.suffix == ".pyc":
                continue
            rel = f.relative_to(root_dir)
            out = dst_runtime / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, out)


def parse_proxy_spec(spec: str) -> tuple[str, str]:
    """把用户输入的 proxy 参数标准化为 (proxyMode, proxyUrl)。"""
    s = spec.strip()
    low = s.lower()
    if not s or low == "auto":
        return "auto", ""
    if low in ("direct", "none", "off", "tun"):
        return "direct", ""
    if "://" not in s:
        s = "http://" + s
    return "manual", s


def _powershell_exe() -> str:
    sys_root = os.environ.get("SystemRoot", r"C:\Windows")
    candidate = Path(sys_root) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    return str(candidate) if candidate.is_file() else "powershell.exe"


def _run_ps(script: str, payload: dict[str, Any] | None = None, timeout: int = 30) -> subprocess.CompletedProcess:
    """用 UTF-16LE EncodedCommand + Base64 UTF-8 payload 调用 PowerShell，彻底规避中文/引号/空格转义问题。"""
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    env = os.environ.copy()
    if payload is not None:
        env["AGY_PS_PAYLOAD_B64"] = base64.b64encode(
            json.dumps(payload, ensure_ascii=False).encode("utf-8")
        ).decode("ascii")
    return subprocess.run(
        [_powershell_exe(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-EncodedCommand", encoded],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=timeout,
    )


def _is_launcher_shortcut(target: str, args: str) -> bool:
    return (
        "powershell" in target.lower()
        and LAUNCHER_SCRIPT_NAME.lower() in args.lower()
    )


def _configure_windows_shortcuts(app_exe: Path, script_path: Path) -> list[dict[str, str]]:
    """备份并接管桌面 / 开始菜单 / 任务栏中的 Antigravity 快捷方式。"""
    ps_exe = _powershell_exe()
    ps_args = f'-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "{script_path}"'
    icon_loc = f"{app_exe},0"
    work_dir = str(app_exe.parent)

    backup_file = shortcut_backup_path()
    backup_data: dict[str, Any] = {}
    if backup_file.is_file():
        try:
            backup_data = json.loads(backup_file.read_text(encoding="utf-8-sig"))
        except Exception:
            backup_data = {}

    ps_code = r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$cfg = [System.Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($env:AGY_PS_PAYLOAD_B64)) | ConvertFrom-Json
$sh = New-Object -ComObject WScript.Shell
$desktop = [Environment]::GetFolderPath('Desktop')
$startMenu = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'
$taskbar = Join-Path $env:APPDATA 'Microsoft\Internet Explorer\Quick Launch\User Pinned\TaskBar'

$targets = @((Join-Path $desktop 'Antigravity.lnk'))

foreach ($dir in @($desktop, $startMenu, $taskbar)) {
    if (-not (Test-Path -LiteralPath $dir)) { continue }
    $found = Get-ChildItem -LiteralPath $dir -Recurse -Filter '*Antigravity*.lnk' -ErrorAction SilentlyContinue
    foreach ($f in $found) {
        if ($targets -notcontains $f.FullName) {
            $targets += $f.FullName
        }
    }
}

$results = @()
foreach ($lnkPath in $targets) {
    $existed = Test-Path -LiteralPath $lnkPath
    $orig = $null
    if ($existed) {
        try { Set-ItemProperty -LiteralPath $lnkPath -Name IsReadOnly -Value $false -ErrorAction SilentlyContinue } catch { }
        $sc = $sh.CreateShortcut($lnkPath)
        $t = [string]$sc.TargetPath
        $a = [string]$sc.Arguments
        $isAgy = ($t -ieq $cfg.appExe) -or ($t -match 'Antigravity\.exe$')
        $isLauncher = ($t -match 'powershell\.exe$') -and ($a -match 'Start-Antigravity\.ps1')
        if (-not $isAgy -and -not $isLauncher) {
            continue
        }
        $orig = [ordered]@{
            target = $t
            arguments = $a
            workingDirectory = [string]$sc.WorkingDirectory
            iconLocation = [string]$sc.IconLocation
            windowStyle = [int]$sc.WindowStyle
            description = [string]$sc.Description
        }
    } else {
        $sc = $sh.CreateShortcut($lnkPath)
    }
    $sc.TargetPath = [string]$cfg.psExe
    $sc.Arguments = [string]$cfg.psArgs
    $sc.WorkingDirectory = [string]$cfg.workDir
    $sc.IconLocation = [string]$cfg.iconLoc
    $sc.WindowStyle = 7
    $sc.Description = 'Antigravity (自动代理 + 自动汉化)'
    $sc.Save()
    # 设为只读：阻止官方 NSIS 更新安装器 (CreateShortCut / IPersistFile::Save) 将快捷方式覆盖回 Antigravity.exe
    try { Set-ItemProperty -LiteralPath $lnkPath -Name IsReadOnly -Value $true -ErrorAction SilentlyContinue } catch { }
    $results += [ordered]@{
        path = [string]$lnkPath
        created = [bool](-not $existed)
        original = $orig
    }
}
Write-Output (ConvertTo-Json -InputObject $results -Depth 5)
"""
    proc = _run_ps(
        ps_code,
        payload={
            "psExe": ps_exe,
            "psArgs": ps_args,
            "iconLoc": icon_loc,
            "workDir": work_dir,
            "appExe": str(app_exe),
        },
        timeout=30,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"配置快捷方式失败: {proc.stderr.strip() or proc.stdout.strip()}")

    raw = proc.stdout.strip()
    items = json.loads(raw) if raw else []
    if isinstance(items, dict):
        items = [items]

    updated: list[dict[str, str]] = []
    for item in items:
        lnk = item["path"]
        orig = item.get("original")
        created = bool(item.get("created"))
        # 仅在首次备份时记录原始目标（且不把启动器自身覆盖为“原版目标”）
        if lnk not in backup_data:
            if created:
                backup_data[lnk] = {"createdByLauncher": True}
            elif orig and not _is_launcher_shortcut(orig.get("target", ""), orig.get("arguments", "")):
                backup_data[lnk] = {"createdByLauncher": False, **orig}
            elif Path(lnk).name.lower() == "antigravity.lnk":
                # 兜底：若原本已被旧启动器接管但缺少备份，记录标准官方原版目标以便 restore 还原
                backup_data[lnk] = {
                    "createdByLauncher": False,
                    "target": str(app_exe),
                    "arguments": "--remote-debugging-port=0",
                    "workingDirectory": str(app_exe.parent),
                    "iconLocation": f"{app_exe},0",
                    "windowStyle": 1,
                    "description": "",
                }
        updated.append({"path": lnk, "action": "created" if created else "updated"})

    backup_file.parent.mkdir(parents=True, exist_ok=True)
    backup_file.write_text(json.dumps(backup_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return updated


def _deploy_shortcut_healer(app_exe: Path, script_path: Path) -> None:
    """部署零黑框 VBScript 快捷方式自愈器与免管理员用户级计划任务（双保险防 NSIS 覆盖）。"""
    d = launcher_dir()
    d.mkdir(parents=True, exist_ok=True)
    state_file = d / SHORTCUT_STATE_NAME
    state_file.write_text("1", encoding="ascii")

    ps_exe = _powershell_exe()
    ps_args_vbs = f'-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""{script_path}""'
    app_exe_str = str(app_exe)
    work_dir_str = str(app_exe.parent)

    vbs_code = f'''Option Explicit
On Error Resume Next
Dim fso, sh, stateFile, stateTxt
Set fso = CreateObject("Scripting.FileSystemObject")
stateFile = "{state_file}"
If fso.FileExists(stateFile) Then
    stateTxt = Trim(fso.OpenTextFile(stateFile, 1, False).ReadAll())
    If stateTxt = "0" Then WScript.Quit 0
End If

Set sh = CreateObject("WScript.Shell")
Dim desktop, startMenu, taskbar, paths(4), i, p, sc, t, a, fObj
desktop = sh.SpecialFolders("Desktop")
startMenu = sh.ExpandEnvironmentStrings("%APPDATA%") & "\\Microsoft\\Windows\\Start Menu\\Programs"
taskbar = sh.ExpandEnvironmentStrings("%APPDATA%") & "\\Microsoft\\Internet Explorer\\Quick Launch\\User Pinned\\TaskBar"

paths(0) = desktop & "\\Antigravity.lnk"
paths(1) = startMenu & "\\Antigravity.lnk"
paths(2) = startMenu & "\\Antigravity\\Antigravity.lnk"
paths(3) = taskbar & "\\Antigravity.lnk"
paths(4) = desktop & "\\Antigravity（代理启动）.lnk"

For i = 0 To 4
    p = paths(i)
    If fso.FileExists(p) Then
        Set sc = sh.CreateShortcut(p)
        t = LCase(Trim(sc.TargetPath))
        a = LCase(Trim(sc.Arguments))
        If Right(t, 16) = "\\antigravity.exe" Or t = "antigravity.exe" Then
            Set fObj = fso.GetFile(p)
            If (fObj.Attributes And 1) <> 0 Then fObj.Attributes = fObj.Attributes And (Not 1)
            sc.TargetPath = "{ps_exe}"
            sc.Arguments = "{ps_args_vbs}"
            sc.WorkingDirectory = "{work_dir_str}"
            sc.IconLocation = "{app_exe_str},0"
            sc.WindowStyle = 7
            sc.Description = "Antigravity (自动代理 + 自动汉化)"
            sc.Save
            Set fObj = fso.GetFile(p)
            fObj.Attributes = fObj.Attributes Or 1
        ElseIf InStr(a, "start-antigravity.ps1") > 0 Then
            Set fObj = fso.GetFile(p)
            If (fObj.Attributes And 1) = 0 Then fObj.Attributes = fObj.Attributes Or 1
        End If
    End If
Next
'''
    vbs_path = d / HEAL_VBS_NAME
    # wscript.exe 原生支持 UTF-16LE BOM，彻底兼容含中文括号/空格的用户目录名
    vbs_path.write_bytes(b"\xff\xfe" + vbs_code.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-16-le"))

    sys_root = os.environ.get("SystemRoot", r"C:\Windows")
    wscript_exe = Path(sys_root) / "System32" / "wscript.exe"
    wscript_str = str(wscript_exe) if wscript_exe.is_file() else "wscript.exe"
    tr = f'"{wscript_str}" //B //NoLogo "{vbs_path}"'
    try:
        subprocess.run(
            ["schtasks", "/Create", "/SC", "MINUTE", "/MO", "5", "/TN", HEAL_TASK_NAME, "/TR", tr, "/F"],
            capture_output=True,
            timeout=15,
        )
    except Exception:
        pass


def _disable_shortcut_healer() -> None:
    """停用快捷方式自愈计划任务（restore / uninstall 时调用）。"""
    if os.name != "nt":
        return
    try:
        state_file = launcher_dir() / SHORTCUT_STATE_NAME
        if launcher_dir().is_dir():
            state_file.write_text("0", encoding="ascii")
    except Exception:
        pass
    try:
        subprocess.run(
            ["schtasks", "/Delete", "/TN", HEAL_TASK_NAME, "/F"],
            capture_output=True,
            timeout=15,
        )
    except Exception:
        pass


def restore_shortcuts(app_exe: Path | None = None) -> list[str]:
    """根据备份还原所有被接管的 Antigravity 快捷方式。"""
    if os.name != "nt":
        return []
    _disable_shortcut_healer()
    backup_file = shortcut_backup_path()
    if not backup_file.is_file():
        return []
    try:
        backup_data = json.loads(backup_file.read_text(encoding="utf-8-sig"))
    except Exception:
        return []
    if not isinstance(backup_data, dict) or not backup_data:
        return []

    ps_restore = r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$p = [System.Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($env:AGY_PS_PAYLOAD_B64)) | ConvertFrom-Json
if (Test-Path -LiteralPath ([string]$p.lnk)) {
    try { Set-ItemProperty -LiteralPath ([string]$p.lnk) -Name IsReadOnly -Value $false -ErrorAction SilentlyContinue } catch { }
}
$sh = New-Object -ComObject WScript.Shell
$sc = $sh.CreateShortcut([string]$p.lnk)
$sc.TargetPath = [string]$p.target
$sc.Arguments = [string]$p.args
$sc.WorkingDirectory = [string]$p.workdir
$sc.IconLocation = [string]$p.icon
$sc.WindowStyle = [int]$p.winStyle
$sc.Description = [string]$p.desc
$sc.Save()
"""
    restored: list[str] = []
    for lnk_str, meta in backup_data.items():
        lnk = Path(lnk_str)
        if not lnk.exists():
            continue
        if meta.get("createdByLauncher"):
            if app_exe and app_exe.is_file():
                target = str(app_exe)
                args = "--remote-debugging-port=0"
                workdir = str(app_exe.parent)
                icon = f"{app_exe},0"
                win_style = 1
                desc = ""
            else:
                continue
        else:
            target = str(meta.get("target") or (app_exe if app_exe else ""))
            if not target:
                continue
            args = str(meta.get("arguments") or "")
            workdir = str(meta.get("workingDirectory") or Path(target).parent)
            icon = str(meta.get("iconLocation") or f"{target},0")
            win_style = int(meta.get("windowStyle") or 1)
            desc = str(meta.get("description") or "")

        proc = _run_ps(
            ps_restore,
            payload={
                "lnk": str(lnk),
                "target": target,
                "args": args,
                "workdir": workdir,
                "icon": icon,
                "winStyle": win_style,
                "desc": desc,
            },
            timeout=20,
        )
        if proc.returncode == 0:
            restored.append(str(lnk))
    return restored


def probe_proxy_windows(script_path: Path | None = None, proxy_override: str = "") -> dict[str, Any] | None:
    """调用 Start-Antigravity.ps1 -ProbeOnly 获取完整探测 JSON。"""
    if os.name != "nt":
        return None
    ps1 = script_path or launcher_script_path()
    if not ps1.is_file():
        return None
    cmd = [_powershell_exe(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps1), "-ProbeOnly"]
    if proxy_override:
        cmd.extend(["-Proxy", proxy_override])
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=25)
    if proc.returncode != 0:
        return None
    raw = proc.stdout.strip()
    if not raw:
        return None
    try:
        return json.loads(raw)
    except Exception:
        return None


def probe_proxy_cross_platform() -> list[dict[str, Any]]:
    """非 Windows 平台的轻量代理探测（环境变量 + 常见本地代理端口）。"""
    found: list[dict[str, Any]] = []
    for k in ("AGY_PROXY", "HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY"):
        v = os.environ.get(k)
        if v:
            found.append({"source": f"env:{k}", "url": v})

    common_ports = [
        (7897, "Clash Verge/Mihomo"),
        (7890, "Clash/Mihomo"),
        (10808, "v2rayN/Xray"),
        (10809, "v2rayN HTTP"),
        (2080, "NekoBox/NekoRay"),
        (12334, "Hiddify"),
        (6152, "Surge/ClashX"),
        (1080, "Shadowsocks/SOCKS"),
    ]
    for port, label in common_ports:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.12) as s:
                s.settimeout(0.18)
                s.sendall(b"CONNECT 127.0.0.1:1 HTTP/1.1\r\nHost: 127.0.0.1:1\r\n\r\n")
                resp = s.recv(64).decode("ascii", "ignore")
                if resp.startswith("HTTP/1.") and not any(c in resp[:15] for c in (" 400", " 401", " 404", " 405", " 501")):
                    found.append({"source": f"port:{port}({label})", "url": f"http://127.0.0.1:{port}"})
                    continue
        except OSError:
            continue
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.12) as s:
                s.settimeout(0.18)
                s.sendall(b"\x05\x01\x00")
                resp = s.recv(4)
                if len(resp) >= 2 and resp[0] == 5 and resp[1] in (0, 2):
                    found.append({"source": f"port:{port}({label})", "url": f"socks5://127.0.0.1:{port}"})
        except OSError:
            pass
    return found


def open_proxy_gui(root_dir: Path) -> int:
    if os.name != "nt":
        print("图形代理配置窗仅支持 Windows；macOS / Linux 请使用 `python3 install.py proxy --probe` 查看推荐代理命令。")
        return 0
    ps1 = launcher_script_path()
    if not ps1.is_file():
        src = root_dir / "tools" / "launcher" / LAUNCHER_SCRIPT_NAME
        if src.is_file():
            _write_ps1_with_bom(src, ps1)
    if not ps1.is_file():
        raise SystemExit(f"未找到启动器脚本: {ps1}")
    proc = subprocess.run(
        [_powershell_exe(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps1), "-Configure"],
        timeout=600,
    )
    return proc.returncode


def install_launcher(
    root_dir: Path,
    app_exe: Path | None,
    proxy_spec: str | None = None,
    take_over_shortcuts: bool = True,
) -> dict[str, Any]:
    """部署自包含代理启动器、同步汉化 runtime，并接管 Windows 快捷方式。"""
    if os.name != "nt":
        return {"supported": False, "reason": "non-windows"}

    src_ps1 = root_dir / "tools" / "launcher" / LAUNCHER_SCRIPT_NAME
    if not src_ps1.is_file():
        raise FileNotFoundError(f"找不到启动器模板: {src_ps1}")

    dst_dir = launcher_dir()
    dst_dir.mkdir(parents=True, exist_ok=True)
    dst_ps1 = launcher_script_path()
    orig_bak = dst_dir / (LAUNCHER_SCRIPT_NAME + ".orig")
    if dst_ps1.is_file() and not orig_bak.is_file():
        shutil.copy2(dst_ps1, orig_bak)
    _write_ps1_with_bom(src_ps1, dst_ps1)

    dst_rt = runtime_dir()
    # 若当前是从 runtime 自身执行，跳过自复制
    if root_dir.resolve() != dst_rt.resolve():
        _sync_runtime(root_dir, dst_rt)

    cfg = load_config()
    if app_exe and app_exe.is_file():
        cfg["appPath"] = str(app_exe)
    if root_dir.resolve() != dst_rt.resolve():
        cfg["sourceDir"] = str(root_dir.resolve())
    cfg["runtimeDir"] = str(dst_rt)
    py_exe = Path(sys.executable)
    if py_exe.is_file() and "WindowsApps" not in str(py_exe):
        cfg["pythonPath"] = str(py_exe)

    if proxy_spec is not None:
        mode, url = parse_proxy_spec(proxy_spec)
        cfg["proxyMode"] = mode
        cfg["proxyUrl"] = url
    save_config(cfg)

    shortcuts: list[dict[str, str]] = []
    if take_over_shortcuts and app_exe and app_exe.is_file():
        shortcuts = _configure_windows_shortcuts(app_exe, dst_ps1)
        _deploy_shortcut_healer(app_exe, dst_ps1)

    probe = probe_proxy_windows(dst_ps1)
    return {
        "supported": True,
        "launcherDir": str(dst_dir),
        "scriptPath": str(dst_ps1),
        "runtimeDir": str(dst_rt),
        "configPath": str(config_path()),
        "proxyMode": cfg["proxyMode"],
        "proxyUrl": cfg["proxyUrl"],
        "shortcuts": shortcuts,
        "probe": (probe or {}).get("proxy"),
    }


def antigravity_user_data_dir() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming")))
        return base / "Antigravity"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Antigravity"
    return Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config"))) / "Antigravity"


def detect_logged_in() -> bool:
    """判断 Antigravity 是否已完成首次 Google 登录（不读取任何 token/敏感凭据）。"""
    ud = antigravity_user_data_dir()
    cred = ud / "credential-user-scope"
    try:
        if cred.is_file() and cred.stat().st_size > 0:
            return True
    except OSError:
        pass
    storage = ud / "app_storage.json"
    if storage.is_file():
        try:
            data = json.loads(storage.read_text(encoding="utf-8", errors="ignore"))
            if isinstance(data, dict) and str(data.get("agy.onboarding.lastLoginUsername", "")).strip():
                return True
        except Exception:
            pass
    return False


def check_language_server(app_exe: Path | None) -> tuple[bool, str]:
    """检查核心二进制 language_server 是否完整（防杀软静默隔离导致无法登录/启动）。"""
    if not app_exe:
        return False, ""
    if os.name == "nt":
        ls = app_exe.parent / "resources" / "bin" / "language_server.exe"
    elif sys.platform == "darwin":
        base = app_exe if app_exe.suffix == ".app" else app_exe.parent.parent.parent
        ls = base / "Contents" / "Resources" / "bin" / "language_server"
    else:
        ls = app_exe.parent / "resources" / "bin" / "language_server"
    return ls.is_file(), str(ls)


def _win_internet_settings() -> dict[str, Any]:
    if os.name != "nt":
        return {"proxyEnable": False, "proxyServer": "", "proxyOverride": "", "autoConfigUrl": ""}
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Internet Settings",
        ) as key:
            def _q(name: str, default: Any) -> Any:
                try:
                    val, _ = winreg.QueryValueEx(key, name)
                    return val
                except OSError:
                    return default

            return {
                "proxyEnable": bool(_q("ProxyEnable", 0)),
                "proxyServer": str(_q("ProxyServer", "") or ""),
                "proxyOverride": str(_q("ProxyOverride", "") or ""),
                "autoConfigUrl": str(_q("AutoConfigURL", "") or ""),
            }
    except Exception:
        return {"proxyEnable": False, "proxyServer": "", "proxyOverride": "", "autoConfigUrl": ""}


def _win_protocol_registered() -> tuple[bool, str]:
    if os.name != "nt":
        return True, "non-windows"
    try:
        import winreg

        for hive, sub in (
            (winreg.HKEY_CURRENT_USER, r"Software\Classes\antigravity\shell\open\command"),
            (winreg.HKEY_CLASSES_ROOT, r"antigravity\shell\open\command"),
        ):
            try:
                with winreg.OpenKey(hive, sub) as key:
                    val, _ = winreg.QueryValueEx(key, "")
                    if val:
                        return True, str(val)
            except OSError:
                continue
    except Exception:
        pass
    return False, ""


def test_http_endpoint(url: str, proxy_url: str = "", timeout: float = 4.5) -> dict[str, Any]:
    """测试经由指定代理（或直连）访问 Google 登录端点的真实连通性与耗时。"""
    if proxy_url and proxy_url.lower().startswith("socks"):
        return {
            "url": url,
            "ok": None,
            "skipped": True,
            "ms": 0,
            "detail": "纯 SOCKS5 代理跳过 urllib 探测（建议开启代理软件 Mixed/HTTP 端口以获得最佳兼容性）",
        }

    handlers = []
    if proxy_url:
        handlers.append(urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url}))
    else:
        handlers.append(urllib.request.ProxyHandler({}))
    opener = urllib.request.build_opener(*handlers)
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "agy-zh-doctor/1.0"})
    t0 = time.monotonic()
    try:
        with opener.open(req, timeout=timeout) as resp:
            ms = int((time.monotonic() - t0) * 1000)
            return {"url": url, "ok": True, "status": resp.status, "ms": ms, "detail": f"HTTP {resp.status}"}
    except urllib.error.HTTPError as exc:
        ms = int((time.monotonic() - t0) * 1000)
        # 404/405/400 说明 TLS + Google 服务器均已连通
        ok = exc.code in (200, 204, 301, 302, 400, 401, 403, 404, 405)
        return {"url": url, "ok": ok, "status": exc.code, "ms": ms, "detail": f"HTTP {exc.code}"}
    except Exception as exc:
        ms = int((time.monotonic() - t0) * 1000)
        return {"url": url, "ok": False, "status": 0, "ms": ms, "detail": str(exc)}


def run_login_doctor(root_dir: Path, app_exe: Path | None) -> dict[str, Any]:
    """执行新用户首次登录全链路 6 项体检。"""
    ls_ok, ls_path = check_language_server(app_exe)
    logged_in = detect_logged_in()

    probe_data: dict[str, Any] | None = None
    proxy_info: dict[str, Any] = {"mode": "missing", "source": "none", "primaryUrl": "", "httpUrl": "", "socksUrl": ""}
    if os.name == "nt":
        ps1 = launcher_script_path()
        if not ps1.is_file():
            ps1 = root_dir / "tools" / "launcher" / LAUNCHER_SCRIPT_NAME
        probe_data = probe_proxy_windows(ps1)
        if probe_data and isinstance(probe_data.get("proxy"), dict):
            proxy_info = probe_data["proxy"]
    else:
        found = probe_proxy_cross_platform()
        if found:
            u = found[0]["url"]
            proxy_info = {
                "mode": "proxy",
                "source": found[0]["source"],
                "primaryUrl": u,
                "httpUrl": u if u.startswith("http") else "",
                "socksUrl": u if u.startswith("socks") else "",
            }

    test_proxy = proxy_info.get("httpUrl") or proxy_info.get("primaryUrl") or ""
    if proxy_info.get("mode") == "direct":
        test_proxy = ""

    google_accounts = (
        test_http_endpoint("https://accounts.google.com/generate_204", test_proxy)
        if proxy_info.get("mode") in ("proxy", "direct")
        else {"url": "https://accounts.google.com/generate_204", "ok": False, "ms": 0, "detail": "未检测到可用代理"}
    )
    google_oauth = (
        test_http_endpoint("https://oauth2.googleapis.com/token", test_proxy)
        if proxy_info.get("mode") in ("proxy", "direct")
        else {"url": "https://oauth2.googleapis.com/token", "ok": False, "ms": 0, "detail": "未检测到可用代理"}
    )

    inet = _win_internet_settings()
    proto_ok, proto_cmd = _win_protocol_registered()
    source_str = str(proxy_info.get("source") or "")
    is_tun = source_str.startswith("tun:")
    browser_direct_ok = False
    if not inet["proxyEnable"] and not inet["autoConfigUrl"] and not is_tun:
        direct_test = test_http_endpoint("https://accounts.google.com/generate_204", "", timeout=2.0)
        browser_direct_ok = bool(direct_test.get("ok"))

    browser_ready = bool(inet["proxyEnable"] or inet["autoConfigUrl"] or is_tun or browser_direct_ok)

    ov = inet["proxyOverride"].lower()
    loopback_bypass_ok = True
    if os.name == "nt" and inet["proxyEnable"]:
        loopback_bypass_ok = ("localhost" in ov or "<local>" in ov) and ("127." in ov or "<local>" in ov)

    issues: list[str] = []
    if not ls_ok:
        issues.append(
            f"缺少语言服务器 {ls_path}（常被卡巴斯基等杀软误隔离，请从隔离区恢复或重跑官方安装包，并将 resources\\bin 加入杀软排除项）"
        )
    if proxy_info.get("mode") not in ("proxy", "direct"):
        issues.append("未检测到运行中的代理软件（请先启动 Clash Verge / v2rayN / NekoBox / Sing-box 等，或双击「工具箱-配置代理与还原.bat」手动指定端口）")
    elif google_accounts.get("ok") is False or google_oauth.get("ok") is False:
        issues.append("本地代理端口在线，但通过该代理无法访问 Google 登录服务器（请检查代理节点是否可用、切换美/日/新加坡等支持地区节点）")
    if os.name == "nt" and not logged_in and not browser_ready:
        issues.append(
            "你尚未登录且未开启 Windows 系统代理/TUN：首次点击「使用 Google 账号登录」时系统浏览器可能打不开 Google 登录页（双击桌面 Antigravity 启动器会自动弹出「首次登录临时系统代理护航」，或直接在代理软件中打开【系统代理】/【TUN 模式】）"
        )
    if not loopback_bypass_ok:
        issues.append("Windows 系统代理的跳过列表（ProxyOverride）未包含 localhost / 127.*，可能导致浏览器 OAuth 回调失败")
    if os.name == "nt" and not proto_ok:
        issues.append("未检测到 antigravity:// 协议注册（首次正常启动一次 Antigravity 会自动注册）")

    return {
        "loggedIn": logged_in,
        "languageServerOk": ls_ok,
        "languageServerPath": ls_path,
        "proxy": proxy_info,
        "googleAccounts": google_accounts,
        "googleOAuth": google_oauth,
        "systemProxyEnabled": inet["proxyEnable"],
        "systemProxyServer": inet["proxyServer"],
        "browserLoginReady": browser_ready,
        "loopbackBypassOk": loopback_bypass_ok,
        "protocolRegistered": proto_ok,
        "protocolCommand": proto_cmd,
        "issues": issues,
        "readyForLogin": len(issues) == 0,
    }


def reset_login_state() -> dict[str, Any]:
    """安全归档 Antigravity 本地登录缓存以打破 Verify 验证死循环（保留全部对话记录与项目数据）。"""
    ud = antigravity_user_data_dir()
    ts = time.strftime("%Y%m%d-%H%M%S")
    backup_dir = launcher_dir() / "login-backups" / ts
    targets = [
        ud / "credential-user-scope",
        ud / "app_storage.json",
        ud / "Network" / "Cookies",
        ud / "Network" / "Cookies-journal",
    ]
    archived: list[str] = []
    for src in targets:
        if src.is_file():
            rel = src.relative_to(ud)
            dst = backup_dir / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))
            archived.append(str(rel).replace("\\", "/"))
    return {
        "userDataDir": str(ud),
        "backupDir": str(backup_dir) if archived else "",
        "archived": archived,
    }


def launch_via_launcher(root_dir: Path) -> bool:
    """非阻塞通过多代理启动器拉起 Antigravity。"""
    if os.name != "nt":
        return False
    ps1 = launcher_script_path()
    if not ps1.is_file():
        ps1 = root_dir / "tools" / "launcher" / LAUNCHER_SCRIPT_NAME
    if not ps1.is_file():
        return False
    creationflags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.Popen(
        [_powershell_exe(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File", str(ps1)],
        creationflags=creationflags,
        close_fds=True,
    )
    return True


def launcher_status() -> dict[str, Any]:
    cfg = load_config()
    return {
        "installed": launcher_script_path().is_file(),
        "launcherDir": str(launcher_dir()),
        "scriptPath": str(launcher_script_path()),
        "configPath": str(config_path()),
        "runtimeExists": (runtime_dir() / "install.py").is_file(),
        "proxyMode": cfg.get("proxyMode", "auto"),
        "proxyUrl": cfg.get("proxyUrl", ""),
        "lastWorkingProxy": cfg.get("lastWorkingProxy", ""),
        "tempSystemProxyActive": bool(cfg.get("tempSystemProxyBackup")),
    }
