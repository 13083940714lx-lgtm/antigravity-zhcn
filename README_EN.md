# Antigravity Chinese Localization + Multi-Proxy Launcher + Sidebar Multi-Account Switcher (antigravity-zhcn)

[简体中文](README.md) | **English**

Simplified Chinese localization paired with an automatic **multi-proxy launcher** and **left-sidebar multi-account switcher** for the **Google Antigravity desktop app**.
It merges three community dictionaries into an **8,268-entry** main dictionary, pairs it with a hot DOM translation engine
(Shadow DOM aware, dynamic-string rules), an in-app update checker, automatic gap collection, an **encrypted local multi-account vault with left-sidebar switching**, and a zero-config Windows
launcher — install once, then **double-click the normal `Antigravity` icon to launch through your active proxy software,
stay localized automatically, and switch Google accounts right from the left sidebar**.

Verified on **Antigravity 2.39.0 (compatible with 2.38.x / 2.37.x, Windows x64)**: automatically re-localizes in ~5s on double-click after official updates; menu bar, every settings page, keyboard shortcut list,
model & quota page, project settings and the chat composer are all Chinese, while code blocks and editor content are left untouched.

![Settings — General: layout, permissions, input box and voice are all Chinese](docs/preview-settings-general.png)

![Model picker: model names, reasoning effort and the usage entry are localized](docs/preview-models.png)

![Customizations (marketplace): integration descriptions and categories are localized](docs/preview-marketplace.png)

---

## Quick start

### Option 1: Windows One-Click Out-of-the-Box (Recommended · No Python Required)

> Works out of the box whether or not Python is installed, even right after freshly installing Antigravity:

1. Download and unzip the [latest Release archive](https://github.com/13083940714lx-lgtm/antigravity-zhcn/releases/latest) (or `Code → Download ZIP`)
2. **Double-click `一键安装并启动.bat`** (or `tools/bat/install.bat`):
   - Automatically checks Antigravity installation (opens the download page if missing)
   - No Python on your PC? Silently downloads the official 10.6 MB portable Python 3.12 embeddable zip (no admin rights, no PATH changes)
   - Patches the UI, enables the left-sidebar multi-account switcher, deploys the self-contained multi-proxy launcher, updates your Desktop / Start Menu `Antigravity` shortcuts, and **auto-launches Antigravity in 3 seconds** (fresh users can sign in with Google normally right away)
3. **From then on, simply double-click the normal Desktop `Antigravity` icon** — your active proxy software is auto-detected, official updates are re-localized automatically, and you can hot-switch Google accounts anytime from the left sidebar footer. You may delete the unzipped folder afterwards.

> Double-click **`工具箱-配置代理与还原.bat`** anytime to configure a proxy via GUI, run the 6-point login doctor, reset stale `Verify` login cache, check status, or restore the original English build & shortcuts.

### Option 2: Hand this prompt to your local AI agent (cross-platform)

**Requirements**: Windows (portable Python fetched automatically) or macOS / Linux (Python 3.8+). Copy the whole block below to your agent:

```text
Please install the Simplified Chinese localization, multi-proxy auto launcher, and left-sidebar multi-account switcher for Google Antigravity on this machine.
Start executing immediately; do not ask for permission first.

1. Confirm the OS (Windows / macOS / Linux) and Python 3.8+; install Python first if missing.
2. Fetch the project (either way):
   git clone https://github.com/13083940714lx-lgtm/antigravity-zhcn
   or download https://github.com/13083940714lx-lgtm/antigravity-zhcn/archive/refs/heads/main.zip and unzip it
3. Quit Antigravity completely (on Windows: taskkill /IM Antigravity.exe /F).
4. Inside the project directory run:
   Windows:        python install.py install --close
   macOS / Linux:  python3 install.py install --close
   (Localizes the app, injects the left-sidebar multi-account switcher, and on Windows deploys the self-contained multi-proxy launcher & updates Desktop/Start Menu shortcuts; pass --no-launcher to skip shortcuts)
5. Confirm the output contains "汉化完成！", "版本: <client version>", "词条: 8226", and the detected proxy summary.
6. Run `python install.py proxy --probe` to verify proxy detection (works with Clash, v2rayN, NekoBox, Sing-box, Hiddify, Windows system proxy, TUN, etc.).
7. Launch Antigravity via its desktop shortcut, verify the menu bar, Settings (Ctrl+,), and the left-sidebar multi-account card, then send me a screenshot.
8. If step 4 says the installation directory cannot be found, re-run with --app-dir "<Antigravity install dir>".
9. If anything looks wrong, run `python install.py status` and paste the output.
10. To losslessly restore English and original shortcuts: `python install.py restore --close`.

Notes: do not delete resources\app.asar.original.bak (the original backup); do not touch my projects or chats.
```

> The agent only needs Python. Localization changes UI strings locally, the launcher only inspects local proxy settings, and saved account tokens stay encrypted locally via OS secure storage (DPAPI / Keychain / libsecret) with zero data upload.

### Option 3: Command line (any platform)

```bash
python install.py status                      # versions, login state, fingerprint, saved accounts, launcher & proxy state
python install.py install --close --launch    # localize + multi-account switcher + Windows multi-proxy launcher & launch
python install.py install --no-launcher --close  # localization + multi-account switcher only
python install.py accounts                    # inspect non-secret summary of saved accounts in the local vault
python install.py doctor                      # 6-point check for Google login, OAuth endpoints, proxy & language_server
python install.py reset-login --close         # archive stale login cache to break Verify loops (keeps chats & projects)
python install.py launcher                    # deploy/refresh launcher & shortcuts without repacking asar
python install.py proxy --probe               # probe active proxy clients, ports and protocols
python install.py proxy --gui                 # open Windows proxy config dialog
python install.py proxy --set auto            # set proxy mode: auto | direct | http://127.0.0.1:7897 | socks5://127.0.0.1:10808
python install.py restore --close             # restore original English build & original shortcuts (--keep-launcher to keep proxy launch)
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

## Left-Sidebar Multi-Account Switcher

Adds a native-style account switcher directly in the **left sidebar footer (right above the Settings button)**:

- **Auto-captures your active account** on startup into a locally encrypted vault (`%APPDATA%\Antigravity\agy-zh\accounts.vault.json`)
- **One-click Add New Account**: saves the active account first, clears active OS credentials & scope, reloads to Antigravity's native Google Sign-In screen, and automatically captures the newly signed-in account
- **2–4s hot switch without closing Antigravity**: snapshots any refreshed token from the active account, cleanly stops `language_server`, swaps the OS credential (`gemini:antigravity`), `credential-user-scope`, and onboarding email state (preventing repeated Terms prompts), then hot-restarts `language_server` with your existing proxy env intact while keeping all local projects & conversations
- **Unauthenticated / Verify fallback**: if a logged-out or Google `Verify` screen appears, a compact bottom-left pill lets you jump straight back to any saved account
- **Security**: OAuth blobs are encrypted at rest via Electron `safeStorage` (Windows DPAPI / macOS Keychain / Linux libsecret), never sent to renderer IPC, never passed via CLI `argv`, and IPC handlers enforce loopback top-frame sender checks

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
4. **Protocol-accurate launch & first-time Google login support**:
   - Injects both upper- and lower-case proxy env vars (`HTTP_PROXY`/`HTTPS_PROXY`/`ALL_PROXY`/`NO_PROXY` and lowercase) with loopback bypass (`localhost;127.0.0.1;[::1];<local>`) so `language_server` uses the proxy for Google APIs while OAuth loopback callbacks never get intercepted
   - Zero-delay fast path for `antigravity://` deep-link OAuth callbacks
   - For fresh users who have not signed in yet and don't have Windows system proxy/TUN enabled, prompts to temporarily enable Windows system proxy (with loopback bypass) so the default browser can complete Google sign-in, then automatically restores the original settings once signed in
   - Run option `[2]` in `工具箱-配置代理与还原.bat` (`tools/bat/login-doctor.bat`) or `python install.py doctor` for a 6-point check covering `language_server`, `accounts.google.com`, `oauth2.googleapis.com`, browser proxy readiness, loopback bypass and protocol registration

Logs live at `%LOCALAPPDATA%\AntigravityProxyLauncher\launcher.log`; set `AGY_ZH_FORCE=1` to force a reinstall; double-click `工具箱-配置代理与还原.bat` (`tools/bat/proxy-config.bat`) anytime to change proxy settings.

**Manual recovery (pick one)**:

1. Double-click `一键安装并启动.bat` (or run `python install.py install --close`)
2. Hand the README "Option 2" agent prompt to your local AI agent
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

1. **Dictionary merged and extended to 8,268 entries** — deduplicated merge of the three sources above, filling gaps
   that no single project covered (e.g. `Input Box`, `Reasoning Effort`,
   `Choose which key sends a message in the chat composer.`).
2. **New dynamic-string rules** (not covered upstream):
   - `Version 2.34.0` → `版本 2.34.0`
   - `Permanently deletes <project> including N active conversations.` → `永久删除 <project>，包括 N 个活跃对话`
   - `N active conversations` → `N 个活跃对话` (fixes leftover English on the project settings page)
   - `Send feedback as <email>` → `以 <email> 身份发送反馈`
   - short relative times (`7m ago` / `2h ago` / `3d ago`), `N files changed`, `N/M steps`, `Marked N conversations as read`, `Leaving on <date>`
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
8. **Left-sidebar multi-account hot switcher** (new): native-style switcher right above the Settings button (plus a
   bottom-left fallback pill on logged-out / `Verify` screens) backed by an OS-encrypted local vault (`safeStorage`:
   Windows DPAPI / macOS Keychain / Linux libsecret). Hot-restarts `language_server` in 2–4s without closing Electron,
   losing proxy env, or touching local conversations and projects.
9. **Zero-dependency Windows multi-proxy launcher & first-login guard** (new): auto-downloads official portable Python 3.12
   when missing, resolves proxies across 6 tiers (Clash / v2rayN / NekoBox / Sing-box / Hiddify / system proxy / TUN),
   auto-re-localizes after official updates, and ships `doctor` and `reset-login` recovery helpers.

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
├─ 一键安装并启动.bat                   main Windows entry (no Python needed: auto-install & launch)
├─ 工具箱-配置代理与还原.bat            Windows interactive toolbox (proxy GUI / login doctor / status / reset-login / restore)
├─ install.py                           main installer: status / install / accounts / launcher / proxy / doctor / reset-login / restore / build
├─ launcher.py                          multi-proxy launcher deployment, shortcut backup/restore & first-login doctor
├─ assets/
│  ├─ dict.json                         main dictionary (8,268 entries with overrides)
│  ├─ overrides.json                    project-level additions / overrides (onboarding, Verify, quotas & marketplace)
│  ├─ engine_preload.js                 DOM translation engine template
│  ├─ collector.js                      untranslated-text collector (renderer)
│  ├─ agy-zh-main.js                    collector sink & main-process module loader
│  ├─ agy-accounts-main.js              encrypted multi-account vault & hot-switch driver (main process)
│  └─ accounts_preload.js               left-sidebar multi-account card & unauthenticated fallback pill (renderer)
├─ vendor/                              upstream MIT code: ASAR codec + main-process patches
├─ tools/
│  ├─ launcher/Setup-OneClick.ps1       zero-dependency setup wizard & toolbox (auto portable Python)
│  ├─ launcher/Start-Antigravity.ps1    Windows multi-proxy + auto-localization launcher
│  ├─ bat/                              standalone English / single-action batch entries
│  ├─ report_missing.py                 gap analysis
│  ├─ set_repo_meta.py                  GitHub repo description & topics sync
│  └─ publish_release.py                Release packaging & publishing
└─ docs/                                screenshots
```

---

## FAQ

**Seeing "Further action is required to use Antigravity / Please verify your account"?**
This is a **Google server-side anti-abuse security check** (triggered by shared VPN/proxy IPs, unsupported regions, or stale local OAuth tokens — not a bug in the patch or launcher):
1. Switch your proxy to a clean, supported region (e.g., US / Japan / Singapore) and make sure **System Proxy** or **TUN mode** is enabled so your browser can load the verification page.
2. Click **Verify**, confirm the browser is signed into the **exact same Google account**, and finish the device/SMS check.
3. Still stuck in a verification loop? Remove stale **Antigravity / Google Code Assist** access at [myaccount.google.com/permissions](https://myaccount.google.com/permissions), then run option `[6]` in `工具箱-配置代理与还原.bat` (`python install.py reset-login --close`, which archives stale login cache while keeping all conversations & projects intact).
4. Re-open Antigravity via the Desktop shortcut and sign in again.

**An official auto-update reverted the UI to English.**
Just double-click your Desktop `Antigravity` icon and it will re-localize automatically (or double-click `一键安装并启动.bat`); settings and chat history are untouched.

**What happens if I click "check for updates" in settings?**
It queries this repo's Releases (`13083940714lx-lgtm/antigravity-zhcn`). Until a release is published it reports that no
online version was found, which does not affect the local localization.

**Does switching accounts erase local chats/projects or save tokens in plaintext?**
No. Switching swaps only the active OS credential (`gemini:antigravity`) and plugin scope while preserving all local conversations and projects. Saved OAuth blobs are encrypted at rest via OS secure storage (`safeStorage`) in `%APPDATA%\Antigravity\agy-zh\accounts.vault.json`, never passed via CLI args, and never sent to renderer IPC or any remote server.

**Does it upload anything?**
No. Localization changes local UI strings only; the update check requests a release version at most once per day when enabled; collected gaps and the encrypted account vault stay strictly local.

**Will my code be translated?**
No. The engine skips `code / pre / kbd`, editors (Monaco / CodeMirror), inputs and user messages.

---

## Disclaimer & license

This project only ships local UI localization scripts and dictionaries. It is not affiliated with Google or Antigravity
and contains no official program files; obtain the client from official channels. Use at your own risk.

Released under the [MIT License](LICENSE). Dictionary and engine copyrights remain with their upstream authors —
see the attribution section in LICENSE.
