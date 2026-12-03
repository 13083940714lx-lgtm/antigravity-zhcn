# Antigravity Chinese Localization + Multi-Proxy Auto Launcher (antigravity-zhcn)

[简体中文](README.md) | **English**

Simplified Chinese localization paired with an automatic **multi-proxy launcher** for the **Google Antigravity desktop app**.
It merges three community dictionaries into an **8,190-entry** main dictionary, pairs it with a hot DOM translation engine
(Shadow DOM aware, dynamic-string rules), an in-app update checker, automatic gap collection, and a zero-config Windows
launcher — install once, then **double-click the normal `Antigravity` icon to launch through your active proxy software
and stay localized automatically** (even after official auto-updates or deleting the extracted folder).

Verified on **Antigravity 2.37.0 (Windows x64 / Electron 44.9.1)**: menu bar, every settings page, keyboard shortcut list,
model & quota page, project settings and the chat composer are all Chinese, while code blocks and editor content are left untouched.

![Settings — General: layout, permissions, input box and voice are all Chinese](docs/preview-settings-general.png)

![Model picker: model names, reasoning effort and the usage entry are localized](docs/preview-models.png)

![Customizations (marketplace): integration descriptions and categories are localized](docs/preview-marketplace.png)

---

## Quick start

**Requirements**: Windows / macOS / Linux with Python 3.8+. Node.js 18+ is only used for the JS syntax self-check —
installation works without it (the check is skipped).

### Option 1: Hand this prompt to your local AI agent (recommended)

Copy the whole block below to the agent on your machine (Claude Code / Cursor / Codex / Antigravity itself).
It downloads the project, quits the client, installs, verifies the UI and reports back with a screenshot:

```text
Please install the Simplified Chinese localization and multi-proxy auto launcher for Google Antigravity on this machine.
Start executing immediately; do not ask for permission first.

1. Confirm the OS (Windows / macOS / Linux) and Python 3.8+; install Python first if missing.
2. Fetch the project (either way):
   git clone https://github.com/13083940714lx-lgtm/antigravity-zhcn
   or download https://github.com/13083940714lx-lgtm/antigravity-zhcn/archive/refs/heads/main.zip and unzip it
3. Quit Antigravity completely (on Windows: taskkill /IM Antigravity.exe /F).
4. Inside the project directory run:
   Windows:        python install.py install --close
   macOS / Linux:  python3 install.py install --close
   (On Windows this localizes the app, deploys the self-contained multi-proxy launcher, and backs up & updates the Desktop/Start Menu Antigravity shortcuts; pass --no-launcher for localization only)
5. Confirm the output contains "汉化完成！", "版本: <client version>", "词条: 8190", and the detected proxy summary.
6. Run `python install.py proxy --probe` to verify proxy detection (works with Clash, v2rayN, NekoBox, Sing-box, Hiddify, Windows system proxy, TUN, etc.).
7. Launch Antigravity via its desktop shortcut, check the menu bar, Settings (Ctrl+,) and keyboard shortcuts page are Chinese, then send me a screenshot of the settings page.
8. If step 4 says the installation directory cannot be found, re-run with --app-dir "<Antigravity install dir>".
9. If anything looks wrong, run `python install.py status` and paste the output.
10. To losslessly restore English and original shortcuts: `python install.py restore --close`.

Notes: do not delete resources\app.asar.original.bak (the original backup); do not touch my projects or chats.
```

> The agent only needs Python. Localization changes UI strings on disk only, and the launcher only inspects local proxy settings — no account logic, no data upload.

### Option 2: Double-click (Windows, recommended)

1. Download and unzip the latest [Release archive](https://github.com/13083940714lx-lgtm/antigravity-zhcn/releases/latest)
2. Double-click `install.bat` (or `一键汉化.bat`) — automatically patches the UI, deploys the self-contained launcher runtime, and configures your `Antigravity` shortcuts
3. From now on, simply **double-click `Antigravity` on your Desktop / Start Menu** to launch through whatever proxy client you run and stay localized automatically
4. Double-click `proxy-config.bat` (`配置代理.bat`) anytime to pick a fixed proxy, switch to direct/TUN, or return to auto-detection

### Option 3: Command line (any platform)

```bash
python install.py status             # versions, dictionary size, fingerprint, launcher & proxy state
python install.py install --close    # localize + install Windows multi-proxy launcher & shortcuts
python install.py install --no-launcher --close  # localization only
python install.py launcher           # deploy/refresh launcher & shortcuts without repacking asar
python install.py proxy --probe      # probe active proxy clients, ports and protocols
python install.py proxy --gui        # open Windows proxy config dialog
python install.py proxy --set auto   # set proxy mode: auto | direct | http://127.0.0.1:7897 | socks5://127.0.0.1:10808
python install.py restore --close    # restore original English build & original shortcuts (--keep-launcher to keep proxy launch)
```

Both `resources/app.asar.original.bak` and `shortcuts.backup.json` are backed up automatically, so `restore` is completely lossless and repeatable.

### Option 4: In-app update check

After localization, open **Settings (Ctrl+,) → General → 中文汉化与更新**:

- **检查更新 / Check for updates**: queries this repository's Releases and compares versions
- When "有新版 vX" appears, click **打开发布页下载**: your browser opens the Release page; download the latest
  package, unzip it and re-run the installer
- The daily auto-check toggle at the bottom can be switched off; once off, no network requests are made at all

![Localization card in Settings: patch version, online version and repository link](docs/preview-settings-card.png)

---

## Multi-proxy compatibility & official update auto-sync

Different users run different proxy tools (Clash Verge, Mihomo, FlClash, v2rayN, Xray, NekoBox/NekoRay, Sing-box,
Hiddify, Karing, v2rayA, Shadowsocks, Windows system proxy, or TUN adapters), and official Antigravity auto-updates
**overwrite** `resources/app.asar` back to English.

The bundled Windows launcher (`tools/launcher/Start-Antigravity.ps1`, automatically deployed to
`%LOCALAPPDATA%\AntigravityProxyLauncher\` and bound to your `Antigravity` shortcuts during `install`) handles both:

1. **6-tier automatic proxy resolution** (no hardcoded port or tool):
   - **L1 `AGY_PROXY` override** (`direct`, `http://...`, or `socks5://...`)
   - **L2 Saved config** (`%LOCALAPPDATA%\AntigravityProxyLauncher\config.json`, defaults to `auto`)
   - **L3 Windows System Proxy & PAC** (`Internet Settings` registry + `AutoConfigURL`)
   - **L4 Environment variables** (`HTTPS_PROXY` / `HTTP_PROXY` / `ALL_PROXY`)
   - **L5 Active proxy process port discovery + 20+ common ports with HTTP `CONNECT` & SOCKS5 protocol handshakes** — automatically detects custom ports of running proxy processes, distinguishes HTTP/Mixed from SOCKS5-only ports, and skips non-proxy management APIs such as Clash's `9090/9097` controller
   - **L6 Active TUN/VPN adapter detection + GUI fallback dialog** — launches directly when a TUN interface is up, or opens a lightweight dialog to retry detection, enter any custom `host:port`, or choose direct/TUN launch
2. **Automatic localization sync**: runs the self-contained runtime (`%LOCALAPPDATA%\AntigravityProxyLauncher\runtime\install.py status --json`, so deleting the extracted download folder won't break auto-sync). Automatically re-patches after official updates or dictionary changes; skips immediately when already up to date.
3. **Seamless tray wake-up**: if Antigravity is already running and up to date, focuses/wakes the existing window without interruption; prompts before restarting when a localization sync or proxy change is needed.
4. **Protocol-accurate launch**: sets `HTTP_PROXY` / `HTTPS_PROXY` / `ALL_PROXY` / `NO_PROXY` and `--proxy-server` / `--proxy-bypass-list`.

Logs live at `%LOCALAPPDATA%\AntigravityProxyLauncher\launcher.log`; set `AGY_ZH_FORCE=1` to force a reinstall; double-click `proxy-config.bat` (`配置代理.bat`) anytime to change proxy settings.

**Manual recovery (pick one)**:

1. `python install.py install --close` (or double-click `install.bat` / `一键汉化.bat`)
2. Hand the README "Option 1" agent prompt to your local AI agent
3. Settings card → "check for updates" → "open release page" when a new version appears

The installer protects you from version mismatch:

- If the client version changed, the old backup is archived as `app.asar.original.bak.<old version>`, the new original
  is backed up, and patching starts from it
- Re-running is idempotent — patches never stack
- JS syntax and unpacked-file parity are verified before deployment

**Still seeing English after a big upgrade (e.g. 2.35 → 2.4x)?**
Visit the new pages once, run `python tools/report_missing.py`, and file the `needs translation` list as an Issue —
or add entries to `assets/overrides.json` and re-run the installer (see "Maintaining the dictionary").

**Tired of re-patching?** Disable silent background downloads of official updates:

```bash
python install.py install --block-auto-update
```

(The manual "check for updates" menu item stays; only background downloads are disabled.)

---

## What this project adds on top of upstream

The dictionary and the DOM engine come from these excellent MIT-licensed projects. Many thanks to their authors:

| Upstream project | Used here |
| --- | --- |
| [**ruxiayu/antigravity-zh-cn**](https://github.com/ruxiayu/antigravity-zh-cn) | 6,767-entry main dictionary, DOM engine, ASAR codec and main-process patches (`vendor/`) |
| [**yuexps/Antigravity-Hans**](https://github.com/yuexps/Antigravity-Hans) | +891 entries (IDE-side NLS and settings copy) |
| [**nkjDSLcvanv/antigravity-codex-theme**](https://github.com/nkjDSLcvanv/antigravity-codex-theme) | +465 entries (covers the 2.30–2.34 settings panel) |

**Improvements made by this project**:

1. **Dictionary merged and extended to 8,190 entries** — deduplicated merge of the three sources above, filling gaps
   that no single project covered (e.g. `Input Box`, `Reasoning Effort`,
   `Choose which key sends a message in the chat composer.`).
2. **New dynamic-string rules** (not covered upstream):
   - `Version 2.34.0` → `版本 2.34.0`
   - `Permanently deletes <project> including N active conversations.` → `永久删除 <project>，包括 N 个活跃对话`
   - `N active conversations` → `N 个活跃对话` (fixes leftover English on the project settings page)
   - `Send feedback as <email>` → `以 <email> 身份发送反馈`
3. **Automatic untranslated-text collection** (new): a renderer-side collector with two-pass confirmation
   (skips code blocks, editors and inputs) reports through IPC to the main process, which appends to
   `%APPDATA%\Antigravity\agy-zh\missing.jsonl`. `tools/report_missing.py` filters out brand names, identifiers,
   key names and e-mails, leaving only real gaps — so future upstream UI changes can be closed quickly.
4. **Update check points at this repository**: the settings-page "update" card and the menu item used to query the
   upstream Releases. They are now redirected to this repo (`retarget_upstream_links` in `install.py`), so an accidental
   upgrade cannot silently replace this build with a slimmer upstream one.
5. **Engineered installer**:
   - single-file Python installer with `status / install / restore / build`
   - automatic backup and idempotent re-patching (no patch stacking)
   - JS syntax verification (`node --check`) and unpacked-file parity checks before/after packing
   - automatic Node.js detection, no PATH setup needed
   - cross-platform state directory (Windows `%APPDATA%`, macOS `Application Support`, Linux `XDG_CONFIG_HOME`)
6. **Traceable layout**: `assets/` (dictionary / engine / collector) is separated from `vendor/` (upstream code), so this
   project's changes stay concentrated in `install.py` and `assets/`.
7. **Marketplace / plugin catalog copy**: descriptions and category names for 20+ integrations (Google Workspace, Gmail,
   Cloudflare, Docusign, n8n, Better Stack, Arize AX, Spacefast, ClickUp, Granola …) and categories
   (Scientific Literature / Structural Biology / Mass Spectrometry) are localized, with a new
   `See N more` → `查看另外 N 个` rule; the collector's per-string limit was raised from 140 to 260 characters so long
   descriptions are captured too.

---

## Maintaining the dictionary

When an official update introduces new English text:

1. Use Antigravity normally and visit the pages once (the collector records gaps in the background)
2. `python tools/report_missing.py` prints a `needs translation` list
3. Add translations to `assets/overrides.json` (`"English": "中文"`)
4. Re-run `python install.py install --close`

Entries in `overrides.json` win over the main dictionary. Sentences containing numbers, version numbers or e-mails should
be handled as regex rules in `ENGINE_EXTRA` inside `install.py`.

---

## Layout

```
antigravity-zhcn/
├─ install.py                           main installer: status / install / launcher / proxy / restore / build
├─ launcher.py                          multi-proxy launcher deployment, shortcut backup/restore & cross-platform probe
├─ install.bat / 一键汉化.bat            one-click install (Windows: localization + proxy launcher + shortcuts)
├─ proxy-config.bat / 配置代理.bat       GUI proxy configuration (Windows)
├─ restore.bat / 还原英文.bat            one-click restore (Windows: original English build & shortcuts)
├─ assets/
│  ├─ dict.json                         8,190-entry main dictionary
│  ├─ overrides.json                    project-level additions / overrides
│  ├─ engine_preload.js                 DOM translation engine template
│  ├─ collector.js                      untranslated-text collector (renderer)
│  └─ agy-zh-main.js                    collector sink (main process)
├─ vendor/                              upstream MIT code: ASAR codec + main-process patches
├─ tools/
│  ├─ launcher/Start-Antigravity.ps1    Windows multi-proxy + auto-localization launcher
│  ├─ report_missing.py                 gap analysis
│  └─ publish_release.py                Release packaging & publishing
└─ docs/                                screenshots
```

---

## FAQ

**An official auto-update reverted the UI to English.**
Double-click `一键汉化.bat` to re-apply; settings and chat history are untouched.

**What happens if I click "check for updates" in settings?**
It queries this repo's Releases (`13083940714lx-lgtm/antigravity-zhcn`). Until a release is published it reports that no
online version was found, which does not affect the local localization.

**Does it upload anything?**
No. Only local UI strings are changed; the update check requests a release version at most once per day when enabled;
collected gaps stay in a local file.

**Will my code be translated?**
No. The engine skips `code / pre / kbd`, editors (Monaco / CodeMirror), inputs and user messages.

---

## Disclaimer & license

This project only ships local UI localization scripts and dictionaries. It is not affiliated with Google or Antigravity
and contains no official program files; obtain the client from official channels. Use at your own risk.

Released under the [MIT License](LICENSE). Dictionary and engine copyrights remain with their upstream authors —
see the attribution section in LICENSE.
