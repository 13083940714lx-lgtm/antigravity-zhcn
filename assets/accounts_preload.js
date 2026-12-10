/* ===== Antigravity 多账号切换 · 左侧边栏 UI（渲染进程 Preload） =====
 * 挂载位置：
 *  1) 主界面左侧边栏底部（[data-testid="settings-button"] 上方），随侧边栏宽窄自适应；
 *  2) 未登录 / 验证页（无侧边栏）且保险箱已有已存账号时，在左下角显示轻量快捷切换胶囊。
 *
 * 所有注入节点均带 data-agy-zh-guard="1" 与 data-agy-zh-ignore="1"，
 * 与 DOM 翻译引擎及漏翻收集器完全隔离，且仅在本地回环 Hub 页面激活。
 */
(function () {
  'use strict';
  if (typeof window === 'undefined' || typeof document === 'undefined') return;
  if (window.__agyAccountsUiInstalled) return;

  try {
    var host = (window.location && window.location.hostname || '').toLowerCase();
    if (host && host !== '127.0.0.1' && host !== 'localhost' && host !== '::1' && host !== '[::1]') {
      return;
    }
  } catch (_e) {
    return;
  }

  var ipc = null;
  try {
    var electron = require('electron');
    if (electron && electron.ipcRenderer && typeof electron.ipcRenderer.invoke === 'function') {
      ipc = electron.ipcRenderer;
    }
  } catch (_e) {
    ipc = null;
  }
  if (!ipc) return;
  window.__agyAccountsUiInstalled = true;

  var GUARD_ATTR = 'data-agy-zh-guard';
  var IGNORE_ATTR = 'data-agy-zh-ignore';
  var WRAP_ID = 'agy-accounts-sidebar-wrap';
  var FLOATING_ID = 'agy-accounts-floating-chip';
  var POPOVER_ID = 'agy-accounts-popover';
  var STYLE_ID = 'agy-accounts-style';

  var AVATAR_COLORS = [
    '#2563EB', '#0891B2', '#059669', '#D97706',
    '#DC2626', '#7C3AED', '#DB2777', '#4F46E5'
  ];

  var state = {
    loaded: false,
    supported: true,
    encryptionAvailable: true,
    busy: false,
    busyText: '',
    awaitingNewLogin: false,
    activeAccountId: null,
    accounts: [],
    popoverOpen: false,
    editingId: null,
    confirmRemoveId: null,
    error: '',
    info: '',
  };

  var mountTimer = null;
  var confirmTimer = null;
  var resizeObs = null;
  var observedContainer = null;

  function markGuard(el) {
    el.setAttribute(GUARD_ATTR, '1');
    el.setAttribute(IGNORE_ATTR, '1');
    return el;
  }

  function hashColor(seed) {
    var s = String(seed || 'a');
    var h = 0;
    for (var i = 0; i < s.length; i++) {
      h = ((h << 5) - h + s.charCodeAt(i)) | 0;
    }
    return AVATAR_COLORS[Math.abs(h) % AVATAR_COLORS.length];
  }

  function displayNameOf(acct) {
    if (!acct) return '未登录账号';
    if (acct.label && acct.label.trim()) return acct.label.trim();
    if (acct.email && acct.email.indexOf('@') > 0) {
      return acct.email.slice(0, acct.email.indexOf('@'));
    }
    return acct.email || acct.id || '已保存账号';
  }

  function avatarCharOf(acct) {
    var name = displayNameOf(acct);
    return name ? name.slice(0, 1).toUpperCase() : '?';
  }

  function getActiveAccount() {
    for (var i = 0; i < state.accounts.length; i++) {
      if (state.accounts[i].isActive || state.accounts[i].id === state.activeAccountId) {
        return state.accounts[i];
      }
    }
    return null;
  }

  function detectDarkTheme(anchor) {
    try {
      var cur = anchor || document.body || document.documentElement;
      while (cur && cur.nodeType === 1) {
        var bg = window.getComputedStyle(cur).backgroundColor;
        var m = /rgba?\(\s*([0-9]+)\s*,\s*([0-9]+)\s*,\s*([0-9]+)(?:\s*,\s*([0-9.]+))?\s*\)/i.exec(bg || '');
        if (m) {
          var alpha = m[4] === undefined ? 1 : parseFloat(m[4]);
          if (alpha > 0.15) {
            var lum = 0.299 * Number(m[1]) + 0.587 * Number(m[2]) + 0.114 * Number(m[3]);
            return lum < 128;
          }
        }
        cur = cur.parentElement;
      }
      if (document.documentElement && document.documentElement.classList && document.documentElement.classList.contains('dark')) {
        return true;
      }
      if (window.matchMedia) {
        return window.matchMedia('(prefers-color-scheme: dark)').matches;
      }
    } catch (_e) { /* ignore */ }
    return false;
  }

  function getPalette(dark) {
    if (dark) {
      return {
        dark: true,
        text: '#F4F4F5',
        muted: 'rgba(244, 244, 245, 0.62)',
        subtleBg: 'rgba(255, 255, 255, 0.05)',
        hoverBg: 'rgba(255, 255, 255, 0.09)',
        activeRowBg: 'rgba(96, 165, 250, 0.13)',
        border: 'rgba(255, 255, 255, 0.12)',
        divider: 'rgba(255, 255, 255, 0.08)',
        popoverBg: '#1F2024',
        popoverShadow: '0 14px 36px rgba(0, 0, 0, 0.52), 0 0 0 1px rgba(255, 255, 255, 0.10)',
        accent: '#60A5FA',
        accentBg: 'rgba(96, 165, 250, 0.16)',
        primaryBg: '#2563EB',
        primaryHover: '#1D4ED8',
        primaryText: '#FFFFFF',
        ok: '#22C55E',
        okBg: 'rgba(34, 197, 94, 0.16)',
        danger: '#F87171',
        dangerBg: 'rgba(248, 113, 113, 0.15)',
        inputBg: 'rgba(255, 255, 255, 0.07)',
      };
    }
    return {
      dark: false,
      text: '#111827',
      muted: 'rgba(17, 24, 39, 0.58)',
      subtleBg: 'rgba(17, 24, 39, 0.04)',
      hoverBg: 'rgba(17, 24, 39, 0.07)',
      activeRowBg: 'rgba(37, 99, 235, 0.08)',
      border: 'rgba(17, 24, 39, 0.11)',
      divider: 'rgba(17, 24, 39, 0.08)',
      popoverBg: '#FFFFFF',
      popoverShadow: '0 12px 32px rgba(15, 23, 42, 0.16), 0 0 0 1px rgba(15, 23, 42, 0.09)',
      accent: '#2563EB',
      accentBg: 'rgba(37, 99, 235, 0.10)',
      primaryBg: '#2563EB',
      primaryHover: '#1D4ED8',
      primaryText: '#FFFFFF',
      ok: '#16A34A',
      okBg: 'rgba(22, 163, 74, 0.12)',
      danger: '#DC2626',
      dangerBg: 'rgba(220, 38, 38, 0.10)',
      inputBg: 'rgba(17, 24, 39, 0.04)',
    };
  }

  function ensureStyle() {
    if (document.getElementById(STYLE_ID)) return;
    var style = markGuard(document.createElement('style'));
    style.id = STYLE_ID;
    style.textContent = [
      '@keyframes agyAcctSpin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }',
      '#' + WRAP_ID + ' button:focus-visible, #' + POPOVER_ID + ' button:focus-visible { outline: 2px solid #3B82F6; outline-offset: 1px; }',
      '.agy-acct-trigger { transition: background-color 120ms ease, border-color 120ms ease; }',
      '.agy-acct-trigger:hover { background-color: var(--agy-acct-hover) !important; }',
      '.agy-acct-row { transition: background-color 120ms ease; }',
      '.agy-acct-row:hover { background-color: var(--agy-acct-hover) !important; }',
      '.agy-acct-iconbtn { opacity: 0.65; transition: opacity 120ms ease, background-color 120ms ease; }',
      '.agy-acct-iconbtn:hover { opacity: 1; background-color: var(--agy-acct-hover) !important; }',
      '.agy-acct-primary:hover { filter: brightness(1.06); }',
      '.agy-acct-spin { display:inline-block; width:12px; height:12px; border:2px solid currentColor; border-right-color:transparent; border-radius:999px; animation:agyAcctSpin 0.75s linear infinite; flex-shrink:0; }',
    ].join('\n');
    (document.head || document.documentElement).appendChild(style);
  }

  function extractDomEmailHint() {
    try {
      var acctBtn = document.querySelector('[data-testid="settings-nav-item-Account"]');
      if (acctBtn) {
        var m = /[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/.exec(acctBtn.textContent || '');
        if (m) return m[0];
      }
    } catch (_e) { /* ignore */ }
    return '';
  }

  function applyStatePayload(res) {
    if (!res || typeof res !== 'object') return;
    if (res.ok === false && res.error) {
      state.error = String(res.error);
      renderAll();
      return;
    }
    state.loaded = true;
    if (typeof res.supported === 'boolean') state.supported = res.supported;
    if (typeof res.encryptionAvailable === 'boolean') state.encryptionAvailable = res.encryptionAvailable;
    if (typeof res.busy === 'boolean') {
      state.busy = res.busy;
      if (!res.busy) state.busyText = '';
    }
    if (typeof res.awaitingNewLogin === 'boolean') state.awaitingNewLogin = res.awaitingNewLogin;
    if ('activeAccountId' in res) state.activeAccountId = res.activeAccountId || null;
    if (Array.isArray(res.accounts)) state.accounts = res.accounts;
    renderAll();
  }

  function fetchAccounts(forceCapture) {
    var hint = extractDomEmailHint();
    var channel = forceCapture ? 'agy-accounts:capture' : 'agy-accounts:list';
    return ipc.invoke(channel, hint ? { emailHint: hint } : undefined)
      .then(function (res) {
        applyStatePayload(res);
      })
      .catch(function (err) {
        state.error = err && err.message ? err.message : '读取账号列表失败';
        renderAll();
      });
  }

  function handleSwitch(acct) {
    if (!acct || state.busy) return;
    if (acct.isActive && state.activeAccountId === acct.id) {
      closePopover();
      return;
    }
    state.error = '';
    state.info = '';
    state.busy = true;
    state.busyText = '正在切换至 ' + displayNameOf(acct) + '（同步模型中）…';
    renderAll();

    ipc.invoke('agy-accounts:switch', { id: acct.id })
      .then(function (res) {
        if (!res || !res.ok) {
          if (res && Array.isArray(res.accounts)) {
            if ('activeAccountId' in res) state.activeAccountId = res.activeAccountId || null;
            state.accounts = res.accounts;
          }
          state.busy = false;
          state.busyText = '';
          state.error = (res && res.error) || '切换账号失败';
          renderAll();
          return;
        }
        state.popoverOpen = false;
        applyStatePayload(res);
      })
      .catch(function (err) {
        state.busy = false;
        state.busyText = '';
        state.error = err && err.message ? err.message : '切换账号失败';
        renderAll();
      });
  }

  function handleAddNew() {
    if (state.busy) return;
    state.error = '';
    state.info = '';
    state.busy = true;
    state.busyText = '正在保存当前账号并前往登录页…';
    renderAll();

    ipc.invoke('agy-accounts:add-new')
      .then(function (res) {
        if (!res || !res.ok) {
          state.busy = false;
          state.busyText = '';
          state.error = (res && res.error) || '切换登录页失败';
          renderAll();
          return;
        }
        state.popoverOpen = false;
        applyStatePayload(res);
      })
      .catch(function (err) {
        state.busy = false;
        state.busyText = '';
        state.error = err && err.message ? err.message : '切换登录页失败';
        renderAll();
      });
  }

  function handleRenameSave(id, newLabel) {
    state.editingId = null;
    state.error = '';
    ipc.invoke('agy-accounts:rename', { id: id, label: newLabel })
      .then(function (res) {
        applyStatePayload(res);
      })
      .catch(function (err) {
        state.error = err && err.message ? err.message : '重命名失败';
        renderAll();
      });
  }

  function handleRemoveClick(acct) {
    if (!acct || state.busy) return;
    if (state.confirmRemoveId !== acct.id) {
      state.confirmRemoveId = acct.id;
      if (confirmTimer) clearTimeout(confirmTimer);
      confirmTimer = setTimeout(function () {
        state.confirmRemoveId = null;
        renderPopover();
      }, 3500);
      renderPopover();
      return;
    }
    state.confirmRemoveId = null;
    if (confirmTimer) {
      clearTimeout(confirmTimer);
      confirmTimer = null;
    }
    state.error = '';
    ipc.invoke('agy-accounts:remove', { id: acct.id })
      .then(function (res) {
        applyStatePayload(res);
      })
      .catch(function (err) {
        state.error = err && err.message ? err.message : '移除账号失败';
        renderAll();
      });
  }

  function closePopover() {
    if (!state.popoverOpen) return;
    state.popoverOpen = false;
    state.editingId = null;
    state.confirmRemoveId = null;
    var pop = document.getElementById(POPOVER_ID);
    if (pop && pop.parentNode) pop.parentNode.removeChild(pop);
    updateTriggerChevron();
  }

  function togglePopover() {
    if (state.popoverOpen) {
      closePopover();
      return;
    }
    state.popoverOpen = true;
    state.error = '';
    state.editingId = null;
    state.confirmRemoveId = null;
    renderPopover();
    updateTriggerChevron();
    fetchAccounts(false);
  }

  function updateTriggerChevron() {
    var chev = document.getElementById('agy-accounts-trigger-chev');
    if (chev) {
      chev.textContent = state.popoverOpen ? '▾' : '▴';
    }
  }

  function findSidebarSettingsAnchor() {
    var settingsBtn = document.querySelector('[data-testid="settings-button"]');
    if (!settingsBtn) return null;
    var anchorRow = settingsBtn;
    if (
      anchorRow.parentElement &&
      typeof anchorRow.parentElement.className === 'string' &&
      anchorRow.parentElement.className.indexOf('items-center') !== -1 &&
      anchorRow.parentElement.parentElement
    ) {
      anchorRow = anchorRow.parentElement;
    }
    var container = anchorRow.parentElement;
    if (!container) return null;
    return { container: container, anchorRow: anchorRow };
  }

  function makeAvatar(acct, sizePx, showOnlineDot, pal) {
    var wrap = document.createElement('span');
    wrap.style.cssText = [
      'position:relative',
      'display:inline-flex',
      'align-items:center',
      'justify-content:center',
      'width:' + sizePx + 'px',
      'height:' + sizePx + 'px',
      'border-radius:999px',
      'flex-shrink:0',
      'font-size:' + Math.max(10, Math.round(sizePx * 0.48)) + 'px',
      'font-weight:600',
      'color:#FFFFFF',
      'user-select:none',
      'background:' + (acct ? hashColor(acct.email || acct.id) : '#6B7280')
    ].join(';');
    wrap.textContent = avatarCharOf(acct);
    if (showOnlineDot) {
      var dot = document.createElement('span');
      dot.style.cssText = [
        'position:absolute',
        'right:-1px',
        'bottom:-1px',
        'width:8px',
        'height:8px',
        'border-radius:999px',
        'background:' + pal.ok,
        'border:1.5px solid ' + pal.popoverBg
      ].join(';');
      wrap.appendChild(dot);
    }
    return wrap;
  }

  function getTriggerEl() {
    return document.getElementById('agy-accounts-sidebar-btn') || document.getElementById(FLOATING_ID);
  }

  function renderSidebarMount(anchor) {
    var floating = document.getElementById(FLOATING_ID);
    if (floating && floating.parentNode) floating.parentNode.removeChild(floating);

    var container = anchor.container;
    var anchorRow = anchor.anchorRow;
    var dark = detectDarkTheme(container);
    var pal = getPalette(dark);
    var active = getActiveAccount();
    var rect = container.getBoundingClientRect();
    var compact = rect.width > 0 && rect.width < 110;
    var count = state.accounts.length;

    var sig = [
      dark,
      compact,
      state.busy,
      state.busyText,
      state.popoverOpen,
      count,
      active ? active.id : '',
      active ? (active.label || '') : '',
      active ? (active.email || '') : ''
    ].join('|');

    var wrap = document.getElementById(WRAP_ID);
    if (wrap && container.contains(wrap) && wrap.getAttribute('data-sig') === sig) {
      return;
    }
    if (!wrap) {
      wrap = markGuard(document.createElement('div'));
      wrap.id = WRAP_ID;
    }
    if (wrap.parentNode !== container || wrap.nextSibling !== anchorRow) {
      container.insertBefore(wrap, anchorRow);
    }
    wrap.setAttribute('data-sig', sig);
    wrap.style.cssText = 'width:100%;margin-bottom:3px;box-sizing:border-box;--agy-acct-hover:' + pal.hoverBg + ';';

    while (wrap.firstChild) wrap.removeChild(wrap.firstChild);

    var btn = document.createElement('button');
    btn.id = 'agy-accounts-sidebar-btn';
    btn.type = 'button';
    btn.className = 'agy-acct-trigger';
    btn.title = active
      ? ('当前账号：' + (active.email || active.id) + '（点击切换账号）')
      : '切换或添加 Antigravity 账号';
    btn.style.cssText = [
      'width:100%',
      'display:flex',
      'align-items:center',
      compact ? 'justify-content:center' : 'justify-content:space-between',
      'gap:8px',
      compact ? 'padding:6px 4px' : 'padding:6px 8px',
      'border-radius:8px',
      'border:1px solid ' + (state.popoverOpen ? pal.accent : pal.border),
      'background:' + (state.popoverOpen ? pal.accentBg : pal.subtleBg),
      'color:' + pal.text,
      'cursor:pointer',
      'text-align:left',
      'box-sizing:border-box',
      'font-family:inherit',
      'font-size:12px',
      'line-height:1.25',
      'min-height:34px',
      'overflow:hidden'
    ].join(';');
    btn.onclick = function (ev) {
      ev.stopPropagation();
      togglePopover();
    };

    if (compact) {
      if (state.busy) {
        var sp = document.createElement('span');
        sp.className = 'agy-acct-spin';
        btn.appendChild(sp);
      } else {
        btn.appendChild(makeAvatar(active, 22, Boolean(active), pal));
      }
      wrap.appendChild(btn);
    } else {
      var left = document.createElement('span');
      left.style.cssText = 'display:flex;align-items:center;gap:8px;min-width:0;flex:1;';
      if (state.busy) {
        var spinner = document.createElement('span');
        spinner.className = 'agy-acct-spin';
        spinner.style.color = pal.accent;
        left.appendChild(spinner);
      } else {
        left.appendChild(makeAvatar(active, 22, Boolean(active), pal));
      }

      var textCol = document.createElement('span');
      textCol.style.cssText = 'display:flex;flex-direction:column;min-width:0;flex:1;';

      var titleLine = document.createElement('span');
      titleLine.style.cssText = 'font-size:12px;font-weight:500;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:' + pal.text + ';';
      titleLine.textContent = state.busy
        ? (state.busyText || '正在切换账号…')
        : (active ? displayNameOf(active) : (count > 0 ? '选择登录账号' : '账号管理'));

      var subLine = document.createElement('span');
      subLine.style.cssText = 'font-size:10.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:' + pal.muted + ';';
      if (state.busy) {
        subLine.textContent = '语言服务重载中，请稍候…';
      } else if (active && active.email) {
        subLine.textContent = active.email;
      } else if (count > 0) {
        subLine.textContent = '已保存 ' + count + ' 个账号 · 点击切换';
      } else {
        subLine.textContent = '点击查看或添加多账号';
      }

      textCol.appendChild(titleLine);
      textCol.appendChild(subLine);
      left.appendChild(textCol);

      var right = document.createElement('span');
      right.style.cssText = 'display:flex;align-items:center;gap:4px;flex-shrink:0;';

      if (count > 0) {
        var badge = document.createElement('span');
        badge.style.cssText = [
          'font-size:10px',
          'font-weight:600',
          'padding:1px 5px',
          'border-radius:999px',
          'background:' + pal.accentBg,
          'color:' + pal.accent
        ].join(';');
        badge.textContent = String(count);
        right.appendChild(badge);
      }

      var chev = document.createElement('span');
      chev.id = 'agy-accounts-trigger-chev';
      chev.style.cssText = 'font-size:11px;opacity:0.65;line-height:1;';
      chev.textContent = state.popoverOpen ? '▾' : '▴';
      right.appendChild(chev);

      btn.appendChild(left);
      btn.appendChild(right);
      wrap.appendChild(btn);
    }

    if (typeof ResizeObserver === 'function' && observedContainer !== container) {
      if (resizeObs) resizeObs.disconnect();
      observedContainer = container;
      resizeObs = new ResizeObserver(function () {
        scheduleMount();
      });
      resizeObs.observe(container);
    }
  }

  function renderFloatingFallback() {
    var oldWrap = document.getElementById(WRAP_ID);
    if (oldWrap && oldWrap.parentNode) oldWrap.parentNode.removeChild(oldWrap);

    var chip = document.getElementById(FLOATING_ID);
    if (state.accounts.length === 0 && !state.busy) {
      if (chip && chip.parentNode) chip.parentNode.removeChild(chip);
      return;
    }

    var dark = detectDarkTheme(document.body);
    var pal = getPalette(dark);
    var sig = [dark, state.busy, state.busyText, state.popoverOpen, state.accounts.length].join('|');
    if (chip && chip.getAttribute('data-sig') === sig) return;

    if (!chip) {
      chip = markGuard(document.createElement('button'));
      chip.id = FLOATING_ID;
      chip.type = 'button';
      chip.className = 'agy-acct-trigger';
      document.body.appendChild(chip);
    }
    chip.setAttribute('data-sig', sig);
    chip.style.cssText = [
      'position:fixed',
      'left:16px',
      'bottom:16px',
      'z-index:2147482000',
      'display:inline-flex',
      'align-items:center',
      'gap:8px',
      'padding:7px 12px',
      'border-radius:10px',
      'border:1px solid ' + pal.border,
      'background:' + pal.popoverBg,
      'color:' + pal.text,
      'box-shadow:' + pal.popoverShadow,
      'cursor:pointer',
      'font-size:12px',
      'font-weight:500',
      'font-family:inherit',
      '--agy-acct-hover:' + pal.hoverBg
    ].join(';');
    chip.onclick = function (ev) {
      ev.stopPropagation();
      togglePopover();
    };

    while (chip.firstChild) chip.removeChild(chip.firstChild);
    if (state.busy) {
      var sp = document.createElement('span');
      sp.className = 'agy-acct-spin';
      sp.style.color = pal.accent;
      chip.appendChild(sp);
    } else {
      var dot = document.createElement('span');
      dot.style.cssText = 'width:8px;height:8px;border-radius:999px;background:' + pal.accent + ';';
      chip.appendChild(dot);
    }
    var txt = document.createElement('span');
    txt.textContent = state.busy
      ? (state.busyText || '正在切换账号…')
      : ('切换已保存账号 (' + state.accounts.length + ')');
    chip.appendChild(txt);
  }

  function renderPopover() {
    var existing = document.getElementById(POPOVER_ID);
    if (!state.popoverOpen) {
      if (existing && existing.parentNode) existing.parentNode.removeChild(existing);
      return;
    }

    var trigger = getTriggerEl();
    var dark = detectDarkTheme(trigger || document.body);
    var pal = getPalette(dark);

    var pop = existing;
    if (!pop) {
      pop = markGuard(document.createElement('div'));
      pop.id = POPOVER_ID;
      document.body.appendChild(pop);
    }

    var popWidth = 292;
    var leftPx = 12;
    var bottomPx = 64;
    if (trigger) {
      var r = trigger.getBoundingClientRect();
      leftPx = Math.max(8, Math.min(r.left, window.innerWidth - popWidth - 8));
      bottomPx = Math.max(12, window.innerHeight - r.top + 8);
    }

    pop.style.cssText = [
      'position:fixed',
      'left:' + Math.round(leftPx) + 'px',
      'bottom:' + Math.round(bottomPx) + 'px',
      'width:' + popWidth + 'px',
      'max-height:min(440px, 72vh)',
      'display:flex',
      'flex-direction:column',
      'z-index:2147482500',
      'border-radius:12px',
      'background:' + pal.popoverBg,
      'color:' + pal.text,
      'box-shadow:' + pal.popoverShadow,
      'overflow:hidden',
      'font-family:inherit',
      'font-size:12px',
      'box-sizing:border-box',
      '--agy-acct-hover:' + pal.hoverBg
    ].join(';');
    pop.onclick = function (ev) {
      ev.stopPropagation();
    };

    while (pop.firstChild) pop.removeChild(pop.firstChild);

    // 顶部标题栏
    var header = document.createElement('div');
    header.style.cssText = 'display:flex;align-items:center;justify-content:space-between;padding:10px 12px 8px 12px;border-bottom:1px solid ' + pal.divider + ';';

    var hLeft = document.createElement('div');
    hLeft.style.cssText = 'display:flex;align-items:center;gap:6px;';
    var hTitle = document.createElement('span');
    hTitle.style.cssText = 'font-size:12.5px;font-weight:600;color:' + pal.text + ';';
    hTitle.textContent = '账号切换';
    var hSub = document.createElement('span');
    hSub.style.cssText = 'font-size:11px;color:' + pal.muted + ';';
    hSub.textContent = state.accounts.length > 0 ? ('· ' + state.accounts.length + ' 个已保存') : '· 本地加密';
    hLeft.appendChild(hTitle);
    hLeft.appendChild(hSub);

    var hRight = document.createElement('div');
    hRight.style.cssText = 'display:flex;align-items:center;gap:4px;';

    var syncBtn = document.createElement('button');
    syncBtn.type = 'button';
    syncBtn.className = 'agy-acct-iconbtn';
    syncBtn.title = '立即同步当前登录账号到列表';
    syncBtn.textContent = '↻';
    syncBtn.disabled = state.busy;
    syncBtn.style.cssText = 'border:none;background:transparent;color:' + pal.text + ';width:22px;height:22px;border-radius:6px;cursor:pointer;font-size:13px;display:inline-flex;align-items:center;justify-content:center;';
    syncBtn.onclick = function () {
      fetchAccounts(true);
    };

    var closeBtn = document.createElement('button');
    closeBtn.type = 'button';
    closeBtn.className = 'agy-acct-iconbtn';
    closeBtn.title = '关闭';
    closeBtn.textContent = '×';
    closeBtn.style.cssText = 'border:none;background:transparent;color:' + pal.text + ';width:22px;height:22px;border-radius:6px;cursor:pointer;font-size:15px;display:inline-flex;align-items:center;justify-content:center;';
    closeBtn.onclick = function () {
      closePopover();
    };

    hRight.appendChild(syncBtn);
    hRight.appendChild(closeBtn);
    header.appendChild(hLeft);
    header.appendChild(hRight);
    pop.appendChild(header);

    // 提示 / 报错横幅
    if (state.error) {
      var errBar = document.createElement('div');
      errBar.style.cssText = 'padding:7px 12px;background:' + pal.dangerBg + ';color:' + pal.danger + ';font-size:11.5px;line-height:1.4;border-bottom:1px solid ' + pal.divider + ';';
      errBar.textContent = state.error;
      pop.appendChild(errBar);
    } else if (state.busy) {
      var busyBar = document.createElement('div');
      busyBar.style.cssText = 'display:flex;align-items:center;gap:8px;padding:8px 12px;background:' + pal.accentBg + ';color:' + pal.accent + ';font-size:11.5px;border-bottom:1px solid ' + pal.divider + ';';
      var sp = document.createElement('span');
      sp.className = 'agy-acct-spin';
      var bTxt = document.createElement('span');
      bTxt.textContent = state.busyText || '正在切换账号并重启语言服务…';
      busyBar.appendChild(sp);
      busyBar.appendChild(bTxt);
      pop.appendChild(busyBar);
    } else if (state.awaitingNewLogin) {
      var waitBar = document.createElement('div');
      waitBar.style.cssText = 'padding:7px 12px;background:' + pal.accentBg + ';color:' + pal.accent + ';font-size:11px;line-height:1.4;border-bottom:1px solid ' + pal.divider + ';';
      waitBar.textContent = '等待新账号完成 Google 登录，成功后将自动收录；也可直接点下方切回旧号。';
      pop.appendChild(waitBar);
    }

    // 账号列表区域
    var list = document.createElement('div');
    list.style.cssText = 'overflow-y:auto;padding:6px;display:flex;flex-direction:column;gap:3px;flex:1;';

    if (!state.supported || !state.encryptionAvailable) {
      var unsup = document.createElement('div');
      unsup.style.cssText = 'padding:14px 10px;text-align:center;color:' + pal.muted + ';font-size:11.5px;line-height:1.5;';
      unsup.textContent = !state.supported
        ? '当前操作系统暂不支持自动切换系统凭据。'
        : '系统安全加密（safeStorage）未就绪，暂时无法保存加密凭据。';
      list.appendChild(unsup);
    } else if (state.accounts.length === 0) {
      var empty = document.createElement('div');
      empty.style.cssText = 'padding:16px 10px;text-align:center;color:' + pal.muted + ';font-size:11.5px;line-height:1.5;';
      empty.textContent = '尚未捕获已登录账号。完成登录后点击右上角 ↻ 即可收录。';
      list.appendChild(empty);
    } else {
      for (var i = 0; i < state.accounts.length; i++) {
        (function (acct) {
          var isAct = Boolean(acct.isActive);
          var rowWrap = document.createElement('div');
          rowWrap.style.cssText = 'display:flex;flex-direction:column;border-radius:8px;overflow:hidden;';

          var row = document.createElement('div');
          row.className = 'agy-acct-row';
          row.style.cssText = [
            'display:flex',
            'align-items:center',
            'gap:8px',
            'padding:7px 8px',
            'border-radius:8px',
            'cursor:' + (state.busy ? 'wait' : (isAct ? 'default' : 'pointer')),
            'background:' + (isAct ? pal.activeRowBg : 'transparent'),
            'opacity:' + (state.busy ? '0.6' : '1')
          ].join(';');
          row.onclick = function () {
            if (state.editingId === acct.id) return;
            handleSwitch(acct);
          };

          row.appendChild(makeAvatar(acct, 26, isAct, pal));

          var info = document.createElement('div');
          info.style.cssText = 'display:flex;flex-direction:column;min-width:0;flex:1;';

          var topRow = document.createElement('div');
          topRow.style.cssText = 'display:flex;align-items:center;gap:5px;min-width:0;';

          var nameEl = document.createElement('span');
          nameEl.style.cssText = 'font-size:12px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:' + pal.text + ';';
          nameEl.textContent = displayNameOf(acct);
          topRow.appendChild(nameEl);

          if (isAct) {
            var curTag = document.createElement('span');
            curTag.style.cssText = 'font-size:10px;font-weight:600;padding:1px 5px;border-radius:999px;flex-shrink:0;background:' + pal.okBg + ';color:' + pal.ok + ';';
            curTag.textContent = '当前';
            topRow.appendChild(curTag);
          }
          if (acct.identityConflict) {
            var badTag = document.createElement('span');
            badTag.style.cssText = 'font-size:9.5px;font-weight:600;padding:1px 5px;border-radius:999px;flex-shrink:0;background:' + pal.dangerBg + ';color:' + pal.danger + ';';
            badTag.title = '凭据实际对应 ' + acct.identityConflict + '，请移除后重新登录';
            badTag.textContent = '已串号·请重登';
            topRow.appendChild(badTag);
          }
          if (acct.isGcpTos) {
            var gcpTag = document.createElement('span');
            gcpTag.style.cssText = 'font-size:9.5px;padding:1px 4px;border-radius:4px;flex-shrink:0;background:' + pal.subtleBg + ';color:' + pal.muted + ';border:1px solid ' + pal.border + ';';
            gcpTag.textContent = 'GCP';
            topRow.appendChild(gcpTag);
          }

          info.appendChild(topRow);

          var mailEl = document.createElement('span');
          mailEl.style.cssText = 'font-size:11px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:' + pal.muted + ';';
          mailEl.textContent = acct.email || acct.id;
          info.appendChild(mailEl);
          row.appendChild(info);

          // 行尾操作按钮：备注 + 移除（非当前账号）
          var actions = document.createElement('div');
          actions.style.cssText = 'display:flex;align-items:center;gap:2px;flex-shrink:0;';
          actions.onclick = function (ev) { ev.stopPropagation(); };

          var editBtn = document.createElement('button');
          editBtn.type = 'button';
          editBtn.className = 'agy-acct-iconbtn';
          editBtn.title = '设置备注名（如：主力号 / 备用号）';
          editBtn.textContent = '✎';
          editBtn.disabled = state.busy;
          editBtn.style.cssText = 'border:none;background:transparent;color:' + pal.text + ';width:22px;height:22px;border-radius:6px;cursor:pointer;font-size:11.5px;display:inline-flex;align-items:center;justify-content:center;';
          editBtn.onclick = function () {
            state.editingId = state.editingId === acct.id ? null : acct.id;
            renderPopover();
          };
          actions.appendChild(editBtn);

          if (!isAct) {
            var delBtn = document.createElement('button');
            delBtn.type = 'button';
            delBtn.className = 'agy-acct-iconbtn';
            var confirming = state.confirmRemoveId === acct.id;
            delBtn.title = confirming ? '再次点击确认从本地列表移除' : '从本地列表移除';
            delBtn.textContent = confirming ? '确认?' : '×';
            delBtn.disabled = state.busy;
            delBtn.style.cssText = [
              'border:none',
              'border-radius:6px',
              'cursor:pointer',
              'height:22px',
              confirming ? 'padding:0 6px;font-size:10.5px;font-weight:600;opacity:1;' : 'width:22px;font-size:14px;',
              'background:' + (confirming ? pal.dangerBg : 'transparent'),
              'color:' + (confirming ? pal.danger : pal.text),
              'display:inline-flex',
              'align-items:center',
              'justify-content:center'
            ].join(';');
            delBtn.onclick = function () {
              handleRemoveClick(acct);
            };
            actions.appendChild(delBtn);
          }

          row.appendChild(actions);
          rowWrap.appendChild(row);

          // 内联备注编辑行（不使用 window.prompt）
          if (state.editingId === acct.id) {
            var editRow = document.createElement('div');
            editRow.style.cssText = 'display:flex;align-items:center;gap:5px;padding:4px 8px 7px 42px;';
            editRow.onclick = function (ev) { ev.stopPropagation(); };

            var input = document.createElement('input');
            input.type = 'text';
            input.value = acct.label || '';
            input.maxLength = 32;
            input.placeholder = '输入备注名（留空恢复默认）';
            input.style.cssText = [
              'flex:1',
              'min-width:0',
              'height:24px',
              'padding:0 7px',
              'border-radius:6px',
              'border:1px solid ' + pal.border,
              'background:' + pal.inputBg,
              'color:' + pal.text,
              'font-size:11.5px',
              'outline:none',
              'box-sizing:border-box'
            ].join(';');
            input.onkeydown = function (ev) {
              if (ev.key === 'Enter') {
                ev.preventDefault();
                handleRenameSave(acct.id, input.value);
              } else if (ev.key === 'Escape') {
                ev.preventDefault();
                state.editingId = null;
                renderPopover();
              }
            };

            var saveBtn = document.createElement('button');
            saveBtn.type = 'button';
            saveBtn.textContent = '保存';
            saveBtn.style.cssText = 'height:24px;padding:0 8px;border:none;border-radius:6px;background:' + pal.primaryBg + ';color:' + pal.primaryText + ';font-size:11px;font-weight:500;cursor:pointer;flex-shrink:0;';
            saveBtn.onclick = function () {
              handleRenameSave(acct.id, input.value);
            };

            editRow.appendChild(input);
            editRow.appendChild(saveBtn);
            rowWrap.appendChild(editRow);
            setTimeout(function () {
              try { input.focus(); input.select(); } catch (_e) {}
            }, 0);
          }

          list.appendChild(rowWrap);
        })(state.accounts[i]);
      }
    }

    pop.appendChild(list);

    // 底部操作栏：添加 / 登录新账号
    var footer = document.createElement('div');
    footer.style.cssText = 'padding:8px 10px 10px 10px;border-top:1px solid ' + pal.divider + ';display:flex;flex-direction:column;gap:5px;';

    var addBtn = document.createElement('button');
    addBtn.type = 'button';
    addBtn.className = 'agy-acct-primary';
    addBtn.disabled = state.busy || !state.supported || !state.encryptionAvailable;
    addBtn.style.cssText = [
      'width:100%',
      'height:32px',
      'border:none',
      'border-radius:8px',
      'background:' + pal.primaryBg,
      'color:' + pal.primaryText,
      'font-size:12px',
      'font-weight:600',
      'cursor:' + (addBtn.disabled ? 'not-allowed' : 'pointer'),
      'opacity:' + (addBtn.disabled ? '0.55' : '1'),
      'display:flex',
      'align-items:center',
      'justify-content:center',
      'gap:6px',
      'font-family:inherit'
    ].join(';');
    addBtn.textContent = '+ 添加 / 登录新账号';
    addBtn.onclick = function () {
      handleAddNew();
    };

    var hint = document.createElement('div');
    hint.style.cssText = 'font-size:10.5px;color:' + pal.muted + ';text-align:center;line-height:1.35;';
    hint.textContent = '自动加密保存当前号，切换仅重载服务 · 保留全部本地对话';

    footer.appendChild(addBtn);
    footer.appendChild(hint);
    pop.appendChild(footer);
  }

  function renderAll() {
    ensureStyle();
    var anchor = findSidebarSettingsAnchor();
    if (anchor) {
      renderSidebarMount(anchor);
    } else {
      renderFloatingFallback();
    }
    if (state.popoverOpen) {
      renderPopover();
    }
  }

  function scheduleMount() {
    if (mountTimer) return;
    mountTimer = setTimeout(function () {
      mountTimer = null;
      renderAll();
    }, 120);
  }

  function init() {
    ensureStyle();
    fetchAccounts(false);

    try {
      ipc.on('agy-accounts:changed', function (_ev, payload) {
        applyStatePayload(payload);
      });
    } catch (_e) { /* ignore */ }

    document.addEventListener('click', function (ev) {
      if (!state.popoverOpen) return;
      var pop = document.getElementById(POPOVER_ID);
      var trig = getTriggerEl();
      if (pop && pop.contains(ev.target)) return;
      if (trig && trig.contains(ev.target)) return;
      closePopover();
    }, true);

    document.addEventListener('keydown', function (ev) {
      if (ev.key === 'Escape' && state.popoverOpen && !state.editingId) {
        closePopover();
      }
    });

    window.addEventListener('resize', function () {
      if (state.popoverOpen) renderPopover();
      scheduleMount();
    });

    try {
      var obs = new MutationObserver(function (mutations) {
        for (var i = 0; i < mutations.length; i++) {
          var t = mutations[i].target;
          if (t && t.closest && t.closest('[' + GUARD_ATTR + '="1"]')) continue;
          if (mutations[i].type === 'childList') {
            scheduleMount();
            break;
          }
        }
      });
      obs.observe(document.documentElement || document.body, { childList: true, subtree: true });
    } catch (_e) { /* ignore */ }

    [300, 1200, 3000, 6000].forEach(function (ms) {
      setTimeout(renderAll, ms);
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
