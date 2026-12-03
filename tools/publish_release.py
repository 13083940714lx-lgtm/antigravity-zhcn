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
    return f"""## Antigravity 中文汉化 + 多代理自动启动 v{version}

适配 **Antigravity {version}（Windows x64 / macOS / Linux）**，词库 **{count} 条**，集「界面级 DOM 热翻译」与「多代理自动启动器」于一体：一次安装后，直接双击桌面 `Antigravity` 图标即可自动识别本机代理并保持中文汉化。

### 傻瓜式开箱即用（Windows，免装 Python）

1. 下载下方 `agy-zh-installer-{version}.zip` 并解压
2. **双击 `一键安装并启动.bat`**（仅此一步：无 Python 自动下载官方便携版 → 完成汉化 → 部署多代理启动器与桌面图标 → 3 秒自动启动 Antigravity）
3. **以后直接双击桌面 `Antigravity` 图标即可**（自动识别你的代理软件、官方更新后自动重新汉化，解压文件夹用完可删）

> 如需手动改代理端口、排查首次登录或还原英文原版，双击 `工具箱-配置代理与还原.bat`；macOS / Linux / 命令行用户可运行 `python3 install.py install --close`。

### 本版亮点

- **零依赖开箱即用（免装 Python）**：电脑未安装 Python 时自动拉取官方签名的便携版 Python 3.12（10.6 MB，国内镜像优先，不污染 PATH、不需管理员权限），根目录精简至 2 个直观入口，双击即全自动完成并启动
- **多代理软件零配置兼容**：支持 Windows 系统代理 / PAC、`AGY_PROXY`/`HTTPS_PROXY` 环境变量、代理进程端口反查、主流端口协议握手嗅探（HTTP `CONNECT` + SOCKS5），以及 TUN 虚拟网卡自动识别；兼容 Clash Verge Rev、Mihomo、FlClash、v2rayN、Xray、NekoBox/NekoRay、Sing-box、Hiddify、Karing、v2rayA、Shadowsocks 等各类代理工具
- **双击即走代理 + 自动保持汉化**：安装时将汉化运行期副本同步至 `%LOCALAPPDATA%\\AntigravityProxyLauncher\\runtime`（删掉下载解压包也照样可用），备份并接管桌面/开始菜单/任务栏的 `Antigravity.lnk`；每次双击自动检查官方更新与词典指纹，必要时静默重打补丁；客户端已在运行时原生唤起窗口不打扰
- **刚下载新用户首次登录全链路护航**：
  - 无需先登录，刚装完官方 Antigravity 即可直接运行 `一键安装并启动.bat`，装完自动拉起客户端进入正常 Google 登录流程
  - 首次未登录且仅开启本地代理端口（未开系统代理/TUN）时，启动器自动提示并支持「临时开启系统代理协助系统浏览器打开 `accounts.google.com`（自动放行 `localhost` 回调，登录成功后下次启动自动无损恢复原设置）」
  - 双大小写代理环境变量同步注入（`HTTP_PROXY`/`HTTPS_PROXY`/`NO_PROXY` + 小写）与 `antigravity://` 深链零延迟快速通道，保障 OAuth 回调与 `language_server` 稳定换票
  - 内置 6 项登录链路一键诊断（工具箱选项 2 / `python install.py doctor`）
- **词库 {count} 条 + 适配 Antigravity {version}**：新增 Google 账号二次验证/地区资格拦截页中文词条（`Further action is required` / `Verify` 等）、词典指纹校验、工具箱新增「重置本地登录缓存（保留对话与项目）」以打破 Verify 验证死循环，支持一键无损还原官方英文原版与原始快捷方式

### 常用命令

```bash
python install.py install --close --launch  # 汉化 + 自动代理启动器一键安装并直接启动
python install.py doctor                    # 诊断首次登录与 Google / OAuth 代理全链路
python install.py proxy --probe             # 查看当前自动探测到的代理软件与协议
python install.py proxy --gui               # 打开代理配置窗口（或双击 配置代理.bat）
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
                "name": f"v{args.version} · Antigravity 中文汉化与多代理自动启动",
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
