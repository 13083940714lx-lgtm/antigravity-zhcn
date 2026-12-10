"""打包安装包并发布 GitHub Release。

用法:
    python tools/publish_release.py --version 2.35.1          # 打包 + 建 tag/release + 上传资产
    python tools/publish_release.py --version 2.35.1 --zip-only

需要本机已有 token: %LOCALAPPDATA%\\agy-zh\\.github-token（install 脚本创建 token 时写入）。
"""
import argparse
import json
import os
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SLUG = "13083940714lx-lgtm/antigravity-zhcn"
TOKEN_FILE = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "agy-zh" / ".github-token"

INCLUDE = [
    "一键安装并启动.bat",
    "工具箱-配置代理与还原.bat",
    "install.py",
    "launcher.py",
    "README.md",
    "README_EN.md",
    "LICENSE",
    "assets",
    "vendor",
    "tools",
]
SKIP_PARTS = {".git", "dist", "build", "__pycache__", "docs"}


def dict_entry_count() -> int:
    data = json.loads((ROOT / "assets" / "dict.json").read_text(encoding="utf-8"))
    ov = ROOT / "assets" / "overrides.json"
    if ov.is_file():
        data.update(json.loads(ov.read_text(encoding="utf-8")))
    return len(data)


def build_zip(out: Path, version: str) -> Path:
    root_name = f"antigravity-zhcn-{version}"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for item in INCLUDE:
            path = ROOT / item
            if path.is_file():
                zf.write(path, f"{root_name}/{item}")
            elif path.is_dir():
                for f in sorted(path.rglob("*")):
                    if not f.is_file():
                        continue
                    if SKIP_PARTS & set(f.parts) or "__pycache__" in f.parts:
                        continue
                    zf.write(f, f"{root_name}/{f.relative_to(ROOT).as_posix()}")
    return out


def notes(version: str) -> str:
    count = dict_entry_count()
    return f"""## Antigravity 中文汉化 + 多代理自动启动 + 左侧边栏多账号切换 v{version}

适配 **Antigravity 2.39.x（兼容 2.38.x / 2.37.x，Windows x64 / macOS / Linux）**，词库 **{count} 条**，集「界面级 DOM 热翻译」「左侧边栏多账号一键热切换」与「多代理自动启动器」于一体：一次安装后，直接双击桌面 `Antigravity` 图标即可自动识别本机代理、保持中文汉化，并在左侧边栏随时切换不同 Google 账号。

### 傻瓜式开箱即用（Windows，免装 Python）

1. 下载下方 `agy-zh-installer-{version}.zip` 并解压
2. **双击 `一键安装并启动.bat`**（仅此一步：无 Python 自动下载官方便携版 → 完成汉化与多账号注入 → 部署多代理启动器与桌面图标 → 3 秒自动启动 Antigravity）
3. **以后直接双击桌面 `Antigravity` 图标即可**（自动识别你的代理软件、官方更新后自动重新汉化，解压文件夹用完可删）

> 如需手动改代理端口、排查首次登录、重置验证缓存或还原英文原版，双击 `工具箱-配置代理与还原.bat`；macOS / Linux / 命令行用户可运行 `python3 install.py install --close`。

### 本版亮点

- **修复：彻底杜绝多账号切换时的串号覆写与 `userScope` 碰撞**：
  - **四层防串号护盾**（`assets/agy-accounts-main.js` + `install.py`）：凭据解析新增 `id_token` JWT 邮箱解码与 `refresh_token` SHA-256 摘要（不落盘明文）；采集凭据时以正在运行的 `language_server` `GetUserStatus` 服务端真实邮箱为最高权威，禁止在 `id_token_email` 缺失时用滞后的 `app_storage.json` 跨槽位覆写其他账号
  - **切号后服务端身份核验**：切换账号后自动比对 `GetUserStatus` 实际登录邮箱与目标槽位，若检测到历史串号立即标红「已串号·请重登」并校正活跃状态，不再循环污染
  - **`userScope` 碰撞自动隔离**：禁止把已被其他账号占用的 `userScope` 写入新槽位，切换时若检测到重复 `userScope` 自动清空交由客户端重建独立作用域
- **紧急修复：适配 Antigravity `v2.39.0`（彻底修复升级后 `ReferenceError: destroyTray is not defined` 启动崩溃）**：
  - 修复 `vendor/patches_main.py` 在 `v2.39.0` `dist/tray.js` 中跨函数误吞 `destroyTray` / `insertTrayMenuItem` / `updateTrayAgentCount` 的正则缺陷，改为优先精准替换 `formatRunningAgentsLabel()`，兜底正则严格限定在单语句块内
  - 在 `install.py` 打包阶段新增**导出函数完整性门禁**（`_verify_exported_funcs`）：对比打补丁前后的 `exports.X = X;` 声明，任意补丁误删导出函数均当场中止打包，杜绝损坏 `app.asar` 落盘
  - 将 `vendor/patches_main.py` 纳入 `compute_patch_fingerprint()`，主进程补丁修复也可自动触发启动器无感同步，并补齐 `v2.39.0` 桌面托盘文案 `Stop all desktop agents` → `停止所有桌面智能体`
- **词库扩容至 {count} 条 + v2.38.x 全量新增界面补齐**：
  - 补全 v2.38.0 新增设置项（隐藏姓名与邮箱、节日装点/飘雪开关）、侧边栏排序与归档提示、子智能体/团队协作/自动化提示、账号资格与网络异常文案，以及官方插件市场/Chrome DevTools 技能描述（+42 条静态词条）
  - 新增 15 条通用动态正则规则：支持紧凑时长格式（如 `4h49m27s` / `5m4s`）的第三方/个人配额重置提示、周/日限额、模型重试倒计时、`Show N More`、子智能体与任务计数、计时器倒计时/到期、智能体步骤摘要组合（Explored/Ran/Edited）与 `Updated HH:MM`
  - 适配 v2.38.0 重构后的桌面控制托盘模块（`dist/computer/computerTray.js`、`dist/computer/desktopTrayController.js`），补全托盘状态与通知汉化（保留旧版 `hud.js`/`hudState.js` 兼容）
- **修复：官方客户端更新后无需重装，双击图标即可自动恢复汉化（已在 `2.38.0` 实测）**：
  - **快捷方式防覆盖只读护盾 + 零黑框自愈计划任务**：阻止官方 NSIS 更新器把桌面/开始菜单 `Antigravity.lnk` 改回直连 `Antigravity.exe`，确保升级后双击图标依然自动走启动器（`restore` 还原时自动解除只读并清理计划任务）
  - **应用内更新接力守护**：在 `agy-zh-main.js` 挂接 `electron-updater` 退出更新事件，从本版起点击「重启以应用更新」后会自动等待 NSIS 安装完毕、修复快捷方式并重打汉化拉起中文版
  - **启动器底层加固**：改用 UTF-8 `System.Diagnostics.Process` 彻底修复 Windows PowerShell 5.1 下 `2>&1` 遇 stderr 警告异常中断与日志乱码，新增互斥锁防重复双击冲突 + 同步期间置顶进度浮窗
  - **跨版本补丁容错**：`install.py` 兼容 `dist/main.js` CRLF/LF、动态匹配新版 `unpacked` 集合并增加文件锁重试
- **修复：热切账号偶发「没有可用的模型」问题**：
  - 切换账号时暂缓重载窗口，先零 RPC 等待新语言服务器完成异步登录与模型列表初始化（`State refresh`），再通过本机 loopback 校验 `GetUserStatus` 模型非空后一次性重载窗口；若遇网络/代理波动导致空模型缓存自动静默重试一次，触发 Google 验证/资格拦截则立即放行验证页
- **全新：左侧边栏多账号一键热切换**：
  - 在主界面**左侧边栏底部（「设置」按钮正上方）**直接提供多账号卡片，启动自动加密收录当前已登录账号，支持内联备注名（`✎`）、手动同步（`↻`）与二次确认移除
  - 点 **`+ 添加 / 登录新账号`** 自动先保存当前号再切到原生 Google 登录页，新号登录后自动收录进列表
  - 点击列表任意账号 **2~4 秒原地热切换**（先保存最新刷新后的 `refresh_token` → 停止 `language_server` → 交换系统凭据 `gemini:antigravity`、`credential-user-scope` 与协议记录 → 原地重启语言服务并重载窗口，不关 Electron、不丢代理、不重复弹协议页、保留全部本地对话与项目）
  - 未登录或触发 Google `Verify` 验证页时，左下角自动显示兜底切换胶囊，一键切回其他正常账号
  - 所有 OAuth 凭据均通过 Electron `safeStorage`（Windows DPAPI / macOS Keychain / Linux libsecret）加密保存在本地 `%APPDATA%\\Antigravity\\agy-zh\\accounts.vault.json`，绝不落盘明文、不经命令行传参、不发往渲染进程
- **零依赖开箱即用（免装 Python）**：电脑未安装 Python 时自动拉取官方签名的便携版 Python 3.12（10.6 MB，国内镜像优先，不污染 PATH、不需管理员权限），根目录精简至 2 个直观入口，双击即全自动完成并启动
- **多代理软件零配置兼容**：支持 Windows 系统代理 / PAC、`AGY_PROXY`/`HTTPS_PROXY` 环境变量、代理进程端口反查、主流端口协议握手嗅探（HTTP `CONNECT` + SOCKS5），以及 TUN 虚拟网卡自动识别；兼容 Clash Verge Rev、Mihomo、FlClash、v2rayN、Xray、NekoBox/NekoRay、Sing-box、Hiddify、Karing、v2rayA、Shadowsocks 等各类代理工具
- **双击即走代理 + 自动保持汉化**：安装时将汉化运行期副本同步至 `%LOCALAPPDATA%\\AntigravityProxyLauncher\\runtime`（删掉下载解压包也照样可用），备份并接管桌面/开始菜单/任务栏的 `Antigravity.lnk`；每次双击自动检查官方更新与词典指纹，必要时静默重打补丁；客户端已在运行时原生唤起窗口不打扰
- **刚下载新用户首次登录护航**：未开系统代理时一键临时开启并自动放行 `localhost` 回调（登录后自动还原），双大小写代理环境变量 + `antigravity://` 深链零延迟直通，内置 6 项登录诊断（`python install.py doctor`）与安全重置登录缓存（`python install.py reset-login`）
- **词库扩充至 {count} 条**：补齐首次条款页、Google 二次验证/地区资格拦截页、AI Pro/Ultra 升级与配额提示、全局搜索占位词，以及短相对时间（`7m ago`/`2h ago`）、`N files changed`、`N/M steps` 等动态文案规则

### 常用命令

```bash
python install.py install --close --launch  # 汉化 + 多账号 + 自动代理启动器一键安装并直接启动
python install.py accounts                  # 查看本地加密保险箱已保存账号摘要（不含凭据明文）
python install.py doctor                    # 诊断首次登录与 Google / OAuth 代理全链路
python install.py proxy --probe             # 查看当前自动探测到的代理软件与协议
python install.py proxy --gui               # 打开代理配置窗口（或双击 工具箱-配置代理与还原.bat）
python install.py restore --close           # 一键还原官方英文原版与原始快捷方式
```

### 鸣谢（词库与引擎来自这些 MIT 项目）

- [ruxiayu/antigravity-zh-cn](https://github.com/ruxiayu/antigravity-zh-cn)
- [yuexps/Antigravity-Hans](https://github.com/yuexps/Antigravity-Hans)
- [nkjDSLcvanv/antigravity-codex-theme](https://github.com/nkjDSLcvanv/antigravity-codex-theme)
"""


def api(method: str, url: str, payload=None, raw: bytes | None = None, ctype: str | None = None):
    token = TOKEN_FILE.read_text(encoding="utf-8").strip()
    data = raw if raw is not None else (json.dumps(payload).encode("utf-8") if payload is not None else None)
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", f"token {token}")
    req.add_header("User-Agent", "agy-zh-release")
    req.add_header("Accept", "application/vnd.github+json")
    if data is not None:
        req.add_header("Content-Type", ctype or "application/json; charset=utf-8")
    with urllib.request.urlopen(req, timeout=180) as resp:
        body = resp.read().decode("utf-8", "replace")
        return resp.status, (json.loads(body) if body.strip().startswith(("{", "[")) else body)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", required=True)
    parser.add_argument("--zip-only", action="store_true")
    parser.add_argument("--update-notes", action="store_true", help="只刷新已有 Release 的说明正文")
    parser.add_argument("--replace-asset", action="store_true", help="同名压缩包已存在时先删旧资产再上传，并同步刷新正文")
    args = parser.parse_args()

    tag = f"v{args.version}"
    if args.update_notes:
        _, current = api("GET", f"https://api.github.com/repos/{SLUG}/releases/tags/{tag}")
        status, rel = api(
            "PATCH",
            f"https://api.github.com/repos/{SLUG}/releases/{current['id']}",
            {"body": notes(args.version)},
        )
        print("notes updated:", status, rel.get("html_url"))
        return 0

    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    zip_path = build_zip(dist / f"agy-zh-installer-{args.version}.zip", args.version)
    size_mb = round(zip_path.stat().st_size / 1024 / 1024, 2)
    print(f"zip built: {zip_path} ({size_mb} MB)")
    if args.zip_only:
        return 0

    try:
        status, release = api(
            "POST",
            f"https://api.github.com/repos/{SLUG}/releases",
            {
                "tag_name": tag,
                "target_commitish": "main",
                "name": f"v{args.version} · Antigravity 中文汉化 + 多代理自动启动 + 多账号切换",
                "body": notes(args.version),
                "draft": False,
                "prerelease": False,
            },
        )
        print("release created:", status, release.get("html_url"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        if exc.code == 422 and "already_exists" in detail:
            _, release = api("GET", f"https://api.github.com/repos/{SLUG}/releases/tags/{tag}")
            print("release exists:", release.get("html_url"))
        else:
            raise SystemExit(f"create release failed: {exc.code} {detail}")

    upload_url = release["upload_url"].split("{")[0]
    if args.replace_asset:
        api("PATCH", f"https://api.github.com/repos/{SLUG}/releases/{release['id']}", {"body": notes(args.version)})
        for existing in release.get("assets", []):
            if existing.get("name") == zip_path.name:
                api("DELETE", f"https://api.github.com/repos/{SLUG}/releases/assets/{existing['id']}")
                print("old asset deleted:", existing["id"])
    try:
        status, asset = api(
            "POST",
            f"{upload_url}?name={zip_path.name}",
            raw=zip_path.read_bytes(),
            ctype="application/zip",
        )
        print("asset uploaded:", status, asset.get("name"), asset.get("browser_download_url"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        if exc.code == 422 and "already_exists" in detail:
            print("asset already exists, skipped")
        else:
            raise SystemExit(f"upload asset failed: {exc.code} {detail}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
