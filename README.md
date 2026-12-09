# Antigravity 中文汉化 + 多代理自动启动 + 左侧边栏多账号切换（antigravity-zhcn）

**简体中文** | [English](README_EN.md)

面向 **Google Antigravity 桌面版** 的简体中文汉化、多代理自动启动与**左侧边栏多账号切换**三合一工具：合并三份社区词库为 **8268 条**主词典，
配合 DOM 热翻译引擎（含 Shadow DOM、动态文案规则）、设置页内更新检查、漏翻自动收集、**左侧边栏多账号加密保险箱与原地热切换**，以及 **Windows 多代理自动启动器**——
一次安装后，**直接双击桌面 `Antigravity` 图标即可自动识别各类代理软件、保持中文汉化，并在左侧边栏随时切换不同 Google 账号**。

已在 **Antigravity 2.39.0（兼容 2.38.x / 2.37.x，Windows x64）** 实测：官方升级后双击图标约 5 秒自动恢复中文，菜单栏、全部设置分页、快捷键列表、
模型与用量、项目设置、对话输入框均为中文，代码块与编辑器内容不被误翻。

![设置通用页：界面布局、权限、输入框、语音模式全部中文](docs/preview-settings-general.png)

![模型选择器：模型名称、推理档位与用量入口已汉化](docs/preview-models.png)

![自定义配置（扩展市场）：集成描述与分类均已中文化](docs/preview-marketplace.png)

---

## 快速开始

### 方式一：Windows 傻瓜式开箱即用（最推荐 · 免装 Python · 双击即用）

> 电脑上**有没有装 Python、刚不刚下载 Antigravity、用什么代理软件**都无所谓，只需 **3 步**：

1. **下载压缩包并解压**：点这里下载 [最新安装包（Release）](https://github.com/13083940714lx-lgtm/antigravity-zhcn/releases/latest)（或点本页右上角绿色 `Code → Download ZIP`），解压到任意目录
2. **双击 `一键安装并启动.bat`**（全程自动，无需敲键盘）：
   - 自动检查 Antigravity 客户端（未安装会引导打开官网）
   - 本机没有 Python？自动静默下载 10.6 MB 官方便携版（不改系统环境、无需管理员权限）
   - 自动完成中文汉化 + 启用左侧边栏多账号切换 + 部署独立多代理启动器 + 接管桌面/开始菜单 `Antigravity` 图标
   - **3 秒后自动带代理启动 Antigravity**（刚下载的新用户直接点「使用 Google 账号登录」走正常登录流程即可）
3. **以后只需直接双击桌面 `Antigravity` 图标**：
   - 自动兼容你的代理软件（Clash Verge / Mihomo / v2rayN / NekoBox / Sing-box / Hiddify / Shadowsocks / 系统代理 / TUN 等）
   - 官方自动更新覆盖回英文后，下次双击**自动重新汉化**
   - 左侧边栏底部（「设置」正上方）可随时切换或添加多个 Google 账号（2~4 秒原地热切换，无需关闭客户端）
   - 原解压文件夹用完可直接删除，不影响后续使用

> 需要手动改代理端口、排查首次登录网络、重置 `Verify` 验证缓存或一键还原英文原版？双击同目录的 **`工具箱-配置代理与还原.bat`** 按数字操作即可。

### 方式二：把这段提示词交给本机 AI Agent（全自动，支持跨平台）

**环境**：Windows（自动免装 Python）或 macOS / Linux（Python 3.8+）。复制下面**整段**，粘给你电脑上的 Agent（Claude Code / Cursor / Codex / Antigravity 自身都可以）：

```text
帮我在这台电脑上安装 Google Antigravity 的简体中文汉化、多代理自动启动器与左侧边栏多账号切换。直接开始执行，不要先问我权限。

1. 确认系统（Windows / macOS / Linux）与 Python 3.8+；没有 Python 就先安装。
2. 获取工程（任选一种）：
   git clone https://github.com/13083940714lx-lgtm/antigravity-zhcn
   或下载 https://github.com/13083940714lx-lgtm/antigravity-zhcn/archive/refs/heads/main.zip 并解压
3. 完全退出 Antigravity（Windows 可执行 taskkill /IM Antigravity.exe /F）。
4. 在工程目录执行：
   Windows:        python install.py install --close
   macOS / Linux:  python3 install.py install --close
   （会自动完成界面汉化 + 注入左侧边栏多账号切换 + Windows 下部署自包含多代理启动器并接管桌面/开始菜单快捷方式；如仅需汉化与多账号可加 --no-launcher）
5. 确认输出里有「汉化完成！」「版本: <客户端版本>」「词条: 8268」，以及 Windows 下的代理探测结果与快捷方式配置信息。
6. 运行 `python install.py proxy --probe` 核实本机代理探测结果（兼容 Clash / v2rayN / NekoBox / Sing-box / Hiddify / 系统代理 / TUN）。
7. 通过桌面 Antigravity 快捷方式启动客户端，检查菜单栏、设置页（Ctrl+,）与左侧边栏底部多账号卡片是否正常，并把截图给我。
8. 第 4 步若提示找不到安装目录，用 --app-dir "<Antigravity 安装目录>" 再执行一次。
9. 安装后有问题时，执行 python install.py status 并把输出贴给我。
10. 需要无损还原英文版与原版快捷方式：python install.py restore --close。

注意：不要删除 resources\app.asar.original.bak（官方原版备份）；不要改动我的项目与对话数据。
```

> Agent 只需要 Python；汉化只改本地界面文案，启动器只读取本机代理配置，多账号凭据经系统安全存储（Windows DPAPI / macOS Keychain / Linux libsecret）加密保存在本地，不上传任何数据。

### 方式三：命令行（任意平台）

```bash
python install.py status                     # 查看版本、登录态、词典指纹、已保存账号数、启动器与代理状态
python install.py install --close --launch   # 一键汉化 + 多账号切换 + 部署多代理启动器与快捷方式并启动（Windows）
python install.py install --no-launcher --close  # 仅安装汉化与多账号切换，不改快捷方式
python install.py accounts                   # 查看多账号保险箱已保存账号摘要（不含凭据明文）
python install.py doctor                     # 6 项登录与代理全链路诊断（实测 accounts.google.com / oauth2）
python install.py reset-login --close        # 归档清理旧登录缓存，修复 Verify 验证死循环（保留对话与项目）
python install.py launcher                   # 单独部署/刷新代理启动器与快捷方式（不重打 asar）
python install.py proxy --probe              # 探测本机当前可用的代理软件、端口与协议
python install.py proxy --gui                # 打开 Windows 图形代理配置窗口
python install.py proxy --set auto           # 切换代理模式：auto | direct | http://127.0.0.1:7897 | socks5://127.0.0.1:10808
python install.py restore --close            # 无损还原官方英文原版与原始快捷方式（加 --keep-launcher 可保留代理启动）
```

安装前自动备份 `resources/app.asar.original.bak` 与原快捷方式 `shortcuts.backup.json`，`restore` 一键无损还原，可反复执行。

### 方式四：应用内检查更新

汉化后在 **设置（Ctrl+,）→ 通用 → 中文汉化与更新** 卡片：

- **检查更新**：请求本仓库 Releases，对比当前补丁与线上版本
- 出现「有新版 vX」时点 **打开发布页下载**：浏览器打开 Release 页面，下载最新安装包解压后重跑安装器
- 卡片底部「每日启动时自动检查」可以随时关掉，关掉后不再发任何网络请求

![设置页的汉化卡片：补丁版本、线上版本与仓库地址](docs/preview-settings-card.png)

---

## 左侧边栏多账号便捷切换

在主界面**左侧边栏底部（「设置」按钮正上方）**直接提供多账号切换入口：

- **自动收录当前账号**：安装后启动 Antigravity，自动读取当前系统凭据并加密收录为首个账号，无需手动导出 token
- **一键添加新账号**：点击账号卡片 → **`+ 添加 / 登录新账号`**，自动先保存当前号再清空活跃会话并切到原生 Google 登录页；浏览器登录新号后自动收录进列表
- **2~4 秒原地热切换**：点击列表中的任意账号，主进程自动先保存当前最新刷新后的 token → 停止 `language_server` → 交换系统凭据（`gemini:antigravity`）、插件作用域（`credential-user-scope`）与协议记录 → 原地重启语言服务并重载窗口（不关闭 Electron、不丢代理配置、不重复弹用户协议、保留全部本地对话与项目）
- **未登录 / Verify 验证页兜底切换**：若某个账号触发 Google `Further action is required / Verify` 或处于退出页，左下角会自动显示「切换已保存账号」胶囊，可一键切回其他正常账号
- **备注与管理**：支持给每个账号设置备注名（如「主力号」「备用 Pro」）、手动同步（`↻`）与二次确认移除非活跃账号
- **本地加密与安全边界**：
  - 所有 OAuth 凭据均通过 Electron `safeStorage`（Windows DPAPI / macOS Keychain / Linux libsecret）加密后存储在 `%APPDATA%\Antigravity\agy-zh\accounts.vault.json`，**不落盘明文 token、不发往渲染进程、不经命令行参数传递、不上传任何服务器**
  - IPC 接口严格校验本地回环顶层 Hub 窗口来源，隔离内置浏览器 / webview / 远端窗口

---

## 多代理自动兼容与官方更新自动同步

不同用户电脑上的代理软件与端口千差万别（Clash Verge、Mihomo、v2rayN、NekoBox、Sing-box、Hiddify、Karing、Shadowsocks、系统代理或 TUN 网卡），且 Antigravity 的自动更新会**直接覆盖** `resources/app.asar` 导致退回英文。

本项目的 Windows 一体化启动器（`tools/launcher/Start-Antigravity.ps1`，安装时自动部署到 `%LOCALAPPDATA%\AntigravityProxyLauncher\` 并接管 `Antigravity` 快捷方式）彻底解决这两个痛点。每次双击 `Antigravity` 图标时按顺序执行：

1. **6 级多代理自动探测（兼容任意代理软件，换工具无需改配置）**：
   - **L1 环境变量覆盖**：`AGY_PROXY`（支持 `direct` 或任意 `http://` / `socks5://` 地址）
   - **L2 用户保存配置**：`%LOCALAPPDATA%\AntigravityProxyLauncher\config.json`（默认 `auto`；也可设为 `manual` 固定地址或 `direct` 直连/TUN）
   - **L3 Windows 系统代理 & PAC**：读取注册表 `Internet Settings`（兼容 `host:port`、`http=...;https=...;socks=...` 及 `AutoConfigURL` PAC）
   - **L4 系统环境变量**：`HTTPS_PROXY` / `HTTP_PROXY` / `ALL_PROXY`
   - **L5 代理进程端口反查 + 主流端口扫描 + 协议握手嗅探**：自动扫描运行中的代理进程（Clash / Mihomo / FlClash / v2rayN / Xray / NekoBox / NekoRay / Sing-box / Hiddify / Karing / v2rayA / Shadowsocks / Privoxy / Surge / Lantern 等，支持任意自定义端口）及 20+ 主流端口，用本地 **HTTP `CONNECT` + SOCKS5 双握手**精准区分 HTTP/Mixed 与纯 SOCKS5 代理，自动排除 Clash 9090/9097 API 面板等非代理端口
   - **L6 TUN 虚拟网卡识别 + 图形兜底弹窗**：检测到活跃 TUN/VPN 网卡自动直连启动；若确实未开代理或用了冷门/局域网端口，弹出图形配置窗支持【重新自动探测 / 填写自定义端口并记住 / 直连或 TUN 启动】
2. **自动同步汉化（含官方升级与词典更新）**：
   - 调用内置运行时 `%LOCALAPPDATA%\AntigravityProxyLauncher\runtime\install.py status --json`（即使删除原解压文件夹也可用）
   - 官方刚升级或词典指纹变化 → 自动静默重打补丁；已是最新 → 跳过，秒开
3. **托盘无感唤起与安全重启**：
   - 客户端已在运行且无需更新 → 原生唤起后台/托盘窗口，零打扰
   - 客户端已在运行但需同步汉化或补挂代理 → 询问是否关闭并自动同步重启，不强制打断对话
4. **带正确协议参数启动与首次登录护航**：
   - 同时注入大小写代理环境变量（`HTTP_PROXY` / `HTTPS_PROXY` / `ALL_PROXY` / `NO_PROXY` 及小写）并放行 `localhost;127.0.0.1;[::1];<local>`，确保 `language_server` 访问 Google API 走代理、本地 OAuth 回调直连不被劫持
   - `antigravity://` 深链 OAuth 回调走零延迟快速通道，绝不弹窗阻塞授权回跳
   - 刚下载未登录的新用户若未开系统代理/TUN，启动器会主动提醒并提供「临时开启系统代理协助系统浏览器完成 Google 登录」一键按钮（自动备份原设置，登录成功后下次启动自动无损还原）
   - 若首次登录遇到超时或异常，双击 `工具箱-配置代理与还原.bat` 选【2】（或运行 `python install.py doctor`）3 秒检查语言服务器、`accounts.google.com` / `oauth2.googleapis.com` 连通性、浏览器系统代理与 Loopback 放行

日志文件位于 `%LOCALAPPDATA%\AntigravityProxyLauncher\launcher.log`；临时强制重打一次汉化可设 `AGY_ZH_FORCE=1`；随时修改代理或还原可双击 `工具箱-配置代理与还原.bat` 或运行 `python install.py proxy --gui`。

**手动恢复方式（三选一）**：

1. 双击 `一键安装并启动.bat`（或命令行 `python install.py install --close`）
2. 把 README「方式二」的 Agent 提示词丢给本机 Agent
3. 设置页卡片点「检查更新」→ 有新版本时「打开发布页下载」

安装器已经针对「版本错配」做了保护：

- 检测到客户端版本变化时，旧备份归档为 `app.asar.original.bak.<旧版本>`，并重新备份当前原版再打补丁
- 重复执行是幂等的，不会叠加补丁
- 打包前后校验 JS 语法与 unpacked 文件集合

**大版本升级（例如 2.35 → 2.4x）后仍有漏翻？**
正常点一遍新出现的页面，然后运行 `python tools/report_missing.py`，把 `needs translation` 清单提到本仓库 Issue，
或自己写进 `assets/overrides.json` 后重跑安装器（详见下方「词库维护流程」）。

**不想反复失效？** 可以关掉官方后台静默下载：

```bash
python install.py install --block-auto-update
```

（保留手动「检查更新」菜单，但不再后台下载安装包。）

---

## 本项目相对上游做了什么

本项目的词库与 DOM 引擎基于下列优秀开源项目（MIT），在此郑重致谢：

| 上游项目 | 本项目使用的内容 |
| --- | --- |
| [**ruxiayu/antigravity-zh-cn**](https://github.com/ruxiayu/antigravity-zh-cn) | 主词典 6767 条、DOM 翻译引擎、ASAR 编解码器与主进程补丁（`vendor/`） |
| [**yuexps/Antigravity-Hans**](https://github.com/yuexps/Antigravity-Hans) | 增补 891 条词条（IDE 侧 NLS 与设置面板文案） |
| [**nkjDSLcvanv/antigravity-codex-theme**](https://github.com/nkjDSLcvanv/antigravity-codex-theme) | 增补 465 条词条（覆盖 2.30–2.34 设置面板） |

在上述基础上，**本项目做的优化**：

1. **词库合并扩到 8268 条**：三份词库去重合并，补齐单一项目缺失的条目（如 `Input Box`、`Reasoning Effort`、
   `Choose which key sends a message in the chat composer.` 等上游漏翻项）。
2. **新增动态文案规则**（上游未覆盖）：
   - `Version 2.34.0` → `版本 2.34.0`
   - `Permanently deletes <项目> including N active conversations.` → `永久删除 <项目>，包括 N 个活跃对话`
   - `N active conversations` → `N 个活跃对话`（修复项目设置页残留英文）
   - `Send feedback as <邮箱>` → `以 <邮箱> 身份发送反馈`
   - 短相对时间（`7m ago` / `2h ago` / `3d ago`）、`N files changed`、`N/M steps`、`Marked N conversations as read`、`Leaving on <日期>` 等动态文案规则
3. **漏翻自动收集系统**（本项目新增）：
   渲染层收集器（二次确认去噪，跳过代码块 / 编辑器 / 输入框）→ IPC → 主进程落盘
   `%APPDATA%\Antigravity\agy-zh\missing.jsonl`；`tools/report_missing.py` 自动过滤品牌名、标识符、快捷键、邮箱，
   只输出真正漏翻的条目。官方改版后可快速闭环补词，不再靠人眼找漏。
4. **更新检查指向本仓库**：设置页「中文汉化与更新」卡片与菜单「检查更新」原本请求上游 Releases，
   现已重定向到本仓库（`install.py` 的 `retarget_upstream_links`），避免误升级回上游精简版而丢掉增强规则与漏翻收集。
5. **安装器工程化**：
   - 单文件 Python 安装器，`status / install / restore / build` 四个子命令
   - 自动备份 + 幂等重打补丁（重复安装不会叠加补丁）
   - 打包前后 JS 语法自检（`node --check`）、unpacked 文件集合一致性校验
   - 自动探测 Node.js 路径，无需手动配 PATH
   - 跨平台状态目录（Windows `%APPDATA%` / macOS `Application Support` / Linux `XDG_CONFIG_HOME`）
6. **可读的交付结构**：`assets/`（词库 / 引擎 / 收集器）与 `vendor/`（上游代码）分离，
   上游补丁逻辑保持可追溯，本项目的改动集中在 `install.py` 与 `assets/`。
7. **扩展市场 / 插件目录文案**：Google Workspace、Gmail、Cloudflare、Docusign、n8n、Better Stack、Arize AX、
   Spacefast、ClickUp、Granola 等 20+ 集成的描述与分类名（科学文献 / 结构生物学 / 质谱分析）已中文化，
   并新增「`See N more` → 查看另外 N 个」动态规则；收集器单条上限由 140 提到 260 字符，长描述也能被纳入。
8. **左侧边栏多账号便捷热切换**（本项目新增）：
   在左侧边栏底部（「设置」正上方）提供原生风格多账号卡片与未登录/`Verify` 页左下角兜底切换胶囊；基于 Electron `safeStorage`（Windows DPAPI / macOS Keychain / Linux libsecret）加密存储多个账号凭据，切换时先保留最新刷新后的 `refresh_token` 再原地重启 `language_server`，2~4 秒切号不关窗口、不丢代理、保留全部对话与项目。
9. **零依赖多代理自动启动器与首次登录护航**（本项目新增）：
   Windows 免装 Python 一键开箱即用（无 Python 自动下载官方便携版），6 级代理自动探测（兼容 Clash / v2rayN / NekoBox / Sing-box / Hiddify / 系统代理 / TUN），官方更新后双击图标自动重新汉化，并提供 6 项登录诊断（`doctor`）与安全登录重置（`reset-login`）。

---

## 词库维护流程

官方更新后如果发现新的英文残留：

1. 正常使用 Antigravity，把各页面点一遍（收集器自动记录）
2. `python tools/report_missing.py` 查看 `needs translation` 清单
3. 把译文写进 `assets/overrides.json`（`"English": "中文"`）
4. `python install.py install --close` 重新安装

说明：`overrides.json` 里的条目优先级高于主词典，适合放动态句子的固定译法；
带数字 / 版本号 / 邮箱的句子请改 `install.py` 的 `ENGINE_EXTRA` 正则规则。

---

## 目录结构

```
antigravity-zhcn/
├─ 一键安装并启动.bat                   Windows 唯一主入口（免装 Python，双击自动装好并启动）
├─ 工具箱-配置代理与还原.bat            Windows 交互菜单（配代理 / 登录诊断 / 看状态 / 重置登录缓存 / 还原英文）
├─ install.py                           主安装器：status / install / accounts / launcher / proxy / doctor / reset-login / restore / build
├─ launcher.py                          多代理启动器部署、快捷方式备份/接管/还原、首次登录全链路诊断
├─ assets/
│  ├─ dict.json                         主词典（合并 overrides 后共 8268 条）
│  ├─ overrides.json                    本项目增补 / 覆盖词条（含条款页、Verify 页、配额与扩展市场文案）
│  ├─ engine_preload.js                 DOM 翻译引擎模板
│  ├─ collector.js                      漏翻收集器（渲染进程）
│  ├─ agy-zh-main.js                    漏翻落盘与主进程模块加载（主进程）
│  ├─ agy-accounts-main.js              多账号本地加密保险箱与原地热切换驱动（主进程）
│  └─ accounts_preload.js               左侧边栏多账号卡片与未登录兜底胶囊（渲染进程）
├─ vendor/                              上游 MIT 代码：ASAR 编解码 + 主进程补丁
├─ tools/
│  ├─ launcher/Setup-OneClick.ps1       零依赖一键安装向导与工具箱（自动备齐便携 Python）
│  ├─ launcher/Start-Antigravity.ps1    Windows 多代理自动启动 + 自动汉化启动器
│  ├─ bat/                              独立单项批处理（英文/单项快捷入口）
│  ├─ report_missing.py                 漏翻分析
│  ├─ set_repo_meta.py                  GitHub 仓库简介与主题标签同步
│  └─ publish_release.py                Release 打包与发布
└─ docs/                                截图
```

---

## 常见问题

**登录时出现「Further action is required to use Antigravity / 需要进一步验证才能使用 Antigravity」怎么办？**
这是 **Google 服务端反滥用系统触发的账号二次验证（并非汉化或启动器故障）**，常见于共享机场 IP、受限地区 IP 或浏览器账号不一致。按以下 4 步即可解决：
1. **换干净支持地区节点**：在代理软件（v2rayN / Clash 等）切换到**美国 / 日本 / 新加坡**等低复用稳定节点，并开启**系统代理**或 **TUN 模式**（避免浏览器打不开验证页）。
2. **确认浏览器账号一致并完成验证**：点击页面上的 **「前往验证（Verify）」**，确保浏览器打开验证页时登录的是**与 Antigravity 完全相同的 Google 账号**，完成设备确认或短信验证（短信收不到时可把验证链接发到已登同账号的手机上选「设备确认」）。
3. **验证完仍死循环？清旧缓存与旧授权**：
   - 打开 [myaccount.google.com/permissions](https://myaccount.google.com/permissions)，移除旧的 **Antigravity / Google Code Assist** 授权；
   - 双击 `工具箱-配置代理与还原.bat` 选 **`[6] 重置本地登录缓存`**（或运行 `python install.py reset-login --close`，仅归档旧登录缓存，**完整保留所有对话与项目**）。
4. **重新登录**：双击桌面 `Antigravity` 图标，点击「重新登录」即可正常进入。

**官方自动更新后变回英文？**
直接双击桌面 `Antigravity` 图标就会自动重新汉化；若未触发，双击 `一键安装并启动.bat` 即可，配置与对话记录不受影响。

**设置页里的「检查更新」点了会怎样？**
请求本仓库的 Releases（`13083940714lx-lgtm/antigravity-zhcn`）。若本仓库尚未发布 Release，会提示"暂未获取到线上版本"，
不影响本地汉化。发布 Release 后在应用内即可直接更新。

**切换账号会删掉我的历史对话或项目吗？Token 会明文落盘吗？**
不会。切号仅切换系统登录凭据（`gemini:antigravity`）与插件作用域，完整保留全部本地对话和项目；所有账号凭据都通过系统级加密（Windows DPAPI / macOS Keychain / Linux libsecret）保存在 `%APPDATA%\Antigravity\agy-zh\accounts.vault.json`，不会明文存储、不经命令行传参、不发送给渲染进程或任何外部服务器。

**会上传数据吗？**
不会。汉化只改本地界面文案；更新检查仅在开启时请求一次 Releases 版本号；漏翻收集与多账号加密保险箱均仅保存在本机。

**代码会被翻译吗？**
不会。引擎跳过 `code / pre / kbd`、编辑器（Monaco / CodeMirror）、输入框与用户消息。

---

## 免责声明与许可

本项目仅提供本地界面汉化脚本与词库，与 Google / Antigravity 官方无任何从属关系，不含任何官方程序文件，
请从官方渠道获取客户端。使用本工具造成的任何问题由使用者自行承担。

以 [MIT License](LICENSE) 发布。词典与引擎的著作权归上游作者所有，详见 LICENSE 中的署名。
