'use strict';
/*
 * Antigravity 多账号管理 · 主进程模块（DPAPI 加密保险箱 + 系统凭据交换 + LS 热重启）
 *
 * - 凭据加密：仅通过 Electron safeStorage（Windows DPAPI / macOS Keychain / Linux libsecret）
 *   加密后落盘至 %APPDATA%\Antigravity\agy-zh\accounts.vault.json，不落盘明文 token。
 * - 安全边界：
 *   1) IPC 仅允许本地回环顶层 Hub 窗口调用（拒绝 webview / iframe / 远端 SSH 窗口）
 *   2) 任何 token / 加密载荷绝不发往渲染进程，也不经由命令行参数传递（均走 stdin/stdout）
 * - 切换机制：
 *   1) 先快照当前活跃账号凭据回保险箱（保留刷新后的最新 refresh_token）
 *   2) 停止 language_server 进程树（确保零锁冲突与零写入竞态）
 *   3) 原子写入目标账号的系统凭据（gemini:antigravity）、credential-user-scope 与 onboarding 标记
 *   4) 原地热重启 language_server 并重新引导所有本地 Hub 窗口至新端口首页（约 2~4 秒，不关窗口、保留代理）
 */

const { app, BrowserWindow, ipcMain, safeStorage } = require('electron');
const { execFile } = require('child_process');
const crypto = require('crypto');
const fs = require('fs');
const https = require('https');
const path = require('path');

const CRED_TARGET = process.env.AGY_ACCOUNTS_CRED_TARGET || 'gemini:antigravity';
const CRED_SERVICE = process.env.AGY_ACCOUNTS_CRED_SERVICE || 'gemini';
const CRED_USER = process.env.AGY_ACCOUNTS_CRED_USER || 'antigravity';

const ONBOARDING_KEYS = {
  EMAIL: 'agy.onboarding.lastLoginUsername',
  GCP_TOS: 'agy.onboarding.lastLoginIsGcpTos',
  STRATEGY: 'agy.onboarding.lastLoginStrategy',
};

const PS_CRED_SCRIPT = [
  '$ErrorActionPreference = "Stop"',
  '$ProgressPreference = "SilentlyContinue"',
  'Add-Type -Language CSharp -TypeDefinition @"',
  'using System;',
  'using System.Runtime.InteropServices;',
  'public static class AgyWinCred {',
  '  [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]',
  '  public struct CREDENTIAL {',
  '    public UInt32 Flags;',
  '    public UInt32 Type;',
  '    public string TargetName;',
  '    public string Comment;',
  '    public System.Runtime.InteropServices.ComTypes.FILETIME LastWritten;',
  '    public UInt32 CredentialBlobSize;',
  '    public IntPtr CredentialBlob;',
  '    public UInt32 Persist;',
  '    public UInt32 AttributeCount;',
  '    public IntPtr Attributes;',
  '    public string TargetAlias;',
  '    public string UserName;',
  '  }',
  '  [DllImport("advapi32.dll", EntryPoint = "CredReadW", CharSet = CharSet.Unicode, SetLastError = true)]',
  '  public static extern bool CredRead(string target, UInt32 type, UInt32 reservedFlag, out IntPtr credentialPtr);',
  '  [DllImport("advapi32.dll", EntryPoint = "CredWriteW", CharSet = CharSet.Unicode, SetLastError = true)]',
  '  public static extern bool CredWrite(ref CREDENTIAL userCredential, UInt32 flags);',
  '  [DllImport("advapi32.dll", EntryPoint = "CredDeleteW", CharSet = CharSet.Unicode, SetLastError = true)]',
  '  public static extern bool CredDelete(string target, UInt32 type, UInt32 flags);',
  '  [DllImport("advapi32.dll", EntryPoint = "CredFree", SetLastError = true)]',
  '  public static extern void CredFree(IntPtr buffer);',
  '  public static byte[] ReadBytes(string target) {',
  '    IntPtr ptr;',
  '    if (!CredRead(target, 1, 0, out ptr)) {',
  '      int err = Marshal.GetLastWin32Error();',
  '      if (err == 1168) return null;',
  '      throw new System.ComponentModel.Win32Exception(err);',
  '    }',
  '    try {',
  '      CREDENTIAL cred = (CREDENTIAL)Marshal.PtrToStructure(ptr, typeof(CREDENTIAL));',
  '      if (cred.CredentialBlob == IntPtr.Zero || cred.CredentialBlobSize == 0) return new byte[0];',
  '      byte[] data = new byte[cred.CredentialBlobSize];',
  '      Marshal.Copy(cred.CredentialBlob, data, 0, (int)cred.CredentialBlobSize);',
  '      return data;',
  '    } finally {',
  '      CredFree(ptr);',
  '    }',
  '  }',
  '  public static void WriteBytes(string target, string user, byte[] data) {',
  '    IntPtr blobPtr = IntPtr.Zero;',
  '    try {',
  '      if (data.Length > 0) {',
  '        blobPtr = Marshal.AllocCoTaskMem(data.Length);',
  '        Marshal.Copy(data, 0, blobPtr, data.Length);',
  '      }',
  '      CREDENTIAL cred = new CREDENTIAL();',
  '      cred.Type = 1;',
  '      cred.TargetName = target;',
  '      cred.UserName = user;',
  '      cred.Persist = 2;',
  '      cred.CredentialBlobSize = (UInt32)data.Length;',
  '      cred.CredentialBlob = blobPtr;',
  '      if (!CredWrite(ref cred, 0)) {',
  '        throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());',
  '      }',
  '    } finally {',
  '      if (blobPtr != IntPtr.Zero) Marshal.FreeCoTaskMem(blobPtr);',
  '    }',
  '  }',
  '  public static bool DeleteTarget(string target) {',
  '    if (CredDelete(target, 1, 0)) return true;',
  '    int err = Marshal.GetLastWin32Error();',
  '    if (err == 1168) return false;',
  '    throw new System.ComponentModel.Win32Exception(err);',
  '  }',
  '}',
  '"@',
  '$op = $env:AGY_CRED_OP',
  '$target = $env:AGY_CRED_TARGET',
  '$user = $env:AGY_CRED_USER',
  'if ($op -eq "read") {',
  '  $bytes = [AgyWinCred]::ReadBytes($target)',
  '  if ($null -eq $bytes) { [Console]::Out.WriteLine("AGY_CRED_MISSING") }',
  '  else { [Console]::Out.WriteLine("AGY_CRED_B64:" + [Convert]::ToBase64String($bytes)) }',
  '} elseif ($op -eq "write") {',
  '  $b64 = [Console]::In.ReadToEnd().Trim()',
  '  $bytes = [Convert]::FromBase64String($b64)',
  '  [AgyWinCred]::WriteBytes($target, $user, $bytes)',
  '  [Console]::Out.WriteLine("AGY_CRED_OK")',
  '} elseif ($op -eq "delete") {',
  '  [void][AgyWinCred]::DeleteTarget($target)',
  '  [Console]::Out.WriteLine("AGY_CRED_OK")',
  '} else {',
  '  throw "Unknown op: $op"',
  '}',
].join('\n');

const PS_CRED_ENCODED = Buffer.from(PS_CRED_SCRIPT, 'utf16le').toString('base64');

let _busy = false;
let _awaitingNewLogin = false;
let _loginWatchTimer = null;
let _loginWatchTicks = 0;
let _writeSeq = 0;

function getUserDataDir() {
  return app.getPath('userData');
}

function getStateDir() {
  return path.join(getUserDataDir(), 'agy-zh');
}

function getVaultPath() {
  return path.join(getStateDir(), 'accounts.vault.json');
}

function getUserScopePath() {
  return path.join(getUserDataDir(), 'credential-user-scope');
}

function getAppStoragePath() {
  return path.join(getUserDataDir(), 'app_storage.json');
}

function getLsLogPath() {
  try {
    if (app && typeof app.getPath === 'function') {
      const logsDir = app.getPath('logs');
      if (logsDir) return path.join(logsDir, 'language_server.log');
    }
  } catch (_e) { /* fall back */ }
  return path.join(getUserDataDir(), 'logs', 'language_server.log');
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function callLsLoopbackRpc(port, csrfToken, method, timeoutMs = 7000) {
  if (!port || !csrfToken) {
    return Promise.resolve({ ok: false, status: 0, error: 'missing_port_or_csrf' });
  }
  const payload = '{}';
  return new Promise((resolve) => {
    let settled = false;
    let req = null;
    const finish = (res) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      resolve(res);
    };
    const timer = setTimeout(() => {
      try { req && req.destroy(); } catch (_e) {}
      finish({ ok: false, status: 0, error: 'timeout' });
    }, timeoutMs);
    if (typeof timer.unref === 'function') timer.unref();

    try {
      req = https.request(
        {
          hostname: '127.0.0.1',
          port: Number(port),
          path: `/exa.language_server_pb.LanguageServerService/${method}`,
          method: 'POST',
          rejectUnauthorized: false,
          agent: false,
          headers: {
            'content-type': 'application/json',
            'connect-protocol-version': '1',
            'x-codeium-csrf-token': csrfToken,
            'content-length': String(Buffer.byteLength(payload)),
          },
        },
        (res) => {
          const chunks = [];
          let total = 0;
          res.on('data', (chunk) => {
            total += chunk.length;
            if (total <= 2 * 1024 * 1024) chunks.push(chunk);
          });
          res.on('end', () => {
            const status = res.statusCode || 0;
            const text = Buffer.concat(chunks).toString('utf8');
            if (status !== 200) {
              finish({ ok: false, status, error: text.slice(0, 240) });
              return;
            }
            try {
              finish({ ok: true, status, data: text ? JSON.parse(text) : {} });
            } catch (e) {
              finish({ ok: false, status, error: e.message });
            }
          });
          res.on('error', (err) => finish({ ok: false, status: 0, error: err.message }));
        }
      );
      req.on('error', (err) => finish({ ok: false, status: 0, error: err.message }));
      req.end(payload);
    } catch (err) {
      finish({ ok: false, status: 0, error: err.message });
    }
  });
}

function extractModelCountFromUserStatus(data) {
  if (!data || typeof data !== 'object') return 0;
  const us = data.userStatus || data.user_status;
  if (!us || typeof us !== 'object') return 0;
  const cm = us.cascadeModelConfigData || us.cascade_model_config_data;
  if (!cm || typeof cm !== 'object') return 0;
  const list = cm.clientModelConfigs || cm.client_model_configs;
  return Array.isArray(list) ? list.length : 0;
}

function extractEmailFromUserStatus(data) {
  if (!data || typeof data !== 'object') return '';
  const us = data.userStatus || data.user_status;
  if (!us || typeof us !== 'object') return '';
  const em = normalizeEmail(us.email || us.userEmail || us.user_email || '');
  return em && em.includes('@') ? em : '';
}

function decodeJwtEmail(jwt) {
  if (!jwt || typeof jwt !== 'string') return '';
  const parts = jwt.split('.');
  if (parts.length < 2 || !parts[1]) return '';
  try {
    const b64 = parts[1].replace(/-/g, '+').replace(/_/g, '/');
    const pad = b64.length % 4 ? '='.repeat(4 - (b64.length % 4)) : '';
    const payload = JSON.parse(Buffer.from(b64 + pad, 'base64').toString('utf8'));
    if (!payload || typeof payload !== 'object') return '';
    const em = normalizeEmail(payload.email || '');
    return em && em.includes('@') ? em : '';
  } catch (_e) {
    return '';
  }
}

function computeTokenHash(tokenStr) {
  const s = String(tokenStr || '').trim();
  if (!s) return '';
  return crypto.createHash('sha256').update(s).digest('hex').slice(0, 24);
}

async function queryLiveServerEmail(timeoutMs = 2500) {
  try {
    const host = global.__agyAccountsHost;
    if (!host || typeof host.getPort !== 'function' || typeof host.getCsrfToken !== 'function') {
      return '';
    }
    const port = Number(host.getPort() || 0);
    const csrf = host.getCsrfToken();
    if (!port || !csrf) return '';
    const res = await callLsLoopbackRpc(port, csrf, 'GetUserStatus', timeoutMs);
    return res && res.ok ? extractEmailFromUserStatus(res.data) : '';
  } catch (_e) {
    return '';
  }
}

function isAuthInteractiveBlock(authData) {
  const ar = authData && (authData.authResult || authData.auth_result);
  if (!ar || typeof ar !== 'object') return false;
  if (ar.hasValidAuth === true || ar.has_valid_auth === true) return false;
  return Boolean(
    ar.verificationRequired ||
    ar.verification_required ||
    ar.ineligible ||
    ar.tosViolation ||
    ar.tos_violation ||
    ar.projectRequired ||
    ar.project_required ||
    ar.licenseRequired ||
    ar.license_required ||
    ar.failureDetails ||
    ar.failure_details
  );
}

async function waitForLsStartupRefreshLog(logPath, startedAtMs, maxWaitMs = 9500, pollMs = 200) {
  if (!logPath) return { reason: 'no_log' };
  const deadline = Date.now() + maxWaitMs;
  while (Date.now() < deadline) {
    try {
      if (fs.existsSync(logPath)) {
        const st = fs.statSync(logPath);
        if (st.mtimeMs >= startedAtMs - 1500 && st.size > 0) {
          const text = fs.readFileSync(logPath, 'utf8');
          if (/State refresh took \d+ms/.test(text)) {
            return { reason: 'state_refresh_done' };
          }
          if (/Auth mode is unspecified, skipping fetchAvailableModels|FetchAvailableModels failed|Failed to poll FetchAvailableModels/.test(text)) {
            return { reason: 'fetch_models_failed' };
          }
          if (/Ineligible tier:|Verification Required|no stored token/.test(text)) {
            return { reason: 'auth_blocked' };
          }
        }
      }
    } catch (_e) { /* keep polling */ }
    await sleep(Math.min(pollMs, Math.max(20, deadline - Date.now())));
  }
  return { reason: 'timeout' };
}

async function waitForLanguageServerModelsReady(port, csrfToken, opts = {}) {
  const startedAtMs = opts.startedAtMs || Date.now();
  const logPath = opts.logPath !== undefined ? opts.logPath : getLsLogPath();
  const rpcFn = typeof opts.callRpc === 'function' ? opts.callRpc : callLsLoopbackRpc;
  const logWaitMs = typeof opts.logWaitMs === 'number' ? opts.logWaitMs : 9500;
  const retryDelayMs = typeof opts.retryDelayMs === 'number' ? opts.retryDelayMs : 800;

  // 1. 零 RPC 等待 language_server 完成 postAuthInit（避免在 AuthMode 未就绪前调用 GetUserStatus 污染 5 分钟空缓存）
  const logRes = await waitForLsStartupRefreshLog(logPath, startedAtMs, logWaitMs, opts.pollMs || 200);
  if (logRes.reason === 'auth_blocked') {
    return { ready: false, stopRetry: true, reason: 'auth_blocked', modelsCount: 0 };
  }

  let authData = null;
  if (logRes.reason === 'timeout' || logRes.reason === 'no_log') {
    // 兜底：若未观察到日志标记，先调用 GetAuthStatus 等待后端鉴权屏障结束，再查模型
    const authRes = await rpcFn(port, csrfToken, 'GetAuthStatus', 6000);
    if (authRes && authRes.ok) {
      authData = authRes.data;
      if (isAuthInteractiveBlock(authData)) {
        return { ready: false, stopRetry: true, reason: 'auth_interactive_block', modelsCount: 0 };
      }
    }
  }

  // 2. 验证 GetUserStatus 已包含可用模型目录（同时读取服务端真实邮箱用于防串号核验）
  const us1 = await rpcFn(port, csrfToken, 'GetUserStatus', 6000);
  const count1 = us1 && us1.ok ? extractModelCountFromUserStatus(us1.data) : 0;
  const email1 = us1 && us1.ok ? extractEmailFromUserStatus(us1.data) : '';
  if (count1 > 0) {
    return { ready: true, stopRetry: false, reason: 'ok', modelsCount: count1, serverEmail: email1 };
  }

  // 3. 若模型数为 0，先确认不是未登录 / Google Verify / 地区限制
  if (!authData) {
    const authRes = await rpcFn(port, csrfToken, 'GetAuthStatus', 5000);
    if (authRes && authRes.ok) {
      authData = authRes.data;
      if (isAuthInteractiveBlock(authData)) {
        return { ready: false, stopRetry: true, reason: 'auth_interactive_block', modelsCount: 0, serverEmail: email1 };
      }
    }
  }
  const hasTokRes = await rpcFn(port, csrfToken, 'HasAuthToken', 3000);
  if (hasTokRes && hasTokRes.ok && hasTokRes.data && hasTokRes.data.hasToken === false) {
    return { ready: false, stopRetry: true, reason: 'no_token', modelsCount: 0, serverEmail: '' };
  }

  // 4. 短暂等待后再读一次，防 fetchAvailableModels 刚落盘的毫秒级竞态
  await sleep(retryDelayMs);
  const us2 = await rpcFn(port, csrfToken, 'GetUserStatus', 6000);
  const count2 = us2 && us2.ok ? extractModelCountFromUserStatus(us2.data) : 0;
  const email2 = (us2 && us2.ok ? extractEmailFromUserStatus(us2.data) : '') || email1;
  if (count2 > 0) {
    return { ready: true, stopRetry: false, reason: 'ok_after_recheck', modelsCount: count2, serverEmail: email2 };
  }
  return { ready: false, stopRetry: false, reason: logRes.reason || 'empty_models', modelsCount: 0, serverEmail: email2 };
}

function normalizeEmail(val) {
  return String(val || '').trim().toLowerCase();
}

function isLoopbackHost(hostname) {
  const h = String(hostname || '').toLowerCase();
  return h === '127.0.0.1' || h === 'localhost' || h === '::1' || h === '[::1]';
}

function isAllowedSender(event) {
  try {
    if (!event || !event.sender) return false;
    if (event.senderFrame && event.sender.mainFrame && event.senderFrame !== event.sender.mainFrame) {
      return false;
    }
    const rawUrl = (event.senderFrame && event.senderFrame.url) || event.sender.getURL() || '';
    if (!rawUrl) return false;
    const u = new URL(rawUrl);
    if (u.protocol !== 'https:' && u.protocol !== 'http:') return false;
    return isLoopbackHost(u.hostname);
  } catch (_e) {
    return false;
  }
}

function isCredentialStoreSupported() {
  return process.platform === 'win32' || process.platform === 'darwin' || process.platform === 'linux';
}

function isEncryptionAvailable() {
  try {
    return Boolean(safeStorage && typeof safeStorage.isEncryptionAvailable === 'function' && safeStorage.isEncryptionAvailable());
  } catch (_e) {
    return false;
  }
}

function encryptSecret(plaintext) {
  if (!isEncryptionAvailable()) {
    throw new Error('系统安全加密（safeStorage）当前不可用，拒绝明文保存账号凭据');
  }
  return safeStorage.encryptString(String(plaintext)).toString('base64');
}

function decryptSecret(b64) {
  if (!isEncryptionAvailable()) {
    throw new Error('系统安全加密（safeStorage）当前不可用，无法解密账号凭据');
  }
  return safeStorage.decryptString(Buffer.from(String(b64), 'base64'));
}

// ---------------------------------------------------------------- OS 凭据读写

function runPowerShellCred(op, stdinData) {
  return new Promise((resolve, reject) => {
    const child = execFile(
      'powershell.exe',
      ['-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-EncodedCommand', PS_CRED_ENCODED],
      {
        windowsHide: true,
        timeout: 15000,
        maxBuffer: 1024 * 1024,
        env: {
          ...process.env,
          AGY_CRED_OP: op,
          AGY_CRED_TARGET: CRED_TARGET,
          AGY_CRED_USER: CRED_USER,
        },
      },
      (err, stdout, stderr) => {
        if (err) {
          const msg = (stderr || err.message || '').trim().slice(0, 400);
          reject(new Error(`Windows 凭据操作 (${op}) 失败: ${msg}`));
          return;
        }
        resolve(String(stdout || ''));
      }
    );
    if (stdinData !== undefined && child.stdin) {
      child.stdin.on('error', () => {});
      child.stdin.end(stdinData, 'utf8');
    } else if (child.stdin) {
      child.stdin.end();
    }
  });
}

function runExecFile(cmd, args, stdinData) {
  return new Promise((resolve, reject) => {
    const child = execFile(
      cmd,
      args,
      { timeout: 15000, maxBuffer: 1024 * 1024, windowsHide: true },
      (err, stdout, stderr) => {
        if (err) {
          err.stderrText = String(stderr || '');
          reject(err);
          return;
        }
        resolve(String(stdout || ''));
      }
    );
    if (stdinData !== undefined && child.stdin) {
      child.stdin.on('error', () => {});
      child.stdin.end(stdinData, 'utf8');
    } else if (child.stdin) {
      child.stdin.end();
    }
  });
}

async function readOsCredential() {
  if (process.platform === 'win32') {
    const out = await runPowerShellCred('read');
    for (const line of out.split(/\r?\n/)) {
      const t = line.trim();
      if (t === 'AGY_CRED_MISSING') return null;
      if (t.startsWith('AGY_CRED_B64:')) {
        return Buffer.from(t.slice('AGY_CRED_B64:'.length), 'base64').toString('utf8');
      }
    }
    return null;
  }
  if (process.platform === 'darwin') {
    try {
      const out = await runExecFile('/usr/bin/security', [
        'find-generic-password', '-s', CRED_SERVICE, '-a', CRED_USER, '-w',
      ]);
      const trimmed = out.trim();
      if (!trimmed) return null;
      // macOS security -w returns hex when blob contains newlines/non-ASCII
      if (/^[0-9a-fA-F]+$/.test(trimmed) && trimmed.length % 2 === 0 && !trimmed.startsWith('{')) {
        try {
          const decoded = Buffer.from(trimmed, 'hex').toString('utf8');
          if (decoded.trim().startsWith('{')) return decoded;
        } catch (_e) { /* fall through */ }
      }
      return trimmed;
    } catch (err) {
      if (err && (err.code === 44 || /could not be found/i.test(err.stderrText || ''))) {
        return null;
      }
      throw err;
    }
  }
  if (process.platform === 'linux') {
    try {
      const out = await runExecFile('secret-tool', ['lookup', 'service', CRED_SERVICE, 'username', CRED_USER]);
      return out.trim() ? out : null;
    } catch (err) {
      if (err && err.code === 1) return null;
      throw err;
    }
  }
  return null;
}

async function writeOsCredential(rawJson) {
  const payload = String(rawJson || '');
  if (!payload.trim()) {
    throw new Error('凭据内容为空，取消写入');
  }
  if (process.platform === 'win32') {
    const b64 = Buffer.from(payload, 'utf8').toString('base64');
    await runPowerShellCred('write', b64);
    return;
  }
  if (process.platform === 'darwin') {
    const hex = Buffer.from(payload, 'utf8').toString('hex');
    const cmd = `add-generic-password -U -s "${CRED_SERVICE}" -a "${CRED_USER}" -X "${hex}"\n`;
    await runExecFile('/usr/bin/security', ['-i'], cmd);
    return;
  }
  if (process.platform === 'linux') {
    await runExecFile(
      'secret-tool',
      ['store', '--label=Antigravity', 'service', CRED_SERVICE, 'username', CRED_USER],
      payload
    );
    return;
  }
  throw new Error(`当前平台 ${process.platform} 暂不支持系统凭据写入`);
}

async function deleteOsCredential() {
  if (process.platform === 'win32') {
    await runPowerShellCred('delete');
    return;
  }
  if (process.platform === 'darwin') {
    try {
      await runExecFile('/usr/bin/security', ['delete-generic-password', '-s', CRED_SERVICE, '-a', CRED_USER]);
    } catch (err) {
      if (err && (err.code === 44 || /could not be found/i.test(err.stderrText || ''))) return;
      throw err;
    }
    return;
  }
  if (process.platform === 'linux') {
    try {
      await runExecFile('secret-tool', ['clear', 'service', CRED_SERVICE, 'username', CRED_USER]);
    } catch (_e) { /* ignore missing */ }
  }
}

// ---------------------------------------------------------------- 本地辅助文件读写

function readUserScope() {
  try {
    const p = getUserScopePath();
    if (!fs.existsSync(p)) return '';
    return fs.readFileSync(p, 'utf8').trim();
  } catch (_e) {
    return '';
  }
}

function writeOrClearUserScope(scopeVal) {
  const p = getUserScopePath();
  const trimmed = String(scopeVal || '').trim();
  if (trimmed) {
    fs.writeFileSync(p, trimmed, 'utf8');
    return;
  }
  if (fs.existsSync(p)) {
    try {
      fs.mkdirSync(getStateDir(), { recursive: true });
      fs.renameSync(p, path.join(getStateDir(), 'last-credential-user-scope.bak'));
    } catch (_e) {
      try { fs.unlinkSync(p); } catch (_e2) { /* ignore */ }
    }
  }
}

function readAppStorageItems() {
  try {
    const host = global.__agyAccountsHost;
    const sm = host && typeof host.getStorageManager === 'function' ? host.getStorageManager() : null;
    if (sm && typeof sm.getItemsSync === 'function') {
      return sm.getItemsSync() || {};
    }
  } catch (_e) { /* fall back to disk */ }
  try {
    const p = getAppStoragePath();
    if (!fs.existsSync(p)) return {};
    const parsed = JSON.parse(fs.readFileSync(p, 'utf8'));
    return parsed && typeof parsed === 'object' ? parsed : {};
  } catch (_e) {
    return {};
  }
}

async function updateAppStorageItems(changes) {
  try {
    const host = global.__agyAccountsHost;
    const sm = host && typeof host.getStorageManager === 'function' ? host.getStorageManager() : null;
    if (sm && typeof sm.updateItems === 'function') {
      await sm.updateItems(changes);
      return;
    }
  } catch (err) {
    console.warn('[agy-accounts] StorageManager updateItems fallback:', err.message);
  }
  const p = getAppStoragePath();
  let cur = {};
  try {
    if (fs.existsSync(p)) {
      const parsed = JSON.parse(fs.readFileSync(p, 'utf8'));
      if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) cur = parsed;
    }
  } catch (_e) { cur = {}; }
  for (const [k, v] of Object.entries(changes)) {
    if (v === null) delete cur[k];
    else cur[k] = String(v);
  }
  fs.mkdirSync(path.dirname(p), { recursive: true });
  const tmp = `${p}.${process.pid}.${++_writeSeq}.tmp`;
  fs.writeFileSync(tmp, JSON.stringify(cur, null, 2), 'utf8');
  fs.renameSync(tmp, p);
}

// ---------------------------------------------------------------- 保险箱读写

function parseStoredToken(rawText) {
  if (!rawText || typeof rawText !== 'string') return null;
  const trimmed = rawText.trim();
  if (!trimmed) return null;
  let obj;
  try {
    obj = JSON.parse(trimmed);
  } catch (_e) {
    return null;
  }
  if (!obj || typeof obj !== 'object') return null;
  const tok = obj.token && typeof obj.token === 'object' ? obj.token : null;
  const hasToken = Boolean(tok && (tok.refresh_token || tok.access_token));
  if (!hasToken) return null;
  const jwtEmail = decodeJwtEmail(obj.id_token || (tok && tok.id_token) || '');
  const fieldEmail = normalizeEmail(obj.id_token_email || (tok && tok.id_token_email) || '');
  const resolvedEmail = jwtEmail || (fieldEmail && fieldEmail.includes('@') ? fieldEmail : '');
  const refreshTokenHash = tok && tok.refresh_token ? computeTokenHash(tok.refresh_token) : '';
  return {
    raw: trimmed,
    email: resolvedEmail,
    jwtEmail,
    fieldEmail,
    authMethod: String(obj.auth_method || 'consumer'),
    writerId: String(obj.writer_id || ''),
    userTier: String(obj.user_tier || ''),
    hasRefreshToken: Boolean(tok && tok.refresh_token),
    refreshTokenHash,
    expiry: tok && tok.expiry ? String(tok.expiry) : '',
  };
}

function deriveAccountId(parsed, storageEmail, emailHint, serverEmail) {
  const srv = normalizeEmail(serverEmail);
  const email = (srv && srv.includes('@') ? srv : '')
    || parsed.jwtEmail
    || parsed.email
    || normalizeEmail(storageEmail)
    || normalizeEmail(emailHint);
  if (email && email.includes('@')) {
    return { id: email, email };
  }
  const seed = parsed.writerId || crypto.createHash('sha256').update(parsed.raw).digest('hex');
  const short = crypto.createHash('sha256').update(seed).digest('hex').slice(0, 12);
  return { id: `account-${short}`, email: '' };
}

function loadVault() {
  const vp = getVaultPath();
  if (!fs.existsSync(vp)) {
    return { version: 1, activeAccountId: null, accounts: [] };
  }
  try {
    const parsed = JSON.parse(fs.readFileSync(vp, 'utf8'));
    if (parsed && typeof parsed === 'object' && Array.isArray(parsed.accounts)) {
      return {
        version: 1,
        activeAccountId: parsed.activeAccountId || null,
        accounts: parsed.accounts.filter((a) => a && typeof a === 'object' && typeof a.id === 'string'),
      };
    }
  } catch (err) {
    console.error('[agy-accounts] Failed to read vault:', err.message);
  }
  return { version: 1, activeAccountId: null, accounts: [] };
}

function saveVault(vault) {
  const dir = getStateDir();
  fs.mkdirSync(dir, { recursive: true });
  const vp = getVaultPath();
  if (fs.existsSync(vp)) {
    try { fs.copyFileSync(vp, vp + '.bak'); } catch (_e) { /* best effort */ }
  }
  const tmp = `${vp}.${process.pid}.${++_writeSeq}.tmp`;
  fs.writeFileSync(tmp, JSON.stringify(vault, null, 2), { encoding: 'utf8', mode: 0o600 });
  fs.renameSync(tmp, vp);
}

function sanitizeAccountForUi(acct, activeId) {
  return {
    id: acct.id,
    email: acct.email || '',
    label: acct.label || '',
    authMethod: acct.authMethod || 'consumer',
    isGcpTos: Boolean(acct.isGcpTos),
    userTier: acct.userTier || '',
    hasRefreshToken: acct.hasRefreshToken !== false,
    addedAt: acct.addedAt || 0,
    lastUsedAt: acct.lastUsedAt || 0,
    tokenUpdatedAt: acct.tokenUpdatedAt || 0,
    identityConflict: acct.identityConflict || '',
    isActive: Boolean(activeId && acct.id === activeId),
  };
}

function buildPublicState(vault) {
  const sorted = [...vault.accounts].sort((a, b) => {
    if (a.id === vault.activeAccountId) return -1;
    if (b.id === vault.activeAccountId) return 1;
    return (b.lastUsedAt || 0) - (a.lastUsedAt || 0);
  });
  return {
    ok: true,
    supported: isCredentialStoreSupported(),
    encryptionAvailable: isEncryptionAvailable(),
    busy: _busy,
    awaitingNewLogin: _awaitingNewLogin,
    activeAccountId: vault.activeAccountId || null,
    accounts: sorted.map((a) => sanitizeAccountForUi(a, vault.activeAccountId)),
  };
}

function broadcastChanged(vault) {
  const payload = buildPublicState(vault || loadVault());
  try {
    for (const win of BrowserWindow.getAllWindows()) {
      if (!win || win.isDestroyed()) continue;
      const wc = win.webContents;
      if (!wc || wc.isDestroyed()) continue;
      try {
        const u = new URL(wc.getURL() || '');
        if (isLoopbackHost(u.hostname)) {
          wc.send('agy-accounts:changed', payload);
        }
      } catch (_e) { /* ignore non-URL windows */ }
    }
  } catch (_e) { /* ignore */ }
}

// ---------------------------------------------------------------- 核心业务操作

async function captureCurrentAccount(opts) {
  const vault = loadVault();
  if (!isCredentialStoreSupported() || !isEncryptionAvailable()) {
    return { vault, captured: null };
  }
  let raw = null;
  try {
    raw = await readOsCredential();
  } catch (err) {
    console.warn('[agy-accounts] readOsCredential failed:', err.message);
    return { vault, captured: null };
  }
  const parsed = parseStoredToken(raw);
  if (!parsed) {
    if (vault.activeAccountId !== null) {
      vault.activeAccountId = null;
      saveVault(vault);
    }
    return { vault, captured: null };
  }

  const storage = readAppStorageItems();
  const storageEmail = storage[ONBOARDING_KEYS.EMAIL] || '';
  const emailHint = opts && opts.emailHint ? opts.emailHint : '';
  const lsStopped = Boolean(opts && opts.lsStopped);
  let serverEmail = normalizeEmail(opts && opts.serverEmail ? opts.serverEmail : '');
  if (!serverEmail && !lsStopped) {
    serverEmail = await queryLiveServerEmail(2500);
  }
  const authoritativeEmail = (serverEmail && serverEmail.includes('@') ? serverEmail : '') || parsed.jwtEmail || '';
  const trustedCredEmail = authoritativeEmail || parsed.email;

  // 若服务端真实邮箱与系统凭据里滞后的 id_token_email 冲突，按服务端权威身份归档并警告
  if (serverEmail && parsed.email && serverEmail !== parsed.email) {
    console.warn(`[agy-accounts] Identity mismatch: credential email=${parsed.email}, server email=${serverEmail}; trusting server email`);
  }

  // 防串号匹配优先级：
  // 1) 权威邮箱（服务端 GetUserStatus 或 id_token JWT）精确命中
  // 2) refreshTokenHash 精确命中（同一 refresh_token 绝不跨账号槽位覆写）
  // 3) 仅当无其他账号占用同一 refreshTokenHash 时，才允许按 parsed.email / storageEmail / emailHint 定位
  const tokenHash = parsed.refreshTokenHash || '';
  const hashOwner = tokenHash
    ? vault.accounts.find((a) => a.refreshTokenHash && a.refreshTokenHash === tokenHash)
    : null;

  let id = '';
  let email = '';
  let existing = null;

  if (authoritativeEmail) {
    id = authoritativeEmail;
    email = authoritativeEmail;
    existing = vault.accounts.find((a) => a.id === id || normalizeEmail(a.email) === email) || null;
  } else if (hashOwner) {
    // 缺少服务端/JWT 权威邮箱时，若 refresh_token 已属于某个已知槽位，严禁被滞后的 storageEmail 改写到其他槽位
    existing = hashOwner;
    id = hashOwner.id;
    email = hashOwner.email || parsed.email || '';
  } else {
    const derived = deriveAccountId(parsed, storageEmail, emailHint, '');
    id = derived.id;
    email = derived.email;
    existing = vault.accounts.find((a) => a.id === id)
      || (email ? vault.accounts.find((a) => normalizeEmail(a.email) === email) : null)
      || (parsed.writerId ? vault.accounts.find((a) => a.writerId && a.writerId === parsed.writerId) : null);

    // 若既无服务端邮箱也无凭据内嵌邮箱，且将要覆写的目标槽位已有不同的 refreshTokenHash，则拒绝盲写防串号
    if (existing && !trustedCredEmail && tokenHash && existing.refreshTokenHash && existing.refreshTokenHash !== tokenHash) {
      console.warn(`[agy-accounts] Refusing to overwrite ${existing.id} with unverified token (hash mismatch)`);
      return { vault, captured: null, skippedReason: 'unverified_token_hash_mismatch' };
    }
  }

  // 若存在另一槽位持有相同 refreshTokenHash，但当前已由权威身份确认归属于 existing，则标记另一槽位为串号冲突
  if (hashOwner && existing && hashOwner.id !== existing.id) {
    hashOwner.identityConflict = email || existing.id;
  }

  const now = Date.now();
  const userScope = readUserScope();
  const isGcpTos = storage[ONBOARDING_KEYS.GCP_TOS] === 'true';
  const loginStrategy = String(storage[ONBOARDING_KEYS.STRATEGY] || '');
  const encryptedCredB64 = encryptSecret(parsed.raw);
  const scopeOwner = userScope
    ? vault.accounts.find((a) => a.userScope && a.userScope === userScope && (!existing || a.id !== existing.id) && !a.identityConflict)
    : null;
  const safeUserScope = (userScope && trustedCredEmail && !scopeOwner) ? userScope : '';

  if (existing) {
    existing.id = id;
    if (email) existing.email = email;
    existing.authMethod = parsed.authMethod;
    existing.writerId = parsed.writerId || existing.writerId || '';
    existing.userTier = parsed.userTier || existing.userTier || '';
    existing.hasRefreshToken = parsed.hasRefreshToken;
    if (tokenHash) existing.refreshTokenHash = tokenHash;
    existing.isGcpTos = isGcpTos;
    if (loginStrategy) existing.loginStrategy = loginStrategy;
    if (safeUserScope) existing.userScope = safeUserScope;
    if (authoritativeEmail) delete existing.identityConflict;
    existing.encryptedCredB64 = encryptedCredB64;
    existing.tokenUpdatedAt = now;
    existing.lastUsedAt = now;
  } else {
    existing = {
      id,
      email,
      label: '',
      authMethod: parsed.authMethod,
      writerId: parsed.writerId,
      userTier: parsed.userTier,
      hasRefreshToken: parsed.hasRefreshToken,
      refreshTokenHash: tokenHash,
      isGcpTos,
      loginStrategy,
      userScope: safeUserScope,
      encryptedCredB64,
      addedAt: now,
      lastUsedAt: now,
      tokenUpdatedAt: now,
    };
    vault.accounts.push(existing);
  }

  vault.activeAccountId = existing.id;
  saveVault(vault);
  return { vault, captured: existing };
}

function stopPostLoginWatcher() {
  if (_loginWatchTimer) {
    clearInterval(_loginWatchTimer);
    _loginWatchTimer = null;
  }
  _loginWatchTicks = 0;
  _awaitingNewLogin = false;
}

function startPostLoginWatcher() {
  stopPostLoginWatcher();
  _awaitingNewLogin = true;
  _loginWatchTimer = setInterval(async () => {
    _loginWatchTicks += 1;
    if (_loginWatchTicks > 120) {
      stopPostLoginWatcher();
      broadcastChanged();
      return;
    }
    if (_busy) return;
    try {
      const { vault, captured } = await captureCurrentAccount();
      if (captured) {
        stopPostLoginWatcher();
        broadcastChanged(vault);
      }
    } catch (_e) { /* keep polling */ }
  }, 2500);
}

async function applySwapAndRestart(beforeStartFn, opts = {}) {
  const host = global.__agyAccountsHost;
  if (host && typeof host.restartLanguageServer === 'function') {
    const wantModelWait = Boolean(
      opts.waitForModels &&
      host.supportsDeferredReload &&
      typeof host.reloadWindows === 'function' &&
      typeof host.getCsrfToken === 'function'
    );

    if (!wantModelWait) {
      await host.restartLanguageServer(beforeStartFn, { resetToHome: true });
      return { method: 'hot-restart' };
    }

    let startedAtMs = Date.now();
    let activePort = await host.restartLanguageServer(beforeStartFn, {
      resetToHome: true,
      deferWindowReload: true,
    });
    const csrf = host.getCsrfToken();
    let modelsReady = false;
    let retried = false;
    let serverEmail = '';

    try {
      const check1 = await waitForLanguageServerModelsReady(activePort, csrf, { startedAtMs });
      serverEmail = check1.serverEmail || '';
      if (check1.ready) {
        modelsReady = true;
      } else if (!check1.stopRetry) {
        // 首次启动可能因代理瞬时 TLS 超时或外部轮询触发空模型缓存，自动静默重启 LS 恢复一次
        console.warn(`[agy-accounts] Models empty after switch (${check1.reason}); retrying language server once`);
        retried = true;
        startedAtMs = Date.now();
        activePort = await host.restartLanguageServer(null, {
          resetToHome: true,
          deferWindowReload: true,
        });
        const check2 = await waitForLanguageServerModelsReady(activePort, csrf, { startedAtMs });
        modelsReady = check2.ready;
        if (check2.serverEmail) serverEmail = check2.serverEmail;
      }
    } catch (err) {
      console.warn('[agy-accounts] waitForLanguageServerModelsReady error:', err && err.message ? err.message : String(err));
    } finally {
      try {
        host.reloadWindows(activePort, true);
      } catch (err) {
        console.warn('[agy-accounts] reloadWindows failed:', err && err.message ? err.message : String(err));
      }
    }
    return { method: 'hot-restart', modelsReady, retried, serverEmail };
  }
  // 兜底：若未来 Antigravity main.js 结构变化未挂接热重启桥，则改走整应用重启
  await beforeStartFn();
  setTimeout(() => {
    app.relaunch();
    app.exit(0);
  }, 150);
  return { method: 'relaunch' };
}

async function switchAccount(targetId) {
  if (_busy) {
    return { ok: false, error: '正在切换账号，请稍候…' };
  }
  const id = String(targetId || '').trim();
  if (!id) {
    return { ok: false, error: '未指定目标账号' };
  }
  if (!isCredentialStoreSupported() || !isEncryptionAvailable()) {
    return { ok: false, error: '当前系统不支持安全凭据切换' };
  }

  const preVault = loadVault();
  const targetMeta = preVault.accounts.find((a) => a.id === id);
  if (!targetMeta || !targetMeta.encryptedCredB64) {
    return { ok: false, error: '未在保险箱中找到该账号凭据' };
  }

  // 在停止 language_server 之前先校验目标凭据可解密、格式完整
  let targetRawJson;
  try {
    targetRawJson = decryptSecret(targetMeta.encryptedCredB64);
    if (!parseStoredToken(targetRawJson)) {
      return { ok: false, error: '目标账号凭据已损坏或为空，请移除后重新登录' };
    }
  } catch (err) {
    return { ok: false, error: `解密目标账号失败：${err.message}` };
  }

  // 切号前先在 LS 仍在运行时探测一次服务端真实邮箱，避免 LS 停机后依赖滞后的 app_storage.json
  const preSwitchServerEmail = await queryLiveServerEmail(1800);

  _busy = true;
  stopPostLoginWatcher();
  broadcastChanged();

  try {
    const result = await applySwapAndRestart(async () => {
      // 1. LS 已完全退出：结合停机前获取的服务端邮箱快照当前系统凭据，严禁跨槽位污染
      try {
        await captureCurrentAccount({ lsStopped: true, serverEmail: preSwitchServerEmail });
      } catch (err) {
        console.warn('[agy-accounts] pre-switch capture skipped:', err.message);
      }

      const vault = loadVault();
      const target = vault.accounts.find((a) => a.id === id);
      if (!target) {
        throw new Error('目标账号已不存在');
      }

      // 2. 写入目标账号的 OS 凭据（gemini:antigravity）
      await writeOsCredential(targetRawJson);

      // 3. 同步 per-user 插件作用域（若存在与其他正常槽位碰撞的 userScope 则清空让客户端重建）
      const dupScope = target.userScope
        ? vault.accounts.some((a) => a.id !== target.id && a.userScope && a.userScope === target.userScope && !a.identityConflict)
        : false;
      writeOrClearUserScope(dupScope ? '' : (target.userScope || ''));

      // 4. 同步 onboarding 账号记录，避免每次切换重复弹出用户协议页
      await updateAppStorageItems({
        [ONBOARDING_KEYS.EMAIL]: target.email || null,
        [ONBOARDING_KEYS.GCP_TOS]: target.email ? String(Boolean(target.isGcpTos)) : null,
        [ONBOARDING_KEYS.STRATEGY]: target.loginStrategy || null,
      });

      // 5. 更新活跃账号与时间
      target.lastUsedAt = Date.now();
      vault.activeAccountId = target.id;
      saveVault(vault);
    }, { waitForModels: true });

    // 6. 切换后服务端身份核验：若 Google 实际登录的邮箱与目标槽位不符，立刻拦截标注串号并校正活跃状态
    const expectedEmail = normalizeEmail(targetMeta.email || (targetMeta.id.includes('@') ? targetMeta.id : ''));
    const actualEmail = normalizeEmail(result.serverEmail || '');
    if (expectedEmail && actualEmail && actualEmail !== expectedEmail) {
      const fixVault = loadVault();
      const dirty = fixVault.accounts.find((a) => a.id === id);
      if (dirty) dirty.identityConflict = actualEmail;
      const realOwner = fixVault.accounts.find((a) => a.id === actualEmail || normalizeEmail(a.email) === actualEmail);
      fixVault.activeAccountId = realOwner ? realOwner.id : actualEmail;
      saveVault(fixVault);
      await updateAppStorageItems({ [ONBOARDING_KEYS.EMAIL]: actualEmail }).catch(() => {});
      broadcastChanged(fixVault);
      return {
        ...buildPublicState(fixVault),
        ok: false,
        identityMismatch: true,
        actualEmail,
        error: `该槽位凭据实际对应 ${actualEmail}（已串号），请移除此条目后点击「+ 添加 / 登录新账号」重新登录`,
      };
    }

    const finalVault = loadVault();
    if (actualEmail && actualEmail === expectedEmail) {
      const okTarget = finalVault.accounts.find((a) => a.id === id);
      if (okTarget && okTarget.identityConflict) {
        delete okTarget.identityConflict;
        saveVault(finalVault);
      }
    }
    return { ...buildPublicState(finalVault), switchedTo: id, method: result.method, modelsReady: result.modelsReady, serverEmail: actualEmail };
  } catch (err) {
    return { ok: false, error: err && err.message ? err.message : String(err) };
  } finally {
    _busy = false;
    broadcastChanged();
  }
}

async function addNewAccount() {
  if (_busy) {
    return { ok: false, error: '正在执行账号切换，请稍候…' };
  }
  if (!isCredentialStoreSupported() || !isEncryptionAvailable()) {
    return { ok: false, error: '当前系统不支持多账号安全保存' };
  }

  // 退出登录前先读取正在运行的 LS 服务端真实邮箱，避免停机后串槽
  const preLogoutServerEmail = await queryLiveServerEmail(1800);

  _busy = true;
  broadcastChanged();

  try {
    let savedBeforeLogout = null;
    const result = await applySwapAndRestart(async () => {
      // 1. 先完整保存当前活跃账号到保险箱，绝不丢号
      const cap = await captureCurrentAccount({ lsStopped: true, serverEmail: preLogoutServerEmail });
      savedBeforeLogout = cap.captured ? cap.captured.id : null;

      // 2. 清空系统活跃凭据与作用域，引导 Antigravity 进入原生 Google 登录页
      await deleteOsCredential();
      writeOrClearUserScope('');
      await updateAppStorageItems({
        [ONBOARDING_KEYS.EMAIL]: null,
        [ONBOARDING_KEYS.GCP_TOS]: null,
        [ONBOARDING_KEYS.STRATEGY]: null,
      });

      const vault = loadVault();
      vault.activeAccountId = null;
      saveVault(vault);
    });

    startPostLoginWatcher();
    const finalVault = loadVault();
    return {
      ...buildPublicState(finalVault),
      savedBeforeLogout,
      method: result.method,
    };
  } catch (err) {
    return { ok: false, error: err && err.message ? err.message : String(err) };
  } finally {
    _busy = false;
    broadcastChanged();
  }
}

function renameAccount(id, label) {
  const cleanId = String(id || '').trim();
  const cleanLabel = String(label || '').trim().slice(0, 32);
  const vault = loadVault();
  const acct = vault.accounts.find((a) => a.id === cleanId);
  if (!acct) return { ok: false, error: '账号不存在' };
  acct.label = cleanLabel;
  saveVault(vault);
  broadcastChanged(vault);
  return buildPublicState(vault);
}

function removeAccount(id) {
  const cleanId = String(id || '').trim();
  const vault = loadVault();
  const idx = vault.accounts.findIndex((a) => a.id === cleanId);
  if (idx === -1) return { ok: false, error: '账号不存在' };
  if (vault.activeAccountId && vault.accounts[idx].id === vault.activeAccountId) {
    return { ok: false, error: '无法移除当前正在使用的账号，请先切换其他账号或点击「添加新账号」' };
  }
  vault.accounts.splice(idx, 1);
  saveVault(vault);
  broadcastChanged(vault);
  return buildPublicState(vault);
}

// ---------------------------------------------------------------- IPC 注册

function registerIpc() {
  const guarded = (channel, handler) => {
    try { ipcMain.removeHandler(channel); } catch (_e) { /* ignore */ }
    ipcMain.handle(channel, async (event, ...args) => {
      if (!isAllowedSender(event)) {
        return { ok: false, error: 'forbidden' };
      }
      try {
        return await handler(event, ...args);
      } catch (err) {
        return { ok: false, error: err && err.message ? err.message : String(err) };
      }
    });
  };

  guarded('agy-accounts:list', async (_ev, opts) => {
    if (!_busy) {
      try {
        await captureCurrentAccount(opts && typeof opts === 'object' ? opts : undefined);
      } catch (_e) { /* return cached vault */ }
    }
    return buildPublicState(loadVault());
  });

  guarded('agy-accounts:capture', async (_ev, opts) => {
    if (_busy) return buildPublicState(loadVault());
    const { vault } = await captureCurrentAccount(opts && typeof opts === 'object' ? opts : undefined);
    broadcastChanged(vault);
    return buildPublicState(vault);
  });

  guarded('agy-accounts:switch', async (_ev, payload) => {
    const id = payload && typeof payload === 'object' ? payload.id : payload;
    return switchAccount(id);
  });

  guarded('agy-accounts:add-new', async () => {
    return addNewAccount();
  });

  guarded('agy-accounts:rename', async (_ev, payload) => {
    if (!payload || typeof payload !== 'object') return { ok: false, error: '参数无效' };
    return renameAccount(payload.id, payload.label);
  });

  guarded('agy-accounts:remove', async (_ev, payload) => {
    const id = payload && typeof payload === 'object' ? payload.id : payload;
    return removeAccount(id);
  });
}

if (app && typeof app.whenReady === 'function') {
  registerIpc();
  app.whenReady().then(() => {
    setTimeout(() => {
      if (!_busy) {
        captureCurrentAccount()
          .then(({ vault }) => broadcastChanged(vault))
          .catch((err) => console.warn('[agy-accounts] boot capture:', err.message));
      }
    }, 3500);
  });
  app.on('will-quit', () => {
    stopPostLoginWatcher();
  });
}

module.exports = {
  getVaultPath,
  readOsCredential,
  writeOsCredential,
  deleteOsCredential,
  parseStoredToken,
  deriveAccountId,
  captureCurrentAccount,
  switchAccount,
  addNewAccount,
  renameAccount,
  removeAccount,
  extractModelCountFromUserStatus,
  extractEmailFromUserStatus,
  decodeJwtEmail,
  computeTokenHash,
  isAuthInteractiveBlock,
  waitForLsStartupRefreshLog,
  waitForLanguageServerModelsReady,
};
