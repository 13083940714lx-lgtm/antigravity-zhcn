#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Antigravity 中文汉化 + 多代理自动启动安装器（Windows / macOS / Linux）

用法:
    python install.py status [--json]
    python install.py install [--close] [--launch] [--no-launcher] [--proxy auto|direct|URL] [--app-dir DIR] [--asar FILE]
    python install.py launcher [--proxy auto|direct|URL] [--uninstall]
    python install.py proxy [--probe] [--set auto|direct|URL] [--gui]
    python install.py doctor [--json]
    python install.py reset-login [--close]
    python install.py accounts [--json]
    python install.py build --out OUT.asar
    python install.py restore [--close] [--keep-launcher]

特性:
    * 备份原始 app.asar（app.asar.original.bak），可一键无损还原
    * 词典 = 社区合并词库 + 本仓库 overrides.json（含词典指纹同步检测）
    * DOM 翻译引擎（含 Shadow DOM / MutationObserver / 动态时间与配额文案）
    * 主进程菜单 / 托盘 / 更新器文本翻译
    * 漏翻文案自动收集：%APPDATA%\\Antigravity\\agy-zh\\missing.jsonl
    * Windows 一体化多代理启动器：自动适配 Clash / v2rayN / NekoBox / Sing-box / 系统代理 / TUN，双击图标即走代理并自动汉化

词库版权: ruxiayu/antigravity-zh-cn (MIT)、yuexps/Antigravity-Hans (MIT)、
nkjDSLcvanv/antigravity-codex-theme (MIT) 的社区词条，本仓库做合并与增补。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# PyInstaller onefile 运行时资源被解到临时目录，用 _MEIPASS 定位
BUNDLE_ROOT = Path(getattr(sys, "_MEIPASS", str(ROOT)))
ASSETS = BUNDLE_ROOT / "assets"
VENDOR = BUNDLE_ROOT / "vendor"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(VENDOR))

import launcher as launcher_mod  # noqa: E402

from asar_codec import (  # noqa: E402
    collect_unpacked_paths,
    compute_integrity,
    extract_asar,
    pack_asar,
    read_header,
    read_text_entry,
)
from localize import (  # noqa: E402
    BACKUP_SUFFIX,
    discover_installation,
    is_asar_localized,
    read_asar_version,
    verify_js_syntax,
)
from patches_main import PRELOAD_MARKERS, apply_all_patches  # noqa: E402

UNPACK_DIRS = ("node_modules/chrome-devtools-mcp",)
MAIN_MODULE = "agy-zh-main.js"
ACCOUNTS_MAIN_MODULE = "agy-accounts-main.js"
ACCOUNTS_PRELOAD_FILE = "accounts_preload.js"
FINGERPRINT_PREFIX = "// agy-zh-fingerprint: "
FINGERPRINT_RE = re.compile(r"// agy-zh-fingerprint:\s*([0-9a-f]{8,32})")

# 设置页「中文汉化与更新」卡片、菜单里的检查更新都指向这个仓库
GITHUB_SLUG = "13083940714lx-lgtm/antigravity-zhcn"
GITHUB_REPO = f"https://github.com/{GITHUB_SLUG}"
GITHUB_API_BASE = f"https://api.github.com/repos/{GITHUB_SLUG}"
GITHUB_API = f"{GITHUB_API_BASE}/releases/latest"

# 上游项目里硬编码的仓库地址，构建时统一重定向到 GITHUB_REPO
UPSTREAM_REPO = "https://github.com/ruxiayu/antigravity-zh-cn"
UPSTREAM_API = "https://api.github.com/repos/ruxiayu/antigravity-zh-cn"
ENGINE_ANCHOR = "if (!trimmed || !/[a-zA-Z]/.test(trimmed)) return str;"
ENGINE_EXTRA = """
    // ===== agy-zh 增强规则：动态版本号 =====
    const __agyVerHit = /^Version\\s+v?([0-9][0-9A-Za-z.\\-]*)$/.exec(trimmed);
    if (__agyVerHit) return replaceTrimmed(str, trimmed, '版本 ' + __agyVerHit[1]);

    // ===== agy-zh 增强规则：项目删除确认（含项目名与对话数） =====
    const __agyDelProj = /^Permanently deletes\\s+(.+?)\\s+including\\s+([0-9]+)\\s+active conversations?\\.?$/i.exec(trimmed);
    if (__agyDelProj) {
      return replaceTrimmed(str, trimmed, '永久删除 ' + __agyDelProj[1] + '，包括 ' + __agyDelProj[2] + ' 个活跃对话');
    }

    // ===== agy-zh 增强规则：N active conversations =====
    const __agyActiveConv = /^([0-9]+)\\s+active conversations?\\.?$/i.exec(trimmed);
    if (__agyActiveConv) return replaceTrimmed(str, trimmed, __agyActiveConv[1] + ' 个活跃对话');

    // ===== agy-zh 增强规则：发送反馈（含邮箱） =====
    const __agyFeedback = /^Send feedback as\\s+(\\S+@\\S+)$/i.exec(trimmed);
    if (__agyFeedback) return replaceTrimmed(str, trimmed, '以 ' + __agyFeedback[1] + ' 身份发送反馈');

    // ===== agy-zh 增强规则：扩展市场「See N more」 =====
    const __agySeeMore = /^See\\s+([0-9]+)\\s+more$/i.exec(trimmed);
    if (__agySeeMore) return replaceTrimmed(str, trimmed, '查看另外 ' + __agySeeMore[1] + ' 个');

    // ===== agy-zh 增强规则：短相对时间（7m ago / 2h ago / 3d ago） =====
    const __agyShortAgo = /^([0-9]+)\\s*([smhdw])\\s+ago$/i.exec(trimmed);
    if (__agyShortAgo) {
      const __uMap = { s: '秒前', m: '分钟前', h: '小时前', d: '天前', w: '周前' };
      return replaceTrimmed(str, trimmed, __agyShortAgo[1] + ' ' + __uMap[__agyShortAgo[2].toLowerCase()]);
    }

    // ===== agy-zh 增强规则：文件变更 / 步骤进度 / 标记已读 =====
    const __agyFilesChanged = /^([0-9]+)\\s+files?\\s+changed$/i.exec(trimmed);
    if (__agyFilesChanged) return replaceTrimmed(str, trimmed, __agyFilesChanged[1] + ' 个文件已更改');

    const __agyStepFrac = /^([0-9]+)\\s*\\/\\s*([0-9]+)\\s+steps?$/i.exec(trimmed);
    if (__agyStepFrac) return replaceTrimmed(str, trimmed, __agyStepFrac[1] + '/' + __agyStepFrac[2] + ' 步');

    const __agyMarkedRead = /^Marked\\s+([0-9]+)\\s+conversations?\\s+as\\s+read$/i.exec(trimmed);
    if (__agyMarkedRead) return replaceTrimmed(str, trimmed, '已将 ' + __agyMarkedRead[1] + ' 个对话标为已读');

    // ===== agy-zh 增强规则：模型提示「<描述>. Leaving on Nov 30.」 =====
    const __agyLeavingOn = /^([\\s\\S]+?)[.\\s]*Leaving on\\s+([A-Za-z]{3,9}\\.?\\s+[0-9]{1,2}(?:,?\\s*[0-9]{4})?)\\.?$/i.exec(trimmed);
    if (__agyLeavingOn) {
      const headRaw = __agyLeavingOn[1].trim().replace(/[.\\s]+$/, '');
      const headCn = exactMap.get(headRaw) || lowerMap.get(headRaw.toLowerCase()) || headRaw;
      const whenRaw = __agyLeavingOn[2].trim();
      const whenCn = String(formatEnDateStr(whenRaw) || whenRaw).replace(/\\s+/g, '');
      return replaceTrimmed(str, trimmed, headCn + ' 将于 ' + whenCn + ' 下线');
    }

    // ===== agy-zh 增强规则：配额耗尽提示（支持紧凑时长如 4h49m27s / 5m4s） =====
    const __agyFmtDur = function(rawDur) {
      const spaced = String(rawDur || '').replace(/([dhms])(?=[0-9])/gi, '$1 ');
      return formatEnDurationStr(spaced, false) || rawDur;
    };
    const __agyThirdPartyQuota = /^Third-party quota reached\\. Please switch to Gemini models or upgrade your subscription to increase your limits\\. Resets in\\s+([^.]+?)\\.?$/i.exec(trimmed);
    if (__agyThirdPartyQuota) {
      return replaceTrimmed(str, trimmed, '第三方模型配额已用完。请切换至 Gemini 模型或升级订阅以提升限额。' + __agyFmtDur(__agyThirdPartyQuota[1]) + '后重置。');
    }
    const __agyIndivQuota = /^Individual quota reached\\. Please upgrade your subscription to increase your limits\\. Resets in\\s+([^.]+?)\\.?$/i.exec(trimmed);
    if (__agyIndivQuota) {
      return replaceTrimmed(str, trimmed, '个人配额已用完。请升级订阅以提升限额。' + __agyFmtDur(__agyIndivQuota[1]) + '后重置。');
    }
    const __agyPeriodReset = /^(Weekly|Daily|Hourly|Monthly)\\s+limit,\\s*resets in\\s+([^.]+?)\\.?$/i.exec(trimmed);
    if (__agyPeriodReset) {
      const __pMap = { weekly: '每周', daily: '每日', hourly: '每小时', monthly: '每月' };
      return replaceTrimmed(str, trimmed, (__pMap[__agyPeriodReset[1].toLowerCase()] || __agyPeriodReset[1]) + '限额，' + __agyFmtDur(__agyPeriodReset[2]) + '后重置');
    }
    const __agyModelRetry = /^Model unavailable,\\s*retrying in\\s+([^\\s(]+)\\s*\\(attempt\\s+([0-9]+\\/[0-9]+)\\)$/i.exec(trimmed);
    if (__agyModelRetry) {
      return replaceTrimmed(str, trimmed, '模型暂不可用，' + __agyFmtDur(__agyModelRetry[1]) + '后重试（第 ' + __agyModelRetry[2] + ' 次）');
    }

    // ===== agy-zh 增强规则：展开更多 / 子智能体与任务状态 / 更新时间 =====
    const __agyShowMore = /^Show\\s+([0-9]+)\\s+More$/i.exec(trimmed);
    if (__agyShowMore) return replaceTrimmed(str, trimmed, '显示其余 ' + __agyShowMore[1] + ' 项');

    const __agySubRun = /^([0-9]+)\\s+subagents?\\s+running$/i.exec(trimmed);
    if (__agySubRun) return replaceTrimmed(str, trimmed, __agySubRun[1] + ' 个子智能体运行中');

    const __agySubStart = /^Started\\s+([0-9]+)\\s+subagents?$/i.exec(trimmed);
    if (__agySubStart) return replaceTrimmed(str, trimmed, '已启动 ' + __agySubStart[1] + ' 个子智能体');

    const __agyTaskRun = /^([0-9]+)\\s+tasks?\\s+running$/i.exec(trimmed);
    if (__agyTaskRun) return replaceTrimmed(str, trimmed, __agyTaskRun[1] + ' 个任务运行中');

    const __agyUpdatedAt = /^Updated\\s+([0-9]{1,2}:[0-9]{2})$/.exec(trimmed);
    if (__agyUpdatedAt) return replaceTrimmed(str, trimmed, '更新于 ' + __agyUpdatedAt[1]);

    // ===== agy-zh 增强规则：计时器状态（等待 / 倒计时 / 已到期） =====
    const __agyWaitTimerLeft = /^Waiting for\\s+([0-9a-zA-Z ]+?)\\s+timer,\\s*([0-9a-zA-Z ]+?)\\s+left$/i.exec(trimmed);
    if (__agyWaitTimerLeft) {
      return replaceTrimmed(str, trimmed, '等待 ' + __agyFmtDur(__agyWaitTimerLeft[1]) + '计时器，剩余 ' + __agyFmtDur(__agyWaitTimerLeft[2]));
    }
    const __agyWaitTimerRun = /^Waiting for\\s+([0-9a-zA-Z ]+?)\\s+timer,\\s*([0-9]+)\\s+(tasks?|subagents?)\\s+running$/i.exec(trimmed);
    if (__agyWaitTimerRun) {
      const __kindCn = /^subagent/i.test(__agyWaitTimerRun[3]) ? '个子智能体' : '个任务';
      return replaceTrimmed(str, trimmed, '等待 ' + __agyFmtDur(__agyWaitTimerRun[1]) + '计时器，' + __agyWaitTimerRun[2] + ' ' + __kindCn + '运行中');
    }
    const __agyTimerExp = /^([0-9]+\\s*[dhms](?:\\s*[0-9]+\\s*[dhms])*)\\s+timer:\\s*Timer has expired$/i.exec(trimmed);
    if (__agyTimerExp) {
      return replaceTrimmed(str, trimmed, __agyFmtDur(__agyTimerExp[1]) + '计时器：已到期');
    }
    const __agyTimerLbl = /^([0-9]+\\s*[dhms](?:\\s*[0-9]+\\s*[dhms])*)\\s+timer$/i.exec(trimmed);
    if (__agyTimerLbl) {
      return replaceTrimmed(str, trimmed, __agyFmtDur(__agyTimerLbl[1]) + '计时器');
    }

    // ===== agy-zh 增强规则：智能体步骤摘要组合（Explored / Ran / Edited） =====
    if (/^(?:Explored(?:\\s+files?)?|Ran\\s+commands?|Edited\\s+(?:files?|artifacts?))(?:\\s*,\\s*(?:explored(?:\\s+files?)?|ran\\s+commands?|edited\\s+(?:files?|artifacts?)))*$/.test(trimmed)) {
      const __actMap = {
        'explored': '查阅了上下文',
        'explored file': '查阅了文件',
        'explored files': '查阅了文件',
        'ran command': '执行了命令',
        'ran commands': '执行了命令',
        'edited file': '编辑了文件',
        'edited files': '编辑了文件',
        'edited artifact': '编辑了产物',
        'edited artifacts': '编辑了产物'
      };
      const __actParts = trimmed.split(/\\s*,\\s*/).map(function(seg) {
        return __actMap[seg.toLowerCase()] || seg;
      });
      return replaceTrimmed(str, trimmed, __actParts.join('、'));
    }

    // ===== agy-zh 增强规则：新模型上线横幅「<Model> now available!」 =====
    const __agyNowAvail = /^([A-Za-z0-9 .+_-]{2,40})\\s+now available!$/.exec(trimmed);
    if (__agyNowAvail) return replaceTrimmed(str, trimmed, __agyNowAvail[1] + ' 现已上线！');
"""


# ---------------------------------------------------------------- 词库

def load_dictionary() -> dict[str, str]:
    base_path = ASSETS / "dict.json"
    dict_data: dict[str, str] = json.loads(base_path.read_text(encoding="utf-8"))
    overrides_path = ASSETS / "overrides.json"
    if overrides_path.exists():
        overrides = json.loads(overrides_path.read_text(encoding="utf-8"))
        dict_data.update({str(k).strip(): str(v) for k, v in overrides.items()})
    return dict_data


def compute_patch_fingerprint() -> str:
    """计算词典与增强补丁内容短指纹，供启动器检测词库/补丁更新。"""
    h = hashlib.sha256()
    for name in (
        "dict.json",
        "overrides.json",
        "engine_preload.js",
        "collector.js",
        ACCOUNTS_PRELOAD_FILE,
        MAIN_MODULE,
        ACCOUNTS_MAIN_MODULE,
    ):
        p = ASSETS / name
        if p.is_file():
            h.update(name.encode("utf-8"))
            h.update(b"\0")
            h.update(p.read_bytes())
            h.update(b"\0")
    pm = VENDOR / "patches_main.py"
    if pm.is_file():
        h.update(b"vendor/patches_main.py\0")
        h.update(pm.read_bytes())
        h.update(b"\0")
    h.update(ENGINE_EXTRA.encode("utf-8"))
    return h.hexdigest()[:12]


def read_installed_fingerprint(asar_path: Path) -> str:
    try:
        preload = read_text_entry(asar_path, ("dist", "preload.js"))
    except Exception:
        return ""
    if not preload:
        return ""
    m = FINGERPRINT_RE.search(preload)
    return m.group(1) if m else ""


def stamp_fingerprint(dist_dir: Path, fp: str) -> None:
    target = dist_dir / "preload.js"
    text = target.read_text(encoding="utf-8")
    text = re.sub(r"\n?// agy-zh-fingerprint:\s*[0-9a-f]{8,32}\s*$", "", text).rstrip()
    target.write_text(text + "\n" + FINGERPRINT_PREFIX + fp + "\n", encoding="utf-8")


def load_engine_template() -> str:
    text = (ASSETS / "engine_preload.js").read_text(encoding="utf-8")
    if "agy-zh 增强规则" in text:
        return text
    if ENGINE_ANCHOR not in text:
        raise SystemExit("引擎模板结构变化：找不到插入锚点，请更新 assets/engine_preload.js")
    return text.replace(ENGINE_ANCHOR, ENGINE_ANCHOR + ENGINE_EXTRA, 1)


# ---------------------------------------------------------------- 补丁

def patch_collector(dist_dir: Path) -> None:
    """在 dist/preload.js 末尾追加漏翻收集器。"""
    collector = (ASSETS / "collector.js").read_text(encoding="utf-8")
    target = dist_dir / "preload.js"
    text = target.read_text(encoding="utf-8")
    marker = "/* ===== Antigravity 汉化 · 漏翻文案收集器"
    idx = text.find(marker)
    if idx == -1:
        idx = text.find("Antigravity 汉化 · 漏翻文案收集器")
    if idx != -1:
        text = text[:idx].rstrip()
    target.write_text(text + "\n\n" + collector, encoding="utf-8")


def patch_accounts_preload(dist_dir: Path) -> None:
    """在 dist/preload.js 末尾追加左侧边栏多账号切换 UI。"""
    src_path = ASSETS / ACCOUNTS_PRELOAD_FILE
    if not src_path.is_file():
        return
    ui_code = src_path.read_text(encoding="utf-8")
    target = dist_dir / "preload.js"
    text = target.read_text(encoding="utf-8")
    marker = "/* ===== Antigravity 多账号切换 · 左侧边栏 UI"
    idx = text.find(marker)
    if idx != -1:
        text = text[:idx].rstrip()
    target.write_text(text + "\n\n" + ui_code, encoding="utf-8")


def _find_matching_brace(text: str, open_idx: int) -> int:
    """从 open_idx ('{') 出发查找匹配的 '}'，跳过字符串与注释。"""
    n = len(text)
    depth = 0
    i = open_idx
    in_str = ""
    in_line_comment = False
    in_block_comment = False
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if in_line_comment:
            if ch == "\n":
                in_line_comment = False
            i += 1
            continue
        if in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                i += 2
            else:
                i += 1
            continue
        if in_str:
            if ch == "\\":
                i += 2
                continue
            if ch == in_str:
                in_str = ""
            i += 1
            continue
        if ch == "/" and nxt == "/":
            in_line_comment = True
            i += 2
            continue
        if ch == "/" and nxt == "*":
            in_block_comment = True
            i += 2
            continue
        if ch in ("'", '"', "`"):
            in_str = ch
            i += 1
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def patch_main_accounts_host(dist_dir: Path) -> None:
    """在 dist/main.js 挂接全局热重启桥 global.__agyAccountsHost（失败时自动回退整应用重启）。"""
    main_path = dist_dir / "main.js"
    text = main_path.read_text(encoding="utf-8")
    if "AGY_ACCOUNTS_HOST_START" in text:
        return
    pat = re.compile(
        r"([ \t]*)handle\s*=\s*await\s*\(0,\s*([A-Za-z_$][\w$]*)\.startAndMonitorLanguageServer\)\(\s*targetPort\s*,\s*csrf\s*,\s*\{"
    )
    m = pat.search(text)
    if not m:
        print("  ! 提示：未在 dist/main.js 匹配到 startAndMonitorLanguageServer，多账号切换将自动使用整应用重启模式")
        return
    indent = m.group(1)
    ls_mod = m.group(2)
    brace_open = m.end() - 1
    brace_close = _find_matching_brace(text, brace_open)
    if brace_close == -1:
        print("  ! 提示：dist/main.js 选项块括号未闭合，跳过热重启桥注入")
        return
    tail = text[brace_close + 1 : brace_close + 10]
    tail_m = re.match(r"\s*\)\s*;", tail)
    if not tail_m:
        print("  ! 提示：dist/main.js startAndMonitorLanguageServer 结尾结构变化，跳过热重启桥注入")
        return
    stmt_end = brace_close + 1 + tail_m.end()
    opts_obj = text[brace_open : brace_close + 1]

    # 在 onPortChanged 内支持：
    # 1) 切换账号时将本地 Hub 窗口重置至新端口首页（__agyGoHome）；
    # 2) 切换账号时延迟重载 Hub 窗口（__agyDeferReloadOnNextPort），等 language_server 完成
    #    postAuthInit 与模型列表拉取后再重载，避免热态渲染进程过早调用 GetUserStatus 触发
    #    "Auth mode is unspecified, skipping fetchAvailableModels" 导致空模型缓存锁死。
    url_pat = re.compile(
        r"([ \t]*)for\s*\(\s*const\s+win\s+of\s+windows\s*\)\s*\{([\s\S]*?)const\s+targetUrl\s*=\s*(\(0,\s*[A-Za-z_$][\w$]*\.buildLsRestartWindowUrl\)\(currentUrl,\s*newBaseUrl\));"
    )
    opts_patched, n_sub = url_pat.subn(
        lambda um: (
            f"{um.group(1)}const __agyGoHome = __agyForceHomeOnNextPort;\n"
            f"{um.group(1)}__agyForceHomeOnNextPort = false;\n"
            f"{um.group(1)}for (const win of windows) {{{um.group(2)}"
            f"const targetUrl = __agyGoHome ? `${{newBaseUrl}}/` : {um.group(3)};"
        ),
        opts_obj,
        count=1,
    )
    if n_sub == 0:
        opts_patched = opts_obj

    base_url_m = re.search(r"const\s+newBaseUrl\s*=\s*([^;]+);", opts_patched)
    headless_m = re.search(r"([ \t]*)if\s*\(\s*!HEADLESS\s*\)\s*\{", opts_patched)
    supports_defer_reload = False
    if base_url_m and headless_m:
        h_open = headless_m.end() - 1
        h_close = _find_matching_brace(opts_patched, h_open)
        if h_close != -1:
            h_indent = headless_m.group(1)
            headless_block = opts_patched[headless_m.start() : h_close + 1]
            reload_base_expr = re.sub(r"\bnewPort\b", "reloadPort", base_url_m.group(1).strip())
            wrapped_headless = (
                f"{h_indent}__agyReloadWindowsFn = (reloadPort, forceHome) => {{\n"
                f"{h_indent}    const newBaseUrl = {reload_base_expr};\n"
                f"{h_indent}    if (forceHome) {{\n"
                f"{h_indent}        __agyForceHomeOnNextPort = true;\n"
                f"{h_indent}        try {{ mendelFlagSync?.refresh?.(); }} catch (_e) {{}}\n"
                f"{h_indent}    }}\n"
                f"{headless_block}\n"
                f"{h_indent}}};\n"
                f"{h_indent}if (__agyDeferReloadOnNextPort) {{\n"
                f"{h_indent}    __agyDeferReloadOnNextPort = false;\n"
                f"{h_indent}    console.log(`[agy-accounts] Deferred Hub window reload on port ${{newPort}} until language server models are ready`);\n"
                f"{h_indent}}} else {{\n"
                f"{h_indent}    __agyReloadWindowsFn(newPort, false);\n"
                f"{h_indent}}}"
            )
            opts_patched = opts_patched[: headless_m.start()] + wrapped_headless + opts_patched[h_close + 1 :]
            supports_defer_reload = True

    defer_flag_js = "true" if supports_defer_reload else "false"
    replacement = (
        f"{indent}// --- AGY_ACCOUNTS_HOST_START ---\n"
        f"{indent}let __agyForceHomeOnNextPort = false;\n"
        f"{indent}let __agyDeferReloadOnNextPort = false;\n"
        f"{indent}let __agyReloadWindowsFn = null;\n"
        f"{indent}const __agyLsOpts = {opts_patched};\n"
        f"{indent}global.__agyAccountsHost = {{\n"
        f"{indent}    supportsDeferredReload: {defer_flag_js},\n"
        f"{indent}    getStorageManager: () => storageManager,\n"
        f"{indent}    getCsrfToken: () => csrf,\n"
        f"{indent}    getPort: () => (handle && handle.port) || 0,\n"
        f"{indent}    reloadWindows: (port, goHome) => {{\n"
        f"{indent}        if (typeof __agyReloadWindowsFn === 'function' && port > 0) {{\n"
        f"{indent}            __agyReloadWindowsFn(port, Boolean(goHome));\n"
        f"{indent}        }}\n"
        f"{indent}    }},\n"
        f"{indent}    restartLanguageServer: async (beforeStartFn, opts) => {{\n"
        f"{indent}        await (0, {ls_mod}.killLanguageServer)();\n"
        f"{indent}        let hookErr = null;\n"
        f"{indent}        try {{\n"
        f"{indent}            if (typeof beforeStartFn === 'function') {{\n"
        f"{indent}                await beforeStartFn();\n"
        f"{indent}            }}\n"
        f"{indent}        }} catch (e) {{\n"
        f"{indent}            hookErr = e;\n"
        f"{indent}        }}\n"
        f"{indent}        const deferReload = Boolean({defer_flag_js} && !hookErr && opts && opts.deferWindowReload);\n"
        f"{indent}        if (deferReload) {{\n"
        f"{indent}            __agyDeferReloadOnNextPort = true;\n"
        f"{indent}        }} else if (!hookErr && opts && opts.resetToHome) {{\n"
        f"{indent}            __agyForceHomeOnNextPort = true;\n"
        f"{indent}        }}\n"
        f"{indent}        try {{\n"
        f"{indent}            handle = await (0, {ls_mod}.startAndMonitorLanguageServer)(targetPort, csrf, __agyLsOpts);\n"
        f"{indent}        }} finally {{\n"
        f"{indent}            __agyDeferReloadOnNextPort = false;\n"
        f"{indent}        }}\n"
        f"{indent}        if (hookErr) {{\n"
        f"{indent}            if (deferReload && typeof __agyReloadWindowsFn === 'function' && handle && handle.port) {{\n"
        f"{indent}                __agyReloadWindowsFn(handle.port, false);\n"
        f"{indent}            }}\n"
        f"{indent}            throw hookErr;\n"
        f"{indent}        }}\n"
        f"{indent}        return handle.port;\n"
        f"{indent}    }},\n"
        f"{indent}}};\n"
        f"{indent}handle = await (0, {ls_mod}.startAndMonitorLanguageServer)(targetPort, csrf, __agyLsOpts);\n"
        f"{indent}// --- AGY_ACCOUNTS_HOST_END ---"
    )
    main_path.write_text(text[: m.start()] + replacement + text[stmt_end:], encoding="utf-8")


def patch_main_module(dist_dir: Path) -> list[str]:
    """把 agy-zh-main.js 与 agy-accounts-main.js 放进 dist/ 并在 main.js 顶部 require。"""
    added: list[str] = []
    module_src = (ASSETS / MAIN_MODULE).read_text(encoding="utf-8")
    (dist_dir / MAIN_MODULE).write_text(module_src, encoding="utf-8")
    added.append(MAIN_MODULE)

    acct_src = ASSETS / ACCOUNTS_MAIN_MODULE
    if acct_src.is_file():
        (dist_dir / ACCOUNTS_MAIN_MODULE).write_text(acct_src.read_text(encoding="utf-8"), encoding="utf-8")
        added.append(ACCOUNTS_MAIN_MODULE)

    main_path = dist_dir / "main.js"
    text = main_path.read_text(encoding="utf-8")
    marker = "require('./agy-zh-main.js')"
    if marker not in text:
        strict_m = re.search(r"""^(['"]use strict['"];\r?\n)""", text)
        if strict_m:
            anchor = strict_m.group(1)
            eol = "\r\n" if anchor.endswith("\r\n") else "\n"
            main_path.write_text(text[: strict_m.end()] + marker + ";" + eol + text[strict_m.end() :], encoding="utf-8")
        else:
            main_path.write_text(f"'use strict';\n{marker};\n" + text, encoding="utf-8")

    try:
        patch_main_accounts_host(dist_dir)
    except Exception as exc:
        print(f"  ! 提示：注入热重启桥异常（自动降级整应用重启模式）：{exc}")
    return added


def retarget_upstream_links(dist_dir: Path) -> list[str]:
    """把上游硬编码的仓库/API 地址重定向到本项目仓库（设置页更新卡片用）。"""
    touched: list[str] = []
    for path in sorted(dist_dir.rglob("*.js")):
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        if UPSTREAM_API not in text and UPSTREAM_REPO not in text:
            continue
        new_text = text.replace(UPSTREAM_API, GITHUB_API_BASE).replace(UPSTREAM_REPO, GITHUB_REPO)
        if new_text != text:
            path.write_text(new_text, encoding="utf-8")
            touched.append(str(path.relative_to(dist_dir)).replace("\\", "/"))
    return touched


def sync_patch_version(dist_dir: Path, app_ver: str) -> list[str]:
    """让补丁展示版本跟随实际上被汉化的客户端版本（上游常量里写死的是 2.34.0）。"""
    pat_meta = re.compile(r'("patchVersion"\s*:\s*")([^"]*)(")')
    pat_var = re.compile(r'(const __agyZhPatchVer = ")([^"]*)(")')
    touched: list[str] = []
    for path in sorted(dist_dir.rglob("*.js")):
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        new_text = pat_meta.sub(lambda m: m.group(1) + app_ver + m.group(3), text)
        new_text = pat_var.sub(lambda m: m.group(1) + app_ver + m.group(3), new_text)
        if new_text != text:
            path.write_text(new_text, encoding="utf-8")
            touched.append(str(path.relative_to(dist_dir)).replace("\\", "/"))
    return touched


def _collect_exported_funcs(dist_dir: Path) -> dict[str, set[str]]:
    """记录原版 dist/*.js 中 `exports.X = X;` 对应已声明的函数名，用于补丁后防吞函数门禁。"""
    exp_re = re.compile(r"\bexports\.([A-Za-z_$][\w$]*)\s*=\s*\1\s*;")
    out: dict[str, set[str]] = {}
    for p in dist_dir.rglob("*.js"):
        txt = p.read_text(encoding="utf-8", errors="ignore")
        names = {
            name
            for name in exp_re.findall(txt)
            if re.search(rf"\b(?:async\s+)?function\s+{re.escape(name)}\s*\(", txt)
        }
        if names:
            out[str(p.relative_to(dist_dir)).replace("\\", "/")] = names
    return out


def _verify_exported_funcs(dist_dir: Path, baseline: dict[str, set[str]], touched: list[str]) -> None:
    """校验补丁未意外吞掉任何已导出的顶层函数声明（防 ReferenceError 启动崩溃）。"""
    for rel in sorted(set(touched)):
        names = baseline.get(rel)
        if not names:
            continue
        p = dist_dir / rel
        if not p.is_file():
            continue
        txt = p.read_text(encoding="utf-8", errors="ignore")
        missing = [
            name for name in sorted(names)
            if not re.search(rf"\b(?:async\s+)?function\s+{re.escape(name)}\s*\(", txt)
        ]
        if missing:
            raise RuntimeError(
                f"补丁破坏了 dist/{rel} 的导出函数声明，已中止打包: {', '.join(missing)}"
            )


def patch_all(
    extracted_dir: Path,
    engine_template: str,
    dictionary: dict[str, str],
    app_ver: str,
    block_auto_update: bool = False,
) -> list[str]:
    touched = apply_all_patches(
        extracted_dir,
        engine_template=engine_template,
        dictionary=dictionary,
        block_auto_update=block_auto_update,
        is_test_preview=False,
    )
    dist_dir = extracted_dir / "dist"
    patch_collector(dist_dir)
    patch_accounts_preload(dist_dir)
    stamp_fingerprint(dist_dir, compute_patch_fingerprint())
    main_modules = patch_main_module(dist_dir)
    touched += retarget_upstream_links(dist_dir)
    touched += sync_patch_version(dist_dir, app_ver)
    return touched + main_modules


# ---------------------------------------------------------------- 构建

def build_localized(
    source_asar: Path,
    out_asar: Path,
    workdir: Path | None = None,
    block_auto_update: bool = False,
) -> dict:
    dictionary = load_dictionary()
    engine_template = load_engine_template()
    header, _base, _unpacked = read_header(source_asar)
    unpacked_files = collect_unpacked_paths(header)
    app_ver = read_asar_version(source_asar)

    tmp_path = Path(workdir) if workdir else Path(tempfile.mkdtemp(prefix="agy_zh_"))
    tmp_path.mkdir(parents=True, exist_ok=True)
    extracted = tmp_path / "extracted"
    packed = tmp_path / "app.asar"
    if extracted.exists():
        shutil.rmtree(extracted)
    if packed.exists():
        packed.unlink()
    if True:
        print(f"[1/5] 解包原版 asar (v{app_ver}, {len(unpacked_files)} 个 unpacked 文件)…")
        extract_asar(source_asar, extracted)
        exported_baseline = _collect_exported_funcs(extracted / "dist")

        print(f"[2/5] 打补丁（词典 {len(dictionary)} 条）…")
        touched = patch_all(extracted, engine_template, dictionary, app_ver, block_auto_update)

        print(f"[3/5] 校验 {len(touched)} 个 JS 模块语法与导出完整性…")
        _verify_exported_funcs(extracted / "dist", exported_baseline, touched)
        if shutil.which("node"):
            verify_js_syntax(extracted, touched)
        else:
            print("      未找到 Node.js，跳过语法校验（不影响安装结果）")

        print("[4/5] 重新打包 asar…")
        effective_unpack_dirs = () if unpacked_files else UNPACK_DIRS
        pack_asar(extracted, packed, unpack_dirs=effective_unpack_dirs, unpack_files=unpacked_files)
        _h, _b, _count = read_header(packed)
        new_unpacked = collect_unpacked_paths(_h)
        if unpacked_files and new_unpacked != unpacked_files:
            only_old = sorted(unpacked_files - new_unpacked)
            only_new = sorted(new_unpacked - unpacked_files)
            print("  ! unpacked 集合差异：")
            for p in only_old[:10]:
                print(f"      仅原版: {p}")
            for p in only_new[:10]:
                print(f"      仅新版: {p}")
            raise SystemExit(
                f"unpacked 文件集合不一致: 原 {len(unpacked_files)} / 新 {len(new_unpacked)}"
            )

        out_asar.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(packed, out_asar)
        packed_unpacked = packed.with_name(packed.name + ".unpacked")
        if packed_unpacked.exists():
            shutil.copytree(
                packed_unpacked,
                out_asar.with_name(out_asar.name + ".unpacked"),
                symlinks=True,
                dirs_exist_ok=True,
            )

    print("[5/5] 完成")
    return {
        "version": app_ver,
        "dict_entries": len(dictionary),
        "md5": compute_integrity(out_asar)["hash"][:16],
        "path": str(out_asar),
    }


# ---------------------------------------------------------------- 进程

def antigravity_running() -> bool:
    try:
        if os.name == "nt":
            out = subprocess.run(
                ["tasklist", "/FI", "IMAGENAME eq Antigravity.exe", "/NH"],
                capture_output=True, text=True, errors="ignore", timeout=15,
            ).stdout
            return "Antigravity.exe" in out
        out = subprocess.run(["pgrep", "-f", "Antigravity"], capture_output=True, text=True, timeout=10).stdout
        return bool(out.strip())
    except Exception:
        return False


def close_antigravity() -> None:
    print("[关闭] 正在退出 Antigravity…")
    if os.name == "nt":
        subprocess.run(["taskkill", "/IM", "Antigravity.exe", "/T", "/F"], capture_output=True, timeout=30)
        subprocess.run(["taskkill", "/IM", "language_server.exe", "/F"], capture_output=True, timeout=15)
    else:
        subprocess.run(["pkill", "-f", "Antigravity"], capture_output=True, timeout=30)
    for _ in range(25):
        if not antigravity_running():
            break
        time.sleep(0.2)


# ---------------------------------------------------------------- 命令

def deploy(built_asar: Path, built_unpacked: Path | None, target_asar: Path) -> None:
    target_unpacked = target_asar.with_name(target_asar.name + ".unpacked")
    last_err: Exception | None = None
    for attempt in range(12):
        try:
            shutil.copy2(built_asar, target_asar)
            last_err = None
            break
        except PermissionError as exc:
            last_err = exc
            time.sleep(0.5)
    if last_err is not None:
        raise SystemExit("写入 app.asar 失败：请完全退出 Antigravity 后重试（或加 --close）。")
    if built_unpacked and built_unpacked.exists():
        shutil.copytree(built_unpacked, target_unpacked, symlinks=True, dirs_exist_ok=True)


def cmd_install(args) -> int:
    target_asar, exe = discover_installation(args.app_dir, args.asar)
    print(f"安装目录: {target_asar.parent}")
    if antigravity_running():
        if args.close:
            close_antigravity()
        else:
            print("Antigravity 正在运行，请先完全退出（或加 --close 自动关闭）。")
            return 2

    backup = target_asar.with_name(target_asar.name + BACKUP_SUFFIX)
    target_ver = read_asar_version(target_asar)
    target_localized = is_asar_localized(target_asar)

    if not target_localized:
        # 官方更新会把 app.asar 换成新版本：旧备份不能再当补丁源，否则版本错配
        if backup.exists():
            backup_ver = read_asar_version(backup)
            if backup_ver != target_ver:
                archived = backup.with_name(f"{backup.name}.{backup_ver}")
                shutil.move(str(backup), str(archived))
                print(f"[备份] 客户端已从 v{backup_ver} 升级到 v{target_ver}，旧备份另存为 {archived.name}")
        if not backup.exists():
            print(f"[备份] 保存当前原版 asar -> {backup.name} (v{target_ver})")
            shutil.copy2(target_asar, backup)
        source = backup
        print(f"[源] 使用当前版本原始备份 {backup.name} (v{read_asar_version(backup)})")
    elif backup.exists() and not is_asar_localized(backup):
        if read_asar_version(backup) == target_ver:
            source = backup
            print(f"[源] 使用原始备份 {backup.name} (v{read_asar_version(backup)})")
        else:
            source = target_asar
            print("[源] 备份版本与当前客户端不一致，改为在已汉化文件上幂等重打补丁")
    else:
        source = target_asar
        print("[源] 目标已含汉化补丁，直接在其上重新打补丁（幂等）")

    out = Path(tempfile.gettempdir()) / "agy-zh-app.asar"
    info = build_localized(source, out, block_auto_update=getattr(args, "block_auto_update", False))
    deploy(out, out.with_name(out.name + ".unpacked"), target_asar)

    launcher_res = None
    if os.name == "nt" and not getattr(args, "no_launcher", False):
        try:
            launcher_res = launcher_mod.install_launcher(
                ROOT,
                exe,
                proxy_spec=getattr(args, "proxy", None),
                take_over_shortcuts=True,
            )
        except Exception as exc:
            print(f"[警告] 代理启动器配置未完成（不影响汉化生效）：{exc}")

    print(
        "\n汉化完成！\n"
        f"  版本      : {info['version']}\n"
        f"  词条      : {info['dict_entries']}\n"
        f"  词典指纹  : {compute_patch_fingerprint()} (asar:{info['md5']})\n"
        f"  可执行文件: {exe}\n"
        "  还原命令  : python install.py restore\n"
        "  漏翻清单  : %APPDATA%\\Antigravity\\agy-zh\\missing.jsonl"
    )
    if launcher_res and launcher_res.get("supported"):
        _print_launcher_summary(launcher_res)

    ls_ok, ls_path = launcher_mod.check_language_server(exe)
    if not ls_ok and ls_path:
        print(f"\n[警告] 未找到语言服务器 {ls_path}（可能被杀软误隔离），启动或登录会失败；请从杀软隔离区恢复或重跑官方安装包。")

    if not launcher_mod.detect_logged_in():
        print("\n[首次登录提示] 检测到本机尚未登录 Antigravity，安装完成后可直接走正常 Google 登录路径：")
        print("  1. 确保你的代理软件已运行（推荐同时开启系统代理或 TUN 模式，便于默认浏览器打开 Google 登录页；")
        print("     若未开系统代理，启动器会在首次启动时自动弹窗提供「临时开启系统代理协助登录」并在登录后恢复）")
        print("  2. 直接双击桌面「Antigravity」图标 → 点击「使用 Google 账号登录」完成浏览器授权")
        print("  3. 如登录遇阻，双击「工具箱-配置代理与还原.bat」选择【2】或运行 `python install.py doctor` 一键排查")

    if getattr(args, "launch", False) and os.name == "nt":
        if launcher_mod.launch_via_launcher(ROOT):
            print("\n已通过多代理启动器拉起 Antigravity…")
    return 0


def _print_launcher_summary(res: dict) -> None:
    print("\n代理启动器已融合部署（以后直接双击桌面 Antigravity 图标即可自动走代理 + 自动保持汉化）：")
    print(f"  启动器脚本: {res['scriptPath']}")
    print(f"  配置文件  : {res['configPath']}")
    mode = res.get("proxyMode", "auto")
    url = res.get("proxyUrl", "")
    print(f"  代理模式  : {mode}" + (f" ({url})" if url else "（自动兼容 Clash / v2rayN / NekoBox / Sing-box / 系统代理 / TUN）"))
    probe = res.get("probe") or {}
    if probe.get("mode") == "proxy":
        print(f"  当前探测  : 已命中 {probe.get('primaryUrl')} [来源: {probe.get('source')}]")
    elif probe.get("mode") == "direct":
        print(f"  当前探测  : 直连 / TUN 模式 [来源: {probe.get('source')}]")
    else:
        print("  当前探测  : 暂未检测到运行中的代理（启动前开启代理软件会自动识别，或弹窗手动输入端口）")
    shortcuts = res.get("shortcuts") or []
    if shortcuts:
        print(f"  快捷方式  : 已自动配置 {len(shortcuts)} 个入口")
        for sc in shortcuts:
            tag = "新建" if sc.get("action") == "created" else "接管"
            print(f"              - [{tag}] {sc.get('path')}")


def cmd_restore(args) -> int:
    target_asar, exe = discover_installation(args.app_dir, args.asar)
    backup = target_asar.with_name(target_asar.name + BACKUP_SUFFIX)
    if not backup.exists():
        print("未找到原始备份，无法还原。")
        return 2
    if antigravity_running():
        if args.close:
            close_antigravity()
        else:
            print("Antigravity 正在运行，请先完全退出（或加 --close 自动关闭）。")
            return 2
    shutil.copy2(backup, target_asar)
    print(f"已还原官方原版: {target_asar}")
    if os.name == "nt" and not getattr(args, "keep_launcher", False):
        restored = launcher_mod.restore_shortcuts(exe)
        if restored:
            print(f"已还原 {len(restored)} 个快捷方式指向原版 Antigravity.exe：")
            for p in restored:
                print(f"  - {p}")
    return 0


def cmd_launcher(args) -> int:
    if os.name != "nt":
        print("Windows 快捷方式启动器仅适用于 Windows；macOS / Linux 请使用 `python3 install.py proxy --probe`。")
        return 0
    _target_asar, exe = discover_installation(args.app_dir, args.asar)
    if getattr(args, "uninstall", False):
        restored = launcher_mod.restore_shortcuts(exe)
        if restored:
            print(f"已还原 {len(restored)} 个快捷方式回原版 Antigravity.exe：")
            for p in restored:
                print(f"  - {p}")
        else:
            print("未找到需要还原的快捷方式备份。")
        return 0

    res = launcher_mod.install_launcher(
        ROOT,
        exe,
        proxy_spec=getattr(args, "proxy", None),
        take_over_shortcuts=not getattr(args, "no_shortcuts", False),
    )
    _print_launcher_summary(res)
    return 0


def cmd_proxy(args) -> int:
    if getattr(args, "gui", False):
        return launcher_mod.open_proxy_gui(ROOT)

    if getattr(args, "set_proxy", None) is not None:
        mode, url = launcher_mod.parse_proxy_spec(args.set_proxy)
        cfg = launcher_mod.load_config()
        cfg["proxyMode"] = mode
        cfg["proxyUrl"] = url
        p = launcher_mod.save_config(cfg)
        print(f"已更新代理配置 ({p}): mode={mode}" + (f", url={url}" if url else ""))

    if os.name == "nt":
        ps1 = launcher_mod.launcher_script_path()
        if not ps1.is_file():
            ps1 = ROOT / "tools" / "launcher" / launcher_mod.LAUNCHER_SCRIPT_NAME
        res = launcher_mod.probe_proxy_windows(ps1, proxy_override=getattr(args, "test_url", "") or "")
        if not res:
            print("代理探测未返回结果，请先运行 `python install.py launcher` 部署启动器。")
            return 1
        if getattr(args, "json", False):
            print(json.dumps(res, ensure_ascii=True))
            return 0
        px = res.get("proxy") or {}
        print(f"当前代理模式: {res.get('proxyMode')}")
        print(f"探测结果    : mode={px.get('mode')}  source={px.get('source')}")
        if px.get("primaryUrl"):
            print(f"代理地址    : {px.get('primaryUrl')}")
        if px.get("httpUrl"):
            print(f"HTTP 代理   : {px.get('httpUrl')}")
        if px.get("socksUrl"):
            print(f"SOCKS5 代理 : {px.get('socksUrl')}")
        if px.get("detail"):
            print(f"说明        : {px.get('detail')}")
        return 0

    found = launcher_mod.probe_proxy_cross_platform()
    if getattr(args, "json", False):
        print(json.dumps({"proxies": found}, ensure_ascii=True))
        return 0
    if not found:
        print("未检测到本机常见代理端口（若使用 TUN/VPN 可直接启动 Antigravity）。")
        return 0
    print("检测到本机可用代理：")
    for item in found:
        print(f"  - {item['url']}  [{item['source']}]")
    best = found[0]["url"]
    print(f"\n启动示例: HTTPS_PROXY={best} HTTP_PROXY={best} antigravity --proxy-server={best}")
    return 0


def cmd_doctor(args) -> int:
    try:
        _target_asar, exe = discover_installation(args.app_dir, args.asar)
    except FileNotFoundError:
        exe = None
    report = launcher_mod.run_login_doctor(ROOT, exe)
    if getattr(args, "json", False):
        print(json.dumps(report, ensure_ascii=True))
        return 0 if report["readyForLogin"] else 1

    print("=== Antigravity 首次登录与代理链路诊断 ===")
    print(f"1. 客户端与语言服务器 : {'正常' if report['languageServerOk'] else '异常（缺失 language_server）'} ({report['languageServerPath'] or '未找到 Antigravity'})")
    print(f"2. 登录状态           : {'已登录' if report['loggedIn'] else '首次未登录（新装状态）'}")
    px = report["proxy"]
    px_desc = f"{px.get('mode')} | {px.get('primaryUrl') or '-'} [来源: {px.get('source')}]"
    print(f"3. 代理自动探测       : {px_desc}")
    ga = report["googleAccounts"]
    go = report["googleOAuth"]
    ga_txt = "跳过(纯SOCKS5)" if ga.get("skipped") else (f"通畅 ({ga.get('detail')}, {ga.get('ms')}ms)" if ga.get("ok") else f"不通 ({ga.get('detail')})")
    go_txt = "跳过(纯SOCKS5)" if go.get("skipped") else (f"通畅 ({go.get('detail')}, {go.get('ms')}ms)" if go.get("ok") else f"不通 ({go.get('detail')})")
    print(f"4. Google 登录页连通  : accounts.google.com -> {ga_txt}")
    print(f"   Google OAuth 端点  : oauth2.googleapis.com -> {go_txt}")
    if os.name == "nt":
        sys_p = f"已开启 ({report['systemProxyServer']})" if report["systemProxyEnabled"] else "未开启"
        print(f"5. 浏览器登录链路     : 系统代理={sys_p} | 浏览器可访Google={'是' if report['browserLoginReady'] else '否（首次登录时启动器将弹窗提供临时系统代理护航）'}")
        print(f"6. Loopback 回调放行  : {'正常' if report['loopbackBypassOk'] else '异常（缺少 localhost/127.* 放行）'} | 协议注册={'正常' if report['protocolRegistered'] else '未注册'}")

    if report["issues"]:
        print("\n发现以下需要注意的项目：")
        for i, item in enumerate(report["issues"], 1):
            print(f"  {i}. {item}")
        return 1

    print("\n[通过] 登录与代理全链路就绪！直接双击桌面「Antigravity」图标即可正常登录与使用。")
    return 0


def cmd_reset_login(args) -> int:
    if antigravity_running():
        if args.close:
            close_antigravity()
        else:
            print("Antigravity 正在运行，请先完全退出（或加 --close 自动关闭）。")
            return 2
    res = launcher_mod.reset_login_state()
    if res["archived"]:
        print("已安全归档本地登录缓存（你的对话记录与项目文件均完整保留）：")
        for item in res["archived"]:
            print(f"  - {item}")
        print(f"备份位置: {res['backupDir']}")
    else:
        print("未发现残留的本地登录缓存文件。")
    print(
        "\n解除「Further action is required / 前往验证」死循环建议步骤：\n"
        "  1. 代理软件切换至美/日/新加坡等稳定低复用节点，并开启【系统代理】或【TUN 模式】\n"
        "  2. 浏览器访问 https://myaccount.google.com/permissions 移除旧的 Antigravity / Google Code Assist 授权\n"
        "  3. 双击桌面「Antigravity」重新登录；若弹出验证，确保浏览器当前登录的是【同一个 Google 账号】并完成设备/短信验证，再点「重新登录」"
    )
    return 0


def state_dir() -> Path:
    """漏翻收集文件的目录（与 Electron 的 app.getPath('userData') 对齐）。"""
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming")))
        return base / "Antigravity" / "agy-zh"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Antigravity" / "agy-zh"
    return Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config"))) / "Antigravity" / "agy-zh"


def read_accounts_vault_summary() -> dict:
    """读取多账号本地保险箱的非敏感元数据摘要（绝不读取或输出加密凭据字段）。"""
    vp = state_dir() / "accounts.vault.json"
    if not vp.is_file():
        return {"vaultFile": str(vp), "exists": False, "activeAccountId": None, "accounts": []}
    try:
        raw = json.loads(vp.read_text(encoding="utf-8"))
        active_id = raw.get("activeAccountId")
        accounts = []
        for item in raw.get("accounts", []):
            if not isinstance(item, dict) or not item.get("id"):
                continue
            accounts.append({
                "id": item.get("id"),
                "email": item.get("email", ""),
                "label": item.get("label", ""),
                "authMethod": item.get("authMethod", "consumer"),
                "isGcpTos": bool(item.get("isGcpTos", False)),
                "isActive": bool(active_id and item.get("id") == active_id),
                "lastUsedAt": item.get("lastUsedAt", 0),
            })
        return {
            "vaultFile": str(vp),
            "exists": True,
            "activeAccountId": active_id,
            "accounts": accounts,
        }
    except Exception as exc:
        return {"vaultFile": str(vp), "exists": True, "error": str(exc), "activeAccountId": None, "accounts": []}


def cmd_accounts(args) -> int:
    summary = read_accounts_vault_summary()
    if getattr(args, "json", False):
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0
    print(f"多账号保险箱 : {summary['vaultFile']}")
    accts = summary.get("accounts") or []
    if not accts:
        print("已保存账号   : 0（启动 Antigravity 登录后会自动收录，或在左侧边栏点账号卡片添加）")
        return 0
    print(f"已保存账号   : {len(accts)} 个")
    for a in accts:
        mark = "* [当前]" if a.get("isActive") else "  "
        label = f" ({a['label']})" if a.get("label") else ""
        gcp = " [GCP]" if a.get("isGcpTos") else ""
        print(f"  {mark} {a.get('email') or a.get('id')}{label}{gcp}")
    return 0


def cmd_status(args) -> int:
    target_asar, exe = discover_installation(args.app_dir, args.asar)
    backup = target_asar.with_name(target_asar.name + BACKUP_SUFFIX)
    dictionary = load_dictionary()
    missing_file = state_dir() / "missing.jsonl"
    localized = is_asar_localized(target_asar)
    app_ver = read_asar_version(target_asar)
    running = antigravity_running()
    dict_hash = compute_patch_fingerprint()
    installed_hash = read_installed_fingerprint(target_asar) if localized else ""
    # 兼容尚未写入指纹的旧版已汉化客户端：只有明确存在不同指纹或尚未汉化时才标记 needsUpdate
    needs_update = (not localized) or (bool(installed_hash) and installed_hash != dict_hash)
    lstat = launcher_mod.launcher_status()
    logged_in = launcher_mod.detect_logged_in()
    ls_ok, _ls_path = launcher_mod.check_language_server(exe)
    missing_lines = 0
    if missing_file.exists():
        missing_lines = sum(1 for _ in missing_file.open("r", encoding="utf-8", errors="ignore"))
    vault_summary = read_accounts_vault_summary()
    saved_accounts_count = len(vault_summary.get("accounts") or [])

    if getattr(args, "json", False):
        print(json.dumps(
            {
                "asar": str(target_asar),
                "exe": str(exe) if exe else "",
                "appVersion": app_ver,
                "localized": bool(localized),
                "dictHash": dict_hash,
                "installedDictHash": installed_hash,
                "needsUpdate": bool(needs_update),
                "backup": backup.exists(),
                "dictEntries": len(dictionary),
                "running": bool(running),
                "loggedIn": bool(logged_in),
                "languageServerOk": bool(ls_ok),
                "missingFile": str(missing_file),
                "missingLines": missing_lines,
                "repo": GITHUB_REPO,
                "launcherInstalled": bool(lstat["installed"]),
                "launcherRuntime": bool(lstat["runtimeExists"]),
                "proxyMode": lstat["proxyMode"],
                "proxyUrl": lstat["proxyUrl"],
                "lastWorkingProxy": lstat["lastWorkingProxy"],
                "savedAccountsCount": saved_accounts_count,
                "activeAccountId": vault_summary.get("activeAccountId"),
            },
            ensure_ascii=True,
        ))
        return 0

    print(f"安装 asar    : {target_asar}")
    print(f"可执行文件   : {exe}")
    print(f"语言服务器   : {'正常' if ls_ok else '缺失（请检查杀软隔离区）'}")
    print(f"应用版本     : {app_ver}")
    print(f"登录状态     : {'已登录' if logged_in else '首次未登录'}")
    print(f"已汉化       : {'是' if localized else '否（官方原版）'}")
    print(f"词典指纹     : 当前 {dict_hash} / 已装 {installed_hash or '旧版无指纹'}")
    print(f"需要同步     : {'是' if needs_update else '否'}")
    print(f"原始备份     : {'存在' if backup.exists() else '无'}")
    print(f"词典词条     : {len(dictionary)}")
    print(f"仓库链接     : {GITHUB_REPO}")
    print(f"代理启动器   : {'已部署' if lstat['installed'] else '未部署'} (模式: {lstat['proxyMode']}" + (f", {lstat['proxyUrl']}" if lstat['proxyUrl'] else (f", 最近: {lstat['lastWorkingProxy']}" if lstat['lastWorkingProxy'] else "")) + ")")
    print(f"多账号切换   : 已启用（左侧边栏）· 本地保险箱已存 {saved_accounts_count} 个账号")
    print(f"进程运行中   : {'是' if running else '否'}")
    if missing_file.exists():
        print(f"漏翻收集     : {missing_file} ({missing_lines} 行)")
    else:
        print(f"漏翻收集     : 尚未生成 ({missing_file})")
    return 0


def cmd_build(args) -> int:
    target_asar, _exe = discover_installation(args.app_dir, args.asar)
    backup = target_asar.with_name(target_asar.name + BACKUP_SUFFIX)
    source = backup if backup.exists() and not is_asar_localized(backup) else target_asar
    info = build_localized(source, Path(args.out), block_auto_update=getattr(args, "block_auto_update", False))
    print(json.dumps(info, ensure_ascii=False, indent=2))
    return 0


def ensure_node() -> None:
    """让脚本在没有配置 PATH 的机器上也能找到 node（校验 JS 语法用）。"""
    if shutil.which("node"):
        return
    candidates = [
        Path(os.environ.get("PROGRAMFILES", "")) / "nodejs" / "node.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "nodejs" / "node.exe",
    ]
    candidates.extend(sorted((Path.home() / ".dsh" / "dsh-runtimes").glob("*/dependencies/node/bin/node.exe")))
    for exe in candidates:
        if exe.is_file():
            os.environ["PATH"] = str(exe.parent) + os.pathsep + os.environ.get("PATH", "")
            return


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Antigravity 中文汉化安装器")
    parser.add_argument("--app-dir", default=None, help="Antigravity 安装目录")
    parser.add_argument("--asar", default=None, help="直接指定 app.asar 路径")
    sub = parser.add_subparsers(dest="cmd", required=True)

    # 子命令也能直接带 --app-dir / --asar（应用内更新调用的是 `install --app-dir ...`）
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--app-dir", default=None, help="Antigravity 安装目录")
    common.add_argument("--asar", default=None, help="直接指定 app.asar 路径")

    p_install = sub.add_parser("install", parents=[common], help="安装/更新汉化（Windows 默认同时部署代理启动器与快捷方式）")
    p_install.add_argument("--close", action="store_true", help="自动关闭正在运行的 Antigravity")
    p_install.add_argument("--launch", action="store_true", help="安装完成后立即通过代理启动器启动 Antigravity")
    p_install.add_argument("--block-auto-update", action="store_true", help="禁止后台静默下载官方更新")
    p_install.add_argument("--no-launcher", action="store_true", help="仅汉化，不部署/更新 Windows 代理启动器与快捷方式")
    p_install.add_argument("--proxy", default=None, help="指定代理：auto / direct / http://127.0.0.1:7897 / socks5://127.0.0.1:10808")
    p_install.set_defaults(func=cmd_install)

    p_doctor = sub.add_parser("doctor", parents=[common], help="诊断首次 Google 登录、代理连通性、语言服务器与 OAuth 回调链路")
    p_doctor.add_argument("--json", action="store_true", help="以 JSON 输出诊断结果")
    p_doctor.set_defaults(func=cmd_doctor)

    p_reset_login = sub.add_parser("reset-login", help="归档清理本地登录缓存，打破 Verify 验证死循环（保留对话与项目）")
    p_reset_login.add_argument("--close", action="store_true", help="自动关闭正在运行的 Antigravity")
    p_reset_login.set_defaults(func=cmd_reset_login)

    p_accounts = sub.add_parser("accounts", help="查看多账号保险箱中已保存的账号摘要（不含凭据明文）")
    p_accounts.add_argument("--json", action="store_true", help="以 JSON 输出账号摘要")
    p_accounts.set_defaults(func=cmd_accounts)

    p_launcher = sub.add_parser("launcher", parents=[common], help="单独部署、刷新或卸载 Windows 代理启动器与快捷方式")
    p_launcher.add_argument("--proxy", default=None, help="设置代理模式：auto / direct / 代理地址")
    p_launcher.add_argument("--no-shortcuts", action="store_true", help="仅更新启动器与 runtime，不改动桌面/开始菜单快捷方式")
    p_launcher.add_argument("--uninstall", action="store_true", help="还原桌面/开始菜单快捷方式指向原版 Antigravity.exe")
    p_launcher.set_defaults(func=cmd_launcher)

    p_proxy = sub.add_parser("proxy", help="探测当前可用代理或修改代理配置")
    p_proxy.add_argument("--probe", action="store_true", help="探测本机代理（默认行为）")
    p_proxy.add_argument("--set", dest="set_proxy", default=None, help="设置代理：auto / direct / 代理地址")
    p_proxy.add_argument("--test", dest="test_url", default=None, help="临时测试指定代理地址")
    p_proxy.add_argument("--gui", action="store_true", help="打开 Windows 图形代理配置窗")
    p_proxy.add_argument("--json", action="store_true", help="以 JSON 输出探测结果")
    p_proxy.set_defaults(func=cmd_proxy)

    p_restore = sub.add_parser("restore", parents=[common], help="还原官方原版（Windows 默认同时还原快捷方式）")
    p_restore.add_argument("--close", action="store_true")
    p_restore.add_argument("--keep-launcher", action="store_true", help="还原英文原版但保留代理启动快捷方式")
    p_restore.set_defaults(func=cmd_restore)

    p_status = sub.add_parser("status", parents=[common], help="查看汉化状态")
    p_status.add_argument("--json", action="store_true", help="以 JSON 输出（供启动脚本解析）")
    p_status.set_defaults(func=cmd_status)

    p_build = sub.add_parser("build", parents=[common], help="只构建，不安装")
    p_build.add_argument("--out", required=True, help="输出 asar 路径")
    p_build.add_argument("--block-auto-update", action="store_true")
    p_build.set_defaults(func=cmd_build)

    args = parser.parse_args(argv)
    ensure_node()
    if sys.platform == "win32":
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
