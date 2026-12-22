/* ============================================================
   云盘共享 · front-end SPA
   ============================================================ */
'use strict';

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

const state = {
  site: null,
  me: null,
  usage: null,
  route: 'dashboard',
  theme: 'dark',
  submitProvider: '',
  submitTab: 'scan',
  filesFilter: 'all',
  filesQuery: '',
  adminTaskFilter: '',
  renderSeq: 0,
  modalSeq: 0,
  modalTimer: null,
  liveTimer: null,
  qrTimer: null,
  qrSid: '',
  authMode: 'login',
  authError: '',
};

/* ------------------------------------------------------------------ */
/* icons                                                               */
/* ------------------------------------------------------------------ */
const ICON_PATHS = {
  home: '<path d="M3 10.8 12 3.5l9 7.3"/><path d="M5.5 9.5V20a1 1 0 0 0 1 1H10v-6h4v6h3.5a1 1 0 0 0 1-1V9.5"/>',
  folder: '<path d="M3.5 7.5a2 2 0 0 1 2-2h4.3l2 2h6.7a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z"/>',
  plus: '<path d="M12 5.5v13M5.5 12h13"/>',
  minus: '<path d="M5.5 12h13"/>',
  user: '<circle cx="12" cy="8" r="3.4"/><path d="M5 20c.7-3.3 3.4-5.2 7-5.2s6.3 1.9 7 5.2"/>',
  users: '<circle cx="9" cy="8" r="3"/><path d="M2.8 19.5c.6-2.8 2.8-4.5 6.2-4.5s5.6 1.7 6.2 4.5"/><path d="M16 5.4a3 3 0 0 1 0 5.2"/><path d="M18.2 15.3c1.7.6 2.8 1.9 3.1 4.2"/>',
  shield: '<path d="M12 3 5 6v5.5c0 4.2 2.8 7.6 7 9.5 4.2-1.9 7-5.3 7-9.5V6z"/><path d="m9 12 2 2 4-4"/>',
  cloud: '<path d="M7.5 18.5h9.2a3.8 3.8 0 0 0 .6-7.5A5.7 5.7 0 0 0 6.4 9.6 4.4 4.4 0 0 0 7.5 18.5z"/>',
  link: '<path d="M10 13.5a4 4 0 0 0 5.7 0l2.8-2.8a4 4 0 0 0-5.7-5.7l-1.5 1.5"/><path d="M14 10.5a4 4 0 0 0-5.7 0l-2.8 2.8a4 4 0 0 0 5.7 5.7l1.5-1.5"/>',
  download: '<path d="M12 3.5v11"/><path d="m7.5 10.5 4.5 4.5 4.5-4.5"/><path d="M4.5 19.5h15"/>',
  upload: '<path d="M12 20.5v-11"/><path d="m7.5 13.5 4.5-4.5 4.5 4.5"/><path d="M4.5 4.5h15"/>',
  trash: '<path d="M4.5 7h15"/><path d="M9 7V4.8h6V7"/><path d="M6.3 7l.8 12a1.5 1.5 0 0 0 1.5 1.4h6.8a1.5 1.5 0 0 0 1.5-1.4L17.7 7"/>',
  refresh: '<path d="M20 11a8 8 0 0 0-14.4-4.4L4 8.5"/><path d="M4 4v4.5h4.5"/><path d="M4 13a8 8 0 0 0 14.4 4.4L20 15.5"/><path d="M20 20v-4.5h-4.5"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.9.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.9 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.9l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.9.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.9-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.9V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
  tag: '<path d="M3 3h8l10 10-8 8L3 11z"/><circle cx="7.5" cy="7.5" r="1.6"/>',
  ticket: '<path d="M3.5 7a2 2 0 0 1 2-2h13a2 2 0 0 1 2 2v2a2 2 0 0 0 0 4v2a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2v-2a2 2 0 0 0 0-4z"/><path d="M14 5v2M14 11v2M14 17v2"/>',
  list: '<path d="M9 6h11M9 12h11M9 18h11"/><path d="M4 6h.01M4 12h.01M4 18h.01"/>',
  lifeBuoy: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="3.6"/><path d="m5.6 5.6 3.9 3.9M14.5 14.5l3.9 3.9M18.4 5.6l-3.9 3.9M9.5 14.5l-3.9 3.9"/>',
  log: '<path d="M6 3.5h9l4 4V20a.5.5 0 0 1-.5.5h-12A.5.5 0 0 1 6 20z"/><path d="M15 3.5V8h4"/><path d="M9 12h6M9 16h6"/>',
  logout: '<path d="M14 4.5H6a1.5 1.5 0 0 0-1.5 1.5v12A1.5 1.5 0 0 0 6 19.5h8"/><path d="M17 8.5 20.5 12 17 15.5"/><path d="M10 12h10.5"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M4.3 4.3l1.4 1.4M18.3 18.3l1.4 1.4M2.5 12h2M19.5 12h2M4.3 19.7l1.4-1.4M18.3 5.7l1.4-1.4"/>',
  moon: '<path d="M20 14.5A8 8 0 0 1 9.5 4 8.5 8.5 0 1 0 20 14.5z"/>',
  search: '<circle cx="11" cy="11" r="6.5"/><path d="m16 16 4.5 4.5"/>',
  arrowRight: '<path d="M4.5 12h15"/><path d="m14 6.5 5.5 5.5-5.5 5.5"/>',
  clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7v5.3l3.3 2"/>',
  check: '<path d="m5 12.5 4.2 4.2L19 6.5"/>',
  checkCircle: '<circle cx="12" cy="12" r="8.7"/><path d="m8 12 2.7 2.7L16.5 9"/>',
  alert: '<path d="M12 3.5 21 20H3z"/><path d="M12 9v4.5M12 16.8h.01"/>',
  info: '<circle cx="12" cy="12" r="8.7"/><path d="M12 11v5M12 7.8h.01"/>',
  x: '<path d="M6 6l12 12M18 6 6 18"/>',
  key: '<circle cx="8" cy="15.5" r="3.5"/><path d="m10.5 13 8-8"/><path d="m15 8.5 2 2M17.5 6l2 2"/>',
  qr: '<rect x="3.5" y="3.5" width="6.5" height="6.5" rx="1"/><rect x="14" y="3.5" width="6.5" height="6.5" rx="1"/><rect x="3.5" y="14" width="6.5" height="6.5" rx="1"/><path d="M14 14h2.5v2.5H14zM20.5 14v2.5M14 20.5h2.5M20.5 20.5h.01"/>',
  cookie: '<path d="M20.5 12.3A8.5 8.5 0 1 1 11.7 3.5a3.5 3.5 0 0 0 4.4 4.4 3.5 3.5 0 0 0 4.4 4.4z"/><path d="M8.5 9h.01M8.5 15h.01M12.5 13h.01"/>',
  creditCard: '<rect x="2.5" y="5" width="19" height="14" rx="2.5"/><path d="M2.5 9.5h19"/><path d="M6 15h4"/>',
  bell: '<path d="M6 16V10a6 6 0 1 1 12 0v6l1.5 2.5H4.5z"/><path d="M10 20a2 2 0 0 0 4 0"/>',
  mail: '<rect x="3" y="5" width="18" height="14" rx="2.5"/><path d="m3.5 7.5 8.5 6 8.5-6"/>',
  wallet: '<rect x="3" y="6" width="18" height="13" rx="2.5"/><path d="M3 10h18"/><circle cx="16.5" cy="14.5" r="1.2"/>',
  server: '<rect x="3.5" y="3.5" width="17" height="6.5" rx="1.5"/><rect x="3.5" y="14" width="17" height="6.5" rx="1.5"/><path d="M7 7h.01M7 17.3h.01M11 7h4M11 17.3h4"/>',
  chart: '<path d="M4 20V4"/><path d="M4 20h16"/><path d="M7.5 16V11M11.5 16V7M15.5 16v-3M19 16V9"/>',
  speed: '<path d="M4 18a8.5 8.5 0 1 1 16 0"/><path d="m12 14 4-4"/><path d="M4 18h3M17 18h3"/>',
  copy: '<rect x="8" y="8" width="11.5" height="11.5" rx="2"/><path d="M16 8V5.5A1.5 1.5 0 0 0 14.5 4H5.5A1.5 1.5 0 0 0 4 5.5v9A1.5 1.5 0 0 0 5.5 16H8"/>',
  external: '<path d="M14 4h6v6"/><path d="M20 4 11 13"/><path d="M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>',
  file: '<path d="M6.5 3.5h7l4 4V20a.5.5 0 0 1-.5.5h-10A.5.5 0 0 1 6.5 20z"/><path d="M13.5 3.5V8h4"/>',
  archive: '<rect x="3.5" y="4" width="17" height="4" rx="1"/><path d="M5 8v11a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8"/><path d="M10 12h4"/>',
  edit: '<path d="m4 20 4.5-1 10-10a2.1 2.1 0 0 0-3-3l-10 10z"/><path d="m14 7 3 3"/>',
  power: '<path d="M12 3v8"/><path d="M7 6.5a8 8 0 1 0 10 0"/>',
  grid: '<rect x="4" y="4" width="6.5" height="6.5" rx="1.6"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1.6"/><rect x="4" y="13.5" width="6.5" height="6.5" rx="1.6"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.6"/>',
  gift: '<rect x="3.5" y="8" width="17" height="4" rx="1"/><path d="M5 8v9a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8"/><path d="M12 8v12"/><path d="M12 8s-3-3.5-5-1.5S12 8 12 8zm0 0s3-3.5 5-1.5S12 8 12 8z"/>',
  calendar: '<rect x="3.5" y="5" width="17" height="15.5" rx="2"/><path d="M8 3v4M16 3v4M3.5 9.5h17"/>',
  eye: '<path d="M2.5 12s3.5-6 9.5-6 9.5 6 9.5 6-3.5 6-9.5 6-9.5-6-9.5-6z"/><circle cx="12" cy="12" r="2.6"/>',
  play: '<path d="m8 5 11 7-11 7z"/>',
  chevronUp: '<path d="m6 15 6-6 6 6"/>',
  chevronDown: '<path d="m6 9 6 6 6-6"/>',
  chevronRight: '<path d="m9 6 6 6-6 6"/>',
  lock: '<rect x="4.5" y="10" width="15" height="10" rx="2"/><path d="M8 10V7.5a4 4 0 0 1 8 0V10"/>',
  globe: '<circle cx="12" cy="12" r="8.7"/><path d="M3.5 12h17M12 3.3c2.4 2.4 3.6 5.3 3.6 8.7s-1.2 6.3-3.6 8.7c-2.4-2.4-3.6-5.3-3.6-8.7S9.6 5.7 12 3.3z"/>',
  sparkle: '<path d="m12 3 1.6 5.4L19 10l-5.4 1.6L12 17l-1.6-5.4L5 10l5.4-1.6z"/><path d="M18.5 16.5 19 18l1.5.5-1.5.5-.5 1.5-.5-1.5L16.5 18l1.5-.5z"/>',
  wifi: '<path d="M3 9a14 14 0 0 1 18 0M6 12.5a9.5 9.5 0 0 1 12 0M9 16a5 5 0 0 1 6 0"/><path d="M12 19.5h.01"/>',
  database: '<ellipse cx="12" cy="5.5" rx="7.5" ry="3"/><path d="M4.5 5.5v13c0 1.7 3.4 3 7.5 3s7.5-1.3 7.5-3v-13"/><path d="M4.5 12c0 1.7 3.4 3 7.5 3s7.5-1.3 7.5-3"/>',
  menu: '<path d="M4 7h16M4 12h16M4 17h16"/>',
  panel: '<rect x="3.5" y="4" width="17" height="16" rx="2"/><path d="M9 4v16"/>',
  inbox: '<path d="M3.5 12.5 6 5h12l2.5 7.5"/><path d="M3.5 12.5H8l1.5 2h5l1.5-2h4.5v6a1.5 1.5 0 0 1-1.5 1.5h-14A1.5 1.5 0 0 1 3.5 18z"/>',
  arrowLeft: '<path d="M19.5 12h-15"/><path d="m10 6.5-5.5 5.5 5.5 5.5"/>',
  more: '<circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/>',
};

function icon(name, cls = '') {
  const p = ICON_PATHS[name] || ICON_PATHS.file;
  return `<svg class="${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${p}</svg>`;
}

const LOGO_SVG = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M7.6 17.5h8.9a3.6 3.6 0 0 0 .5-7.1A5.4 5.4 0 0 0 6.8 9.2a4.2 4.2 0 0 0 .8 8.3z"/><path d="M12 10.2v5.6"/><path d="m9.8 13.6 2.2 2.2 2.2-2.2"/></svg>`;

/* ------------------------------------------------------------------ */
/* helpers                                                             */
/* ------------------------------------------------------------------ */
function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, (c) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[c]));
}
function fmtBytes(n) {
  n = Number(n || 0);
  if (!n) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB', 'TB', 'PB'];
  let i = 0;
  while (n >= 1024 && i < units.length - 1) { n /= 1024; i++; }
  return `${n >= 100 ? n.toFixed(0) : n >= 10 ? n.toFixed(1) : n.toFixed(2)} ${units[i]}`;
}
function fmtSpeed(bps) {
  if (!bps) return '';
  return fmtBytes(bps) + '/s';
}
function fmtGB(bytes) {
  if (!bytes) return '0';
  const gb = bytes / (1024 ** 3);
  if (gb < 0.01) return gb.toFixed(3);
  return gb >= 100 ? gb.toFixed(0) : gb >= 10 ? gb.toFixed(1) : gb.toFixed(2);
}
function fmtDate(ts, withTime = false) {
  if (!ts) return '-';
  const d = new Date(ts * 1000);
  const p = (x) => String(x).padStart(2, '0');
  const date = `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
  return withTime ? `${date} ${p(d.getHours())}:${p(d.getMinutes())}` : date;
}
function timeAgo(ts) {
  if (!ts) return '-';
  const diff = Math.floor(Date.now() / 1000 - ts);
  if (diff < 60) return '刚刚';
  if (diff < 3600) return `${Math.floor(diff / 60)} 分钟前`;
  if (diff < 86400) return `${Math.floor(diff / 3600)} 小时前`;
  if (diff < 86400 * 7) return `${Math.floor(diff / 86400)} 天前`;
  return fmtDate(ts);
}
function countdown(ts) {
  if (!ts) return '永久';
  const diff = ts - Math.floor(Date.now() / 1000);
  if (diff <= 0) return '即将清理';
  if (diff < 3600) return `${Math.max(1, Math.floor(diff / 60))} 分钟后`;
  if (diff < 86400) return `${Math.floor(diff / 3600)} 小时后`;
  return `${Math.floor(diff / 86400)} 天 ${Math.floor((diff % 86400) / 3600)} 小时后`;
}
function quotaCycleText(days) {
  const n = Number(days || 0);
  if (!n) return '长期';
  return `${n} 天`;
}
function providerLabel(p) {
  return { quark: '夸克网盘', baidu: '百度网盘', webdav: 'WebDAV',
    pan123: '123 云盘', baidu_fnos: '百度网盘（飞牛 P2P）' }[p] || p;
}
function providerShort(p) {
  return { quark: '夸克', baidu: '百度', webdav: 'WebDAV',
    pan123: '123', baidu_fnos: '百度P2P' }[p] || p;
}
function providerAccent(p) {
  return { quark: 'color-quark', baidu: 'color-baidu', pan123: 'color-pan123',
    baidu_fnos: 'color-baidu-fnos', webdav: 'color-webdav' }[p] || 'color-webdav';
}
function providerLogo(p) {
  const src = {
    quark: '/img/quark.png', baidu: '/img/baidu.png', baidu_fnos: '/img/baidu.png',
    pan123: '/img/pan123.png', webdav: '/img/webdav.svg',
  }[p];
  if (!src) return `<span class="logo-fallback">${providerLetter(p)}</span>`;
  return `<img class="logo-img" src="${src}" alt="" loading="lazy">`;
}

function providerLetter(p) {
  return { quark: 'Q', baidu: 'B', pan123: '1', baidu_fnos: '飞', webdav: 'W' }[p] || '?';
}
function statusClass(s) {
  return {
    ready: 'badge-green', downloading: 'badge-accent', transferring: 'badge-indigo',
    resolving: 'badge-indigo', pending: 'badge-amber', failed: 'badge-rose',
    canceled: 'badge-rose', expired: 'badge-amber',
  }[s] || 'badge';
}
function statusText(s) {
  return {
    pending: '排队中', resolving: '解析中', transferring: '转存中',
    downloading: '下载中', ready: '可下载', failed: '失败',
    canceled: '已取消', expired: '已过期',
  }[s] || s;
}
function initials(name) {
  const s = String(name || '?').trim();
  return s ? s.slice(0, 1).toUpperCase() : '?';
}
function emptyState(iconName, title, desc = '') {
  return `<div class="empty"><div class="empty-icon">${icon(iconName)}</div>
    <div class="empty-title">${esc(title)}</div>
    ${desc ? `<div class="empty-desc">${esc(desc)}</div>` : ''}</div>`;
}
function toast(message, type = 'info') {
  const root = $('#toast-root');
  const el = document.createElement('div');
  el.className = `toast ${type}`;
  const iconName = type === 'success' ? 'checkCircle' : type === 'error' ? 'alert' : 'info';
  el.innerHTML = `${icon(iconName)}<div>${esc(message)}</div>`;
  root.appendChild(el);
  setTimeout(() => {
    el.classList.add('leaving');
    setTimeout(() => el.remove(), 220);
  }, 3600);
}

class ApiError extends Error {
  constructor(message, status, code) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

async function api(path, options = {}) {
  const opts = {
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'CloudShare' },
    ...options,
  };
  if (opts.body && typeof opts.body !== 'string') opts.body = JSON.stringify(opts.body);
  let res;
  try {
    res = await fetch(path, opts);
  } catch (e) {
    throw new ApiError('网络连接失败，请检查服务器是否在线', 0, 'network');
  }
  let data = null;
  try { data = await res.json(); } catch (e) { /* ignore */ }
  if (!res.ok || (data && data.ok === false)) {
    const err = (data && data.error) || {};
    if (res.status === 401 && state.me && path !== '/api/auth/me') {
      state.me = null;
      if (state.closeModal) { try { state.closeModal(); } catch (e) { /* ignore */ } }
      renderAuth();
    }
    throw new ApiError(err.message || `请求失败 (${res.status})`, res.status, err.code || 'error');
  }
  return data ? data.data : null;
}

/* ------------------------------------------------------------------ */
/* theme                                                               */
/* ------------------------------------------------------------------ */
function applyTheme(theme) {
  state.theme = theme;
  document.documentElement.dataset.theme = theme;
  try { localStorage.setItem('cs-theme', theme); } catch (e) { /* ignore */ }
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.setAttribute('content', theme === 'light' ? '#f3f6fb' : '#070b14');
  $$('[data-theme-icon]').forEach((el) => {
    el.innerHTML = icon(theme === 'dark' ? 'sun' : 'moon');
  });
}
function initTheme() {
  let theme = 'dark';
  try {
    theme = localStorage.getItem('cs-theme') || (window.matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark');
  } catch (e) { /* ignore */ }
  applyTheme(theme);
}
function toggleTheme() {
  applyTheme(state.theme === 'dark' ? 'light' : 'dark');
}

/* ------------------------------------------------------------------ */
/* modal / toast                                                       */
/* ------------------------------------------------------------------ */
function openModal({ title, sub = '', body = '', foot = '', wide = false, xwide = false, onMount, onClose }) {
  const root = $('#modal-root');
  const seq = ++state.modalSeq;
  const size = xwide ? 'xwide' : wide ? 'wide' : '';
  root.innerHTML = `
    <div class="modal-backdrop" data-modal-close></div>
    <div class="modal ${size}" role="dialog" aria-modal="true" aria-label="${esc(title)}">
      <div class="modal-head">
        <div><div class="modal-title">${esc(title)}</div>${sub ? `<div class="modal-sub">${sub}</div>` : ''}</div>
        <button class="modal-close" data-modal-close aria-label="关闭">${icon('x')}</button>
      </div>
      <div class="modal-body">${body}</div>
      ${foot ? `<div class="modal-foot">${foot}</div>` : ''}
    </div>`;
  root.classList.add('open');
  document.body.style.overflow = 'hidden';
  const close = () => {
    if (state.modalSeq !== seq) return;
    state.modalSeq++;
    if (state.qrTimer) { clearInterval(state.qrTimer); state.qrTimer = null; }
    if (state.modalTimer) { clearInterval(state.modalTimer); state.modalTimer = null; }
    root.classList.remove('open');
    root.innerHTML = '';
    document.body.style.overflow = '';
    if (onClose) onClose();
  };
  state.closeModal = close;
  root.querySelectorAll('[data-modal-close]').forEach((el) => el.addEventListener('click', close));
  const escHandler = (e) => {
    if (e.key === 'Escape') { close(); document.removeEventListener('keydown', escHandler); }
  };
  document.addEventListener('keydown', escHandler);
  if (onMount) onMount(root, close);
  return { close, root };
}
function closeModal() { if (state.closeModal) state.closeModal(); }

/* ------------------------------------------------------------------ */
/* API client / boot                                                   */
/* ------------------------------------------------------------------ */
async function boot() {
  initTheme();
  try {
    state.site = await api('/api/site');
  } catch (e) {
    $('#app').innerHTML = `<div class="boot-screen"><div class="boot-logo">◈</div><div class="boot-text">${esc(e.message)}</div></div>`;
    return;
  }
  if (state.site.needs_setup) {
    renderSetup();
  } else {
    try {
      const me = await api('/api/auth/me');
      setMe(me);
      renderShell();
    } catch (e) {
      renderAuth();
    }
  }
  window.addEventListener('hashchange', () => router());
  // 悬浮提交按钮：点击涟漪
  document.addEventListener('pointerdown', (ev) => {
    const fab = ev.target.closest('.fab-submit');
    if (!fab) return;
    fab.classList.remove('is-tap');
    void fab.offsetWidth;
    fab.classList.add('is-tap');
    setTimeout(() => fab.classList.remove('is-tap'), 520);
  }, true);
}

function setMe(me) {
  state.me = {
    ...(me.user || {}),
    providers: me.providers || [],
    webdav_accounts: me.webdav_accounts || [],
    // top-level flags from /api/auth/me drive nav & gates
    plans_enabled: !!me.plans_enabled,
    voucher_count: me.voucher_count || 0,
    voucher_total: me.voucher_total || 0,
    ui: me.ui || (me.user && me.user.ui) || { nav: ['dashboard', 'plans', 'files', 'account'], glass: true },
    balance_cents: me.balance_cents || 0,
    balance: me.balance || '0.00',
    pending_orders: me.pending_orders || 0,
    pending_orders_review: me.pending_orders_review || 0,
    pending_tickets: me.pending_tickets || 0,
    ticket_replies: me.ticket_replies || 0,
    unread_messages: me.unread_messages || 0,

    voucher_total_bytes: me.voucher_total_bytes || 0,
    email_login_enabled: !!me.email_login_enabled,
    legal: me.legal || null,
    email: me.email || "",
  };
  state.usage = me.usage;
  state.site = {
    ...(state.site || {}),
    site_name: me.site_name,
    announcement: me.announcement,
    plans_enabled: !!me.plans_enabled,
  };
}

async function refreshMe() {
  try {
    const me = await api('/api/auth/me');
    setMe(me);
    return me;
  } catch (e) {
    return null;
  }
}

function hasProvider(p) {
  return state.me && (state.me.allowed_providers || []).includes(p);
}

/* ------------------------------------------------------------------ */
/* auth / setup                                                       */
/* ------------------------------------------------------------------ */
function renderSetup() {
  $('#app').innerHTML = `
    <div class="auth-wrap">
      <div class="auth-hero">
        <div class="auth-brand"><div class="auth-mark">${LOGO_SVG}</div>
          <div><div class="auth-name">云盘共享</div><div class="auth-tag">CLOUDSHARE · 私人共享网盘</div></div>
        </div>
        <div class="auth-hero-main">
          <span class="auth-kicker">${icon('sparkle')} 首次安装</span>
          <h1 class="auth-title">把会员网盘<br><span class="grad">变成全家的网盘</span></h1>
          <p class="auth-copy">管理员完成初始化后，家人和朋友只需一个网页账号，就能提交分享链接、从服务器下载，不再需要登录你的网盘账号。</p>
          <div class="auth-features">
            ${authFeature('cloud', '一次部署，多人使用', '配额、限速、网盘类型按用户独立控制')}
            ${authFeature('shield', '账号隔离', '所有云盘下载都从服务器发起，家人只访问你的服务器')}
            ${authFeature('download', '先存服务器再下载', '支持断点续传、打包下载与到期自动清理')}
            ${authFeature('qr', '扫码接入', '夸克 / 百度扫码登录，WebDAV 账号密码直连')}
          </div>
        </div>
        <div class="auth-hero-foot"><span>fnOS 原生应用</span><span class="dot-sep"></span><span>数据保存在本机</span><span class="dot-sep"></span><span>v${esc(state.site?.version || '1.0.0')}</span></div>
      </div>
      <div class="auth-panel">
        <div class="auth-mobile-brand"><div class="auth-mark">${LOGO_SVG}</div><div><div class="auth-name">云盘共享</div><div class="auth-tag">CLOUDSHARE</div></div></div>
        <button class="icon-btn auth-theme" data-act="theme" aria-label="切换主题"><span data-theme-icon></span></button>
        <div class="auth-card">
          <div class="auth-card-head">
            <div class="auth-card-title">初始化云盘共享</div>
            <div class="auth-card-sub">请输入安装日志中的「首次安装口令」。安装时填写了管理员密码的话，可直接前往登录。</div>
          </div>
          <form class="auth-form" id="setup-form">
            <div class="field"><label>安装口令</label>
              <input class="input" name="token" autocomplete="off" placeholder="形如 cyhckUC..." required>
              <div class="hint">口令保存在服务器的 <code class="inline-code">/var/apps/cloudshare/etc/setup_token</code>，安装日志也可查看。</div>
            </div>
            <div class="field"><label>管理员用户名</label><input class="input" name="username" value="admin" autocomplete="username" required></div>
            <div class="field"><label>管理员密码</label><input class="input" type="password" name="password" autocomplete="new-password" minlength="8" required></div>
            <div class="field"><label>确认密码</label><input class="input" type="password" name="confirm" autocomplete="new-password" minlength="8" required></div>
            <div class="auth-error" id="setup-error"></div>
            <button class="btn btn-primary btn-lg btn-block" type="submit"><span class="btn-label">完成初始化</span></button>
          </form>
          <div class="auth-foot">初始化完成前，除本机外的访问不会暴露任何数据。</div>
        </div>
      </div>
    </div>`;
  applyTheme(state.theme);
  const form = $('#setup-form');
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const f = new FormData(form);
    const err = $('#setup-error');
    err.classList.remove('show');
    if (f.get('password') !== f.get('confirm')) {
      err.textContent = '两次输入的密码不一致'; err.classList.add('show'); return;
    }
    const btn = form.querySelector('button[type=submit]');
    btn.dataset.loading = 'true';
    try {
      const me = await api('/api/setup', { method: 'POST', body: {
        token: f.get('token'), username: f.get('username'), password: f.get('password'),
      }});
      setMe(me);
      location.hash = '#/dashboard';
      renderShell();
    } catch (ex) {
      err.textContent = ex.message; err.classList.add('show');
    } finally { btn.dataset.loading = 'false'; }
  });
}

function authFeature(iconName, title, desc) {
  return `<div class="auth-feature">${icon(iconName)}<div><b>${title}</b><span>${desc}</span></div></div>`;
}

function renderAuth(mode = state.authMode) {
  state.authMode = mode;
  const site = state.site || {};
  const registration = site.register_mode !== 'closed';
  $('#app').innerHTML = `
    <div class="auth-wrap">
      <div class="auth-hero">
        <div class="auth-brand"><div class="auth-mark">${LOGO_SVG}</div>
          <div><div class="auth-name">${esc(site.site_name || '云盘共享')}</div><div class="auth-tag">CLOUDSHARE · 私人共享网盘</div></div>
        </div>
        <div class="auth-hero-main">
          <span class="auth-kicker">${icon('sparkle')} 为家人朋友准备的私人网盘</span>
          <h1 class="auth-title">你买会员，<br><span class="grad">全家一起用</span></h1>
          <p class="auth-copy">把夸克、百度网盘和 WebDAV 里的分享链接交给服务器。服务器先转存、下载到本机，再从网页把文件交给家人——不用登录你的账号，也没有多地下载的风险。</p>
          <div class="auth-features">
            ${authFeature('link', '粘贴分享链接', '夸克 / 百度链接自动识别，支持提取码')}
            ${authFeature('shield', '本机代理下载', '只从服务器的一个出口访问网盘')}
            ${authFeature('speed', '按人限速限量', '管理员可为每位用户设置配额与速度')}
            ${authFeature('archive', '网页直接取回', '断点续传、目录打包、到期自动清理')}
          </div>
        </div>
        <div class="auth-hero-foot"><span>数据保存在你的服务器</span><span class="dot-sep"></span><span>不经过第三方服务器</span><span class="dot-sep"></span><span>v${esc(site.version || '1.0.0')}</span></div>
      </div>
      <div class="auth-panel">
        <div class="auth-mobile-brand"><div class="auth-mark">${LOGO_SVG}</div><div><div class="auth-name">${esc(site.site_name || '云盘共享')}</div><div class="auth-tag">CLOUDSHARE</div></div></div>
        <button class="icon-btn auth-theme" data-act="theme" aria-label="切换主题"><span data-theme-icon></span></button>
        <div class="auth-card">
          ${registration ? `<div class="auth-tabs">
            <button class="${mode === 'login' ? 'active' : ''}" data-auth-tab="login">登录</button>
            ${registration ? `<button class="${mode === 'register' ? 'active' : ''}" data-auth-tab="register">注册</button>` : ''}
          </div>` : ''}
          <div class="auth-card-head">
            <div class="auth-card-title">${mode === 'register' ? '创建账号' : '欢迎回来'}</div>
            <div class="auth-card-sub">${mode === 'register' ? (site.register_mode === 'open' ? '本站已开放注册，填写邀请码可获得预设额度。' : '请输入管理员提供的邀请码。') : `登录 ${esc(site.site_name || '云盘共享')}，继续使用你的私人网盘。`}</div>
          </div>
          <form class="auth-form" id="auth-form">
            ${mode === 'register' ? `<section class="register-legal" aria-label="注册条款"><div id="register-legal-status" role="status">正在加载注册条款…</div><button class="btn btn-sm" type="button" id="register-legal-retry" hidden>重新加载条款</button><div id="register-legal-controls" hidden></div></section>` : ''}
            <div class="field"><label>${mode === 'register' ? '用户名' : (state.site && state.site.email_login_enabled ? '用户名 / 邮箱' : '用户名')}</label><input class="input input-lg" name="username" autocomplete="username" placeholder="${mode === 'register' ? '输入用户名' : (state.site && state.site.email_login_enabled ? '用户名或邮箱' : '输入用户名')}" required></div>
            <div class="field"><label>密码</label><input class="input input-lg" type="password" name="password" autocomplete="${mode === 'register' ? 'new-password' : 'current-password'}" placeholder="输入密码" required></div>
            ${mode === 'register' ? `<div class="field"><label>邀请码 <span class="label-hint">${site.register_mode === 'open' ? '（可选）' : '（必填）'}</span></label><input class="input input-lg" name="invite_code" autocomplete="off" placeholder="例如 A1B2C3D4" style="text-transform:uppercase" ${site.register_mode === 'open' ? '' : 'required'}></div>
            <div class="field"><label>邮箱 ${site.register_email_verify ? '' : '<span class="label-hint">（选填）</span>'}</label><input class="input input-lg" name="email" type="email" autocomplete="email" placeholder="you@example.com" ${site.register_email_verify ? 'required' : ''}></div>
            ${site.register_email_verify ? `<div class="field"><label>邮箱验证码</label>
              <div class="row" style="gap:8px">
                <input class="input input-lg" name="email_code" inputmode="numeric" autocomplete="one-time-code" placeholder="6 位验证码" maxlength="6" style="flex:1" required>
                <button class="btn btn-lg" type="button" id="reg-send-code" style="white-space:nowrap">获取验证码</button>
              </div></div>` : ''}
            <div class="field"><label>确认密码</label><input class="input input-lg" type="password" name="confirm" autocomplete="new-password" required></div>` : ''}
            <div class="auth-error" id="auth-error"></div>
            <button class="btn btn-primary btn-lg btn-block" type="submit" ${mode === 'register' ? 'disabled' : ''}><span class="btn-label">${mode === 'register' ? '注册并登录' : '登录'}</span></button>
          </form>
          <div class="auth-foot">${registration ? (mode === 'register' ? '已有账号？<a href="#" data-auth-tab="login" style="color:var(--accent)">直接登录</a>' : '没有账号？<a href="#" data-auth-tab="register" style="color:var(--accent)">注册新账号</a>') : '本站暂未开放注册，请联系管理员开通账号。'}</div>
        </div>
      </div>
    </div>`;
  applyTheme(state.theme);
  const form = $('#auth-form');
  const consent = mode === 'register' ? bindRegistrationTerms(form) : null;
  form && form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const f = new FormData(form);
    const err = $('#auth-error');
    err.classList.remove('show');
    if (consent && !consent.ready()) {
      err.textContent = '请先阅读并同意用户协议和隐私政策'; err.classList.add('show'); return;
    }
    if (mode === 'register' && f.get('password') !== f.get('confirm')) {
      err.textContent = '两次输入的密码不一致'; err.classList.add('show'); return;
    }
    const btn = form.querySelector('button[type=submit]');
    btn.dataset.loading = 'true';
    try {
      const path = mode === 'register' ? '/api/auth/register' : '/api/auth/login';
      const body = { username: f.get('username'), password: f.get('password') };
      if (mode === 'register') {
        body.invite_code = String(f.get('invite_code') || '').trim();
        body.email = String(f.get('email') || '').trim();
        body.email_code = String(f.get('email_code') || '').trim();
        Object.assign(body, consent.fields());
      }
      const me = await api(path, { method: 'POST', body });
      setMe(me);
      location.hash = '#/dashboard';
      renderShell();
    } catch (ex) {
      err.textContent = ex.message; err.classList.add('show');
      if (consent && ['version_changed', 'legal_required'].includes(ex.code)) consent.reload();
    } finally { btn.dataset.loading = 'false'; }
  });

  const regSendBtn = $('#reg-send-code');
  regSendBtn && regSendBtn.addEventListener('click', async () => {
    const form2 = $('#auth-form');
    const input = form2 && form2.querySelector('input[name=email]');
    const email = input ? input.value.trim() : '';
    const err = $('#auth-error');
    if (!email) { err.textContent = '请先填写邮箱'; err.classList.add('show'); return; }
    regSendBtn.dataset.loading = 'true';
    try {
      const r = await api('/api/auth/email/code', { method: 'POST', body: { email } });
      let left = (r && r.interval) || 60;
      regSendBtn.disabled = true; regSendBtn.textContent = `${left}s 后重发`;
      const timer = setInterval(() => {
        left -= 1;
        if (left <= 0) { clearInterval(timer); regSendBtn.disabled = false; regSendBtn.textContent = '获取验证码'; }
        else { regSendBtn.textContent = `${left}s 后重发`; }
      }, 1000);
    } catch (ex) {
      err.textContent = ex.message; err.classList.add('show');
    } finally { regSendBtn.dataset.loading = 'false'; }
  });
}

/* ------------------------------------------------------------------ */
/* shell                                                               */
/* ------------------------------------------------------------------ */
function navItems() {
  const items = [
    { route: 'dashboard', label: '概览', icon: 'home' },
    { route: 'files', label: '我的文件', icon: 'folder' },
    { route: 'account', label: '账户', icon: 'user' },
  ];
  if (state.me && state.me.plans_enabled) {
    items.push({ route: 'plans', label: '套餐', icon: 'wallet' });
    items.push({ route: 'orders', label: '我的订单', icon: 'list',
                 badge: state.me.pending_orders || 0 });
  }
  if (state.me) {
    items.push({ route: 'wallet', label: '钱包', icon: 'wallet' });
    items.push({ route: 'messages', label: '消息', icon: 'mail',
                 badge: state.me.unread_messages || 0 });
    const site = state.site || {};
    if (site.checkin_enabled) items.push({ route: 'checkin', label: '签到', icon: 'calendar' });
    if (site.lottery_enabled) items.push({ route: 'lottery', label: '抽奖', icon: 'gift' });
    items.push({ route: 'tickets', label: '工单', icon: 'lifeBuoy',
                 badge: state.me.ticket_replies || 0 });
  }
  if (state.me) {
    items.push({ route: 'grants', label: '我的券', icon: 'ticket',
                 badge: state.me.voucher_count || 0 });
  }
  if (state.me && state.me.role === 'admin') {
    items.push(
      { route: 'admin', label: '管理概览', icon: 'shield' },
      { route: 'accounts', label: '网盘账号', icon: 'server' },
      { route: 'users', label: '用户与限额', icon: 'users' },
      { route: 'invites', label: '邀请码', icon: 'ticket' },
      { route: 'admin-plans', label: '套餐管理', icon: 'wallet' },
      { route: 'admin-orders', label: '订单审核', icon: 'list',
        badge: state.me.pending_orders_review || 0 },
      { route: 'admin-refunds', label: '退款/充值', icon: 'wallet',
        badge: state.me.pending_orders_review || 0 },
      { route: 'admin-grants', label: '赠送券', icon: 'ticket' },
      { route: 'admin-announcements', label: '公告', icon: 'bell' },
      { route: 'admin-payments', label: '支付设置', icon: 'creditCard' },
      { route: 'admin-email', label: '邮箱登录', icon: 'mail' },
      { route: 'admin-limits', label: '限流', icon: 'shield' },
      { route: 'admin-daily', label: '签到/抽奖', icon: 'gift' },
      { route: 'admin-storage', label: '存储与默认', icon: 'database' },
      { route: 'admin-tasks', label: '任务', icon: 'list' },
      { route: 'admin-tickets', label: '工单', icon: 'lifeBuoy',
        badge: state.me.pending_tickets || 0 },
      { route: 'settings', label: '设置', icon: 'settings' },
      { route: 'logs', label: '日志', icon: 'log' },
    );
  }
  return items;
}

function navMeta(route) {
  const map = {
    dashboard: { label: '概览', icon: 'home' },
    files: { label: '文件', icon: 'folder' },
    messages: { label: '消息', icon: 'mail' },
    account: { label: '我的', icon: 'user' },
    plans: { label: '套餐', icon: 'wallet' },
    orders: { label: '订单', icon: 'list' },
    wallet: { label: '钱包', icon: 'creditCard' },
    grants: { label: '我的券', icon: 'ticket' },
    checkin: { label: '签到', icon: 'calendar' },
    lottery: { label: '抽奖', icon: 'gift' },
  };
  return map[route] || { label: route, icon: 'home' };
}

function renderShell() {
  const me = state.me;
  if (!me) { renderAuth(); return; }
  const nav = navItems();
  const adminStart = nav.findIndex((n) => n.route === 'admin');
  const userNav = adminStart > 0 ? nav.slice(0, adminStart) : nav;
  const adminNav = adminStart > 0 ? nav.slice(adminStart) : [];
  const current = state.route;
  const ui = me.ui || {};
  const glassOn = ui.glass !== false;
  let navRoutes = (ui.nav && ui.nav.length >= 3) ? ui.nav : ['dashboard', 'plans', 'files', 'account'];
  // 套餐功能关闭时，把「套餐」换成「消息」，保证底栏始终可用
  navRoutes = navRoutes.map((r) => (r === 'plans' && !me.plans_enabled) ? 'messages' : r);
  navRoutes = navRoutes.filter((r, i, arr) => arr.indexOf(r) === i);
  const dockItems = navRoutes.map((r) => ({ route: r, ...navMeta(r) }));
  document.body.classList.toggle('glass-off', !glassOn);
  $('#app').innerHTML = `
    <aside class="sidebar">
      <div class="brand">
        <div class="brand-mark">${LOGO_SVG}</div>
        <div class="brand-text"><div class="brand-name">${esc(state.site?.site_name || '云盘共享')}</div><div class="brand-sub">CLOUDSHARE</div></div>
      </div>
      <nav class="nav">
        <div class="nav-label">我的空间</div>
        ${userNav.map((n) => navLink(n, current)).join('')}
        <button class="nav-item" data-act="open-submit">${icon('plus')}<span>提交链接</span></button>
        ${adminNav.length ? `<div class="nav-label">管理员</div>${adminNav.map((n) => navLink(n, current)).join('')}` : ''}
      </nav>
      <div class="sidebar-spacer"></div>
      <div class="side-user">
        <div class="avatar ${me.role === 'admin' ? 'indigo' : ''}">${esc(initials(me.username))}</div>
        <div class="side-user-meta"><div class="side-user-name">${esc(me.username)}</div><div class="side-user-role">${me.role === 'admin' ? '管理员' : '普通用户'}</div></div>
        <button class="icon-btn" data-act="theme" aria-label="切换主题"><span data-theme-icon></span></button>
        <button class="icon-btn" data-act="logout" aria-label="退出登录">${icon('logout')}</button>
      </div>
    </aside>
    <div class="main">
      <div class="mobile-top">
        <div class="mobile-brand"><div class="brand-mark">${LOGO_SVG}</div><span>${esc(state.site?.site_name || '云盘共享')}</span></div>
        <div class="mobile-actions">
          ${me.role === 'admin' ? `<button class="icon-btn" data-act="goto-admin" aria-label="管理后台" title="管理后台">${icon('shield')}</button>` : ''}
          <button class="icon-btn msg-btn" data-act="open-messages" aria-label="站内私信" title="站内私信">${icon('mail')}${
            me.unread_messages ? `<em class="nav-badge">${me.unread_messages}</em>` : ''}</button>
          <button class="icon-btn" data-act="ann-center" aria-label="公告中心" title="公告中心">${icon('bell')}</button>
          <button class="icon-btn" data-act="theme" aria-label="切换主题"><span data-theme-icon></span></button>
          <button class="icon-btn" data-act="logout" aria-label="退出登录">${icon('logout')}</button>
        </div>
      </div>
      <div class="content" id="view"></div>
    </div>
    <nav class="mobile-nav ${glassOn ? 'is-glass' : 'is-flat'}" id="mobile-dock">
      <span class="dock-glow" id="dock-glow"></span>
      ${dockItems.map((n, i) => `<a href="#/${n.route}" class="dock-item ${current === n.route ? 'active' : ''}"
        data-dock-index="${i}" data-dock-route="${n.route}">
        <span class="di-icon">${icon(n.icon)}${
          n.route === 'messages' && me.unread_messages ? `<em class="nav-badge">${me.unread_messages}</em>` : ''}${
          n.route === 'account' && me.voucher_count ? '<i class="nav-dot"></i>' : ''}</span>
        <span class="di-label">${n.label}</span></a>`).join('')}
    </nav>`;
  applyTheme(state.theme);
  bindDockDrag();
  initLiquidGlass();
  router();
}

/* ═══════════════════════════════════════════════════════════════════
   液态玻璃真折射（酷安 16.7.4 → Kyant0/AndroidLiquidGlass，Apache-2.0）
   Web 等效通道：SDF 位移图 → feImage + feDisplacementMap → backdrop-filter
   参数逐值对齐：面板 lens(24dp, 24dp, depth=1)；feDisplacementMap scale=48
   ═══════════════════════════════════════════════════════════════════ */
function initLiquidGlass() {
  const SPAN = 48;
  const PANEL = { refractionHeight: 20, refractionAmount: 12, depthEffect: 1, magnify: 0 };

  function sdRoundedRect(x, y, hw, hh, r) {
    const cx = Math.abs(x) - (hw - r);
    const cy = Math.abs(y) - (hh - r);
    return Math.hypot(Math.max(cx, 0), Math.max(cy, 0)) - r + Math.min(Math.max(cx, cy), 0);
  }
  function gradSdRoundedRect(x, y, hw, hh, r) {
    const cx = Math.abs(x) - (hw - r);
    const cy = Math.abs(y) - (hh - r);
    if (cx >= 0 || cy >= 0) {
      const mx = Math.max(cx, 0), my = Math.max(cy, 0);
      const len = Math.hypot(mx, my);
      if (len === 0) return [0, 0];
      return [Math.sign(x) * (mx / len), Math.sign(y) * (my / len)];
    }
    const gx = cx >= cy ? 1 : 0;
    return [Math.sign(x) * gx, Math.sign(y) * (1 - gx)];
  }
  function circleMap(x) {
    const c = Math.min(Math.max(x, 0), 1);
    return 1 - Math.sqrt(Math.max(0, 1 - c * c));
  }
  function encode(d, span) {
    return Math.round(Math.min(255, Math.max(0, 128 + (d / span) * 255)));
  }

  function buildMap(W, H, radius, p) {
    const canvas = document.createElement('canvas');
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.max(1, Math.round(W * dpr));
    canvas.height = Math.max(1, Math.round(H * dpr));
    const ctx = canvas.getContext('2d');
    if (!ctx) return '';
    const img = ctx.createImageData(canvas.width, canvas.height);
    const data = img.data;
    const hw = W / 2, hh = H / 2;
    const gradRadius = Math.min(radius * 1.5, Math.min(hw, hh));
    for (let py = 0; py < canvas.height; py++) {
      const y = (py + 0.5) / dpr - hh;
      for (let px = 0; px < canvas.width; px++) {
        const x = (px + 0.5) / dpr - hw;
        const i = (py * canvas.width + px) * 4;
        let sd = sdRoundedRect(x, y, hw, hh, radius);
        let dx = 0, dy = 0;
        // 放大镜：整块径向向内位移（越靠中心越强），让透过它的文字放大变形
        if (p.magnify) {
          const nx = x / hw, ny = y / hh;
          const rr = Math.hypot(nx, ny);
          const fall = Math.max(0, 1 - rr * rr);      // 中心 1 → 边缘 0
          const k = p.magnify * fall;
          dx += -x * k;
          dy += -y * k;
        }
        if (-sd < p.refractionHeight) {
          if (sd > 0) sd = 0;
          const t = -sd / p.refractionHeight;
          const amount = circleMap(1 - t) * p.refractionAmount;
          const [gx, gy] = gradSdRoundedRect(x, y, hw, hh, gradRadius);
          let nx = gx, ny = gy;
          if (p.depthEffect !== 0) {
            const len = Math.hypot(x, y);
            if (len > 0) { nx += p.depthEffect * (x / len); ny += p.depthEffect * (y / len); }
          }
          const nl = Math.hypot(nx, ny);
          if (nl > 0) { dx = -amount * (nx / nl); dy = -amount * (ny / nl); }
        }
        data[i] = encode(dx, SPAN);
        data[i + 1] = encode(dy, SPAN);
        data[i + 2] = 128;
        data[i + 3] = 255;
      }
    }
    ctx.putImageData(img, 0, 0);
    return canvas.toDataURL('image/png');
  }

  function ensureSvg() {
    let svg = document.getElementById('cs-lens-filters');
    if (svg) return svg;
    svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('id', 'cs-lens-filters');
    svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('width', '0');
    svg.setAttribute('height', '0');
    svg.style.cssText = 'position:absolute;width:0;height:0;overflow:hidden;pointer-events:none;inset:0;';
    document.body.appendChild(svg);
    return svg;
  }

  const mapCache = new Map();
  function upsert(id, rect, params) {
    const prm = params || PANEL;
    const key = `${rect.width}x${rect.height}r${Math.round(rect.radius)}` +
                `h${prm.refractionHeight}a${prm.refractionAmount}m${prm.magnify || 0}d${prm.depthEffect}`;
    let mapUrl = mapCache.get(key);
    if (!mapUrl) {
      mapUrl = buildMap(rect.width, rect.height, rect.radius, prm);
      if (mapUrl) {
        mapCache.set(key, mapUrl);
        if (mapCache.size > 24) mapCache.delete(mapCache.keys().next().value);
      }
    }
    if (!mapUrl) return false;
    if (!mapUrl) return false;
    const svg = ensureSvg();
    let filter = svg.querySelector(`filter[id="${id}"]`);
    if (!filter) {
      const NS = 'http://www.w3.org/2000/svg';
      filter = document.createElementNS(NS, 'filter');
      filter.setAttribute('id', id);
      filter.setAttribute('filterUnits', 'userSpaceOnUse');
      filter.setAttribute('color-interpolation-filters', 'sRGB');
      const feImage = document.createElementNS(NS, 'feImage');
      feImage.setAttribute('preserveAspectRatio', 'none');
      feImage.setAttribute('result', 'disp');
      feImage.setAttribute('href', mapUrl);
      const feDisp = document.createElementNS(NS, 'feDisplacementMap');
      feDisp.setAttribute('in', 'SourceGraphic');
      feDisp.setAttribute('in2', 'disp');
      feDisp.setAttribute('scale', String(SPAN));
      feDisp.setAttribute('xChannelSelector', 'R');
      feDisp.setAttribute('yChannelSelector', 'G');
      feDisp.setAttribute('result', 'warped');
      // 不接 feGaussianBlur：位移不是模糊，加水珠背后文字会糊
      filter.append(feImage, feDisp);
      svg.appendChild(filter);
    } else {
      const feImage = filter.querySelector('feImage');
      if (feImage) feImage.setAttribute('href', mapUrl);
    }
    filter.setAttribute('x', '0');
    filter.setAttribute('y', '0');
    filter.setAttribute('width', String(rect.width));
    filter.setAttribute('height', String(rect.height));
    return true;
  }

  function measure() {
    const dock = document.getElementById('mobile-dock');
    if (!dock) return;
    const r = dock.getBoundingClientRect();
    if (r.width < 10 || r.height < 10) return;

    // 面板：lens(24dp, 24dp, depth=1)
    const ok = upsert('cs-dock-lens', {
      width: Math.round(r.width), height: Math.round(r.height), radius: r.height / 2,
    }, PANEL);

    // 水珠：lens(10dp, 14dp) —— 只做轻微边缘折射，中间保持清晰
    const drop = document.getElementById('dock-glow');
    if (drop) {
      const dr = drop.getBoundingClientRect();
      if (dr.width > 8 && dr.height > 8) {
        upsert('cs-ind-lens', {
          width: Math.round(dr.width), height: Math.round(dr.height), radius: dr.height / 2,
        }, { refractionHeight: 7, refractionAmount: 6, depthEffect: 0, magnify: 0.07 });
      }
    }

    document.documentElement.classList.toggle('lens-ready', ok);
  }

  let measureTimer = 0;
  const measureDebounced = () => {
    clearTimeout(measureTimer);
    measureTimer = setTimeout(measure, 120);
  };
  if (window.ResizeObserver) {
    const ro = new ResizeObserver(() => measureDebounced());
    const dock = document.getElementById('mobile-dock');
    if (dock) ro.observe(dock);
    const drop = document.getElementById('dock-glow');
    if (drop) ro.observe(drop);
    const fab = document.querySelector('.fab-submit');
    if (fab) ro.observe(fab);
  }
  requestAnimationFrame(measure);
  setTimeout(measure, 80);
  setTimeout(measure, 400);
  window.addEventListener('resize', measure);
}

/* 底栏：高亮水珠连续跟手（缓动插值 + 拉伸），松手弹到最近的一项 */
function bindDockDrag() {
  const dock = $('#mobile-dock');
  if (!dock) return;
  const items = Array.from(dock.querySelectorAll('.dock-item'));
  const drop = $('#dock-glow');
  if (!items.length || !drop) return;

  const centerOf = (el) => {
    const d = dock.getBoundingClientRect();
    const r = el.getBoundingClientRect();
    return r.left + r.width / 2 - d.left;
  };
  // 水珠宽度固定 72px，与项目宽度解耦（酷安指示器宽度恒定）

  const startEl = dock.querySelector('.dock-item.active') || items[0];
  let curX = centerOf(startEl);
  let tgtX = curX;
  let raf = 0;
  let vx = 0;
  let dragging = false;
  let hoverIndex = items.indexOf(startEl);

  const EASE_SPRING = 'cubic-bezier(0.34, 1.3, 0.64, 1)';
  const paint = () => {
    // 速度越大，横向拉伸、纵向压扁，像液体被推着走
    const k = Math.min(0.16, Math.abs(vx) / 26);
    drop.style.transform =
      `translate3d(${curX}px, 0, 0) translateX(-50%) scale(${(1 + k).toFixed(3)}, ${(1 - k * 0.55).toFixed(3)})`;
  };
  const tick = () => {
    const dx = tgtX - curX;
    curX += dx * 0.3;
    vx = vx * 0.72 + dx * 0.28;
    if (Math.abs(dx) < 0.4) {
      curX = tgtX; vx = 0;
      paint();
      raf = 0;
      return;
    }
    paint();
    raf = requestAnimationFrame(tick);
  };
  const kick = () => { if (!raf) raf = requestAnimationFrame(tick); };

  paint();
  kick();

  // 标签展开/收起会改变项目宽度 → 中心随之移动；动画结束后重新对齐
  let recenterTimer = 0;
  const recenter = () => {
    const el = dock.querySelector('.dock-item.active') || items[0];
    if (!el) return;
    curX = tgtX = centerOf(el);
    paint();
    // 位移图只在水珠尺寸变化时重建，这里不碰（之前每帧重建 Canvas 导致卡顿）
    clearTimeout(recenterTimer);
    recenterTimer = setTimeout(() => initLiquidGlass(), 420);
  };
  setTimeout(recenter, 60);
  setTimeout(recenter, 420);   // 展开过渡 400ms 结束后
  if (window.ResizeObserver) {
    const ro = new ResizeObserver(() => recenter());
    items.forEach((el) => ro.observe(el));
  }

  const nearestIndex = (clientX) => {
    let best = 0;
    let bestDist = Infinity;
    items.forEach((el, i) => {
      const r = el.getBoundingClientRect();
      const d = Math.abs(clientX - (r.left + r.width / 2));
      if (d < bestDist) { bestDist = d; best = i; }
    });
    return best;
  };
  const highlight = (idx) => {
    if (idx === hoverIndex) return;
    hoverIndex = idx;
    items.forEach((el, i) => el.classList.toggle('dock-hover', i === idx));
  };
  const follow = (clientX) => {
    const d = dock.getBoundingClientRect();
    const half = 36;
    // 水珠中心贴着手指走，边界内收，不做“磁性吸附”
    tgtX = Math.min(Math.max(clientX - d.left, half + 4), d.width - half - 4);
    kick();
  };
  const end = (clientX, canceled) => {
    if (!dragging) return;
    dragging = false;
    dock.classList.remove('is-dragging');
    items.forEach((el) => el.classList.remove('dock-hover'));
    const idx = canceled ? items.indexOf(dock.querySelector('.dock-item.active') || items[0]) : nearestIndex(clientX);
    const target = items[Math.max(0, Math.min(items.length - 1, idx))];
    if (target) {
      tgtX = centerOf(target);
      kick();
      const route = target.dataset.dockRoute;
      if (!canceled && route && route !== state.route) location.hash = '#/' + route;
    }
    hoverIndex = -1;
  };

  dock.addEventListener('touchstart', (ev) => {
    if (ev.touches.length !== 1) return;
    dragging = true;
    dock.classList.add('is-dragging');
    follow(ev.touches[0].clientX);
    highlight(nearestIndex(ev.touches[0].clientX));
  }, { passive: true });
  dock.addEventListener('touchmove', (ev) => {
    if (!dragging || !ev.touches.length) return;
    follow(ev.touches[0].clientX);
    highlight(nearestIndex(ev.touches[0].clientX));
    if (ev.cancelable) ev.preventDefault();
  }, { passive: false });
  dock.addEventListener('touchend', (ev) => {
    const t = ev.changedTouches && ev.changedTouches[0];
    end(t ? t.clientX : curX, false);
  });
  dock.addEventListener('touchcancel', () => end(curX, true));

  dock.addEventListener('pointerdown', (ev) => {
    if (ev.pointerType === 'touch') return;
    dragging = true;
    dock.classList.add('is-dragging');
    follow(ev.clientX);
    try { dock.setPointerCapture(ev.pointerId); } catch (e) {}
  });
  dock.addEventListener('pointermove', (ev) => {
    if (ev.pointerType === 'touch' || !dragging) return;
    follow(ev.clientX);
    highlight(nearestIndex(ev.clientX));
  });
  dock.addEventListener('pointerup', (ev) => { if (ev.pointerType !== 'touch') end(ev.clientX, false); });
  dock.addEventListener('pointercancel', (ev) => { if (ev.pointerType !== 'touch') end(curX, true); });

  dock.addEventListener('click', (ev) => {
    const a = ev.target.closest('.dock-item');
    if (!a) return;
    ev.preventDefault();
    const route = a.dataset.dockRoute;
    if (route && route !== state.route) location.hash = '#/' + route;
  });

  window.addEventListener('resize', () => {
    const el = dock.querySelector('.dock-item.active') || items[0];
    curX = tgtX = centerOf(el);
    paint();
  });
}

function navLink(n, current) {
  const badge = n.badge ? `<span class="nav-badge">${n.badge}</span>` : '';
  return `<a class="nav-item ${current === n.route ? 'active' : ''}" href="#/${n.route}">${icon(n.icon)}<span>${n.label}</span>${badge}</a>`;
}
function mobileLink(n, current, extraBadge = 0) {
  const badge = n.badge ? `<span class="nav-badge">${n.badge}</span>` : '';
  const dot = extraBadge > 0 ? '<span class="nav-dot"></span>' : '';
  return `<a href="#/${n.route}" class="${current === n.route ? 'active' : ''}">${icon(n.icon)}<span>${n.label}</span>${badge}${dot}</a>`;
}

function setRoute(route) {
  state.route = route;
  $$('.nav-item').forEach((el) => el.classList.toggle('active', el.getAttribute('href') === `#/${route}`));
  $$('.mobile-nav a').forEach((el) => el.classList.toggle('active', el.getAttribute('href') === `#/${route}`));
}

function router() {
  const hash = location.hash.replace(/^#\/?/, '') || 'dashboard';
  const route = hash.split('?')[0];
  state.route = route;
  stopLive();
  if (!state.me) { renderAuth(); return; }
  if (route === 'dashboard') renderDashboard();
  else if (route === 'files') renderFiles();
  else if (route === 'account') renderAccount();
  else if (route === 'admin' && isAdmin()) renderAdminOverview();
  else if (route === 'accounts' && isAdmin()) renderAdminAccounts();
  else if (route === 'users' && isAdmin()) renderAdminUsers();
  else if (route === 'invites' && isAdmin()) renderAdminInvites();
  else if (route === 'admin-tasks' && isAdmin()) renderAdminTasks();
  else if (route === 'settings' && isAdmin()) renderAdminSettings();
  else if (route === 'logs' && isAdmin()) renderAdminLogs();
  else if (route === 'plans') renderPlans();
  else if (route === 'admin-plans' && isAdmin()) renderAdminPlans();
  else if (route === 'admin-orders' && isAdmin()) renderAdminOrders();
  else if (route === 'admin-announcements' && isAdmin()) renderAdminAnnouncements();
  else if (route === 'admin-grants' && isAdmin()) renderAdminGrants();
  else if (route === 'grants') renderMyGrants();
  else if (route === 'orders') renderMyOrders();
  else if (route === 'wallet') renderWallet();
  else if (route === 'messages') renderMessages();
  else if (route === 'tickets') renderTickets();
  else if (route === 'admin-tickets' && isAdmin()) renderAdminTickets();
  else if (route === 'checkin') renderCheckin();
  else if (route === 'lottery') renderLottery();
  else if (route === 'admin-daily' && isAdmin()) renderAdminDaily();
  else if (route === 'admin-refunds' && isAdmin()) renderAdminRefunds();
  else if (route === 'admin-payments' && isAdmin()) renderAdminPayments();
  else if (route === 'admin-email' && isAdmin()) renderAdminEmail();
  else if (route === 'admin-limits' && isAdmin()) renderAdminLimits();
  else if (route === 'admin-storage' && isAdmin()) renderAdminStorage();
  else { location.hash = '#/dashboard'; }
  setRoute(route);
  showAnnouncements(false);
}
function isAdmin() { return state.me && state.me.role === 'admin'; }

function loadingView(title = '加载中') {
  return `<div class="page-head"><div><div class="eyebrow">CLOUDSHARE</div><h1 class="page-title">${title}</h1></div></div>
    <div class="card card-pad"><div class="skeleton" style="height:18px;width:40%;margin-bottom:14px"></div><div class="skeleton" style="height:12px;width:70%;margin-bottom:8px"></div><div class="skeleton" style="height:12px;width:55%"></div></div>`;
}

/* ------------------------------------------------------------------ */
/* charts                                                              */
/* ------------------------------------------------------------------ */
function usageChart(series) {
  const map = new Map((series || []).map((x) => [x.day, Number(x.bytes || 0)]));
  const days = [];
  const now = new Date();
  for (let i = 13; i >= 0; i--) {
    const d = new Date(now.getTime() - i * 86400000);
    const key = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
    days.push({ key, label: `${d.getMonth() + 1}/${d.getDate()}`, value: map.get(key) || 0 });
  }
  const max = Math.max(1, ...days.map((d) => d.value));
  return `<div class="chart">${days.map((d) => {
    const h = Math.max(3, Math.round((d.value / max) * 118));
    return `<div class="chart-bar"><div class="bar-tip">${d.label} · ${fmtBytes(d.value)}</div>
      <div class="bar" style="height:${h}px"></div><div class="bar-label">${d.label}</div></div>`;
  }).join('')}</div>`;
}

/* ------------------------------------------------------------------ */
/* task components                                                     */
/* ------------------------------------------------------------------ */
function providerBadge(p) {
  const cls = p === 'quark' ? 'badge-indigo' : (p === 'baidu' || p === 'baidu_fnos') ? 'badge-blue' : p === 'pan123' ? 'badge-cyan' : 'badge-green';
  return `<span class="badge ${cls}">${providerShort(p)}</span>`;
}

function taskRow(t, opts = {}) {
  const active = ['pending', 'resolving', 'transferring', 'downloading'].includes(t.status);
  const pct = Math.max(0, Math.min(100, Number(t.progress || 0)));
  const color = t.status === 'failed' ? 'rose' : t.status === 'downloading' ? '' : 'indigo';
  return `<div class="task" data-task-open="${esc(t.id)}">
    <div class="task-icon logo ${esc(t.provider)} ${t.status === 'failed' ? 'failed' : ''}">${providerLogo(t.provider)}</div>
    <div class="task-main">
      <div class="task-title">${esc(t.title)}</div>
      <div class="task-meta">${providerBadge(t.provider)}
        <span class="badge ${statusClass(t.status)} badge-dot">${statusText(t.status)}</span>
        <span>${t.file_count || 0} 个文件</span><span>${fmtBytes(t.total_bytes)}</span>
        ${opts.admin && t.username ? `<span>· ${esc(t.username)}</span>` : ''}
        <span>· ${timeAgo(t.created_at)}</span>
      </div>
      ${active ? `<div class="progress ${color}"><span style="width:${pct}%"></span></div>
        <div class="task-progress-meta"><span>${esc(t.message || statusText(t.status))} ${t.progress ? `· ${t.progress}%` : ''}</span><span class="speed">${fmtSpeed(t.speed_bps)}</span></div>` : ''}
      ${t.status === 'failed' && t.error ? `<div class="task-progress-meta"><span style="color:var(--rose)">${esc(t.error)}</span></div>` : ''}
      ${t.status === 'ready' ? `<div class="task-progress-meta"><span>${fmtBytes(t.total_bytes)} · 已缓存到服务器</span><span>${countdown(t.expires_at)}清理</span></div>` : ''}
    </div>
    <div class="task-actions">
      ${t.status === 'ready' ? `<a class="btn btn-primary btn-sm" href="/api/tasks/${esc(t.id)}/download" title="下载">${icon('download')}<span class="btn-label">下载</span></a>` : ''}
      ${active ? `<button class="btn btn-ghost btn-sm" data-task-cancel="${esc(t.id)}" title="取消">${icon('x')}</button>` : ''}
      ${!active && t.status !== 'ready' ? `<button class="btn btn-ghost btn-sm" data-task-delete="${esc(t.id)}" title="删除">${icon('trash')}</button>` : ''}
    </div>
  </div>`;
}

function fileCard(t) {
  return `<div class="file-card" data-task-open="${esc(t.id)}">
    <div class="file-card-top"><div class="folder-mark">${icon('folder')}</div><span class="badge ${statusClass(t.status)}">${statusText(t.status)}</span></div>
    <div class="file-card-title">${esc(t.title)}</div>
    <div class="file-card-meta"><span>${providerShort(t.provider)} · ${t.file_count || 0} 个文件</span><span>${fmtBytes(t.total_bytes)}</span></div>
    <div class="file-card-foot"><span class="small muted">${t.status === 'ready' ? `${countdown(t.expires_at)}清理` : timeAgo(t.created_at)}</span>
      <span class="row" style="gap:6px">${t.status === 'ready' ? `<a class="btn btn-primary btn-sm" href="/api/tasks/${esc(t.id)}/download" onclick="event.stopPropagation()">${icon('download')}下载</a>` : `<span class="badge ${statusClass(t.status)} badge-dot">${statusText(t.status)}</span>`}</span></div>
  </div>`;
}

/* ------------------------------------------------------------------ */
/* dashboard                                                           */
/* ------------------------------------------------------------------ */
async function renderDashboard() {
  const seq = ++state.renderSeq;
  $('#view').innerHTML = loadingView('概览');
  let data;
  try { data = await api('/api/overview'); } catch (e) {
    if (seq === state.renderSeq) $('#view').innerHTML = `<div class="card card-pad">${emptyState('alert', '加载失败', e.message)}</div>`;
    return;
  }
  if (seq !== state.renderSeq) return;
  state.usage = data.usage;
  const u = data.usage;
  const me = state.me;
  const hour = new Date().getHours();
  const greet = hour < 6 ? '夜深了' : hour < 12 ? '早上好' : hour < 18 ? '下午好' : '晚上好';
  const providers = data.providers || [];
  const allowed = data.allowed_providers || [];
  const perProv = data.per_provider || {};
  const active = (data.recent_tasks || []).filter((t) => ['pending', 'resolving', 'transferring', 'downloading'].includes(t.status));
  const ready = (data.recent_tasks || []).filter((t) => t.status === 'ready');
  const balance = (me.balance_cents || 0) / 100;
  const vouchers = me.voucher_count || 0;        // 待领取 + 待使用
  const voucherTotal = me.voucher_total || 0;    // 含已生效

  // 通用（全局）额度
  const quotaTotal = u.quota_bytes;
  const egressTotal = u.egress_quota_bytes || 0;
  const card = (label, value, sub, icn, tone, href) => `<a class="card dash-stat ${tone || ''}" ${href ? `href="${href}"` : ''}>
      <div class="ds-icon">${icon(icn)}</div>
      <div class="ds-body"><div class="ds-value">${value}</div><div class="ds-label">${label}</div>
        <div class="ds-sub">${sub}</div></div></a>`;

  const shortName = (p) => ({ quark: '夸克网盘', baidu: '百度网盘', baidu_fnos: '百度网盘',
    pan123: '123 云盘', webdav: 'WebDAV' })[p] || p;
  const provDesc = (p) => (p === 'baidu_fnos' ? '飞牛 P2P 通道' : p === 'webdav' ? '自定义地址' : '分享链接直下');
  const provCard = (p) => {
    const d = perProv[p];
    const avail = providers.includes(p);
    if (!d) {
      return `<div class="card prov-card unavailable">
        <div class="row" style="gap:10px;align-items:center">
          <div class="account-logo logo ${p}">${providerLogo(p)}</div>
          <div class="grow"><div class="pc-name">${shortName(p)}</div><div class="tiny muted">${avail ? provDesc(p) : '暂无可用账号'}</div></div>
          <span class="badge badge-rose">未开通</span>
        </div>
        <div class="tiny muted" style="margin-top:8px">如需使用请联系管理员开通该网盘权限。</div>
      </div>`;
    }
    const qPct = d.quota_bytes ? Math.min(100, Math.round(d.used_bytes * 100 / d.quota_bytes)) : 0;
    const ePct = d.egress_quota_bytes ? Math.min(100, Math.round(d.egress_used_bytes * 100 / d.egress_quota_bytes)) : 0;
    const planTag = d.plan_covers
      ? '<span class="badge badge-green">套餐额度适用</span>'
      : '<span class="badge">仅基础额度</span>';
    return `<div class="card prov-card ${avail ? '' : 'unavailable'}">
      <div class="row-between" style="align-items:flex-start">
        <div class="row" style="gap:10px;align-items:center">
          <div class="account-logo logo ${p}">${providerLogo(p)}</div>
          <div><div class="pc-name">${shortName(p)}</div>
            <div class="tiny muted">${avail ? provDesc(p) : '未配置账号，暂不可用'}</div></div>
        </div>
        ${planTag}
      </div>
      <div class="pc-metric">
        <div class="pc-metric-head"><span>转存容量</span>
          <span class="${d.quota_bytes && d.remaining_bytes <= 0 ? 'text-rose' : ''}">${d.quota_bytes ? `剩 ${esc(d.remaining_text)}` : '不限'}</span></div>
        <div class="pc-bar"><i style="width:${qPct}%"></i></div>
        <div class="tiny muted">${d.quota_bytes ? `已用 ${fmtBytes(d.used_bytes)} / ${esc(d.quota_text)}` : '管理员未限制'}</div>
      </div>
      <div class="pc-metric">
        <div class="pc-metric-head"><span>下载流量</span>
          <span class="${d.egress_quota_bytes && d.egress_remaining_bytes <= 0 ? 'text-rose' : ''}">${d.egress_quota_bytes ? `剩 ${esc(d.egress_remaining_text)}` : '不限'}</span></div>
        <div class="pc-bar egress"><i style="width:${ePct}%"></i></div>
        <div class="tiny muted">${d.egress_quota_bytes ? `已用 ${fmtBytes(d.egress_used_bytes || 0)} / ${esc(d.egress_quota_text)}` : '管理员未限制'}</div>
      </div>
    </div>`;
  };

  const ordered = Array.from(new Set([...allowed, ...Object.keys(perProv)]));
  const provCards = ordered.length ? ordered.map(provCard).join('')
    : `<div class="card">${emptyState('server', '还没有可用网盘', '请联系管理员为你开通网盘权限。')}</div>`;

  $('#view').innerHTML = `
    <div class="page-head rise">
      <div>
        <div class="eyebrow">DASHBOARD</div>
        <h1 class="page-title">${greet}，${esc(me.username)}</h1>
        <div class="page-desc">${new Date().toLocaleDateString('zh-CN', { year: 'numeric', month: 'long', day: 'numeric', weekday: 'long' })} · 把喜欢的资源转存到服务器，再随时下载</div>
      </div>
      <div class="row">
        <button class="icon-btn" data-act="ann-center" aria-label="公告中心" title="公告中心">${icon('bell')}</button>
      </div>
    </div>
    ${state.site?.announcement ? `<div class="notice info rise" style="margin-bottom:18px">${icon('info')}<div>${esc(state.site.announcement)}</div></div>` : ''}
    ${(me.pending_orders && me.role !== 'admin') ? `<div class="notice rise" style="margin-bottom:18px;border-color:rgba(251,191,36,.35);color:var(--amber)">${icon('alert')}<div>你有 ${me.pending_orders} 笔待支付订单。<a href="#/orders" style="text-decoration:underline">去我的订单继续支付</a></div></div>` : ''}

    <div class="dash-stats rise rise-2">
      ${card('账户余额', '¥' + balance.toFixed(2), '可直接抵扣套餐', 'wallet', '', '#/wallet')}
      ${card('转存容量', quotaTotal ? fmtBytes(u.remaining_bytes) : '不限', quotaTotal ? `共 ${fmtBytes(quotaTotal)}${u.quota_days ? ` · 每 ${u.quota_days} 天重置` : ''}` : '管理员未限制', 'archive', '', '#/account')}
      ${card('下载流量', egressTotal ? fmtBytes(u.egress_remaining_bytes || 0) : '不限', egressTotal ? `共 ${fmtBytes(egressTotal)}` : '管理员未限制', 'download', 'blue', '#/account')}
      ${card('我的券', vouchers ? `${vouchers} 张待处理` : (voucherTotal ? `${voucherTotal} 张生效中` : '暂无'), vouchers ? '点「我的券」领取并使用' : (voucherTotal ? '已启用，正在抵扣额度' : '签到、抽奖或管理员赠送可获得'), 'ticket', 'amber', '#/grants')}
    </div>

    ${state.me && data.plans_enabled && data.plan && data.plan.plan_id ? `<div class="mt16">${planBanner(data.plan, u)}</div>` : ''}

    <div class="section-head mt28"><div class="section-title">${icon('server')}我的网盘与额度</div>
      <span class="tiny muted">转存＝网盘→服务器；下载＝服务器→你的设备${allowed.length ? `　·　已开通 ${allowed.length} 个` : ''}</span></div>
    <div class="prov-grid">${provCards}</div>

    <div class="section-head mt28"><div class="section-title">${icon('refresh')}进行中的任务</div><a class="btn btn-ghost btn-sm" href="#/files">全部文件 ${icon('chevronRight')}</a></div>
    <div class="card card-pad" id="live-tasks">
      ${active.length ? active.map((t) => taskRow(t)).join('') : emptyState('inbox', '当前没有进行中的任务', '粘贴一个分享链接，服务器会在后台自动转存并下载。')}
    </div>
    <div class="section-head mt28"><div class="section-title">${icon('folder')}最近可下载</div><a class="btn btn-ghost btn-sm" href="#/files">查看全部 ${icon('chevronRight')}</a></div>
    ${ready.length ? `<div class="file-card-grid">${ready.map((t) => fileCard(t)).join('')}</div>` : `<div class="card">${emptyState('archive', '还没有可下载的文件', '任务完成后，文件会先保存在服务器，再出现在这里。')}</div>`}
    <button class="fab-submit" data-act="quick-open" aria-label="提交分享链接" title="提交链接">${icon('plus')}</button>`;
  startLive();
}

/* ------------------------------------------------------------------ */
/* files                                                               */
/* ------------------------------------------------------------------ */
async function renderFiles() {
  const seq = ++state.renderSeq;
  $('#view').innerHTML = loadingView('我的文件');
  let tasks;
  try { tasks = await api('/api/tasks?limit=200'); } catch (e) {
    $('#view').innerHTML = `<div class="card card-pad">${emptyState('alert', '加载失败', e.message)}</div>`; return;
  }
  if (seq !== state.renderSeq) return;
  state.filesTasks = tasks;
  const filters = [
    { key: 'all', label: '全部' },
    { key: 'ready', label: '可下载' },
    { key: 'active', label: '进行中' },
    { key: 'failed', label: '失败 / 过期' },
  ];
  $('#view').innerHTML = `
    <div class="page-head rise">
      <div><div class="eyebrow">LIBRARY</div><h1 class="page-title">我的文件</h1><div class="page-desc">任务完成后文件缓存在服务器上，可直接下载或整包取回。到期会自动清理。</div></div>
      <button class="btn btn-primary" data-act="open-submit">${icon('plus')}提交链接</button>
    </div>
    <div class="row wrap" style="justify-content:space-between;margin-bottom:16px">
      <div class="segmented" id="file-filters">
        ${filters.map((f) => `<button data-file-filter="${f.key}" class="${state.filesFilter === f.key ? 'active' : ''}">${f.label}</button>`).join('')}
      </div>
      <div class="search-box" style="width:min(280px,100%)">${icon('search')}<input class="input" id="file-search" placeholder="搜索标题…" value="${esc(state.filesQuery)}"></div>
    </div>
    <div id="file-list"></div>`;
  const EASE_SPRING = 'cubic-bezier(0.34, 1.3, 0.64, 1)';
  const paint = () => {
    const tasks = state.filesTasks || [];
    const q = state.filesQuery.trim().toLowerCase();
    const f = state.filesFilter;
    let list = tasks.filter((t) => t.status !== 'canceled');
    if (f === 'ready') list = list.filter((t) => t.status === 'ready');
    else if (f === 'active') list = list.filter((t) => ['pending', 'resolving', 'transferring', 'downloading'].includes(t.status));
    else if (f === 'failed') list = list.filter((t) => ['failed', 'expired'].includes(t.status));
    if (q) list = list.filter((t) => String(t.title || '').toLowerCase().includes(q));
    const target = $('#file-list');
    if (!target) return;
    if (!list.length) {
      target.innerHTML = `<div class="card">${emptyState('folder', q ? '没有匹配的文件' : '这里还是空的', q ? '换个关键词试试。' : '提交一个分享链接，服务器会自动帮你下载。')}</div>`;
      return;
    }
    target.innerHTML = `<div class="file-card-grid">${list.map((t) => fileCard(t)).join('')}</div>`;
  };
  state.filesPainter = paint;
  paint();
  $$('#file-filters button').forEach((btn) => btn.addEventListener('click', () => {
    state.filesFilter = btn.dataset.fileFilter;
    $$('#file-filters button').forEach((b) => b.classList.toggle('active', b === btn));
    paint();
  }));
  const search = $('#file-search');
  let timer = null;
  search.addEventListener('input', () => {
    state.filesQuery = search.value;
    clearTimeout(timer); timer = setTimeout(paint, 160);
  });
  startLive();
}

/* ------------------------------------------------------------------ */
/* account                                                             */
/* ------------------------------------------------------------------ */
function openUiSettingsModal() {
  const me = state.me || {};
  const ui = me.ui || {};
  const ALL = [
    ['dashboard', '概览'], ['plans', '套餐'], ['files', '文件'], ['account', '我的'],
    ['messages', '消息'], ['orders', '订单'], ['wallet', '钱包'], ['grants', '我的券'],
    ['checkin', '签到'], ['lottery', '抽奖'],
  ];
  const labelOf = (r) => (ALL.find(([k]) => k === r) || [r, r])[1];
  let order = (ui.nav && ui.nav.length >= 3 ? ui.nav : ['dashboard', 'plans', 'files', 'account'])
    .filter((r) => ALL.some(([k]) => k === r));

  const body = `<div class="stack" style="gap:14px">
    <div class="switch-row">
      <div><div class="sr-title">玻璃特效</div>
        <div class="sr-desc">开启后顶栏、底栏与悬浮按钮为毛玻璃质感；关闭则使用平面 2D 样式。</div></div>
      <label class="switch"><input type="checkbox" id="ui-glass" ${ui.glass !== false ? 'checked' : ''}></label>
    </div>
    <div>
      <div class="row-between" style="margin-bottom:8px">
        <div><div class="sr-title">底栏显示的项目与顺序</div>
          <div class="sr-desc">最多 6 个、最少 3 个；用 ↑ ↓ 调整顺序，顺序就是底栏从左到右的顺序。</div></div>
        <span class="tiny muted" id="ui-nav-count"></span>
      </div>
      <div id="ui-nav-current" class="dock-order"></div>
      <div class="tiny muted" style="margin:12px 0 8px">可添加（点 + 加入底栏）</div>
      <div id="ui-nav-available" class="row wrap" style="gap:8px"></div>
    </div>
  </div>`;

  openModal({
    title: '界面与底栏', sub: '只影响你自己的设备',
    body,
    foot: `<button class="btn btn-ghost" data-modal-close>取消</button><button class="btn btn-primary" data-act="ui-save" id="ui-save">${icon('check')}保存</button>`,
    onMount(root) {
      const cur = root.querySelector('#ui-nav-current');
      const avail = root.querySelector('#ui-nav-available');
      const countEl = root.querySelector('#ui-nav-count');

      const render = () => {
        countEl.textContent = `已选 ${order.length} / 6`;
        cur.innerHTML = order.map((r, i) => `<div class="dock-order-row" data-row="${r}">
          <span class="dor-index">${i + 1}</span>
          <span class="dor-name">${labelOf(r)}</span>
          <button class="icon-btn dor-btn" data-move="-1" data-r="${r}" ${i === 0 ? 'disabled' : ''} aria-label="上移">${icon('chevronUp')}</button>
          <button class="icon-btn dor-btn" data-move="1" data-r="${r}" ${i === order.length - 1 ? 'disabled' : ''} aria-label="下移">${icon('chevronDown')}</button>
          <button class="icon-btn dor-btn dor-del" data-del="${r}" ${order.length <= 3 ? 'disabled' : ''} aria-label="移除">${icon('x')}</button>
        </div>`).join('');
        const rest = ALL.map(([k]) => k).filter((r) => !order.includes(r));
        avail.innerHTML = rest.length
          ? rest.map((r) => `<button class="btn btn-sm" data-add="${r}" ${order.length >= 6 ? 'disabled' : ''}>${icon('plus')}${labelOf(r)}</button>`).join('')
          : '<span class="tiny muted">全部项目都已在底栏</span>';
      };

      root.addEventListener('click', (ev) => {
        const mv = ev.target.closest('[data-move]');
        if (mv) {
          const r = mv.dataset.r;
          const i = order.indexOf(r);
          const j = i + Number(mv.dataset.move);
          if (i >= 0 && j >= 0 && j < order.length) {
            [order[i], order[j]] = [order[j], order[i]];
            render();
          }
          return;
        }
        const del = ev.target.closest('[data-del]');
        if (del) {
          if (order.length <= 3) { toast('底栏至少保留 3 项', 'error'); return; }
          order = order.filter((x) => x !== del.dataset.del);
          render();
          return;
        }
        const add = ev.target.closest('[data-add]');
        if (add) {
          if (order.length >= 6) { toast('底栏最多 6 项', 'error'); return; }
          order.push(add.dataset.add);
          render();
        }
      });
      render();

      root.querySelector('#ui-save').addEventListener('click', async () => {
        if (order.length < 3) { toast('底栏至少选择 3 项', 'error'); return; }
        const glass = root.querySelector('#ui-glass').checked;
        const btn = root.querySelector('#ui-save');
        btn.dataset.loading = 'true';
        try {
          const next = await api('/api/auth/ui', { method: 'PUT', body: { nav: order, glass } });
          if (state.me) state.me.ui = next;
          toast('界面设置已保存', 'success');
          closeModal();
          renderShell();
          if (state.route === 'account') renderAccount();
        } catch (err) { toast(err.message, 'error'); }
        finally { btn.dataset.loading = 'false'; }
      });
    },
  });
}

function openDeleteAccountModal() {
  const me = state.me || {};
  const balance = (me.balance_cents || 0) / 100;
  const warn = [];
  warn.push('账号、配额、套餐、券、签到/抽奖记录、站内消息会被永久删除。');
  if (balance > 0) warn.push(`钱包余额 ¥${balance.toFixed(2)} 将一并作废，不会退还。`);
  if (me.plan && me.plan.plan_id) warn.push(`套餐「${esc(me.plan.name)}」会被收回。`);
  warn.push('服务器上已下载的文件会被删除。');
  warn.push('用户名会立即释放，其他人可以重新注册。');
  openModal({
    title: '注销账号', sub: me.username,
    body: `<div class="stack" style="gap:14px">
      <div class="notice" style="border-color:rgba(244,63,94,.35);color:var(--rose)">
        ${icon('alert')}<div><b>此操作不可撤销。</b><br>${warn.map((w) => '· ' + w).join('<br>')}</div>
      </div>
      <div class="field"><label>登录密码</label>
        <input class="input" type="password" id="del-pass" autocomplete="current-password" placeholder="输入当前密码"></div>
      <div class="field"><label>输入「注销」两个字确认</label>
        <input class="input" id="del-confirm" placeholder="注销" autocomplete="off"></div>
    </div>`,
    foot: `<button class="btn btn-ghost" data-modal-close>取消</button>
      <button class="btn btn-danger" id="del-go">${icon('trash')}永久注销</button>`,
    onMount(root) {
      root.querySelector('#del-go').addEventListener('click', async () => {
        const password = root.querySelector('#del-pass').value;
        const confirm = root.querySelector('#del-confirm').value.trim();
        if (confirm !== '注销') { toast('请输入「注销」两个字确认', 'error'); return; }
        if (!password) { toast('请输入登录密码', 'error'); return; }
        const btn = root.querySelector('#del-go');
        btn.dataset.loading = 'true';
        try {
          const res = await api('/api/auth/delete', { method: 'POST', body: { password, confirm } });
          closeModal();
          toast('账号已注销，感谢使用', 'success');
          setMe(null);
          state.me = null;
          location.hash = '#/';
          renderAuth();
          if (res && res.renamed) console.info('username freed:', res.renamed);
        } catch (e) {
          toast(e.message, 'error');
          btn.dataset.loading = 'false';
        }
      });
    },
  });
}

function openPasswordModal() {
  openModal({
    title: '修改密码', sub: state.me ? state.me.username : '',
    body: `<form id="password-form" class="stack" style="gap:12px">
      <div class="field"><label>原密码</label><input class="input" type="password" name="old_password" autocomplete="current-password" required></div>
      <div class="field"><label>新密码</label><input class="input" type="password" name="new_password" autocomplete="new-password" minlength="6" required></div>
      <div class="field"><label>确认新密码</label><input class="input" type="password" name="confirm" autocomplete="new-password" required></div>
    </form>`,
    foot: `<button class="btn btn-ghost" data-modal-close>取消</button><button class="btn btn-primary" id="pw-save">${icon('check')}保存新密码</button>`,
    onMount(root) {
      root.querySelector('#password-form').addEventListener('submit', async (e) => {
        e.preventDefault();
        const f = new FormData(e.target);
        if (f.get('new_password') !== f.get('confirm')) { toast('两次输入的新密码不一致', 'error'); return; }
        const btn = root.querySelector('#pw-save');
        btn.dataset.loading = 'true';
        try {
          await api('/api/auth/password', { method: 'POST', body: {
            old_password: f.get('old_password'), new_password: f.get('new_password'),
          }});
          toast('密码已更新', 'success');
          e.target.reset();
          closeModal();
        } catch (ex) { toast(ex.message, 'error'); }
        finally { btn.dataset.loading = 'false'; }
      });
    },
  });
}

function renderAccount() {
  const me = state.me;
  const u = state.usage || {};
  // 「更多功能」：排除底栏已有的项、消息与提交链接（消息在顶栏，提交链接有悬浮按钮）
  const dockRoutes = (me.ui && me.ui.nav && me.ui.nav.length >= 3) ? me.ui.nav : ['dashboard', 'plans', 'files', 'account'];
  const skip = new Set(['dashboard', 'files', 'account', 'messages', 'admin', ...dockRoutes]);
  const meta = {
    plans: ['套餐', '购买 / 续费', 'wallet'],
    orders: ['我的订单', '支付 / 退款', 'list'],
    wallet: ['钱包', `余额 ${me.balance || '0.00'} 元`, 'creditCard'],
    grants: ['我的券', me.voucher_count ? `${me.voucher_count} 张待处理` : '领取 / 使用', 'ticket'],
    checkin: ['签到', '每日领容量', 'calendar'],
    lottery: ['抽奖', '每日一次', 'gift'],
    tickets: ['工单', me.ticket_replies ? `${me.ticket_replies} 条新回复` : '提交问题 / 查看回复', 'lifeBuoy'],
  };
  // 管理员专属入口（手机端没有侧边栏，必须在这里给出）
  const ADMIN_META = {
    admin: ['管理概览', '运行状态 / 任务', 'shield'],
    accounts: ['网盘账号', '扫码 / Cookie', 'server'],
    users: ['用户与限额', '配额 / 限速', 'users'],
    invites: ['邀请码', '生成 / 管理', 'ticket'],
    'admin-plans': ['套餐管理', '容量 / 价格', 'wallet'],
    'admin-orders': ['订单审核', '确认到账 / 开通', 'list'],
    'admin-refunds': ['退款 / 充值', '审批', 'wallet'],
    'admin-grants': ['赠送券', '容量 / 余额 / 高速', 'ticket'],
    'admin-announcements': ['公告', '弹窗 / 中心', 'bell'],
    'admin-payments': ['支付设置', '套餐开关 / 支付', 'creditCard'],
    'admin-email': ['邮箱登录', 'SMTP / 白名单', 'mail'],
    'admin-limits': ['限流', '同 IP 限制', 'shield'],
    'admin-daily': ['签到 / 抽奖', '奖励 / 奖项', 'gift'],
    'admin-storage': ['存储与默认', '缓存 / 默认额度', 'database'],
    'admin-tasks': ['任务管理', '全部任务 / 重试', 'list'],
    'admin-tickets': ['工单', '用户提交的问题', 'lifeBuoy'],
    settings: ['站点设置', '名称 / 注册 / 公告', 'settings'],
    logs: ['操作日志', '登录 / 管理记录', 'log'],
  };
  const moreLinks = [];
  navItems().forEach((n) => {
    if (skip.has(n.route) || !meta[n.route]) return;
    if (n.route === 'checkin' && !(state.site && state.site.checkin_enabled)) return;
    if (n.route === 'lottery' && !(state.site && state.site.lottery_enabled)) return;
    const [label, sub, icn] = meta[n.route];
    moreLinks.push({ route: n.route, label, sub, icon: icn });
  });
  // 管理员：把侧边栏里所有管理页搬进「更多功能」
  if (me.role === 'admin') {
    Object.entries(ADMIN_META).forEach(([route, [label, sub, icn]]) => {
      moreLinks.push({ route, label, sub, icon: icn, admin: true });
    });
  }
  moreLinks.push({ act: 'password-modal', label: '修改密码', sub: '更改登录密码', icon: 'key' });
  moreLinks.push({ act: 'ui-settings', label: '界面与底栏', sub: '玻璃特效 · 底栏项目', icon: 'settings' });
  if (me.role !== 'admin') {
    moreLinks.push({ act: 'delete-account', label: '注销账号', sub: '永久删除账号与数据', icon: 'trash' });
  }
  $('#view').innerHTML = `
    <div class="page-head rise"><div><div class="eyebrow">ACCOUNT</div><h1 class="page-title">账户</h1><div class="page-desc">查看配额、修改密码，或切换界面主题。</div></div></div>
    <div class="grid g2">
      <div class="card profile-hero">
        <div class="avatar avatar-lg ${me.role === 'admin' ? 'indigo' : ''}">${esc(initials(me.username))}</div>
        <div class="grow"><div class="name">${esc(me.username)}</div><div class="sub">${me.role === 'admin' ? '管理员' : '普通用户'} · 加入于 ${fmtDate(me.created_at)}</div>
          ${me.email
            ? `<div class="sub" style="margin-top:6px">邮箱 ${esc(me.email)} ${me.email_verified ? '<span class="badge badge-green" style="margin-left:6px">已验证</span>' : '<span class="badge badge-amber" style="margin-left:6px">未验证</span>'}</div>
               ${me.email_verified ? '' : `<button class="btn btn-sm" data-act="verify-email" style="margin-top:6px">${icon('mail')}验证邮箱</button>`}`
            : `<div class="sub" style="margin-top:6px">未绑定邮箱 <span class="badge badge-amber" style="margin-left:6px">未绑定</span></div>
               <button class="btn btn-sm" data-act="bind-email" style="margin-top:6px">${icon('mail')}绑定邮箱</button>`}
          <div class="row" style="gap:6px;margin-top:10px;flex-wrap:wrap">
            ${(me.allowed_providers || []).map((p) => providerBadge(p)).join('')}
          </div>
          ${me.plan ? `<div class="plan-inline">${icon('wallet')}<span>${me.plan.plan_id ? `${esc(me.plan.name)} · ${esc(planExpiryText(me.plan))}` : '未开通套餐'}</span>${me.plans_enabled ? `<a class="btn btn-sm" href="#/plans">去套餐</a>` : ''}</div>` : ''}
        </div>
      </div>
      <div class="card card-pad">
        <div class="row-between"><div class="section-title">${icon('chart')}流量使用</div><span class="badge badge-accent">${u.quota_days ? `每 ${u.quota_days} 天` : '不重置'}</span></div>
        <div class="usage-wrap" style="margin-top:12px">${usageBars(u)}</div>
        <div class="kv"><span class="k">限速</span><span class="v">${u.speed_kbps ? `${u.speed_kbps} KB/s` : '不限速'}</span></div>
        <div class="kv"><span class="k">并发任务</span><span class="v">${u.max_tasks || '不限'}</span></div>
        <div class="kv"><span class="k">文件保留</span><span class="v">${u.retention_days || me.retention_days || 7} 天</span></div>
      </div>
    </div>
    <div class="section-head mt28"><div class="section-title">${icon('grid')}更多功能</div>
      <span class="tiny muted">手机端底栏只保留最常用的 4 个入口，其余都在这里</span></div>
    <div class="acct-links">
      ${moreLinks.filter((l) => !l.admin).map((l) => `<a class="card acct-link" ${l.act ? `data-act="${l.act}" href="#"` : `href="#/${l.route}"`}>${icon(l.icon)}<div><b>${l.label}</b><small>${l.sub}</small></div></a>`).join('')}
    </div>
    ${me.role === 'admin' ? `
      <div class="section-head mt28"><div class="section-title">${icon('shield')}管理后台</div>
        <span class="tiny muted">管理员专属</span></div>
      <div class="acct-links">
        ${moreLinks.filter((l) => l.admin).map((l) => `<a class="card acct-link" href="#/${l.route}">${icon(l.icon)}<div><b>${l.label}</b><small>${l.sub}</small></div></a>`).join('')}
      </div>` : ''}
    <div class="card mt16">
      <div class="card-head"><div class="section-title">${icon('settings')}偏好</div></div>
        <div class="card-body">
          <div class="switch-row"><div><div class="sr-title">深色 / 浅色主题</div><div class="sr-desc">跟随系统或手动切换，设置会保存在本机。</div></div><button class="btn btn-sm" data-act="theme"><span data-theme-icon></span><span class="btn-label">切换主题</span></button></div>
          <div class="switch-row"><div><div class="sr-title">退出登录</div><div class="sr-desc">退出后需要重新输入账号密码。</div></div><button class="btn btn-sm btn-danger" data-act="logout">${icon('logout')}退出</button></div>
          <div class="switch-row"><div><div class="sr-title">应用信息</div><div class="sr-desc">云盘共享 v${esc(state.site?.version || '1.0.0')} · 数据仅保存在本机服务器。</div></div></div>
        </div>
      </div>
    </div>`;
}

/* ------------------------------------------------------------------ */
/* submit                                                              */
/* ------------------------------------------------------------------ */
async function openSubmitModal(provider) {
  let providers = state.me?.providers || [];
  let webdavAccounts = state.me?.webdav_accounts || [];
  try {
    const fresh = await api('/api/providers');
    providers = fresh.providers || [];
    webdavAccounts = fresh.webdav_accounts || [];
    if (state.me) { state.me.providers = providers; state.me.webdav_accounts = webdavAccounts; }
  } catch (e) {
    providers = state.me?.providers || [];
  }
  if (!providers.length) {
    if (isAdmin()) {
      toast('还没有可用的网盘账号，已转到「网盘账号」页', 'info');
      location.hash = '#/accounts';
    } else {
      toast('管理员还没有配置可用的网盘账号，请联系管理员', 'error');
    }
    return;
  }
  state.submitProvider = provider || state.submitProvider || providers[0];
  if (!providers.includes(state.submitProvider)) state.submitProvider = providers[0];
  const body = `
    <div class="provider-select" id="provider-select">
      ${providers.map((p) => `<button class="provider-option ${state.submitProvider === p ? 'active' : ''}" data-submit-provider="${p}">
        <span class="po-dot ${providerAccent(p)}">${icon(p === 'webdav' ? 'server' : 'cloud')}</span>
        <span><b>${providerLabel(p)}</b><span>${p === 'webdav' ? '选择已挂载路径' : p === 'baidu_fnos' ? '复用飞牛百度登录态' : '粘贴分享链接'}</span></span>
      </button>`).join('')}
    </div>
    <div id="submit-body" class="tab-body"></div>`;
  const m = openModal({
    title: '提交下载任务',
    sub: '服务器会先把文件转存/下载到本机，完成后再提供给你。',
    body,
    foot: `<button class="btn btn-ghost" data-modal-close>取消</button><button class="btn btn-primary" id="submit-go">${icon('download')}<span class="btn-label">开始下载</span></button>`,
    wide: true,
    onMount(root) {
      renderSubmitBody(root);
      root.querySelectorAll('[data-submit-provider]').forEach((btn) => btn.addEventListener('click', () => {
        state.submitProvider = btn.dataset.submitProvider;
        root.querySelectorAll('[data-submit-provider]').forEach((b) => b.classList.toggle('active', b === btn));
        renderSubmitBody(root);
      }));
      root.querySelector('#submit-go').addEventListener('click', submitTask);
    },
  });
}

function renderSubmitBody(root) {
  const p = state.submitProvider;
  const box = root.querySelector('#submit-body');
  if (!box) return;
  if (p === 'webdav') {
    const accounts = state.me?.webdav_accounts || [];
    box.innerHTML = accounts.length ? `
      <div class="stack" style="gap:12px">
        <div class="field"><label>选择 WebDAV 账号</label>
          <select class="select" id="wd-account">${accounts.map((a) => `<option value="${a.id}">${esc(a.name)}</option>`).join('')}</select>
        </div>
        <div class="field"><label>目录 / 文件路径</label>
          <div class="row"><input class="input" id="wd-path" placeholder="例如 Movies/纪录片" style="flex:1">
          <button class="btn" id="wd-browse">${icon('folder')}浏览</button></div>
          <div class="hint">从 WebDAV 根目录开始，不包含前导斜杠。</div>
        </div>
        <div class="notice info">${icon('info')}<div>WebDAV 任务同样会先下载到服务器缓存，再提供网页下载。</div></div>
      </div>` : `<div class="notice">${icon('alert')}<div>管理员还没有配置可用的 WebDAV 账号。</div></div>`;
    if (accounts.length) {
      root.querySelector('#wd-browse').addEventListener('click', () => {
        const accountId = Number(root.querySelector('#wd-account').value);
        const startPath = root.querySelector('#wd-path').value.trim();
        showWebdavBrowserInline(root, accountId, startPath, (picked) => {
          renderSubmitBody(root);
          const sel = root.querySelector('#wd-account');
          if (sel) sel.value = String(accountId);
          const input = root.querySelector('#wd-path');
          if (input) input.value = picked;
        });
      });
    }
    return;
  }
  box.innerHTML = `
    <div class="stack" style="gap:12px">
      <div class="field"><label>分享链接</label>
        <input class="input" id="share-url" placeholder="${p === 'quark' ? 'https://pan.quark.cn/s/...' : p === 'pan123' ? 'https://www.123pan.com/s/...' : 'https://pan.baidu.com/s/...'}" autocomplete="off">
        <div class="hint">支持带提取码的链接，例如 <code class="inline-code">?pwd=abcd</code>。</div>
      </div>
      <div class="field"><label>提取码 <span class="label-hint">（没有可留空）</span></label>
        <input class="input" id="share-passcode" maxlength="16" placeholder="4 位提取码" autocomplete="off" style="max-width:200px">
      </div>
      <div class="notice info">${icon('shield')}<div>${p === 'pan123' || p === 'baidu_fnos' ? '服务器会直接从分享链接下载到服务器；不会在你的网盘里创建中转目录。' : '服务器会先把分享转存到临时目录，下载完成后自动删除；整个过程只从服务器发起。'}</div></div>
    </div>`;
}

async function showWebdavBrowserInline(root, accountId, startPath, onPick) {
  const box = root.querySelector('#submit-body');
  if (!box) return;
  let current = startPath || '';
  const load = async (path) => {
    box.innerHTML = `<div class="skeleton" style="height:42px;width:100%;margin-bottom:10px"></div><div class="skeleton" style="height:120px;width:100%"></div>`;
    let data;
    try { data = await api(`/api/webdav/browse?account_id=${accountId}&path=${encodeURIComponent(path)}`); }
    catch (e) {
      box.innerHTML = `<div class="notice">${icon('alert')}<div>${esc(e.message)}</div></div>
        <button class="btn mt12" id="wd-back">${icon('arrowLeft')}返回表单</button>`;
      box.querySelector('#wd-back').addEventListener('click', () => onPick(path));
      return;
    }
    current = path;
    box.innerHTML = `
      <div class="row" style="justify-content:space-between;margin-bottom:10px;gap:8px">
        <button class="btn btn-sm" id="wd-up" ${path ? '' : 'disabled'}>${icon('arrowLeft')}上一级</button>
        <span class="small muted mono truncate" style="flex:1;text-align:right">/${esc(path)}</span>
      </div>
      <div style="max-height:300px;overflow:auto">
        ${data.dirs.map((d) => `<div class="file-row" style="cursor:pointer" data-wd-dir="${esc(d.path)}">
          <div class="file-row-icon" style="color:var(--amber)">${icon('folder')}</div>
          <div class="file-row-main"><div class="file-row-name">${esc(d.name)}</div><div class="file-row-path">目录</div></div>
          ${icon('chevronRight')}</div>`).join('')}
        ${data.files.map((f) => `<div class="file-row" style="cursor:pointer" data-wd-file="${esc(f.path)}">
          <div class="file-row-icon">${icon('file')}</div>
          <div class="file-row-main"><div class="file-row-name">${esc(f.name)}</div><div class="file-row-path">${esc(f.path)}</div></div>
          <div class="file-row-size">${fmtBytes(f.size)}</div></div>`).join('')}
        ${!data.dirs.length && !data.files.length ? `<div class="empty" style="padding:24px"><div class="empty-desc">此目录为空</div></div>` : ''}
      </div>
      <div class="row mt12" style="justify-content:space-between">
        <button class="btn btn-sm" id="wd-back">${icon('arrowLeft')}返回表单</button>
        <button class="btn btn-primary btn-sm" id="wd-use">${icon('check')}使用此目录</button>
      </div>`;
    box.querySelectorAll('[data-wd-dir]').forEach((el) => el.addEventListener('click', () => load(el.dataset.wdDir)));
    box.querySelectorAll('[data-wd-file]').forEach((el) => el.addEventListener('click', () => onPick(el.dataset.wdFile)));
    box.querySelector('#wd-up').addEventListener('click', () => load(path.split('/').slice(0, -1).join('/')));
    box.querySelector('#wd-back').addEventListener('click', () => onPick(path));
    box.querySelector('#wd-use').addEventListener('click', () => {
      if (!current) { toast('请先进入一个目录', 'error'); return; }
      onPick(current);
    });
  };
  load(startPath);
}

async function submitTask() {
  const root = $('#modal-root');
  const p = state.submitProvider;
  const btn = root.querySelector('#submit-go');
  const body = { provider: p };
  if (p === 'webdav') {
    body.account_id = Number(root.querySelector('#wd-account')?.value || 0);
    body.path = root.querySelector('#wd-path')?.value.trim() || '';
    if (!body.account_id) { toast('请选择 WebDAV 账号', 'error'); return; }
    if (!body.path) { toast('请填写 WebDAV 路径', 'error'); return; }
  } else {
    body.url = root.querySelector('#share-url')?.value.trim() || '';
    body.passcode = root.querySelector('#share-passcode')?.value.trim() || '';
    if (!body.url) { toast('请粘贴分享链接', 'error'); return; }
    const active = state.me?.providers || [];
    let detected = detectProvider(body.url);
    if (detected === 'baidu' && p === 'baidu_fnos') detected = 'baidu_fnos';
    if (detected && active.includes(detected)) body.provider = detected;
  }
  btn.dataset.loading = 'true';
  try {
    const task = await api('/api/tasks', { method: 'POST', body });
    closeModal();
    toast('任务已创建，服务器正在后台处理', 'success');
    location.hash = '#/files';
    if (state.route === 'files') renderFiles();
  } catch (e) { toast(e.message, 'error'); }
  finally { btn.dataset.loading = 'false'; }
}

function detectProvider(url) {
  const u = String(url || '');
  // 123 云盘：www.123pan.com(com) / 123684.com / 123865.com / 随机子域.share.123pan.cn/123pan/...
  if (/(?:123pan\.com|123pan\.cn|123684\.com|123865\.com|share\.123pan\.cn)/i.test(u)) return 'pan123';
  if (/(?:pan|yun)\.baidu\.com/i.test(u)) return 'baidu';
  if (/(?:pan|drive)\.quark\.cn/i.test(u)) return 'quark';
  return '';
}

/* 悬浮按钮：快速提交（网盘图标 + 各自额度 + 通用链接输入） */
async function openQuickSubmitModal(presetProvider) {
  let usage = null;
  try { usage = await api('/api/usage'); } catch (e) { usage = null; }
  const providers = (state.me && state.me.providers) || [];
  const perProv = (usage && usage.per_provider) || {};
  const labels = { quark: '夸克网盘', baidu: '百度网盘', baidu_fnos: '百度网盘', pan123: '123 云盘', webdav: 'WebDAV' };
  const real = providers.filter((p) => p !== 'webdav');
  let selected = presetProvider && providers.includes(presetProvider) ? presetProvider : '';

  const chip = (p) => {
    const d = perProv[p] || {};
    const q = d.quota_bytes ? `转存剩 ${d.remaining_text}` : '转存不限';
    const e = d.egress_quota_bytes ? `下载剩 ${d.egress_remaining_text}` : '下载不限';
    return `<button type="button" class="sub-chip ${p} ${selected === p ? 'active' : ''}" data-sub-prov="${p}">
      <span class="sc-logo logo ${p}">${providerLogo(p)}</span>
      <span class="sc-body"><b>${labels[p] || providerLabel(p)}</b><small>${q} · ${e}</small></span>
    </button>`;
  };

  const body = `<div class="stack" style="gap:14px">
    <div>
      <div class="row-between" style="margin-bottom:8px">
        <div class="section-title" style="font-size:13px">${icon('server')}可用网盘</div>
        <span class="tiny muted">点图标可指定网盘</span>
      </div>
      ${real.length ? `<div class="sub-chips">${real.map(chip).join('')}</div>`
        : '<div class="tiny muted">暂无可用网盘，请联系管理员开通。</div>'}
    </div>
    <div class="field">
      <label id="sub-url-label">分享链接</label>
      <input class="input" id="sub-url" placeholder="粘贴分享链接，支持夸克 / 百度 / 123" autocomplete="off">
      <div class="hint" id="sub-hint">未选择网盘时会自动识别链接类型。</div>
    </div>
    <div class="field" id="sub-pass-wrap">
      <label>提取码 <span class="label-hint">（没有可留空）</span></label>
      <input class="input" id="sub-pass" placeholder="4 位提取码" autocomplete="off">
    </div>
    ${providers.includes('webdav') ? `<div class="hint">要提交 WebDAV 文件，请用左侧「提交链接」并选择一个 WebDAV 文件。</div>` : ''}
  </div>`;

  openModal({
    title: '提交下载任务', sub: '服务器会先把文件转存/下载到本机，完成后再提供给你',
    body,
    foot: `<button class="btn btn-ghost" data-modal-close>取消</button>
      <button class="btn btn-primary" id="sub-go">${icon('arrowRight')}开始下载</button>`,
    onMount(root) {
      const urlInput = root.querySelector('#sub-url');
      const passWrap = root.querySelector('#sub-pass-wrap');
      const hint = root.querySelector('#sub-hint');
      const label = root.querySelector('#sub-url-label');
      const sync = () => {
        root.querySelectorAll('[data-sub-prov]').forEach((b) => b.classList.toggle('active', b.dataset.subProv === selected));
        const name = selected ? ({ quark: '夸克网盘', baidu: '百度网盘', baidu_fnos: '百度网盘', pan123: '123 云盘' }[selected] || selected) : '';
        label.textContent = selected ? `${name}链接` : '分享链接';
        urlInput.placeholder = selected ? `粘贴${name}分享链接` : '粘贴分享链接，支持夸克 / 百度 / 123';
        hint.textContent = selected
          ? `已指定为「${name}」${selected === 'baidu_fnos' ? '（走飞牛 P2P 通道）' : ''}，链接会按该网盘解析。`
          : '未选择网盘时会自动识别链接类型。';
        passWrap.style.display = selected === 'webdav' ? 'none' : '';
      };
      root.querySelectorAll('[data-sub-prov]').forEach((btn) => {
        btn.addEventListener('click', () => {
          selected = (selected === btn.dataset.subProv) ? '' : btn.dataset.subProv;
          sync();
          urlInput.focus();
        });
      });
      sync();
      urlInput.focus();
      const go = async () => {
        const url = urlInput.value.trim();
        const passcode = root.querySelector('#sub-pass').value.trim();
        if (!url) { toast('请粘贴分享链接', 'error'); return; }
        const provider = selected || detectProvider(url);
        if (!provider) { toast('无法识别链接，请先点选上方的网盘图标', 'error'); return; }
        if (!providers.includes(provider) && !(provider === 'baidu' && providers.includes('baidu_fnos'))) {
          toast('你没有使用该网盘的权限', 'error'); return;
        }
        const btn = root.querySelector('#sub-go');
        btn.dataset.loading = 'true';
        try {
          await api('/api/tasks', { method: 'POST', body: { provider, url, passcode } });
          toast('任务已创建，服务器正在后台处理', 'success');
          closeModal();
          if (state.route === 'dashboard') renderDashboard();
          else location.hash = '#/files';
        } catch (e) { toast(e.message, 'error'); }
        finally { btn.dataset.loading = 'false'; }
      };
      root.querySelector('#sub-go').addEventListener('click', go);
      urlInput.addEventListener('keydown', (ev) => { if (ev.key === 'Enter') { ev.preventDefault(); go(); } });
    },
  });
}

async function quickSubmit() {
  const input = $('#quick-url');
  if (!input || !input.value.trim()) { openSubmitModal(); return; }
  const url = input.value.trim();
  const active = state.me?.providers || [];
  let provider = detectProvider(url);
  if (provider === 'baidu' && !active.includes('baidu') && active.includes('baidu_fnos')) provider = 'baidu_fnos';
  if (!provider) { toast('无法识别链接，请确认是夸克、百度或 123 云盘分享链接', 'error'); return; }
  if (!hasProvider(provider)) { toast('你没有使用该网盘的权限', 'error'); return; }
  const btn = $('[data-act="quick-submit"]');
  if (btn) btn.dataset.loading = 'true';
  try {
    await api('/api/tasks', { method: 'POST', body: { provider, url } });
    toast('任务已创建，正在后台处理', 'success');
    input.value = '';
    renderDashboard();
  } catch (e) { toast(e.message, 'error'); }
  finally { if (btn) btn.dataset.loading = 'false'; }
}

/* ------------------------------------------------------------------ */
/* WebDAV browser                                                      */
/* ------------------------------------------------------------------ */
async function openWebDAVBrowser(accountId, onPick) {
  let current = '';
  const render = async () => {
    let data;
    try { data = await api(`/api/webdav/browse?account_id=${accountId}&path=${encodeURIComponent(current)}`); }
    catch (e) { toast(e.message, 'error'); return; }
    const body = `
      <div class="row" style="justify-content:space-between;margin-bottom:10px">
        <button class="btn btn-sm" data-wd-up ${current ? '' : 'disabled'}>${icon('arrowLeft')}上一级</button>
        <span class="small muted mono truncate">/${esc(current)}</span>
      </div>
      <div style="max-height:320px;overflow:auto">
        ${data.dirs.length ? data.dirs.map((d) => `<div class="file-row" style="cursor:pointer" data-wd-dir="${esc(d.path)}">
          <div class="file-row-icon" style="color:var(--amber)">${icon('folder')}</div>
          <div class="file-row-main"><div class="file-row-name">${esc(d.name)}</div><div class="file-row-path">目录</div></div>
          ${icon('chevronRight')}
        </div>`).join('') : ''}
        ${data.files.length ? data.files.map((f) => `<div class="file-row" style="cursor:pointer" data-wd-file="${esc(f.path)}" data-wd-size="${f.size}">
          <div class="file-row-icon">${icon('file')}</div>
          <div class="file-row-main"><div class="file-row-name">${esc(f.name)}</div><div class="file-row-path">${esc(f.path)}</div></div>
          <div class="file-row-size">${fmtBytes(f.size)}</div>
        </div>`).join('') : ''}
        ${!data.dirs.length && !data.files.length ? `<div class="empty" style="padding:26px"><div class="empty-desc">此目录为空</div></div>` : ''}
      </div>`;
    const modal = openModal({
      title: '浏览 WebDAV',
      sub: '选择文件，或进入目录后选择“使用此目录”。',
      body,
      foot: `<button class="btn btn-ghost" data-modal-close>取消</button><button class="btn btn-primary" id="wd-use">${icon('check')}使用此目录</button>`,
      onMount(root) {
        root.querySelectorAll('[data-wd-dir]').forEach((el) => el.addEventListener('click', () => { current = el.dataset.wdDir; closeModal(); render(); }));
        root.querySelectorAll('[data-wd-file]').forEach((el) => el.addEventListener('click', () => { onPick(el.dataset.wdFile); closeModal(); }));
        const up = root.querySelector('[data-wd-up]');
        if (up) up.addEventListener('click', () => { current = current.split('/').slice(0, -1).join('/'); closeModal(); render(); });
        root.querySelector('#wd-use').addEventListener('click', () => { if (current) onPick(current); else toast('请先进入一个目录', 'error'); closeModal(); });
      },
    });
  };
  render();
}

/* ------------------------------------------------------------------ */
/* task detail                                                         */
/* ------------------------------------------------------------------ */
async function openTaskDetail(taskId) {
  let task;
  try { task = await api(`/api/tasks/${encodeURIComponent(taskId)}`); }
  catch (e) { toast(e.message, 'error'); return; }
  const render = () => {
    const active = ['pending', 'resolving', 'transferring', 'downloading'].includes(task.status);
    const pct = Math.max(0, Math.min(100, Number(task.progress || 0)));
    const files = task.files || [];
    const body = `
      <div class="row" style="gap:8px;flex-wrap:wrap;margin-bottom:14px">
        ${providerBadge(task.provider)}<span class="badge ${statusClass(task.status)} badge-dot">${statusText(task.status)}</span>
        <span class="badge">${task.file_count || 0} 个文件</span><span class="badge">${fmtBytes(task.total_bytes)}</span>
        ${task.status === 'ready' ? `<span class="badge badge-amber">${countdown(task.expires_at)}清理</span>` : ''}
      </div>
      ${active ? `<div class="progress ${task.status === 'downloading' ? '' : 'indigo'}"><span style="width:${pct}%"></span></div>
        <div class="task-progress-meta"><span>${esc(task.message || statusText(task.status))}</span><span class="speed">${fmtSpeed(task.speed_bps)}</span></div>` : ''}
      ${task.status === 'failed' ? `<div class="notice" style="margin-top:12px">${icon('alert')}<div>${esc(task.error || '任务失败')}</div></div>` : ''}
      ${task.status === 'ready' ? `<div class="notice ok" style="margin-top:12px">${icon('checkCircle')}<div>文件已缓存在服务器。请在本站下载，链接在缓存到期前有效。</div></div>` : ''}
      <div class="divider"></div>
      <div class="row-between" style="margin-bottom:6px"><div class="section-title" style="font-size:13px">${icon('file')}文件列表</div>${task.status === 'ready' ? (files.length === 1 ? `<a class="btn btn-sm btn-primary" href="/api/files/${esc(files[0].id)}/download">${icon('download')}下载文件</a>` : `<a class="btn btn-sm btn-primary" href="/api/tasks/${esc(task.id)}/zip">${icon('archive')}打包下载</a>`) : ''}</div>
      <div style="max-height:340px;overflow:auto">${files.length ? files.map((f) => `
        <div class="file-row">
          <div class="file-row-icon">${icon('file')}</div>
          <div class="file-row-main"><div class="file-row-name">${esc(f.name)}</div><div class="file-row-path">${esc(f.relpath)}</div></div>
          <div class="file-row-size">${fmtBytes(f.size)}</div>
          ${task.status === 'ready' ? `<a class="btn btn-sm" href="/api/files/${esc(f.id)}/download">${icon('download')}</a>` : ''}
        </div>`).join('') : `<div class="empty" style="padding:24px"><div class="empty-desc">${active ? '正在解析文件列表…' : '没有文件'}</div></div>`}</div>`;
    const foot = `${task.status === 'ready' ? `<button class="btn btn-danger" data-act="task-delete" data-id="${esc(task.id)}">${icon('trash')}删除</button>` : ''}
      ${active ? `<button class="btn btn-danger" data-act="task-cancel" data-id="${esc(task.id)}">${icon('x')}取消任务</button>` : ''}
      <button class="btn" data-modal-close>关闭</button>`;
    openModal({
      title: task.title,
      sub: `任务 ${task.id} · ${fmtDate(task.created_at, true)}`,
      body, foot, wide: true,
      onMount(root) {
        root.querySelectorAll('[data-act="task-delete"]').forEach((b) => b.addEventListener('click', () => deleteTask(task.id)));
        root.querySelectorAll('[data-act="task-cancel"]').forEach((b) => b.addEventListener('click', () => cancelTask(task.id)));
      },
    });
  };
  render();
  if (['pending', 'resolving', 'transferring', 'downloading'].includes(task.status)) {
    state.modalTimer = setInterval(async () => {
      try {
        const latest = await api(`/api/tasks/${encodeURIComponent(taskId)}`);
        if (!state.closeModal) return;
        Object.assign(task, latest);
        if (!['pending', 'resolving', 'transferring', 'downloading'].includes(task.status)) {
          clearInterval(state.modalTimer); state.modalTimer = null;
        }
        render();
      } catch (e) { /* ignore */ }
    }, 3000);
  }
}

async function cancelTask(id) {
  try { await api(`/api/tasks/${id}/cancel`, { method: 'POST' }); toast('任务已取消', 'success'); closeModal(); renderFiles(); }
  catch (e) { toast(e.message, 'error'); }
}
async function deleteTask(id) {
  const ok = await confirmAction('删除任务', '删除后本地缓存文件会被清理，已使用的配额不会退回。确定删除？');
  if (!ok) return;
  try { await api(`/api/tasks/${id}`, { method: 'DELETE' }); toast('已删除', 'success'); closeModal(); router(); }
  catch (e) { toast(e.message, 'error'); }
}

function promptText(title, hint = '') {
  return new Promise((resolve) => {
    let done = false;
    openModal({
      title, body: `<div class="field"><label>${esc(hint || '说明')}</label>
        <textarea class="textarea" id="prompt-text" style="min-height:80px"></textarea></div>`,
      foot: `<button class="btn btn-ghost" data-modal-close id="prompt-cancel">取消</button>
             <button class="btn btn-primary" id="prompt-ok">确定</button>`,
      onMount(root) {
        const finish = (v) => { if (done) return; done = true; closeModal(); resolve(v); };
        root.querySelector('#prompt-ok').addEventListener('click', () => finish(root.querySelector('#prompt-text').value));
        root.querySelector('#prompt-cancel').addEventListener('click', () => finish(null));
      },
      onClose: () => { if (!done) { done = true; resolve(null); } },
    });
  });
}

function confirmAction(title, message, danger = true) {
  return new Promise((resolve) => {
    let done = false;
    const finish = (value) => { if (!done) { done = true; resolve(value); } };
    openModal({
      title, body: `<div class="small" style="line-height:1.7;color:var(--text-2)">${esc(message)}</div>`,
      foot: `<button class="btn btn-ghost" data-modal-close>取消</button><button class="btn ${danger ? 'btn-danger' : 'btn-primary'}" id="confirm-ok">确认</button>`,
      onClose() { finish(false); },
      onMount(root, close) {
        root.querySelector('#confirm-ok').addEventListener('click', () => { finish(true); close(); });
      },
    });
  });
}

/* ================================================================== */
/* admin                                                               */
/* ================================================================== */
function adminHead(eyebrow, title, desc, action = '') {
  return `<div class="page-head rise"><div><div class="eyebrow">${eyebrow}</div><h1 class="page-title">${title}</h1>${desc ? `<div class="page-desc">${desc}</div>` : ''}</div>${action ? `<div class="row">${action}</div>` : ''}</div>`;
}

async function renderAdminOverview() {
  if (!isAdmin()) { location.hash = '#/dashboard'; return; }
  const seq = ++state.renderSeq;
  $('#view').innerHTML = loadingView('管理概览');
  let data, accounts;
  try {
    [data, accounts] = await Promise.all([api('/api/admin/overview'), api('/api/admin/accounts')]);
  } catch (e) {
    $('#view').innerHTML = `<div class="card card-pad">${emptyState('alert', '加载失败', e.message)}</div>`; return;
  }
  if (seq !== state.renderSeq) return;
  const countBy = {};
  (data.tasks || []).forEach((t) => { countBy[t.status] = t; });
  const activeCount = ['pending', 'resolving', 'transferring', 'downloading'].reduce((n, s) => n + Number(countBy[s]?.n || 0), 0);
  $('#view').innerHTML = `
    ${adminHead('ADMIN', '管理概览', `运行状态、存储用量和最近任务。当前 ${data.users} 位用户，${data.accounts} 个网盘账号。`, `<button class="btn" data-act="admin-refresh">${icon('refresh')}刷新</button>`)}
    <div class="mobile-admin-links">
      <a class="card admin-link" href="#/users"><span class="admin-link-icon" style="color:var(--indigo)">${icon('users')}</span><span><b>用户与限额</b><small>配额 · 限速 · 并发</small></span></a>
      <a class="card admin-link" href="#/invites"><span class="admin-link-icon" style="color:var(--amber)">${icon('ticket')}</span><span><b>邀请码</b><small>生成 / 管理</small></span></a>
      <a class="card admin-link" href="#/accounts"><span class="admin-link-icon" style="color:var(--accent)">${icon('server')}</span><span><b>网盘账号</b><small>扫码 / Cookie</small></span></a>
      <a class="card admin-link" href="#/admin-tasks"><span class="admin-link-icon" style="color:var(--blue)">${icon('list')}</span><span><b>任务管理</b><small>重试 / 清理</small></span></a>
      <a class="card admin-link" href="#/admin-refunds"><span class="admin-link-icon" style="color:var(--amber)">${icon('wallet')}</span><span><b>退款 / 充值</b><small>审批退款 · 确认充值</small></span></a>
      <a class="card admin-link" href="#/admin-grants"><span class="admin-link-icon" style="color:var(--amber)">${icon('ticket')}</span><span><b>赠送券</b><small>容量 / 余额 / 高速</small></span></a>
      <a class="card admin-link" href="#/admin-daily"><span class="admin-link-icon" style="color:var(--accent)">${icon('gift')}</span><span><b>签到 / 抽奖</b><small>开关 · 奖励 · 奖项</small></span></a>
      <a class="card admin-link" href="#/admin-announcements"><span class="admin-link-icon" style="color:var(--blue)">${icon('bell')}</span><span><b>公告</b><small>登录弹窗 / 倒计时</small></span></a>
      <a class="card admin-link" href="#/admin-plans"><span class="admin-link-icon" style="color:var(--accent)">${icon('wallet')}</span><span><b>套餐管理</b><small>容量 / 限时 / 价格</small></span></a>
      <a class="card admin-link" href="#/admin-orders"><span class="admin-link-icon" style="color:var(--green)">${icon('list')}</span><span><b>订单审核</b><small>${data.pending_orders ? `${data.pending_orders} 笔待确认` : '确认到账 / 开通'}</small></span></a>
      <a class="card admin-link" href="#/admin-payments"><span class="admin-link-icon" style="color:var(--green)">${icon('creditCard')}</span><span><b>支付设置</b><small>套餐开关 / 支付宝 / 微信</small></span></a>
      <a class="card admin-link" href="#/admin-email"><span class="admin-link-icon" style="color:var(--blue)">${icon('mail')}</span><span><b>邮箱登录</b><small>SMTP / 后缀白名单</small></span></a>
      <a class="card admin-link" href="#/admin-limits"><span class="admin-link-icon" style="color:var(--rose)">${icon('shield')}</span><span><b>限流</b><small>同 IP 下载 / 提交</small></span></a>
      <a class="card admin-link" href="#/admin-storage"><span class="admin-link-icon" style="color:var(--indigo)">${icon('database')}</span><span><b>存储与默认</b><small>缓存 / 默认额度</small></span></a>
      <a class="card admin-link" href="#/settings"><span class="admin-link-icon" style="color:var(--text-2)">${icon('settings')}</span><span><b>站点设置</b><small>名称 / 公告 / 注册</small></span></a>
      <a class="card admin-link" href="#/logs"><span class="admin-link-icon" style="color:var(--muted)">${icon('log')}</span><span><b>日志</b><small>操作记录</small></span></a>
    </div>
    <div class="grid g4 rise rise-2">
      ${statCard('users', '用户', data.users, `${data.users_enabled} 个已启用`, 'rgba(129,140,248,.12)', 'var(--indigo)')}
      ${statCard('server', '网盘账号', data.accounts, `${data.accounts_ok} 个连接正常`, 'rgba(45,212,191,.10)', 'var(--accent)')}
      ${statCard('database', '本地缓存', fmtBytes(data.storage_used), `磁盘剩余 ${fmtBytes(data.storage_free)}`, 'rgba(96,165,250,.10)', 'var(--blue)')}
      ${statCard('chart', '今日流量', fmtBytes(data.today_bytes), `${activeCount} 个任务进行中`, 'rgba(251,191,36,.10)', 'var(--amber)')}
    </div>
    <div class="grid g2 mt16">
      <div class="card">
        <div class="card-head"><div class="section-title">${icon('chart')}近 14 天下载流量</div><span class="badge">${fmtBytes((data.series || []).reduce((n, x) => n + Number(x.bytes || 0), 0))}</span></div>
        <div class="card-body">${usageChart(data.series)}</div>
      </div>
      <div class="card">
        <div class="card-head"><div class="section-title">${icon('server')}网盘账号状态</div><a class="btn btn-ghost btn-sm" href="#/accounts">管理 ${icon('chevronRight')}</a></div>
        <div class="card-body" style="display:flex;flex-direction:column;gap:10px">
          ${(accounts || []).length ? accounts.map((a) => `<div class="row" style="justify-content:space-between">
            <div class="row" style="gap:10px;min-width:0"><div class="account-logo logo ${a.type}" style="width:30px;height:30px;border-radius:8px">${providerLogo(a.type)}</div>
              <div style="min-width:0"><div class="small" style="font-weight:600">${esc(a.name)}</div><div class="tiny muted">${a.type_label}${a.details?.nickname ? ` · ${esc(a.details.nickname)}` : ''}</div></div></div>
            <span class="status-line"><span class="status-dot ${a.status === 'ok' ? 'ok' : a.status === 'error' ? 'error' : 'unknown'}"></span>${a.status === 'ok' ? '正常' : a.status === 'error' ? '异常' : '未知'}</span>
          </div>`).join('') : `<div class="empty" style="padding:20px"><div class="empty-desc">还没有网盘账号</div></div>`}
        </div>
      </div>
    </div>
    <div class="section-head mt28"><div class="section-title">${icon('clock')}最近任务</div><a class="btn btn-ghost btn-sm" href="#/admin-tasks">全部任务 ${icon('chevronRight')}</a></div>
    <div class="card"><div class="table-wrap"><table class="table"><thead><tr><th>用户</th><th>任务</th><th>网盘</th><th>状态</th><th>大小</th><th>时间</th><th></th></tr></thead><tbody>
      ${(data.recent || []).map((t) => `<tr data-task-open="${esc(t.id)}" style="cursor:pointer">
        <td><div class="user-cell"><div class="avatar">${esc(initials(t.username))}</div><span>${esc(t.username || '-')}</span></div></td>
        <td><div class="truncate" style="max-width:260px">${esc(t.title)}</div></td>
        <td>${providerBadge(t.provider)}</td>
        <td><span class="badge ${statusClass(t.status)} badge-dot">${statusText(t.status)}</span></td>
        <td class="nowrap">${fmtBytes(t.total_bytes)}</td>
        <td class="nowrap muted">${timeAgo(t.created_at)}</td>
        <td class="th-right"><button class="btn btn-ghost btn-sm" data-task-open="${esc(t.id)}">查看</button></td>
      </tr>`).join('') || `<tr><td colspan="7">${emptyState('inbox', '暂无任务')}</td></tr>`}
    </tbody></table></div></div>
    <div class="section-head mt28"><div class="section-title">${icon('users')}用量排行</div></div>
    <div class="card card-pad">
      ${(data.top_users || []).length ? data.top_users.map((u, i) => `<div class="row" style="justify-content:space-between;padding:8px 0;border-bottom:1px solid var(--line)">
        <div class="row" style="gap:10px"><span class="mono muted" style="width:20px">${String(i + 1).padStart(2, '0')}</span><div class="avatar" style="width:28px;height:28px;font-size:11px">${esc(initials(u.username))}</div><span class="small">${esc(u.username)}</span></div>
        <span class="small mono">${fmtBytes(u.bytes)}</span></div>`).join('') : `<div class="empty" style="padding:20px"><div class="empty-desc">暂无用量数据</div></div>`}
    </div>`;
}

function statCard(iconName, label, value, note, tint, fg) {
  return `<div class="card stat-card" style="--tint:${tint};--tint-fg:${fg}">
    <div class="stat-top"><div class="stat-icon">${icon(iconName)}</div></div>
    <div class="stat-value">${value}</div><div class="stat-label">${label}</div><div class="stat-note">${note}</div></div>`;
}

async function renderAdminAccounts() {
  if (!isAdmin()) { location.hash = '#/dashboard'; return; }
  const seq = ++state.renderSeq;
  $('#view').innerHTML = loadingView('网盘账号');
  let accounts;
  try { accounts = await api('/api/admin/accounts'); } catch (e) {
    $('#view').innerHTML = `<div class="card card-pad">${emptyState('alert', '加载失败', e.message)}</div>`; return;
  }
  if (seq !== state.renderSeq) return;
  $('#view').innerHTML = `
    ${adminHead('STORAGE', '网盘账号', '管理员在这里接入夸克、百度网盘、123 云盘和 WebDAV。所有用户任务都复用这些账号，从服务器统一出口下载。', `<button class="btn btn-primary" data-act="account-add">${icon('plus')}添加账号</button>`)}
    ${accounts.length ? `<div class="grid g3">${accounts.map((a) => accountCard(a)).join('')}</div>` : `<div class="card">${emptyState('server', '还没有网盘账号', '添加一个夸克 / 百度 / 123 账号或 WebDAV 服务，用户才能提交任务。')}</div>`}
    <div class="notice info mt16">${icon('shield')}<div><b>安全提示：</b>Cookie 和飞牛联动登录态只在本机加密/只读使用，接口只返回昵称、容量等摘要。建议优先使用扫码或飞牛百度网盘联动；账号异常时重新扫码或打开百度网盘应用刷新登录。</div></div>`;
}

function accountCard(a) {
  const d = a.details || {};
  const total = Number(d.total || 0);
  const used = Number(d.used || 0);
  const pct = total ? Math.min(100, (used / total) * 100) : 0;
  return `<div class="card account-card card-hover">
    <div class="account-top">
      <div class="account-logo logo ${a.type}">${providerLogo(a.type)}</div>
      <div class="grow"><div class="account-name">${esc(a.name)}</div><div class="account-sub">${a.type_label}${d.nickname ? ` · ${esc(d.nickname)}` : ''}${d.vip ? ` · ${esc(d.vip)}` : ''}</div></div>
      <span class="status-line"><span class="status-dot ${a.status === 'ok' ? 'ok' : a.status === 'error' ? 'error' : 'unknown'}"></span>${a.status === 'ok' ? '正常' : a.status === 'error' ? '异常' : '未知'}</span>
    </div>
    ${a.status === 'error' && a.status_msg ? `<div class="notice" style="padding:8px 10px;font-size:10.5px">${icon('alert')}<div>${esc(a.status_msg)}</div></div>` : ''}
    ${total ? `<div class="account-cap"><div class="cap-row"><span>${fmtBytes(used)} 已用</span><span>${fmtBytes(total)}</span></div><div class="meter ${pct > 90 ? 'danger' : pct > 70 ? 'warn' : ''}"><span style="width:${pct}%"></span></div></div>` : `<div class="account-cap"><div class="cap-row"><span>${a.type === 'webdav' ? '自定义 WebDAV' : '容量信息不可用'}</span><span>${a.enabled ? '已启用' : '已停用'}</span></div></div>`}
    <div class="account-actions">
      <button class="btn btn-sm" data-account-test="${a.id}">${icon('wifi')}测试</button>
      <button class="btn btn-sm" data-account-edit="${a.id}">${icon('edit')}编辑</button>
      <button class="btn btn-sm btn-ghost" data-account-toggle="${a.id}" data-enabled="${a.enabled ? '1' : '0'}">${icon('power')}${a.enabled ? '停用' : '启用'}</button>
      <button class="btn btn-sm btn-danger" data-account-delete="${a.id}" style="margin-left:auto">${icon('trash')}</button>
    </div>
  </div>`;
}

function openAccountModal(account = null) {
  const isEdit = !!account;
  let type = account?.type || 'quark';
  let tab = 'scan';
  const body = `
    ${!isEdit ? `<div class="provider-select" id="acc-type-select">
      ${['quark', 'baidu', 'baidu_fnos', 'pan123', 'webdav'].map((p) => `<button class="provider-option ${p === type ? 'active' : ''}" data-acc-type="${p}">
        <span class="po-dot ${providerAccent(p)}">${icon(p === 'webdav' ? 'server' : p === 'baidu_fnos' ? 'link' : 'cloud')}</span>
        <span><b>${providerLabel(p)}</b><span>${p === 'webdav' ? '地址 + 账号密码' : p === 'baidu_fnos' ? 'Cookie + P2P 下载' : p === 'pan123' ? '账号 + 密码' : '扫码或 Cookie'}</span></span></button>`).join('')}
    </div>` : ''}
    <div class="field mt16"><label>显示名称</label><input class="input" id="acc-name" placeholder="例如 我的夸克会员" value="${esc(account?.name || '')}"></div>
    <div id="acc-config" class="mt16"></div>`;
  openModal({
    title: isEdit ? '编辑网盘账号' : '添加网盘账号',
    sub: isEdit ? '修改连接信息后会立即测试；Cookie 留空表示保持不变。' : '扫码登录更安全，也可以粘贴浏览器 Cookie。',
    body, wide: true,
    foot: `<button class="btn btn-ghost" data-modal-close>取消</button><button class="btn btn-primary" id="acc-save">${icon('check')}<span class="btn-label">${isEdit ? '保存' : '添加并测试'}</span></button>`,
    onMount(root) {
      const EASE_SPRING = 'cubic-bezier(0.34, 1.3, 0.64, 1)';
  const paint = () => {
        const box = root.querySelector('#acc-config');
        if (type === 'webdav') {
          const ed = account?.editable || {};
          box.innerHTML = `<div class="stack" style="gap:12px">
            <div class="field"><label>WebDAV 地址</label><input class="input" id="acc-url" placeholder="https://dav.example.com/dav" value="${esc(ed.url || '')}"></div>
            <div class="field-row"><div class="field"><label>用户名</label><input class="input" id="acc-username" value="${esc(ed.username || '')}"></div>
            <div class="field"><label>密码</label><input class="input" type="password" id="acc-password" placeholder="${ed.has_password ? '留空保持不变' : ''}"></div></div>
            <div class="field"><label>根目录 <span class="label-hint">（可选）</span></label><input class="input" id="acc-root" placeholder="/" value="${esc(ed.root || '')}"></div>
            <div class="hint">使用 HTTP Basic 认证。支持群晖、Alist / OpenList、坚果云等标准 WebDAV。</div>
          </div>`;
        } else if (type === 'pan123') {
          const ed = account?.editable || {};
          box.innerHTML = `<div class="stack" style="gap:12px">
            <div class="field"><label>123 云盘账号</label><input class="input" id="acc-pan123-user" placeholder="手机号或邮箱" value="${esc(ed.username || '')}"></div>
            <div class="field"><label>密码</label><input class="input" type="password" id="acc-pan123-pass" placeholder="${ed.has_password ? '留空保持不变' : ''}"></div>
            <div class="hint">账号仅用于获取分享下载直链。用户提交 123 分享链接后，由服务器直接下载，不会转存到你的 123 网盘。</div>
          </div>`;
        } else if (type === 'baidu_fnos') {
          const ed = account?.editable || {};
          box.innerHTML = `<div class="stack" style="gap:12px">
            <div class="notice info">${icon('link')}<div><b>使用飞牛官方百度网盘 App 的 P2P 下载。</b>需要填写飞牛 fnOS 登录 Cookie，不是百度网盘 Cookie。</div></div>
            <div class="field"><label>飞牛地址</label><input class="input" id="acc-fnos-url" value="${esc(ed.fnos_url || 'http://127.0.0.1:1000')}" placeholder="http://127.0.0.1:1000"></div>
            <div class="field"><label>fnOS Cookie</label><textarea class="textarea" id="acc-fnos-cookie" placeholder="${ed.has_cookie ? '已保存，留空保持不变' : '复制浏览器 Cookie，例如 ost=...'}">${isEdit ? '' : ''}</textarea>
              <div class="hint">登录飞牛系统网页时<b>勾选「保持登录」</b>，再打开「百度网盘」应用 → F12 → Application/存储 → Cookies → 复制 <code class="inline-code">ost</code> 的值，粘贴为 <code class="inline-code">ost=...</code>。<br>勾选「保持登录」的 Cookie 有效期约 24 小时；没勾选只能维持几小时。后台每 10 分钟会自动探活一次。</div>
            </div>
            <div class="field"><label>临时下载目录</label><input class="input" id="acc-fnos-dir" value="${esc(ed.fnos_download_dir || '/vol1/1000/下载/暂存/CloudShare')}" placeholder="/vol1/1000/下载/暂存/CloudShare">
              <div class="hint">官方百度网盘 App 会把文件下载到这里，CloudShare 再复制到任务缓存。必须是飞牛用户文件空间里的目录，默认 /vol1/1000/下载/暂存/CloudShare 由安装脚本自动创建并授权。</div>
            </div>
            <div class="notice">${icon('shield')}<div>只填写 fnOS Cookie，不要填百度账号密码。Cookie 失效后重新复制即可；建议使用临时账号或定期更换。</div></div>
          </div>`;
        } else {
          box.innerHTML = `<div class="auth-tabs" style="margin-bottom:14px">
            <button class="${tab === 'scan' ? 'active' : ''}" data-acc-tab="scan">${icon('qr')}扫码登录</button>
            <button class="${tab === 'cookie' ? 'active' : ''}" data-acc-tab="cookie">${icon('cookie')}粘贴 Cookie</button>
          </div>
          <div id="acc-tab-body">${tab === 'scan' ? `<div class="qr-wrap" id="qr-wrap">
            <div class="qr-box" id="qr-box"><div class="qr-overlay">点击下方按钮<br>获取登录二维码</div></div>
            <div class="qr-status" id="qr-status">${type === 'quark' ? '使用夸克 App 扫码' : '使用百度网盘 App 扫码'}</div>
            <button class="btn btn-primary btn-sm" id="qr-start">${icon('qr')}获取二维码</button>
          </div>` : `<div class="stack" style="gap:10px">
            <div class="field"><label>Cookie</label><textarea class="textarea" id="acc-cookie" placeholder="${type === 'quark' ? '__puus=...; __pus=...' : 'BDUSS=...; STOKEN=...; BAIDUID=...'}">${isEdit ? '' : ''}</textarea></div>
            <div class="qr-help">${type === 'quark' ? '在浏览器登录 pan.quark.cn，打开开发者工具 → Network → 任意请求 → 复制 Cookie 请求头。' : '在浏览器登录 pan.baidu.com，复制任意请求的 Cookie，至少需要 BDUSS、STOKEN、BAIDUID。'}</div>
          </div>`}</div>`;
          root.querySelectorAll('[data-acc-tab]').forEach((b) => b.addEventListener('click', () => { tab = b.dataset.accTab; paint(); }));
          const qrBtn = root.querySelector('#qr-start');
          if (qrBtn) qrBtn.addEventListener('click', () => startQr(type, root));
        }
      };
      root.querySelectorAll('[data-acc-type]').forEach((b) => b.addEventListener('click', () => {
        type = b.dataset.accType;
        root.querySelectorAll('[data-acc-type]').forEach((x) => x.classList.toggle('active', x === b));
        paint();
      }));
      paint();
      root.querySelector('#acc-save').addEventListener('click', () => saveAccount(type, account, root));
    },
  });
}

function startQr(type, root) {
  const box = root.querySelector('#qr-box');
  const status = root.querySelector('#qr-status');
  const btn = root.querySelector('#qr-start');
  btn.dataset.loading = 'true';
  api('/api/admin/accounts/qr/start', { method: 'POST', body: { type, name: (root.querySelector('#acc-name')?.value || '').trim() } }).then((data) => {
    state.qrSid = data.sid;
    if (type === 'quark') {
      box.innerHTML = '';
      new QRCode(box, { text: data.qr_url, width: 158, height: 158, correctLevel: QRCode.CorrectLevel.M });
      status.textContent = '打开夸克 App → 扫一扫';
    } else {
      box.innerHTML = `<img src="${data.image_url}?t=${Date.now()}" alt="百度登录二维码">`;
      status.textContent = '打开百度网盘 App → 扫一扫';
    }
    btn.style.display = 'none';
    if (state.qrTimer) clearInterval(state.qrTimer);
    state.qrTimer = setInterval(async () => {
      if (!state.qrSid || !document.body.contains(box)) { clearInterval(state.qrTimer); state.qrTimer = null; return; }
      try {
        const res = await api(`/api/admin/accounts/qr/${state.qrSid}`);
        if (res.status === 'ok') {
          clearInterval(state.qrTimer); state.qrTimer = null;
          toast('扫码登录成功，账号已添加', 'success');
          closeModal();
          await refreshMe();
          renderAdminAccounts();
        } else if (res.status === 'expired' || res.status === 'error') {
          clearInterval(state.qrTimer); state.qrTimer = null;
          status.textContent = res.status === 'error' ? (res.message || '登录失败，请重试') : '二维码已失效，请重新获取';
          btn.style.display = '';
        } else if (res.message) {
          status.textContent = res.message;
        }
      } catch (e) { /* keep polling */ }
    }, 2000);
  }).catch((e) => { toast(e.message, 'error'); }).finally(() => { btn.dataset.loading = 'false'; });
}

async function saveAccount(type, account, root) {
  const name = root.querySelector('#acc-name').value.trim();
  const body = { name };
  if (type === 'webdav') {
    body.url = root.querySelector('#acc-url').value.trim();
    body.username = root.querySelector('#acc-username').value;
    body.password = root.querySelector('#acc-password').value;
    body.root = root.querySelector('#acc-root').value;
    if (!body.url) { toast('请填写 WebDAV 地址', 'error'); return; }
    if (!account && !body.username) { toast('请填写 WebDAV 用户名', 'error'); return; }
  } else if (type === 'pan123') {
    body.username = root.querySelector('#acc-pan123-user')?.value.trim() || '';
    body.password = root.querySelector('#acc-pan123-pass')?.value || '';
    if (!body.username) { toast('请填写 123 云盘账号', 'error'); return; }
    if (!account && !body.password) { toast('请填写 123 云盘密码', 'error'); return; }
  } else if (type === 'baidu_fnos') {
    body.fnos_url = root.querySelector('#acc-fnos-url')?.value.trim() || 'http://127.0.0.1:1000';
    body.fnos_cookie = root.querySelector('#acc-fnos-cookie')?.value.trim() || '';
    body.fnos_download_dir = root.querySelector('#acc-fnos-dir')?.value.trim() || '/vol1/1000/下载/暂存/CloudShare';
    if (!account && !body.fnos_cookie) { toast('请填写飞牛 fnOS Cookie', 'error'); return; }
    if (!body.fnos_download_dir.startsWith('/')) { toast('临时下载目录必须是绝对路径', 'error'); return; }
  } else {
    const cookie = root.querySelector('#acc-cookie')?.value.trim() || '';
    if (!account && !cookie) { toast('请粘贴 Cookie 或使用扫码登录', 'error'); return; }
    if (cookie) body.cookie = cookie;
  }
  const btn = root.querySelector('#acc-save');
  btn.dataset.loading = 'true';
  try {
    if (account) await api(`/api/admin/accounts/${account.id}`, { method: 'PUT', body });
    else await api('/api/admin/accounts', { method: 'POST', body: { ...body, type } });
    toast('账号已保存', 'success');
    closeModal();
    await refreshMe();
    renderAdminAccounts();
  } catch (e) { toast(e.message, 'error'); }
  finally { btn.dataset.loading = 'false'; }
}

async function testAccount(id, btn) {
  btn.dataset.loading = 'true';
  try { await api(`/api/admin/accounts/${id}/test`, { method: 'POST' }); toast('连接正常', 'success'); renderAdminAccounts(); }
  catch (e) { toast(e.message, 'error'); renderAdminAccounts(); }
  finally { btn.dataset.loading = 'false'; }
}

async function toggleAccount(id, enabled, btn) {
  btn.dataset.loading = 'true';
  try { await api(`/api/admin/accounts/${id}`, { method: 'PUT', body: { enabled: !enabled } }); toast(enabled ? '已停用' : '已启用', 'success'); await refreshMe(); renderAdminAccounts(); }
  catch (e) { toast(e.message, 'error'); }
  finally { btn.dataset.loading = 'false'; }
}

async function deleteAccount(id) {
  const ok = await confirmAction('删除网盘账号', '删除后，使用该账号的任务将无法继续。历史任务记录会保留。确定删除？');
  if (!ok) return;
  try { await api(`/api/admin/accounts/${id}`, { method: 'DELETE' }); toast('已删除', 'success'); await refreshMe(); renderAdminAccounts(); }
  catch (e) { toast(e.message, 'error'); }
}

/* ------------------------------------------------------------------ */
/* admin users                                                         */
/* ------------------------------------------------------------------ */
async function renderAdminUsers() {
  if (!isAdmin()) { location.hash = '#/dashboard'; return; }
  const seq = ++state.renderSeq;
  $('#view').innerHTML = loadingView('用户');
  let users;
  try { users = await api('/api/admin/users'); } catch (e) {
    $('#view').innerHTML = `<div class="card card-pad">${emptyState('alert', '加载失败', e.message)}</div>`; return;
  }
  if (seq !== state.renderSeq) return;
  $('#view').innerHTML = `
    ${adminHead('MEMBERS', '用户与限额', '在每位用户右侧点「编辑」，可设置可用网盘、下载配额、限速、并发任务数和缓存天数。', `<button class="btn btn-primary" data-act="user-add">${icon('plus')}新建用户</button>`)}
    <div class="notice info" style="margin-bottom:14px">${icon('info')}<div><b>用户限速与配额：</b>点用户行末的铅笔图标（手机端为「设置限额」）。限速单位是 KB/s（0 为不限），配额支持每天 / 每月 / 长期，修改后立即生效。</div></div>
    <div class="card"><div class="table-wrap"><table class="table">
      <thead><tr><th>用户</th><th>权限</th><th>本期用量</th><th>限速 / 并发</th><th>余额</th><th>状态</th><th>注册时间</th><th class="th-right">操作</th></tr></thead>
      <tbody>${users.map((u) => `<tr>
        <td><div class="user-cell"><div class="avatar ${u.role === 'admin' ? 'indigo' : ''}">${esc(initials(u.username))}</div>
          <div><div style="font-weight:600">${esc(u.username)}${u.role === 'admin' ? ' <span class="badge badge-indigo" style="margin-left:4px">管理员</span>' : ''}</div><div class="tiny muted">${u.task_count} 个任务</div>
            <div class="mobile-user-action"><button class="btn btn-sm" data-user-message="${u.id}">${icon('mail')}私信</button><button class="btn btn-sm" data-user-balance="${u.id}">${icon('wallet')}赠余额</button><button class="btn btn-sm" data-user-grant="${u.id}">${icon('ticket')}赠券</button><button class="btn btn-sm btn-primary" data-user-edit="${u.id}">${icon('settings')}设置限额</button></div>
          </div></div></td>
        <td><div class="row" style="gap:4px;flex-wrap:wrap">${(u.allowed_providers || []).map((p) => providerBadge(p)).join('') || '<span class="muted tiny">无</span>'}</div></td>
        <td style="min-width:150px"><div class="row-between tiny"><span>${fmtBytes(u.usage.used_bytes)}</span><span class="muted">${u.usage.quota_bytes ? fmtBytes(u.usage.quota_bytes) : '不限'}</span></div>
          <div class="meter ${u.usage.percent > 90 ? 'danger' : u.usage.percent > 70 ? 'warn' : ''}" style="margin-top:5px"><span style="width:${Math.min(100, u.usage.percent || 0)}%"></span></div></td>
        <td class="nowrap small">${u.speed_kbps ? `${u.speed_kbps} KB/s` : '不限'} / ${u.max_tasks || '∞'}</td>
        <td class="nowrap mono">¥${((u.balance_cents || 0) / 100).toFixed(2)}</td>
        <td><span class="badge ${u.enabled ? 'badge-green' : 'badge-rose'} badge-dot">${u.enabled ? '正常' : '已禁用'}</span></td>
        <td class="nowrap muted small">${fmtDate(u.created_at)}</td>
        <td class="th-right"><div class="table-actions"><button class="btn btn-ghost btn-sm" data-user-message="${u.id}" title="发私信">${icon('mail')}</button><button class="btn btn-ghost btn-sm" data-user-balance="${u.id}" title="赠送余额">${icon('wallet')}</button><button class="btn btn-ghost btn-sm" data-user-grant="${u.id}" title="赠送券">${icon('ticket')}</button><button class="btn btn-ghost btn-sm" data-user-edit="${u.id}">${icon('edit')}</button><button class="btn btn-ghost btn-sm" data-user-delete="${u.id}">${icon('trash')}</button></div></td>
      </tr>`).join('')}</tbody></table></div></div>`;
}

function openUserModal(user = null) {
  const isEdit = !!user;
  const selected = new Set(user?.allowed_providers || ['quark', 'baidu', 'pan123', 'baidu_fnos', 'webdav']);
  const body = `
    <div class="field-row">
      <div class="field"><label>用户名</label><input class="input" id="u-username" value="${esc(user?.username || '')}" ${isEdit ? '' : 'placeholder="2-24 位中英文或数字"'}></div>
      <div class="field"><label>${isEdit ? '重置密码（留空不改）' : '密码'}</label><input class="input" type="password" id="u-password" autocomplete="new-password" ${isEdit ? '' : 'required'}></div>
    </div>
    <div class="field mt12"><label>网盘权限</label>
      <div class="row wrap" style="gap:6px">${['quark', 'baidu', 'baidu_fnos', 'pan123', 'webdav'].map((p) => `<label class="check"><input type="checkbox" data-provider="${p}" ${selected.has(p) ? 'checked' : ''}> ${providerLabel(p)}</label>`).join('')}</div>
    </div>
    <div class="field-row mt12">
      <div class="field"><label>容量 · 入库（GB，0 为不限）</label><input class="input" type="number" step="0.1" min="0" id="u-quota" value="${user ? (user.quota_bytes ? fmtGB(user.quota_bytes) : '0') : '20'}"><div class="hint">网盘 → 服务器 的转存量，落盘时扣。</div></div>
      <div class="field"><label>余额（元，正数增加 / 负数扣减）</label>
        <div class="row" style="gap:8px">
          <input class="input" type="number" step="0.01" id="u-balance" value="0" style="flex:1">
          <span class="badge" style="align-self:center">当前 ¥${user ? ((user.balance_cents || 0) / 100).toFixed(2) : '0.00'}</span>
        </div>
        <div class="hint">保存后会记一条「管理员调整」流水；留 0 表示不调整。</div></div>
      <div class="field"><label>下载容量 · 出库（GB，0 为不限）</label><input class="input" type="number" step="0.01" min="0" id="u-egress" value="${user ? (user.egress_bytes ? fmtGB(user.egress_bytes) : '0') : '0'}"><div class="hint">服务器 → 用户浏览器的传输量，按实际发送字节扣。</div></div>
      <div class="field"><label>周期天数（0 = 长期不重置）</label><input class="input" type="number" min="0" max="3650" id="u-period" value="${user ? (user.quota_days || 0) : 30}"><div class="hint">按天数循环，到期自动归零重新计算已用配额。</div></div>
    </div>
    <div class="field-row mt12">
      <div class="field"><label>限速（KB/s，0 不限）</label><input class="input" type="number" min="0" id="u-speed" value="${user?.speed_kbps || 0}"></div>
      <div class="field"><label>最大并发任务</label><input class="input" type="number" min="0" id="u-max" value="${user?.max_tasks ?? 2}"></div>
    </div>
    <div class="field-row mt12">
      <div class="field"><label>文件保留天数</label><input class="input" type="number" min="1" max="3650" id="u-retention" value="${user?.retention_days || 7}"></div>
      <div class="field"><label>角色</label><select class="select" id="u-role"><option value="user" ${user?.role !== 'admin' ? 'selected' : ''}>普通用户</option><option value="admin" ${user?.role === 'admin' ? 'selected' : ''}>管理员</option></select></div>
    </div>
    <div class="field mt12"><label>备注</label><input class="input" id="u-note" value="${esc(user?.note || '')}" placeholder="可选，例如「姑姑家」"></div>
    ${isEdit ? `<div class="switch-row mt12"><div><div class="sr-title">账号启用</div><div class="sr-desc">停用后该用户无法登录，进行中的任务会失败。</div></div><label class="switch"><input type="checkbox" id="u-enabled" ${user.enabled ? 'checked' : ''}></label></div>` : ''}`;
  openModal({
    title: isEdit ? '编辑用户' : '新建用户', sub: isEdit ? '修改后立即生效；密码留空不修改。' : '创建后用户可直接登录，无需邀请码。',
    body, wide: true,
    foot: `<button class="btn btn-ghost" data-modal-close>取消</button><button class="btn btn-primary" id="u-save">${icon('check')}保存</button>`,
    onMount(root) {
      root.querySelector('#u-save').addEventListener('click', async () => {
        const providers = $$('[data-provider]', root).filter((x) => x.checked).map((x) => x.dataset.provider);
        if (!providers.length) { toast('至少选择一个网盘权限', 'error'); return; }
        const payload = {
          username: root.querySelector('#u-username').value.trim(),
          allowed_providers: providers,
          quota_bytes: Math.round(Number(root.querySelector('#u-quota').value || 0) * (1024 ** 3)),
          egress_bytes: Math.round(Number(root.querySelector('#u-egress').value || 0) * (1024 ** 3)),
          quota_days: Number(root.querySelector('#u-period').value || 0),
          __balance: Number(root.querySelector('#u-balance')?.value || 0),
          speed_kbps: Number(root.querySelector('#u-speed').value || 0),
          max_tasks: Number(root.querySelector('#u-max').value || 0),
          retention_days: Number(root.querySelector('#u-retention').value || 7),
          role: root.querySelector('#u-role').value,
          note: root.querySelector('#u-note').value,
        };
        const password = root.querySelector('#u-password').value;
        if (password) payload.password = password;
        if (isEdit) payload.enabled = root.querySelector('#u-enabled').checked;
        const btn = root.querySelector('#u-save');
        btn.dataset.loading = 'true';
        const balanceDelta = Number(payload.__balance || 0);
        delete payload.__balance;
        try {
          if (isEdit) await api(`/api/admin/users/${user.id}`, { method: 'PUT', body: payload });
          else await api('/api/admin/users', { method: 'POST', body: payload });
          if (isEdit && balanceDelta) {
            await api(`/api/admin/users/${user.id}/balance`,
                      { method: 'POST', body: { amount: balanceDelta, note: '管理员调整' } });
          }
          toast('用户已保存', 'success'); closeModal(); renderAdminUsers();
        } catch (e) { toast(e.message, 'error'); }
        finally { btn.dataset.loading = 'false'; }
      });
    },
  });
}

async function deleteUser(id) {
  const ok = await confirmAction('删除用户', '删除后该用户无法登录。若存在历史任务，系统会改为禁用并保留记录。');
  if (!ok) return;
  try {
    const res = await api(`/api/admin/users/${id}`, { method: 'DELETE' });
    toast(res?.disabled ? res.message : '用户已删除', 'success');
    renderAdminUsers();
  } catch (e) { toast(e.message, 'error'); }
}

/* ------------------------------------------------------------------ */
/* admin invites                                                       */
/* ------------------------------------------------------------------ */
async function renderAdminInvites() {
  if (!isAdmin()) { location.hash = '#/dashboard'; return; }
  const seq = ++state.renderSeq;
  $('#view').innerHTML = loadingView('邀请码');
  let invites;
  try { invites = await api('/api/admin/invites'); } catch (e) {
    $('#view').innerHTML = `<div class="card card-pad">${emptyState('alert', '加载失败', e.message)}</div>`; return;
  }
  if (seq !== state.renderSeq) return;
  $('#view').innerHTML = `
    ${adminHead('INVITES', '邀请码', '把邀请码发给家人朋友，注册时会自动套用预设的配额与限速。', '')}
    <div class="card card-pad rise rise-2">
      <div class="section-title" style="margin-bottom:14px">${icon('plus')}生成邀请码</div>
      <div class="grid g3" style="gap:12px">
        <div class="field"><label>可使用次数</label><input class="input" type="number" min="1" max="9999" id="inv-uses" value="1"></div>
        <div class="field"><label>有效期（小时，0 长期）</label><input class="input" type="number" min="0" id="inv-hours" value="72"></div>
        <div class="field"><label>预设容量 · 入库（GB，0 不限）</label><input class="input" type="number" min="0" step="0.1" id="inv-quota" value="20"></div>
        <div class="field"><label>预设下载容量 · 出库（GB，0 不限）</label><input class="input" type="number" min="0" step="0.01" id="inv-egress" value="0"></div>
        <div class="field"><label>周期天数（0 = 长期）</label><input class="input" type="number" min="0" max="3650" id="inv-period" value="30"></div>
        <div class="field"><label>限速（KB/s，0 不限）</label><input class="input" type="number" min="0" id="inv-speed" value="0"></div>
        <div class="field"><label>最大并发</label><input class="input" type="number" min="0" id="inv-max" value="2"></div>
        <div class="field"><label>可用网盘</label>
          <div class="row wrap" style="gap:10px" id="inv-providers">
            ${['quark', 'baidu', 'baidu_fnos', 'pan123', 'webdav'].map((p) => `<label class="check"><input type="checkbox" value="${p}" checked> ${providerLabel(p)}</label>`).join('')}
          </div>
          <div class="hint">不勾选则使用「存储与默认」里的默认可用网盘。</div></div>
      </div>
      <button class="btn btn-primary mt16" data-act="invite-create">${icon('ticket')}生成邀请码</button>
    </div>
    <div class="section-head mt28"><div class="section-title">${icon('ticket')}已生成的邀请码</div></div>
    ${invites.length ? `<div class="grid g3">${invites.map((i) => `<div class="card card-pad">
      <div class="row-between"><div class="code-box" style="flex:1;border:0;background:rgba(148,163,184,.06);font-size:15px">${esc(i.code)}</div>
        <button class="copy-btn" data-copy="${esc(i.code)}" title="复制">${icon('copy')}</button></div>
      <div class="row-between mt12 tiny muted"><span>已用 ${i.used}/${i.max_uses}</span><span>${i.expires_at ? `${fmtDate(i.expires_at, true)} 到期` : '长期有效'}</span></div>
      <div class="row-between mt8"><span class="badge ${i.expired || i.used >= i.max_uses ? 'badge-rose' : 'badge-green'}">${i.expired ? '已过期' : i.used >= i.max_uses ? '已用完' : '可用'}</span>
        <button class="btn btn-ghost btn-sm" data-invite-delete="${esc(i.code)}">${icon('trash')}</button></div>
    </div>`).join('')}</div>` : `<div class="card">${emptyState('ticket', '还没有邀请码', '生成一个邀请码发给家人朋友吧。')}</div>`}`;
}

async function createInvite() {
  const body = {
    max_uses: Number($('#inv-uses').value || 1),
    expires_hours: Number($('#inv-hours').value || 0),
    quota_bytes: Math.round(Number($('#inv-quota').value || 0) * (1024 ** 3)),
    egress_bytes: Math.round(Number($('#inv-egress').value || 0) * (1024 ** 3)),
    quota_days: Number($('#inv-period').value || 0),
    allowed_providers: (() => {
      const box = document.getElementById('inv-providers');
      if (!box) return [];
      return Array.from(box.querySelectorAll('input[type=checkbox]')).filter((x) => x.checked).map((x) => x.value);
    })(),
    speed_kbps: Number($('#inv-speed').value || 0),
    max_tasks: Number($('#inv-max').value || 0),
  };
  try { const res = await api('/api/admin/invites', { method: 'POST', body }); toast(`邀请码已生成：${res.code}`, 'success'); renderAdminInvites(); }
  catch (e) { toast(e.message, 'error'); }
}

/* ------------------------------------------------------------------ */
/* admin tasks                                                         */
/* ------------------------------------------------------------------ */
async function renderAdminTasks() {
  if (!isAdmin()) { location.hash = '#/dashboard'; return; }
  const seq = ++state.renderSeq;
  $('#view').innerHTML = loadingView('任务');
  const statuses = [
    { key: '', label: '全部' }, { key: 'downloading', label: '下载中' }, { key: 'ready', label: '可下载' },
    { key: 'failed', label: '失败' }, { key: 'expired', label: '已过期' },
  ];
  let tasks;
  try { tasks = await api(`/api/admin/tasks?limit=200${state.adminTaskFilter ? `&status=${state.adminTaskFilter}` : ''}`); }
  catch (e) { $('#view').innerHTML = `<div class="card card-pad">${emptyState('alert', '加载失败', e.message)}</div>`; return; }
  if (seq !== state.renderSeq) return;
  $('#view').innerHTML = `
    ${adminHead('TASKS', '任务管理', '查看所有用户的任务；失败任务可重试，缓存会占用服务器空间。', `<button class="btn" data-act="admin-refresh">${icon('refresh')}刷新</button>`)}
    <div class="segmented" style="margin-bottom:16px">${statuses.map((s) => `<button data-admin-status="${s.key}" class="${state.adminTaskFilter === s.key ? 'active' : ''}">${s.label}</button>`).join('')}</div>
    <div class="card"><div class="table-wrap"><table class="table">
      <thead><tr><th>用户</th><th>任务</th><th>网盘</th><th>状态</th><th>大小</th><th>进度</th><th>时间</th><th class="th-right">操作</th></tr></thead>
      <tbody>${tasks.map((t) => `<tr data-task-open="${esc(t.id)}" style="cursor:pointer">
        <td><div class="user-cell"><div class="avatar">${esc(initials(t.username))}</div><span>${esc(t.username || '-')}</span></div></td>
        <td><div class="truncate" style="max-width:240px">${esc(t.title)}</div><div class="tiny muted">${t.file_count} 个文件</div></td>
        <td>${providerBadge(t.provider)}</td>
        <td><span class="badge ${statusClass(t.status)} badge-dot">${statusText(t.status)}</span>${t.error ? `<div class="tiny" style="color:var(--rose);max-width:180px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${esc(t.error)}">${esc(t.error)}</div>` : ''}</td>
        <td class="nowrap">${fmtBytes(t.total_bytes)}</td>
        <td style="min-width:100px"><div class="meter"><span style="width:${t.progress || 0}%"></span></div><div class="tiny muted" style="margin-top:3px">${t.progress || 0}%</div></td>
        <td class="nowrap muted">${timeAgo(t.created_at)}</td>
        <td class="th-right"><div class="table-actions">
          <button class="btn btn-ghost btn-sm" data-task-open="${esc(t.id)}" title="详情">${icon('eye')}</button>
          ${['failed', 'canceled', 'expired'].includes(t.status) ? `<button class="btn btn-ghost btn-sm" data-task-retry="${esc(t.id)}" title="重试">${icon('refresh')}</button>` : ''}
          <button class="btn btn-ghost btn-sm" data-task-admin-delete="${esc(t.id)}" title="删除">${icon('trash')}</button>
        </div></td>
      </tr>`).join('') || `<tr><td colspan="8">${emptyState('inbox', '没有任务')}</td></tr>`}</tbody></table></div></div>`;
}

/* ------------------------------------------------------------------ */
/* admin settings                                                      */
/* ------------------------------------------------------------------ */
function collectSettings(root = document) {
  const out = {};
  const groups = new Set();
  root.querySelectorAll('[data-list]').forEach((el) => groups.add(el.dataset.list));
  groups.forEach((name) => {
    out[name] = Array.from(root.querySelectorAll(`[data-list="${name}"]`))
      .filter((x) => x.checked).map((x) => x.value);
  });
  root.querySelectorAll('[data-set]').forEach((el) => {
    const kind = el.dataset.kind || 'text';
    let value;
    if (kind === 'check') value = el.checked;
    else if (kind === 'num') value = Number(el.value || 0);
    else if (kind === 'gb') value = Math.round(Number(el.value || 0) * (1024 ** 3));
    else if (kind === 'trim') value = el.value.trim();
    else value = el.value;
    out[el.dataset.set] = value;
  });
  return out;
}

async function saveSettingsPage(reload) {
  const body = collectSettings();
  try {
    const res = await api('/api/admin/settings', { method: 'PUT', body });
    toast(res.note || '设置已保存', 'success');
    if (state.site && body.site_name) {
      state.site.site_name = body.site_name;
      document.querySelectorAll('.brand-name, .mobile-brand > span').forEach((el) => { el.textContent = body.site_name; });
    }
    if (reload) reload();
  } catch (e) { toast(e.message, 'error'); }
}

/* ---------------- 站点（前端相关） ---------------- */
async function renderAdminSettings() {
  if (!isAdmin()) { location.hash = '#/dashboard'; return; }
  const seq = ++state.renderSeq;
  $('#view').innerHTML = loadingView('站点设置');
  let s;
  try { s = await api('/api/admin/settings'); } catch (e) {
    $('#view').innerHTML = `<div class="card card-pad">${emptyState('alert', '加载失败', e.message)}</div>`; return;
  }
  if (seq !== state.renderSeq) return;
  $('#view').innerHTML = `
    ${adminHead('SITE', '站点设置', '只包含网站与前端展示相关的设置；存储、套餐、邮箱、限流都在管理概览里单独进入。',
      `<button class="btn btn-primary" data-act="settings-save">${icon('check')}保存设置</button>`)}
    <div class="grid g2">
      <div class="card"><div class="card-head"><div class="section-title">${icon('globe')}站点</div></div><div class="card-body stack" style="gap:14px">
        <div class="field"><label>站点名称</label><input class="input" data-set="site_name" data-kind="trim" value="${esc(s.site_name)}"></div>
        <div class="field"><label>公告 <span class="label-hint">（显示在用户概览页）</span></label><textarea class="textarea" data-set="announcement" data-kind="trim" style="font-family:var(--font);min-height:74px">${esc(s.announcement || '')}</textarea></div>
        <div class="field"><label>注册模式</label><select class="select" data-set="register_mode">
          <option value="invite" ${s.register_mode === 'invite' ? 'selected' : ''}>仅邀请码注册</option>
          <option value="open" ${s.register_mode === 'open' ? 'selected' : ''}>开放注册</option>
          <option value="closed" ${s.register_mode === 'closed' ? 'selected' : ''}>关闭注册</option>
        </select><div class="hint">已有用户的登录不受影响。</div></div>
        <div class="switch-row"><div><div class="sr-title">允许用户删除任务</div><div class="sr-desc">关闭后用户只能取消，不能清理自己的缓存。</div></div><label class="switch"><input type="checkbox" data-set="allow_user_delete" data-kind="check" ${s.allow_user_delete ? 'checked' : ''}></label></div>
      </div></div>
      <div class="card"><div class="card-head"><div class="section-title">${icon('info')}关于</div></div><div class="card-body stack" style="gap:10px">
        <div class="kv"><span class="k">应用版本</span><span class="v mono">v${esc(s.version || '1.5.0')}</span></div>
        <div class="kv"><span class="k">数据目录</span><span class="v mono small">${esc(s.storage_effective)}</span></div>
        <div id="update-status" class="update-status"><span class="tiny muted">正在检查更新…</span></div>
        <div class="notice info">${icon('info')}<div>站点名称与公告会立即显示给所有用户；注册模式对已有账号无影响。</div></div>
      </div></div>
      ${legalEditorCard(s)}
    </div>`;
  refreshUpdateStatus();
}

/* ---------------- 存储与默认限额 ---------------- */
async function renderAdminStorage() {
  if (!isAdmin()) { location.hash = '#/dashboard'; return; }
  const seq = ++state.renderSeq;
  $('#view').innerHTML = loadingView('存储与默认限额');
  let s;
  try { s = await api('/api/admin/settings'); } catch (e) {
    $('#view').innerHTML = `<div class="card card-pad">${emptyState('alert', '加载失败', e.message)}</div>`; return;
  }
  if (seq !== state.renderSeq) return;
  $('#view').innerHTML = `
    ${adminHead('STORAGE', '存储与默认限额', '缓存目录、全站上限与新建用户的默认额度。',
      `<button class="btn btn-primary" data-act="settings-save">${icon('check')}保存设置</button>`)}
    <div class="grid g2">
      <div class="card"><div class="card-head"><div class="section-title">${icon('database')}存储</div></div><div class="card-body stack" style="gap:14px">
        <div class="field"><label>缓存目录</label><input class="input" data-set="storage_root" data-kind="trim" value="${esc(s.storage_root || '')}" placeholder="留空使用应用数据目录">
          <div class="hint">当前生效：<span class="mono">${esc(s.storage_effective)}</span><br>磁盘剩余：${fmtBytes(s.storage_free)}。必须是应用用户可写的绝对路径。</div></div>
        <div class="field"><label>最大缓存占用（GB，0 不限）</label><input class="input" type="number" min="0" step="1" data-set="max_storage_bytes" data-kind="gb" value="${s.max_storage_bytes ? fmtGB(s.max_storage_bytes) : 0}"><div class="hint">仅作提示，达到阈值后管理员可手动清理。</div></div>
        <div class="field"><label>单任务最大体积（GB，0 不限）</label><input class="input" type="number" min="0" step="1" data-set="max_task_bytes" data-kind="gb" value="${s.max_task_bytes ? fmtGB(s.max_task_bytes) : 0}"></div>
        <div class="notice info">${icon('info')}<div>缓存默认保留 7 天（按用户设置覆盖）。到期后后台自动清理，配额不会退回。</div></div>
      </div></div>
      <div class="card"><div class="card-head"><div class="section-title">${icon('users')}默认限额</div></div><div class="card-body stack" style="gap:14px">
        <div class="field-row"><div class="field"><label>默认容量 · 入库（GB）</label><input class="input" type="number" min="0" step="0.1" data-set="default_quota_bytes" data-kind="gb" value="${s.default_quota_bytes ? fmtGB(s.default_quota_bytes) : 0}"></div>
          <div class="field"><label>周期天数（0 = 长期）</label><input class="input" type="number" min="0" max="3650" data-set="default_quota_days" data-kind="num" value="${s.default_quota_days ?? 30}"></div></div>
        <div class="field"><label>默认下载容量 · 出库（GB，0 不限）</label><input class="input" type="number" min="0" step="0.01" data-set="default_egress_bytes" data-kind="gb" value="${s.default_egress_bytes ? fmtGB(s.default_egress_bytes) : 0}"><div class="hint">服务器 → 用户的传输额度，按周期归零。</div></div>
        <div class="field-row"><div class="field"><label>默认限速（KB/s）</label><input class="input" type="number" min="0" data-set="default_speed_kbps" data-kind="num" value="${s.default_speed_kbps || 0}"></div>
          <div class="field"><label>默认并发</label><input class="input" type="number" min="0" data-set="default_max_tasks" data-kind="num" value="${s.default_max_tasks || 2}"></div></div>
        <div class="field"><label>默认保留天数</label><input class="input" type="number" min="1" max="3650" data-set="default_retention_days" data-kind="num" value="${s.default_retention_days || 7}"></div>
        <div class="field"><label>默认可用网盘</label>
          <div class="row wrap" style="gap:10px">
            ${['quark', 'baidu', 'baidu_fnos', 'pan123', 'webdav'].map((p) => `<label class="check"><input type="checkbox" data-list="default_allowed_providers" value="${p}" ${((s.default_allowed_providers || []).includes(p)) ? 'checked' : ''}> ${providerLabel(p)}</label>`).join('')}
          </div>
          <div class="hint">新注册用户与邮箱登录新账号默认获得这些网盘权限；邀请码可在生成时单独指定。</div></div>
        <div class="field"><label>全站限速（KB/s，0 不限）</label><input class="input" type="number" min="0" data-set="global_speed_kbps" data-kind="num" value="${s.global_speed_kbps || 0}"><div class="hint">与用户限速取较小值。</div></div>
      </div></div>
      <div class="card"><div class="card-head"><div class="section-title">${icon('settings')}运行</div></div><div class="card-body stack" style="gap:14px">
        <div class="field"><label>同时下载任务数</label><input class="input" type="number" min="1" max="4" data-set="worker_concurrency" data-kind="num" value="${s.worker_concurrency || 2}"><div class="hint">修改后需在 fnOS 应用中心重启“云盘共享”。</div></div>
        <div class="switch-row"><div><div class="sr-title">自动更新</div><div class="sr-desc">后台检查更新，自动下载、校验并原地升级，完成后自动重启。</div></div><label class="switch"><input type="checkbox" data-set="auto_update" data-kind="check" ${s.auto_update !== false ? 'checked' : ''}></label></div>
        <div class="notice">${icon('alert')}<div>不要将缓存目录设置为系统目录或其他应用的私有目录。修改前请确认路径已存在且可写。</div></div>
      </div></div>
    </div>`;
}

/* ---------------- 套餐与支付 ---------------- */
async function renderAdminPayments() {
  if (!isAdmin()) { location.hash = '#/dashboard'; return; }
  const seq = ++state.renderSeq;
  $('#view').innerHTML = loadingView('支付设置');
  let s;
  try { s = await api('/api/admin/settings'); } catch (e) {
    $('#view').innerHTML = `<div class="card card-pad">${emptyState('alert', '加载失败', e.message)}</div>`; return;
  }
  if (seq !== state.renderSeq) return;
  $('#view').innerHTML = `
    ${adminHead('PAYMENTS', '支付设置', '套餐总开关与支付渠道凭据；套餐内容在「套餐管理」里维护。',
      `<div class="row"><a class="btn" href="#/admin-plans">${icon('wallet')}套餐管理</a><button class="btn btn-primary" data-act="settings-save">${icon('check')}保存</button></div>`)}
    <div class="grid g2">
      <div class="card"><div class="card-head"><div class="section-title">${icon('wallet')}套餐</div></div><div class="card-body stack" style="gap:14px">
        <div class="switch-row"><div><div class="sr-title">套餐功能总开关</div><div class="sr-desc">关闭后用户看不到套餐页，也不能下单；已购买的套餐继续有效。</div></div><label class="switch"><input type="checkbox" data-set="plans_enabled" data-kind="check" ${s.plans_enabled ? 'checked' : ''}></label></div>
        <div class="field"><label>对外域名（回调前缀，可选）</label><input class="input" data-set="pay_notify_base" data-kind="trim" value="${esc(s.pay_notify_base || '')}" placeholder="https://cloud.example.com">
          <div class="hint">支付宝/微信的异步通知必须能被公网访问；留空则使用访问域名。</div></div>
        <div class="notice info">${icon('info')}<div>在线支付需要真实商户资质；没有时用「手动支付」，管理员在订单里确认到账即可。</div></div>
      </div></div>
      <div class="card"><div class="card-head"><div class="section-title">${icon('user')}手动支付 / 收款码</div></div><div class="card-body stack" style="gap:14px">
        <div class="switch-row"><div><div class="sr-title">启用手动支付</div><div class="sr-desc">用户下单后看到收款码和订单号，转账后由管理员在「订单」里确认到账。</div></div><label class="switch"><input type="checkbox" data-set="pay_manual_enabled" data-kind="check" ${s.pay_manual_enabled !== false ? 'checked' : ''}></label></div>
        <div class="field"><label>付款说明</label><textarea class="textarea" data-set="pay_manual_note" style="min-height:70px">${esc(s.pay_manual_note || '')}</textarea></div>
        ${[['wechat', '微信收款码'], ['alipay', '支付宝收款码']].map(([kind, label]) => `<div class="field">
          <label>${label}</label>
          <div class="qr-manage">
            ${s['pay_qr_' + kind + '_set'] ? `<img class="qr-thumb" src="/api/pay-qr/${kind}?t=${Date.now()}" alt="${label}">` : `<div class="qr-thumb empty">${icon('creditCard')}<span>未上传</span></div>`}
            <div class="stack" style="gap:6px">
              <input type="file" accept="image/png,image/jpeg,image/webp" id="qr-file-${kind}" style="display:none">
              <button class="btn btn-sm" data-qr-upload="${kind}">${icon('plus')}${s['pay_qr_' + kind + '_set'] ? '更换' : '上传'}</button>
              ${s['pay_qr_' + kind + '_set'] ? `<button class="btn btn-sm btn-ghost" data-qr-delete="${kind}">${icon('trash')}删除</button>` : ''}
              <div class="hint">PNG/JPEG/WebP，≤ 3 MB</div>
            </div>
          </div>
        </div>`).join('')}
      </div></div>
      <div class="card"><div class="card-head"><div class="section-title">${icon('wallet')}支付宝</div></div><div class="card-body stack" style="gap:14px">
        <div class="switch-row"><div><div class="sr-title">启用支付宝</div><div class="sr-desc">RSA2 签名，异步通知验签。</div></div><label class="switch"><input type="checkbox" data-set="pay_alipay_enabled" data-kind="check" ${s.pay_alipay_enabled ? 'checked' : ''}></label></div>
        <div class="field-row"><div class="field"><label>AppID</label><input class="input" data-set="pay_alipay_app_id" data-kind="trim" value="${esc(s.pay_alipay_app_id || '')}" placeholder="2021000000000000"></div>
          <div class="field"><label>支付场景</label><select class="select" data-set="pay_alipay_mode"><option value="page" ${s.pay_alipay_mode === 'page' ? 'selected' : ''}>电脑网站</option><option value="wap" ${s.pay_alipay_mode === 'wap' ? 'selected' : ''}>手机网站</option></select></div></div>
        <div class="field"><label>应用私钥（PEM 或 base64）</label><textarea class="textarea mono small" data-set="pay_alipay_private_key" data-kind="trim" style="min-height:70px" placeholder="${s.pay_alipay_private_key_set ? '已配置，留空保持不变' : 'MIIEvQIBADANBgkq...'}"></textarea></div>
        <div class="field"><label>支付宝公钥</label><textarea class="textarea mono small" data-set="pay_alipay_public_key" data-kind="trim" style="min-height:70px" placeholder="${s.pay_alipay_public_key_set ? '已配置，留空保持不变' : 'MIIBIjANBgkq...'}"></textarea></div>
      </div></div>
      <div class="card"><div class="card-head"><div class="section-title">${icon('wallet')}微信支付</div></div><div class="card-body stack" style="gap:14px">
        <div class="switch-row"><div><div class="sr-title">启用微信支付</div><div class="sr-desc">v2 扫码（NATIVE），MD5 验签。</div></div><label class="switch"><input type="checkbox" data-set="pay_wxpay_enabled" data-kind="check" ${s.pay_wxpay_enabled ? 'checked' : ''}></label></div>
        <div class="field-row"><div class="field"><label>AppID</label><input class="input" data-set="pay_wxpay_app_id" data-kind="trim" value="${esc(s.pay_wxpay_app_id || '')}" placeholder="wx0000000000000000"></div>
          <div class="field"><label>商户号</label><input class="input" data-set="pay_wxpay_mch_id" data-kind="trim" value="${esc(s.pay_wxpay_mch_id || '')}" placeholder="1600000000"></div></div>
        <div class="field"><label>APIv2 密钥</label><input class="input" type="password" data-set="pay_wxpay_api_key" data-kind="trim" placeholder="${s.pay_wxpay_api_key_set ? '已配置，留空保持不变' : '32 位密钥'}"></div>
      </div></div>
    </div>`;
  ['wechat', 'alipay'].forEach((kind) => {
    const input = document.getElementById('qr-file-' + kind);
    if (!input) return;
    input.addEventListener('change', async () => {
      const file = input.files && input.files[0];
      if (!file) return;
      if (file.size > 3 * 1024 * 1024) { toast('图片不能超过 3 MB', 'error'); return; }
      const data = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result);
        reader.onerror = reject;
        reader.readAsDataURL(file);
      });
      try {
        await api('/api/admin/pay-qr', { method: 'POST', body: { kind, data } });
        toast('收款码已保存', 'success');
        renderAdminPayments();
      } catch (err) { toast(err.message, 'error'); }
      finally { input.value = ''; }
    });
  });
}

/* ---------------- 邮箱登录 ---------------- */
async function renderAdminEmail() {
  if (!isAdmin()) { location.hash = '#/dashboard'; return; }
  const seq = ++state.renderSeq;
  $('#view').innerHTML = loadingView('邮箱登录');
  let s;
  try { s = await api('/api/admin/settings'); } catch (e) {
    $('#view').innerHTML = `<div class="card card-pad">${emptyState('alert', '加载失败', e.message)}</div>`; return;
  }
  if (seq !== state.renderSeq) return;
  $('#view').innerHTML = `
    ${adminHead('EMAIL', '邮箱登录', 'SMTP 接入、邮箱后缀白名单与验证码策略。',
      `<button class="btn btn-primary" data-act="settings-save">${icon('check')}保存</button>`)}
    <div class="grid g2">
      <div class="card"><div class="card-head"><div class="section-title">${icon('mail')}SMTP</div></div><div class="card-body stack" style="gap:14px">
        <div class="switch-row"><div><div class="sr-title">开启邮箱验证码登录</div><div class="sr-desc">登录页会出现「邮箱验证」入口；未注册邮箱按注册模式自动建号。</div></div><label class="switch"><input type="checkbox" data-set="email_login_enabled" data-kind="check" ${s.email_login_enabled ? 'checked' : ''}></label></div>
        <div class="switch-row"><div><div class="sr-title">注册时必须验证邮箱</div><div class="sr-desc">开启后注册需填邮箱并输入验证码；关闭后邮箱选填、可不验证先注册，之后在账户页补验证。</div></div><label class="switch"><input type="checkbox" data-set="register_email_verify" data-kind="check" ${s.register_email_verify ? 'checked' : ''}></label></div>
        <div class="field-row"><div class="field"><label>SMTP 服务器</label><input class="input" data-set="smtp_host" data-kind="trim" value="${esc(s.smtp_host || '')}" placeholder="smtp.qq.com"></div>
          <div class="field"><label>端口</label><input class="input" type="number" data-set="smtp_port" data-kind="num" value="${s.smtp_port || 465}"></div></div>
        <div class="field-row"><div class="field"><label>加密方式</label><select class="select" data-set="smtp_security">
          ${[['ssl','SSL/TLS（465）'],['starttls','STARTTLS（587）'],['none','不加密（25）']].map(([v,l]) => `<option value="${v}" ${s.smtp_security === v ? 'selected' : ''}>${l}</option>`).join('')}
        </select></div>
          <div class="field"><label>发件人地址</label><input class="input" data-set="smtp_from" data-kind="trim" value="${esc(s.smtp_from || '')}" placeholder="notice@example.com"></div></div>
        <div class="field-row"><div class="field"><label>SMTP 用户名</label><input class="input" data-set="smtp_user" data-kind="trim" value="${esc(s.smtp_user || '')}" autocomplete="off" placeholder="notice@example.com"></div>
          <div class="field"><label>SMTP 密码 / 授权码</label><input class="input" type="password" data-set="smtp_password" data-kind="trim" placeholder="${s.smtp_password_set ? '已配置，留空保持不变' : '邮箱授权码'}"></div></div>
        <div class="field"><label>发件人显示名</label><input class="input" data-set="smtp_from_name" data-kind="trim" value="${esc(s.smtp_from_name || '云盘共享')}"></div>
        <div class="field"><label>发件测试</label>
          <div class="row" style="gap:8px"><input class="input" id="smtp-test-to" placeholder="收件邮箱" style="flex:1">
          <button class="btn" data-act="smtp-test">${icon('mail')}发送测试</button></div>
          <div class="hint" id="smtp-test-result"></div></div>
      </div></div>
      <div class="card"><div class="card-head"><div class="section-title">${icon('shield')}后缀白名单与策略</div></div><div class="card-body stack" style="gap:14px">
        <div class="switch-row"><div><div class="sr-title">使用默认邮箱后缀白名单</div><div class="sr-desc">内置 QQ、163、126、Gmail、Outlook、iCloud 等常用后缀。</div></div><label class="switch"><input type="checkbox" data-set="email_use_default_whitelist" data-kind="check" ${s.email_use_default_whitelist !== false ? 'checked' : ''}></label></div>
        <div class="field"><label>额外允许的邮箱后缀</label><textarea class="textarea" data-set="email_domain_whitelist" style="min-height:64px" placeholder="example.com&#10;@company.cn">${esc(s.email_domain_whitelist || '')}</textarea>
          <div class="hint">每行一个，可写 <code class="inline-code">example.com</code> 或 <code class="inline-code">@example.com</code>；关闭默认白名单且这里为空时允许任意后缀。</div></div>
        <div class="field-row"><div class="field"><label>验证码有效期（秒）</label><input class="input" type="number" min="60" data-set="email_code_ttl" data-kind="num" value="${s.email_code_ttl || 300}"></div>
          <div class="field"><label>同邮箱发送间隔（秒）</label><input class="input" type="number" min="30" data-set="email_send_interval" data-kind="num" value="${s.email_send_interval || 60}"></div></div>
        <div class="field"><label>同邮箱每小时最多发送</label><input class="input" type="number" min="0" data-set="email_hour_limit" data-kind="num" value="${s.email_hour_limit || 5}"><div class="hint">0 = 不限。</div></div>
        <div class="field-row"><div class="field"><label>验证邮箱奖励：转存容量（GB，0 = 不奖）</label><input class="input" type="number" min="0" step="0.1" data-set="email_verify_reward_bytes" data-kind="gb" value="${s.email_verify_reward_bytes ? (s.email_verify_reward_bytes / 1073741824).toFixed(2) : 0}"></div>
          <div class="field"><label>验证邮箱奖励：下载流量（GB，0 = 不奖）</label><input class="input" type="number" min="0" step="0.1" data-set="email_verify_reward_egress_bytes" data-kind="gb" value="${s.email_verify_reward_egress_bytes ? (s.email_verify_reward_egress_bytes / 1073741824).toFixed(2) : 0}"></div></div>
        <div class="hint" style="margin-top:-6px">用户首次主动验证邮箱后，自动发放对应券，需到「我的券」点击使用才生效。</div>
      </div></div>
    </div>`;
}

/* ---------------- 限流 ---------------- */
async function renderAdminLimits() {
  if (!isAdmin()) { location.hash = '#/dashboard'; return; }
  const seq = ++state.renderSeq;
  $('#view').innerHTML = loadingView('限流');
  let s;
  try { s = await api('/api/admin/settings'); } catch (e) {
    $('#view').innerHTML = `<div class="card card-pad">${emptyState('alert', '加载失败', e.message)}</div>`; return;
  }
  if (seq !== state.renderSeq) return;
  $('#view').innerHTML = `
    ${adminHead('LIMITS', '同公网 IP 限流', '按真实客户端公网 IP 统计下载、提交与验证码发送。',
      `<button class="btn btn-primary" data-act="settings-save">${icon('check')}保存</button>`)}
    <div class="grid g2">
      <div class="card"><div class="card-head"><div class="section-title">${icon('shield')}额度</div></div><div class="card-body stack" style="gap:14px">
        <div class="field-row"><div class="field"><label>每 IP 下载次数</label><input class="input" type="number" min="0" data-set="limit_ip_downloads" data-kind="num" value="${s.limit_ip_downloads || 0}"></div>
          <div class="field"><label>每 IP 提交任务</label><input class="input" type="number" min="0" data-set="limit_ip_submits" data-kind="num" value="${s.limit_ip_submits || 0}"></div></div>
        <div class="field-row"><div class="field"><label>每 IP 获取验证码</label><input class="input" type="number" min="0" data-set="limit_ip_emails" data-kind="num" value="${s.limit_ip_emails || 0}"></div>
          <div class="field"><label>统计窗口（分钟）</label><input class="input" type="number" min="1" data-set="limit_window_minutes" data-kind="num" value="${s.limit_window_minutes || 60}"></div></div>
        <div class="notice info">${icon('info')}<div>0 = 不限。提交只统计通过校验的请求，失败不会占用额度。</div></div>
      </div></div>
      <div class="card"><div class="card-head"><div class="section-title">${icon('globe')}客户端 IP</div></div><div class="card-body stack" style="gap:12px">
        <div class="tiny muted" style="line-height:1.8">直连时使用真实对端地址；对端为内网（反向代理/Lucky）时读取 <code class="inline-code">X-Forwarded-For</code> 的第一个公网地址。</div>
        <div class="notice">${icon('alert')}<div>如果代理没有透传 X-Forwarded-For，所有用户会被算成同一个代理 IP，容易出现整站被限。</div></div>
      </div></div>
    </div>`;
}

async function refreshUpdateStatus() {
  const box = $('#update-status');
  if (!box) return;
  try {
    const u = await api('/api/admin/update');
    if (u.installing) {
      box.innerHTML = `<span class="badge badge-accent">正在更新，完成后应用会自动重启…</span>`;
      return;
    }
    if (u.error) {
      box.innerHTML = `<span class="tiny muted">更新检查暂不可用：${esc(u.error)}</span>`;
      return;
    }
    if (u.update_available) {
      box.innerHTML = `<div class="row-between" style="gap:10px"><span><b>发现新版本 v${esc(u.latest_version)}</b><span class="tiny muted"> · ${u.auto_update ? '将自动更新' : '等待管理员操作'}</span></span>${u.auto_update ? '' : `<button class="btn btn-primary btn-sm" id="update-now">立即更新</button>`}</div>`;
      const btn = $('#update-now');
      if (btn) btn.addEventListener('click', async () => {
        btn.dataset.loading = 'true';
        try { await api('/api/admin/update/install', { method: 'POST' }); toast('更新已开始，应用即将重启', 'success'); box.innerHTML = `<span class="badge badge-accent">正在更新，完成后应用会自动重启…</span>`; }
        catch (e) { toast(e.message, 'error'); btn.dataset.loading = 'false'; }
      });
    } else {
      box.innerHTML = `<span class="tiny muted">已是最新版本${u.auto_update ? ' · 自动更新已开启' : ''}</span>`;
    }
  } catch (e) {
    box.innerHTML = `<span class="tiny muted">更新检查暂不可用</span>`;
  }
}

/* ------------------------------------------------------------------ */
/* admin logs                                                          */
/* ------------------------------------------------------------------ */
async function renderAdminLogs() {
  if (!isAdmin()) { location.hash = '#/dashboard'; return; }
  const seq = ++state.renderSeq;
  $('#view').innerHTML = loadingView('日志');
  let logs;
  try { logs = await api('/api/admin/logs?limit=300'); } catch (e) {
    $('#view').innerHTML = `<div class="card card-pad">${emptyState('alert', '加载失败', e.message)}</div>`; return;
  }
  if (seq !== state.renderSeq) return;
  const actionText = {
    'auth.login': '登录', 'auth.register': '注册', 'auth.password': '修改密码',
    'task.create': '创建任务', 'task.ready': '任务完成', 'task.failed': '任务失败',
    'task.cancel': '取消任务', 'task.delete': '删除任务', 'task.retry': '重试任务',
    'task.expired': '缓存过期', 'account.create': '添加网盘账号',
    'account.update': '更新网盘账号', 'account.delete': '删除网盘账号',
    'account.qr_login': '扫码登录', 'user.create': '创建用户', 'user.update': '更新用户',
    'user.delete': '删除用户', 'user.disable': '禁用用户', 'invite.create': '生成邀请码',
    'invite.delete': '删除邀请码', 'settings.update': '更新设置', 'maintenance.cleanup': '清理缓存',
    'setup': '初始化系统',
  };
  $('#view').innerHTML = `
    ${adminHead('AUDIT', '操作日志', '最近的登录、任务和管理操作，仅管理员可见。', `<button class="btn" data-act="admin-refresh">${icon('refresh')}刷新</button>`)}
    <div class="card card-pad"><div class="timeline">
      ${logs.length ? logs.map((l) => `<div class="timeline-item">
        <span class="timeline-dot ${l.level === 'error' ? 'error' : 'info'}"></span>
        <div class="timeline-main"><div class="timeline-action">${esc(actionText[l.action] || l.action)}${l.actor_name ? ` · ${esc(l.actor_name)}` : ''}</div>
          ${l.detail ? `<div class="timeline-detail">${esc(l.detail)}</div>` : ''}</div>
        <div class="timeline-time">${fmtDate(l.at, true)}</div>
      </div>`).join('') : emptyState('log', '暂无日志')}
    </div></div>`;
}

/* ================================================================== */
/* live polling / events / boot                                        */
/* ================================================================== */
function stopLive() {
  if (state.liveTimer) { clearInterval(state.liveTimer); state.liveTimer = null; }
}
function startLive() {
  stopLive();
  state.liveTimer = setInterval(async () => {
    if (document.hidden || document.querySelector('.modal-root.open')) return;
    if (state.route === 'dashboard') {
      try {
        const tasks = await api('/api/tasks?limit=8');
        const active = tasks.filter((t) => ['pending', 'resolving', 'transferring', 'downloading'].includes(t.status));
        const box = $('#live-tasks');
        if (box) box.innerHTML = active.length ? active.map((t) => taskRow(t)).join('') : emptyState('inbox', '当前没有进行中的任务', '粘贴一个分享链接，服务器会在后台自动转存并下载。');
      } catch (e) { /* ignore */ }
    } else if (state.route === 'files' && state.filesPainter) {
      try {
        state.filesTasks = await api('/api/tasks?limit=200');
        state.filesPainter();
      } catch (e) { /* ignore */ }
    }
  }, 5000);
}

async function logout() {
  try { await api('/api/auth/logout', { method: 'POST' }); } catch (e) { /* ignore */ }
  state.me = null; state.usage = null;
  stopLive();
  location.hash = '#/';
  renderAuth();
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    toast('已复制', 'success');
  } catch (e) {
    const ta = document.createElement('textarea');
    ta.value = text; document.body.appendChild(ta); ta.select();
    try { document.execCommand('copy'); toast('已复制', 'success'); } catch (err) { toast('复制失败，请手动选择', 'error'); }
    ta.remove();
  }
}

document.addEventListener('click', async (e) => {
  const actEl = e.target.closest('[data-act]');
  if (actEl) {
    const act = actEl.dataset.act;
    if (act === 'theme') { e.preventDefault(); toggleTheme(); return; }
    if (act === 'logout') { e.preventDefault(); logout(); return; }
    if (act === 'open-submit') { e.preventDefault(); openSubmitModal(); return; }
    if (act === 'quick-open') { e.preventDefault(); openQuickSubmitModal(); return; }
    if (act === 'quick-submit') { e.preventDefault(); quickSubmit(); return; }
    if (act === 'admin-refresh') { e.preventDefault(); router(); return; }
    if (act === 'account-add') { e.preventDefault(); openAccountModal(null); return; }
    if (act === 'user-add') { e.preventDefault(); openUserModal(null); return; }
    if (act === 'invite-create') { e.preventDefault(); createInvite(); return; }
    if (act === 'settings-save') { e.preventDefault(); saveSettingsPage(() => router()); return; }
  }
  const authTab = e.target.closest('[data-auth-tab]');
  if (authTab) { e.preventDefault(); renderAuth(authTab.dataset.authTab); return; }
  const smtpTest = e.target.closest('[data-act="smtp-test"]');
  if (smtpTest) {
    e.preventDefault();
    const box = $('#smtp-test-result');
    const to = ($('#smtp-test-to') || {}).value || '';
    if (!to.trim()) { if (box) box.textContent = '请先填写收件邮箱'; toast('请先填写收件邮箱', 'error'); return; }
    smtpTest.dataset.loading = 'true';
    if (box) box.textContent = '正在发送…';
    try {
      await saveSettingsPage();
      await api('/api/admin/email/test', { method: 'POST', body: { to: to.trim() } });
      if (box) box.textContent = '发送成功，请查收收件箱（含垃圾邮件）。';
      toast('测试邮件已发送', 'success');
    } catch (err) {
      if (box) box.textContent = '发送失败：' + err.message;
      toast(err.message, 'error');
    } finally { smtpTest.dataset.loading = 'false'; }
    return;
  }
  const legalSave = e.target.closest('[data-act="legal-save"]');
  if (legalSave) {
    e.preventDefault();
    const payload = {
      enabled: $('#s-legal-enabled').checked,
      terms_title: $('#s-legal-terms-title').value.trim(),
      terms_body: $('#s-legal-terms-body').value,
      privacy_title: $('#s-legal-privacy-title').value.trim(),
      privacy_body: $('#s-legal-privacy-body').value,
    };
    if (!payload.terms_body.trim() || !payload.privacy_body.trim()) { toast('协议与隐私政策正文不能为空', 'error'); return; }
    try {
      const res = await api('/api/admin/legal', { method: 'PUT', body: payload });
      toast(`已保存，当前版本 v${res.version}`, 'success');
      renderAdminSettings();
    } catch (err) { toast(err.message, 'error'); }
    return;
  }
  const legalPreview = e.target.closest('[data-act="legal-preview"]');
  if (legalPreview) {
    e.preventDefault();
    const docs = {
      version: (state.site && state.site.legal_version) || 1,
      terms: { title: $('#s-legal-terms-title').value.trim() || '用户协议', body: $('#s-legal-terms-body').value },
      privacy: { title: $('#s-legal-privacy-title').value.trim() || '隐私政策', body: $('#s-legal-privacy-body').value },
    };
    openModal({
      title: '协议预览', sub: '仅预览，不会记录同意',
      body: `<div class="legal-body" style="max-height:60vh;border:1px solid var(--line);border-radius:12px;padding:12px">${esc(docs.terms.body).replace(/\n/g, '<br>')}</div>`,
      foot: `<button class="btn btn-ghost" data-modal-close>关闭</button>`,
    });
    return;
  }
  const msgRead = e.target.closest('[data-msg-read]');
  if (msgRead) {
    try { await api(`/api/messages/${msgRead.dataset.msgRead}/read`, { method: 'POST' }); await refreshMe(); renderMessages(); }
    catch (err) { toast(err.message, 'error'); }
    return;
  }
  const giftClaim = e.target.closest('[data-gift-claim]');
  if (giftClaim) {
    giftClaim.dataset.loading = 'true';
    try {
      await api(`/api/grants/${giftClaim.dataset.giftClaim}/claim`, { method: 'POST' });
      toast('已领取，请点击「使用」生效', 'success');
      if (state.route === 'grants') renderMyGrants(); else renderMessages();
    } catch (err) { toast(err.message, 'error'); giftClaim.dataset.loading = 'false'; }
    return;
  }
  const giftUse = e.target.closest('[data-gift-use]');
  if (giftUse) {
    giftUse.dataset.loading = 'true';
    try {
      await api(`/api/grants/${giftUse.dataset.giftUse}/activate`, { method: 'POST' });
      toast('券已生效', 'success');
      await refreshMe();
      if (state.route === 'grants') renderMyGrants(); else renderMessages();
    } catch (err) { toast(err.message, 'error'); giftUse.dataset.loading = 'false'; }
    return;
  }
  const msgReadAll = e.target.closest('[data-act="messages-read-all"]');
  if (msgReadAll) {
    e.preventDefault();
    try { await api('/api/messages/read-all', { method: 'POST' }); await refreshMe(); renderMessages(); }
    catch (err) { toast(err.message, 'error'); }
    return;
  }
  const checkinDo = e.target.closest('[data-act="checkin-do"]');
  if (checkinDo) {
    e.preventDefault();
    checkinDo.dataset.loading = 'true';
    try {
      const r = await api('/api/checkin', { method: 'POST' });
      toast(`签到成功，奖励 ${r.reward_text}`, 'success');
      renderCheckin();
    } catch (e) { toast(e.message, 'error'); checkinDo.dataset.loading = 'false'; }
    return;
  }
  const prizeAdd = e.target.closest('[data-act="prize-add"]');
  if (prizeAdd) {
    e.preventDefault();
    state.lotteryPrizes = state.lotteryPrizes || [];
    state.lotteryPrizes.push({ id: -Date.now(), name: '谢谢参与', bytes: 0, egress_bytes: 0, weight: 10, enabled: true });
    paintPrizeRows();
    return;
  }
  const prizeDel = e.target.closest('[data-prize-del]');
  if (prizeDel) {
    state.lotteryPrizes = (state.lotteryPrizes || []).filter((p) => String(p.id) !== String(prizeDel.dataset.prizeDel));
    paintPrizeRows();
    return;
  }
  const prizesSave = e.target.closest('[data-act="prizes-save"]');
  if (prizesSave) {
    const prizes = (state.lotteryPrizes || []).map((p) => ({
      name: p.name, bytes: p.bytes, weight: p.weight, enabled: p.enabled, sort: p.sort,
    }));
    // 从输入框读取最新值
    const rows = Array.from(document.querySelectorAll('#prize-rows tr'));
    const next = rows.map((tr) => {
      const name = tr.querySelector('[data-pz="name"]');
      const bytes = tr.querySelector('[data-pz="bytes"]');
      const weight = tr.querySelector('[data-pz="weight"]');
      const egress = tr.querySelector('[data-pz="egress"]');
      return {
        name: name ? name.value.trim() || '奖项' : '奖项',
        bytes: bytes ? Math.round(Number(bytes.value || 0) * 1073741824) : 0,
        egress_bytes: egress ? Math.round(Number(egress.value || 0) * 1073741824) : 0,
        weight: weight ? Math.max(1, Number(weight.value || 1)) : 1,
        enabled: true, sort: 0,
      };
    });
    try {
      await api('/api/admin/lottery-prizes', { method: 'PUT', body: { prizes: next } });
      toast('奖项已保存', 'success');
      renderAdminDaily();
    } catch (e) { toast(e.message, 'error'); }
    return;
  }
  if (e.target.closest('[data-act="goto-admin"]')) {
    e.preventDefault();
    location.hash = '#/admin';
    return;
  }
  if (e.target.closest('[data-act="open-messages"]')) {
    e.preventDefault();
    location.hash = '#/messages';
    return;
  }
  if (e.target.closest('[data-act="ui-settings"]')) {
    e.preventDefault();
    openUiSettingsModal();
    return;
  }
  if (e.target.closest('[data-act="password-modal"]')) {
    e.preventDefault();
    openPasswordModal();
    return;
  }
  if (e.target.closest('[data-act="delete-account"]')) {
    e.preventDefault();
    openDeleteAccountModal();
    return;
  }
  const bindEmail = e.target.closest('[data-act="bind-email"]');
  if (bindEmail) {
    e.preventDefault();
    openBindEmailModal();
    return;
  }
  const verifyEmail = e.target.closest('[data-act="verify-email"]');
  if (verifyEmail) {
    e.preventDefault();
    openVerifyEmailModal();
    return;
  }
  const ticketNew = e.target.closest('[data-act="ticket-new"]');
  if (ticketNew) { e.preventDefault(); openTicketNewModal(); return; }
  const ticketFilter = e.target.closest('[data-ticket-filter]');
  if (ticketFilter) { e.preventDefault(); renderAdminTickets(ticketFilter.dataset.ticketFilter); return; }
  const ticketOpen = e.target.closest('[data-ticket-open]');
  if (ticketOpen) {
    e.preventDefault();
    const isAdminView = state.route === 'admin-tickets';
    openTicketDetail(ticketOpen.dataset.ticketOpen, isAdminView);
    return;
  }
  const annCenter = e.target.closest('[data-act="ann-center"]');
  if (annCenter) {
    e.preventDefault();
    openAnnouncementCenter();
    return;
  }
  const topupOpen = e.target.closest('[data-act="topup-open"]');
  if (topupOpen) {
    e.preventDefault();
    try { state.wallet = state.wallet || await api('/api/wallet'); } catch (err) { /* ignore */ }
    openTopupModal(); return;
  }
  const topupPay = e.target.closest('[data-topup-pay]');
  if (topupPay) {
    try {
      const o = await api(`/api/orders/${topupPay.dataset.topupPay}`);
      openManualPay(o);
    } catch (err) { toast(err.message, 'error'); }
    return;
  }
  const refundReq = e.target.closest('[data-refund-request]');
  if (refundReq) {
    const o = (state.myOrders || []).find((x) => x.order_no === refundReq.dataset.refundRequest);
    if (o) openRefundModal(o);
    return;
  }
  const refundApprove = e.target.closest('[data-refund-approve]');
  if (refundApprove) {
    const r = (state.adminRefunds || []).find((x) => String(x.id) === String(refundApprove.dataset.refundApprove));
     const who = r ? `${r.username || ''} 的订单 ${r.order_no}，退款合计 ¥${r.amount}${r.external_refund_cents > 0 && r.wallet_refund_cents > 0 ? `（转账 ¥${r.external_refund}，退余额 ¥${r.wallet_refund}）` : ''}` : '该订单';
    const how = r && r.refund_method === 'qr' ? '，审核通过后请线下转账，再确认已打款'
      : r && r.refund_method === 'original' ? '，审核通过后请在商户后台退款，再确认已打款'
      : '，将进入其余额';
    const ok = await confirmAction('同意退款', `${who}${how}，确定吗？`);
    if (!ok) return;
    try { const result = await api(`/api/admin/refunds/${refundApprove.dataset.refundApprove}/approve`, { method: 'POST', body: {} });
      toast(result.status === 'awaiting_payout' ? '审核已通过，待打款' : '退款已完成', 'success'); renderAdminRefunds(); }
    catch (err) { toast(err.message, 'error'); }
    return;
  }
  const refundConfirm = e.target.closest('[data-refund-confirm]');
  if (refundConfirm) {
    const r = (state.adminRefunds || []).find((x) => String(x.id) === refundConfirm.dataset.refundConfirm);
    const split = r?.wallet_refund_cents ? `仅需外部打款 ¥${r.external_refund}，确认后 ¥${r.wallet_refund} 会自动退至余额。` : '';
    if (!await confirmAction('确认已打款', `${split}核实外部退款成功后再确认，系统会收回本单权益。`)) return;
    try {
      await api(`/api/admin/refunds/${refundConfirm.dataset.refundConfirm}/confirm`, { method: 'POST', body: {} });
      toast('已确认退款完成', 'success'); renderAdminRefunds();
    } catch (err) { toast(err.message, 'error'); }
    return;
  }
  const refundQr = e.target.closest('[data-refund-qr]');
  if (refundQr) {
    e.preventDefault();
    openModal({
      title: '用户收款码', wide: false,
      body: `<div style="display:flex;justify-content:center;padding:8px"><img src="${refundQr.getAttribute('src')}" style="max-width:100%;max-height:70vh;border-radius:12px;background:#fff;padding:8px" alt="收款码"></div>`,
      foot: `<button class="btn btn-ghost" data-modal-close>关闭</button>`,
    });
    return;
  }
  const refundReject = e.target.closest('[data-refund-reject]');
  if (refundReject) {
    const reason = await promptText('拒绝退款', '可以填写拒绝原因（选填）');
    if (reason === null) return;
    try { await api(`/api/admin/refunds/${refundReject.dataset.refundReject}/reject`, { method: 'POST', body: { note: reason } });
      toast('已拒绝', 'success'); renderAdminRefunds(); }
    catch (err) { toast(err.message, 'error'); }
    return;
  }
  const topupPaid = e.target.closest('[data-topup-paid]');
  if (topupPaid) {
    const o = (state.adminTopups || []).find((x) => x.order_no === topupPaid.dataset.topupPaid);
    const who = o ? `${o.username || ''} 充值 ¥${((o.amount_cents || 0) / 100).toFixed(2)}` : '该笔充值';
    const ok = await confirmAction('确认充值到账', `${who}，确认到账并加入其余额？`);
    if (!ok) return;
    try { await api(`/api/admin/topups/${topupPaid.dataset.topupPaid}/paid`, { method: 'POST', body: {} });
      toast('已到账', 'success'); renderAdminRefunds(); }
    catch (err) { toast(err.message, 'error'); }
    return;
  }
  const topupCancel = e.target.closest('[data-topup-cancel]');
  if (topupCancel) {
    try { await api(`/api/admin/topups/${topupCancel.dataset.topupCancel}/cancel`, { method: 'POST', body: {} });
      toast('已关闭', 'success'); renderAdminRefunds(); }
    catch (err) { toast(err.message, 'error'); }
    return;
  }
  const orderPay = e.target.closest('[data-order-pay]');
  if (orderPay) {
    try {
      const o = await api(`/api/orders/${orderPay.dataset.orderPay}`);
      if (o.status === 'paid') { toast('该订单已支付', 'success'); renderMyOrders(); return; }
      openManualPay(o);
    } catch (err) { toast(err.message, 'error'); }
    return;
  }
  const orderCancel = e.target.closest('[data-order-cancel]');
  if (orderCancel) {
    const ok = await confirmAction('取消订单', '请仅在未转账时取消。取消后，本单抵扣的余额会自动退回。');
    if (!ok) return;
    try { await api(`/api/orders/${orderCancel.dataset.orderCancel}/cancel`, { method: 'POST' });
      toast('订单已取消', 'success'); await refreshMe(); renderMyOrders(); }
    catch (err) { toast(err.message, 'error'); }
    return;
  }
  const qrUpload = e.target.closest('[data-qr-upload]');
  if (qrUpload) {
    e.preventDefault();
    const input = $('#qr-file-' + qrUpload.dataset.qrUpload);
    if (input) input.click();
    return;
  }
  const qrDelete = e.target.closest('[data-qr-delete]');
  if (qrDelete) {
    const ok = await confirmAction('删除收款码', '删除后用户将看不到该收款码。');
    if (!ok) return;
    try { await api(`/api/admin/pay-qr/${qrDelete.dataset.qrDelete}`, { method: 'DELETE' }); toast('已删除', 'success'); renderAdminPayments(); }
    catch (err) { toast(err.message, 'error'); }
    return;
  }
  const grantAct = e.target.closest('[data-grant-activate]');
  if (grantAct) {
    grantAct.dataset.loading = 'true';
    try { await api(`/api/grants/${grantAct.dataset.grantActivate}/activate`, { method: 'POST' }); toast('券已启用', 'success'); await refreshMe(); renderMyGrants(); }
    catch (err) { toast(err.message, 'error'); grantAct.dataset.loading = 'false'; }
    return;
  }
  const grantDel = e.target.closest('[data-grant-del]');
  if (grantDel) {
    const ok = await confirmAction('删除券', '删除后用户将无法使用该券。');
    if (!ok) return;
    try { await api(`/api/admin/grants/${grantDel.dataset.grantDel}`, { method: 'DELETE' }); toast('已删除', 'success'); renderAdminGrants(); }
    catch (err) { toast(err.message, 'error'); }
    return;
  }
  const annAdd = e.target.closest('[data-act="ann-add"]');
  if (annAdd) { e.preventDefault(); openAnnouncementEditor(null); return; }
  const annEdit = e.target.closest('[data-ann-edit]');
  if (annEdit) {
    const item = (state.adminAnnouncements || []).find((x) => String(x.id) === String(annEdit.dataset.annEdit));
    if (item) openAnnouncementEditor(item);
    return;
  }
  const annDel = e.target.closest('[data-ann-del]');
  if (annDel) {
    const ok = await confirmAction('删除公告', '删除后用户将不再看到这条公告。');
    if (!ok) return;
    try { await api(`/api/admin/announcements/${annDel.dataset.annDel}`, { method: 'DELETE' }); toast('已删除', 'success'); renderAdminAnnouncements(); }
    catch (err) { toast(err.message, 'error'); }
    return;
  }
  const userMessage = e.target.closest('[data-user-message]');
  if (userMessage) {
    try {
      const users = await api('/api/admin/users');
      const u = users.find((x) => String(x.id) === String(userMessage.dataset.userMessage));
      if (u) openSendMessageModal(u);
    } catch (err) { toast(err.message, 'error'); }
    return;
  }
  const userBalance = e.target.closest('[data-user-balance]');
  if (userBalance) {
    try {
      const users = await api('/api/admin/users');
      const u = users.find((x) => String(x.id) === String(userBalance.dataset.userBalance));
      if (u) openGrantBalanceModal(u);
    } catch (err) { toast(err.message, 'error'); }
    return;
  }
  const grantBtn = e.target.closest('[data-user-grant]');
  if (grantBtn) {
    try { const users = await api('/api/admin/users'); const u = users.find((x) => String(x.id) === String(grantBtn.dataset.userGrant)); if (u) openGrantModal(u); }
    catch (err) { toast(err.message, 'error'); }
    return;
  }
  const buyPlan = e.target.closest('[data-buy-plan]');
  if (buyPlan) { e.preventDefault(); openBuyModal(buyPlan.dataset.buyPlan); return; }
  const planAdd = e.target.closest('[data-act="plan-add"]');
  if (planAdd) { e.preventDefault(); openPlanEditor(null); return; }
  const planEdit = e.target.closest('[data-plan-edit]');
  if (planEdit) {
    const p = (state.adminPlans || []).find((x) => String(x.id) === String(planEdit.dataset.planEdit));
    if (p) openPlanEditor(p);
    return;
  }
  const planDelete = e.target.closest('[data-plan-delete]');
  if (planDelete) {
    const ok = await confirmAction('删除套餐', '已购买的套餐不会退款，但会影响后续购买。确定删除？');
    if (!ok) return;
    try { await api(`/api/admin/plans/${planDelete.dataset.planDelete}`, { method: 'DELETE' }); toast('已删除', 'success'); renderAdminPlans(); }
    catch (err) { toast(err.message, 'error'); }
    return;
  }
  const planToggle = e.target.closest('[data-plan-toggle]');
  if (planToggle) {
    try { await api(`/api/admin/plans/${planToggle.dataset.planToggle}`, { method: 'PUT', body: { enabled: planToggle.checked } }); toast(planToggle.checked ? '已上架' : '已下架', 'success'); }
    catch (err) { planToggle.checked = !planToggle.checked; toast(err.message, 'error'); }
    return;
  }
  const orderPaid = e.target.closest('[data-order-paid]');
  if (orderPaid) {
    const order = (state.adminOrders || []).find((x) => x.order_no === orderPaid.dataset.orderPaid);
    if (!order) return;
    const ok = await confirmAction('确认到账', order.balance_applied_cents > 0
      ? `请核实实际收到差额 ¥${order.external_amount}，不要按订单总额收款。确认后开通套餐。`
      : '确认后将为该用户开通对应套餐。');
    if (!ok) return;
    try { await api(`/api/admin/orders/${order.order_no}/paid`, { method: 'POST',
      body: order.balance_applied_cents > 0 ? { external_amount_cents: order.external_amount_cents } : {} }); toast('已开通', 'success'); renderAdminOrders(); }
    catch (err) { toast(err.message, 'error'); }
    return;
  }
  const orderClose = e.target.closest('[data-order-close]');
  if (orderClose) {
    try { await api(`/api/admin/orders/${orderClose.dataset.orderClose}/close`, { method: 'POST' }); toast('已关闭', 'success'); renderAdminOrders(); }
    catch (err) { toast(err.message, 'error'); }
    return;
  }
  const taskCancel = e.target.closest('[data-task-cancel]');
  if (taskCancel) { e.preventDefault(); cancelTask(taskCancel.dataset.taskCancel); return; }
  const taskDelete = e.target.closest('[data-task-delete]');
  if (taskDelete) { e.preventDefault(); deleteTask(taskDelete.dataset.taskDelete); return; }
  const taskRetry = e.target.closest('[data-task-retry]');
  if (taskRetry) {
    try { await api(`/api/admin/tasks/${taskRetry.dataset.taskRetry}/retry`, { method: 'POST' }); toast('已重新排队', 'success'); renderAdminTasks(); }
    catch (err) { toast(err.message, 'error'); }
    return;
  }
  const taskAdminDelete = e.target.closest('[data-task-admin-delete]');
  if (taskAdminDelete) {
    const ok = await confirmAction('删除任务', '将清理本地缓存并删除任务记录。确定继续？');
    if (!ok) return;
    try { await api(`/api/admin/tasks/${taskAdminDelete.dataset.taskAdminDelete}`, { method: 'DELETE' }); toast('已删除', 'success'); renderAdminTasks(); }
    catch (err) { toast(err.message, 'error'); }
    return;
  }
  const taskOpen = e.target.closest('[data-task-open]');
  if (taskOpen) {
    const interactive = e.target.closest('a,button');
    if (interactive && !interactive.matches('[data-task-open]')) return;
    e.preventDefault(); openTaskDetail(taskOpen.dataset.taskOpen); return;
  }
  const accountEdit = e.target.closest('[data-account-edit]');
  if (accountEdit) {
    try { const accounts = await api('/api/admin/accounts'); const acc = accounts.find((a) => String(a.id) === accountEdit.dataset.accountEdit); if (acc) openAccountModal(acc); }
    catch (err) { toast(err.message, 'error'); }
    return;
  }
  const accountTest = e.target.closest('[data-account-test]');
  if (accountTest) { testAccount(accountTest.dataset.accountTest, accountTest); return; }
  const accountToggle = e.target.closest('[data-account-toggle]');
  if (accountToggle) { toggleAccount(accountToggle.dataset.accountToggle, accountToggle.dataset.enabled === '1', accountToggle); return; }
  const accountDelete = e.target.closest('[data-account-delete]');
  if (accountDelete) { deleteAccount(accountDelete.dataset.accountDelete); return; }
  const userEdit = e.target.closest('[data-user-edit]');
  if (userEdit) {
    try { const users = await api('/api/admin/users'); const u = users.find((x) => String(x.id) === userEdit.dataset.userEdit); if (u) openUserModal(u); }
    catch (err) { toast(err.message, 'error'); }
    return;
  }
  const userDelete = e.target.closest('[data-user-delete]');
  if (userDelete) { deleteUser(userDelete.dataset.userDelete); return; }
  const inviteDelete = e.target.closest('[data-invite-delete]');
  if (inviteDelete) {
    try { await api(`/api/admin/invites/${inviteDelete.dataset.inviteDelete}`, { method: 'DELETE' }); toast('邀请码已删除', 'success'); renderAdminInvites(); }
    catch (err) { toast(err.message, 'error'); }
    return;
  }
  const copyBtn = e.target.closest('[data-copy]');
  if (copyBtn) { copyText(copyBtn.dataset.copy); return; }
  const adminStatus = e.target.closest('[data-admin-status]');
  if (adminStatus) { state.adminTaskFilter = adminStatus.dataset.adminStatus; renderAdminTasks(); return; }
});

document.addEventListener('keydown', (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key === 'k') { e.preventDefault(); openSubmitModal(); }
  if (e.key === 'Enter' && e.target && e.target.id === 'quick-url') { e.preventDefault(); quickSubmit(); }
});

/* go */
boot();

/* ================================================================== */
/* plans & payments                                                    */
/* ================================================================== */
function planExpiryText(plan) {
  if (!plan || !plan.plan_id) return '未开通';
  if (plan.permanent) return '长期有效';
  const dt = new Date(plan.expires_at * 1000);
  return `${dt.toLocaleDateString('zh-CN')} 到期 · 剩 ${plan.days_left} 天`;
}


function usageBar(label, hint, used, quota, remaining, percent, extra) {
  const unlimited = !quota;
  const pct = unlimited ? 0 : Math.min(100, Number(percent || 0));
  const cls = unlimited ? '' : (pct > 90 ? 'danger' : pct > 70 ? 'warn' : '');
  const head = unlimited ? '不限' : `${fmtBytes(used)} / ${fmtBytes(quota)}`;
  const foot = unlimited
    ? '未限制'
    : `剩余 ${fmtBytes(remaining)} · 已用 ${pct > 0 && pct < 1 ? '<1' : Math.round(pct)}%${extra ? ` · ${extra}` : ''}`;
  return `<div class="usage-row">
    <div class="usage-row-head">
      <span class="usage-name">${label} <em>${hint}</em></span>
      <span class="usage-num">${head}</span>
    </div>
    <div class="meter ${cls}"><span style="width:${unlimited ? 0 : pct}%"></span></div>
    <div class="usage-foot">${unlimited && !extra ? foot : foot}${unlimited && extra ? ` · ${extra}` : ''}</div>
  </div>`;
}

function usageBars(u) {
  const src = [
    u.voucher_quota_bytes ? `券 ${fmtBytes(u.voucher_quota_bytes)}` : '',
    u.plan_quota_bytes ? `套餐 ${fmtBytes(u.plan_quota_bytes)}` : '',
  ].filter(Boolean).join(' + ');
  const extra = src ? `含 ${src}` : '';
  const esrc = [
    u.egress_plan_quota_bytes ? `套餐 ${fmtBytes(u.egress_plan_quota_bytes)}` : '',
    u.egress_voucher_bytes ? `券 ${fmtBytes(u.egress_voucher_bytes)}` : '',
  ].filter(Boolean).join(' + ');
  const eextra = esrc ? `含 ${esrc}` : '';
  return usageBar('转存流量', '网盘 → 服务器', u.used_bytes, u.quota_bytes, u.remaining_bytes, u.percent, extra)
    + usageBar('下载流量', '服务器 → 你的设备', u.egress_used_bytes || 0, u.egress_quota_bytes,
               u.egress_remaining_bytes, u.egress_percent, eextra);
}

function planBanner(plan, usage) {
  if (!plan || !plan.plan_id) return '';
  const split = usage && usage.plan_quota_bytes
    ? `套餐额度 ${esc(usage.plan_quota_text)}（已用 ${fmtBytes(usage.plan_used_bytes)}）`
    : '';
  const remain = usage && usage.quota_bytes ? `剩余 ${esc(usage.remaining_text)}` : '下载配额不限';
  return `<div class="card card-pad plan-banner">
    <div class="row-between wrap">
      <div>
        <div class="eyebrow">MY PLAN</div>
        <div class="plan-name">${esc(plan.name)}</div>
        <div class="tiny muted">${esc(planExpiryText(plan))}${split ? ` · ${split}` : ''}</div>
      </div>
      <div class="row" style="gap:8px">
        <span class="badge badge-accent">${icon('wallet')}${remain}</span>
        ${state.me && state.me.plans_enabled ? `<a class="btn btn-sm" href="#/orders">${icon('list')}我的订单 / 退款</a>` : ''}
      </div>
    </div>
  </div>`;
}

function groupPlansByCategory(plans) {
  const groups = [];
  const index = new Map();
  for (const p of plans) {
    const cat = (p.category || '').trim();
    if (!index.has(cat)) {
      index.set(cat, { category: cat, plans: [] });
      groups.push(index.get(cat));
    }
    index.get(cat).plans.push(p);
  }
  return groups;
}

function planSpecs(p) {
  const cycle = p.quota_days === -1 ? '' : p.quota_days
    ? (p.quota_days === 1 ? '天' : `${p.quota_days} 天`)
    : '';
  const rows = [];
  if (p.quota_bytes) {
    rows.push(['转存', cycle ? `${p.quota_label} / ${cycle}` : `${p.quota_label}（一次性）`]);
  } else {
    rows.push(['转存', '不限']);
  }
  const eCycle = p.egress_days === -1 ? '' : p.egress_days
    ? (p.egress_days === 1 ? '天' : `${p.egress_days} 天`) : '';
  rows.push(['下载', p.egress_bytes
    ? (eCycle ? `${fmtBytes(p.egress_bytes)} / ${eCycle}`
       : (p.egress_days === -1 ? `${fmtBytes(p.egress_bytes)}（一次性）` : fmtBytes(p.egress_bytes)))
    : '不限']);
  rows.push(['限速', p.speed_kbps ? p.speed_label : '不限速']);
  rows.push(['并发', p.max_tasks ? `${p.max_tasks} 个` : '不限']);
  rows.push(['保留', `${p.retention_days || 7} 天`]);
  rows.push(['网盘', (p.allowed_providers && p.allowed_providers.length)
    ? p.allowed_providers.map(providerShort).join(' / ') : '全部']);
  return rows;
}

function planSpecsHtml(p, compact) {
  const rows = planSpecs(p);
  const owner = p.allowed_providers && p.allowed_providers.length && !compact;
  return `<div class="plan-spec">${rows.map(([k, v]) => `<div class="spec-row"><span class="spec-k">${k}</span><span class="spec-v">${esc(v)}</span></div>`).join('')}</div>`;
}

function planFeatureList(p) {
  return (p.features || []).slice(0, 8);
}

async function renderPlans() {
  if (!state.me) { renderAuth(); return; }
  const seq = ++state.renderSeq;
  $('#view').innerHTML = loadingView('套餐');
  let d;
  try { d = await api('/api/plans'); } catch (e) {
    $('#view').innerHTML = `<div class="card card-pad">${emptyState('alert', '加载失败', e.message)}</div>`;
    return;
  }
  if (seq !== state.renderSeq) return;
  if (!d.enabled) {
    $('#view').innerHTML = `<div class="card card-pad">${emptyState('wallet', '本站暂未开放套餐', '管理员关闭了套餐功能。')}</div>`;
    return;
  }
  const plan = d.plan || {};
  const plans0 = d.plans || [];
  const balanceCents = d.balance_cents ?? (state.me.balance_cents || 0);
  $('#view').innerHTML = `
    <div class="page-head rise"><div><div class="eyebrow">PLANS</div><h1 class="page-title">套餐</h1>
      <div class="page-desc">套餐额度叠加在你原有配额上，先消耗原有额度再消耗套餐额度；限速与并发取更快/更多的一方；续费在当前到期时间上顺延。</div></div></div>
    <div class="card card-pad balance-banner rise rise-2">
      <div class="row-between" style="flex-wrap:wrap;gap:10px">
        <div><div class="tiny muted">我的余额</div>
          <div style="font-size:26px;font-weight:750;letter-spacing:-.02em">¥${esc((balanceCents / 100).toFixed(2))}</div>
          <div class="tiny muted">可用余额全额付款；余额不足时，扫码转账可选择抵扣余额后补差额。</div></div>
        <div class="row" style="gap:8px">
          <a class="btn btn-sm" href="#/wallet">${icon('list')}收支明细</a>
          <button class="btn btn-sm btn-primary" data-act="topup-open">${icon('plus')}充值</button>
        </div>
      </div>
    </div>
    ${plan.plan_id ? planBanner(plan, d.usage) : `<div class="notice info rise">${icon('info')}<div>你当前没有套餐，使用默认限额。购买套餐可提升配额与速度。</div></div>`}
    ${groupPlansByCategory(plans0).map((g) => `
      <div class="section-head mt16" style="margin-top:22px"><div class="section-title">${icon('tag')}${g.category ? esc(g.category) : '全部套餐'}</div><span class="tiny muted">${g.plans.length} 个</span></div>
      <div class="plan-grid">
        ${g.plans.map((p) => `<div class="card plan-card ${p.badge ? 'featured' : ''}">
          ${p.badge ? `<span class="plan-badge">${esc(p.badge)}</span>` : ''}
          <div class="plan-title">${esc(p.name)}</div>
          ${p.subtitle ? `<div class="tiny muted">${esc(p.subtitle)}</div>` : ''}
          <div class="plan-price">¥${esc(p.price)}<small> / ${p.duration_days ? p.duration_days + ' 天' : '长期'}</small></div>
          ${planSpecsHtml(p)}
          ${(p.features || []).length ? `<ul class="plan-features">${planFeatureList(p).map((f) => `<li>${icon('check')}<span>${esc(f)}</span></li>`).join('')}</ul>` : ''}
          <div class="plan-note">额度叠加在原有限额之上，不会覆盖</div>
          <button class="btn btn-primary" data-buy-plan="${p.id}">${icon('wallet')}立即购买</button>
        </div>`).join('')}
      </div>`).join('') || `<div class="card card-pad">${emptyState('wallet', '暂无在售套餐', '请联系管理员。')}</div>`}
    ${d.orders && d.orders.length ? `<div class="section-head mt28"><div class="section-title">${icon('list')}我的订单</div></div>
      <div class="card card-pad">${d.orders.map((o) => `<div class="order-row">
        <div><b>${esc(o.plan_name)}${o.quantity > 1 ? ` <span class="badge">×${o.quantity}</span>` : ''}</b><div class="tiny muted">${esc(o.order_no)} · ${new Date(o.created_at * 1000).toLocaleString('zh-CN')}</div></div>
        <div class="stack" style="gap:4px;align-items:flex-end"><div class="row" style="gap:10px"><span class="mono">¥${esc(o.amount)}</span>
        <span class="badge ${o.status === 'paid' ? 'badge-green' : ['closed', 'canceled', 'expired'].includes(o.status) ? 'badge-rose' : 'badge-amber'}">${esc(({paid:'已支付',refunded:'已退款',closed:'已关闭',canceled:'已取消',expired:'已过期'})[o.status] || (o.status === 'pending' ? '待支付' : o.status))}</span></div>${mixedOrderAmounts(o)}</div>
      </div>`).join('')}</div>` : ''}`;
  state.planCatalog = d;
}

function openBuyModal(planId) {
  const d = state.planCatalog || {};
  const plan = (d.plans || []).find((p) => String(p.id) === String(planId));
  if (!plan) return;
  const balanceCents = d.balance_cents ?? (state.me.balance_cents || 0);
  const unitCents = Math.round(Number(plan.price) * 100);
  const channels = (d.channels || []).filter((c) => ['manual', 'alipay', 'wxpay', 'balance'].includes(c));
  const choices = [...channels];
  if (channels.includes('manual') && balanceCents > 0) choices.push('manual_balance');
  const label = { manual: '扫码转账（付全款）', manual_balance: '余额抵扣 + 扫码补差额', alipay: '支付宝', wxpay: '微信支付', balance: '余额支付' };
  const money = (cents) => `¥${(cents / 100).toFixed(2)}`;
  const qtyMax = 99;
  const body = `<div class="stack" style="gap:14px">
    <div class="card card-pad" style="background:var(--panel-2)">
      <div class="row-between"><b>${esc(plan.name)}</b><span class="mono" id="buy-unit">¥${esc(plan.price)} / 份</span></div>
      <div class="tiny muted" style="margin-top:6px">${plan.duration_days ? plan.duration_days + ' 天有效期' : '长期有效'}${plan.plan_id ? ' · 续费顺延' : ''}${plan.quota_days === -1 ? ' · 一次性额度，多份叠加' : ''}</div>
    </div>
    <div class="field"><label>购买数量</label>
      <div class="row" style="gap:8px;align-items:center">
        <button class="btn btn-sm" type="button" id="qty-minus">−</button>
        <input class="input" id="buy-qty" type="number" min="1" max="${qtyMax}" step="1" value="1" style="max-width:110px;text-align:center">
        <button class="btn btn-sm" type="button" id="qty-plus">＋</button>
        <span class="tiny muted" id="buy-qty-hint" style="margin-left:6px"></span>
      </div>
      <div class="hint">多份会合并为一笔订单；时长类套餐按份数顺延，一次性额度类按份数叠加。</div>
    </div>
    <div class="card card-pad" style="background:var(--panel-2)">
      <div class="row-between"><span class="tiny muted">合计</span><b class="mono" id="buy-total" style="font-size:18px">¥${(unitCents / 100).toFixed(2)}</b></div>
      <div class="tiny muted" id="buy-days" style="margin-top:6px"></div>
    </div>
    <div class="field"><label>支付方式</label>
      <div class="stack" style="gap:8px" id="buy-channels">
        ${choices.map((c) => {
          const isBalance = c === 'balance';
          const disabled = isBalance && balanceCents < unitCents;
          return `<label class="pay-channel ${disabled ? 'disabled' : ''}"><input type="radio" name="paych" value="${c}" ${disabled ? 'disabled' : ''}><span>${icon('wallet')}${label[c]}<em data-ch="${c}"></em></span></label>`;
        }).join('')}
        ${channels.length ? '' : '<div class="tiny" style="color:var(--rose)">当前没有可用的支付方式，请联系管理员。</div>'}
      </div>
    </div>
    ${d.manual_note ? `<div class="notice info">${icon('info')}<div>${esc(d.manual_note)}</div></div>` : ''}
  </div>`;
  openModal({
    title: '购买套餐', sub: esc(plan.name), body,
    foot: `<button class="btn btn-ghost" data-modal-close>取消</button><button class="btn btn-primary" id="buy-go">${icon('check')}确认支付</button>`,
    onMount(root) {
      const qtyInput = root.querySelector('#buy-qty');
      const totalEl = root.querySelector('#buy-total');
      const daysEl = root.querySelector('#buy-days');
      const hintEl = root.querySelector('#buy-qty-hint');
      const goBtn = root.querySelector('#buy-go');
      const readQty = () => {
        let q = Math.round(Number(qtyInput.value || 1));
        if (!Number.isFinite(q) || q < 1) q = 1;
        if (q > qtyMax) q = qtyMax;
        return q;
      };
      const sync = () => {
        const q = readQty();
        qtyInput.value = String(q);
        const total = unitCents * q;
        totalEl.textContent = '¥' + (total / 100).toFixed(2);
        hintEl.textContent = q > 1 ? `共 ${q} 份` : '';
        const bits = [];
        if (plan.duration_days) bits.push(`有效期 ${plan.duration_days * q} 天`);
        if (plan.quota_days === -1) bits.push('一次性额度按份数叠加');
        daysEl.textContent = bits.join(' · ');
        // 余额渠道可用性/文案
        root.querySelectorAll('[data-ch]').forEach((el) => {
          const c = el.dataset.ch;
          if (c === 'manual_balance') {
            const box = el.closest('label');
            const radio = box.querySelector('input');
            const usable = balanceCents > 0 && balanceCents < total;
            box.style.display = usable ? '' : 'none';
            radio.disabled = !usable;
            if (!usable) radio.checked = false;
            el.textContent = usable ? `抵扣 ${money(balanceCents)}，还需转账 ${money(total - balanceCents)}` : '';
            return;
          }
          if (c !== 'balance') { el.textContent = ''; return; }
          const radio = el.closest('label').querySelector('input');
          const enough = balanceCents >= total;
          el.textContent = enough
            ? `余额 ¥${(balanceCents / 100).toFixed(2)}，抵扣后剩 ¥${((balanceCents - total) / 100).toFixed(2)}`
            : `余额 ¥${(balanceCents / 100).toFixed(2)}，还差 ¥${((total - balanceCents) / 100).toFixed(2)}`;
          el.closest('label').classList.toggle('disabled', !enough);
          radio.disabled = !enough;
          if (!enough && radio.checked) radio.checked = false;
        });
        // 默认选中第一个可用渠道
        const checked = root.querySelector('input[name=paych]:checked');
        if (!checked) {
          const first = Array.from(root.querySelectorAll('input[name=paych]')).find((r) => !r.disabled);
          if (first) first.checked = true;
        }
        const anyUsable = Array.from(root.querySelectorAll('input[name=paych]')).some((r) => !r.disabled);
        if (goBtn) goBtn.disabled = !anyUsable;
      };
      root.querySelector('#qty-minus').addEventListener('click', () => { qtyInput.value = String(Math.max(1, readQty() - 1)); sync(); });
      root.querySelector('#qty-plus').addEventListener('click', () => { qtyInput.value = String(Math.min(qtyMax, readQty() + 1)); sync(); });
      qtyInput.addEventListener('input', sync);
      qtyInput.addEventListener('blur', sync);
      sync();
      let submitting = false;
      goBtn?.addEventListener('click', async () => {
        if (submitting) return;
        const choice = root.querySelector('input[name=paych]:checked:not(:disabled)')?.value;
        if (!choice) { toast('请选择支付方式', 'error'); return; }
        const mixed = choice === 'manual_balance';
        const channel = mixed ? 'manual' : choice;
        const quantity = readQty();
        submitting = true;
        goBtn.dataset.loading = 'true';
        try {
          const order = await api('/api/orders', { method: 'POST', body: { plan_id: plan.id, channel, quantity,
            ...(mixed ? { balance_applied_cents: balanceCents } : {}) } });
          if (order.status === 'paid') {
            await refreshMe();
            toast('余额支付成功，套餐已开通', 'success');
            closeModal(); renderPlans();
            return;
          }
          if (order.pay_url) { window.open(order.pay_url, '_blank'); toast('已打开支付页面，支付完成后自动开通', 'success'); closeModal(); return; }
          if (order.code_url) { openPayQr(order); return; }
          if (mixed) await refreshMe();
          openManualPay(order);
        } catch (e) { toast(e.message, 'error'); }
        finally { submitting = false; if (goBtn) goBtn.dataset.loading = 'false'; }
      });
    },
  });
}

function openManualPay(order) {
  const qrs = order.qrs || [];
  const mixed = order.balance_applied_cents > 0;
  openModal({
    title: '扫码付款', sub: `订单 ${order.order_no}`,
    body: `<div class="stack" style="gap:14px">
      <div class="row-between"><span>套餐</span><b>${esc(order.plan_name)}</b></div>
      ${mixed ? `<div class="row-between"><span>订单总额</span><b class="mono">¥${esc(order.amount)}</b></div>
      <div class="row-between"><span>已抵扣余额</span><b class="mono">¥${esc(order.balance_applied)}</b></div>` : ''}
      <div class="row-between"><span>${mixed ? '请只转账差额' : '应转账金额'}</span><b class="mono" style="font-size:18px">¥${esc(order.external_amount ?? order.amount)}</b></div>
      ${mixed ? `<div class="hint">请在 ${new Date(order.expires_at * 1000).toLocaleString('zh-CN')} 前联系管理员确认到账。未付款可取消订单，抵扣余额会退回；已转账请勿取消，超时请联系管理员核对。</div>` : ''}
      <div class="field"><label>订单号</label>
        <div class="row" style="gap:8px"><input class="input mono" readonly value="${esc(order.order_no)}" id="pay-order-no" style="flex:1">
        <button class="btn" data-copy="${esc(order.order_no)}">复制</button></div>
        <div class="hint">付款时把订单号写在备注里，或截图发给管理员。</div></div>
      ${qrs.length ? `<div class="pay-qr-grid">${qrs.map((q) => `<div class="pay-qr-box">
          <img src="${esc(q.url)}" alt="${esc(q.label)}">
          <div class="tiny muted">${esc(q.label)}</div></div>`).join('')}</div>` : ''}
      <div class="notice info">${icon('info')}<div>${esc(order.message || '扫码付款后联系管理员确认。')}</div></div>
      <div class="tiny muted">管理员确认到账后套餐自动开通；可稍后在「套餐」页刷新查看。</div>
    </div>`,
    foot: `<button class="btn btn-ghost" data-modal-close>稍后付款</button><a class="btn btn-primary" href="#/plans">刷新套餐</a>`,
    onClose() {
      refreshMe().then(() => {
        if (state.route === 'plans') renderPlans();
        else if (state.route === 'orders') renderMyOrders();
      }).catch(() => {});
    },
  });
}

function openPayQr(order) {
  openModal({
    title: '微信扫码支付', sub: `订单 ${order.order_no} · ¥${order.amount}`,
    body: `<div class="stack" style="gap:14px;align-items:center">
      <div id="pay-qr" class="pay-qr"></div>
      <div class="tiny muted">请使用微信扫一扫完成支付，支付成功后自动开通。</div>
      <div class="badge badge-amber" id="pay-state">等待支付…</div>
    </div>`,
    foot: `<button class="btn btn-ghost" data-modal-close>稍后支付</button>`,
    onMount(root) {
      if (window.QRCode) new QRCode(root.querySelector('#pay-qr'), { text: order.code_url, width: 190, height: 190, correctLevel: QRCode.CorrectLevel.M });
      const timer = setInterval(async () => {
        try {
          const o = await api(`/api/orders/${order.order_no}`);
          if (o.status === 'paid') {
            clearInterval(timer);
            const st = root.querySelector('#pay-state');
            if (st) { st.className = 'badge badge-green'; st.textContent = '支付成功，套餐已开通'; }
            toast('支付成功，套餐已开通', 'success');
            await refreshMe(); setTimeout(() => { closeModal(); renderPlans(); }, 1200);
          }
        } catch (e) { /* keep polling */ }
      }, 3000);
      state.payTimer = timer;
    },
    onClose() { if (state.payTimer) { clearInterval(state.payTimer); state.payTimer = null; } },
  });
}

/* ---------------- admin: plans ---------------- */
async function renderAdminPlans() {
  if (!isAdmin()) { location.hash = '#/dashboard'; return; }
  const seq = ++state.renderSeq;
  $('#view').innerHTML = loadingView('套餐管理');
  let list, settings;
  try { [list, settings] = await Promise.all([api('/api/admin/plans'), api('/api/admin/settings')]); }
  catch (e) { $('#view').innerHTML = `<div class="card card-pad">${emptyState('alert', '加载失败', e.message)}</div>`; return; }
  if (seq !== state.renderSeq) return;
  $('#view').innerHTML = `
    ${adminHead('PLANS', '套餐管理', '套餐决定用户购买后获得的配额、速度、并发与可用网盘；关闭「套餐」总开关后用户看不到套餐页。',
      `<button class="btn btn-primary" data-act="plan-add">${icon('plus')}新建套餐</button>`)}
    ${settings.plans_enabled ? '' : `<div class="notice" style="border-color:rgba(251,191,36,.3);color:var(--amber)">${icon('alert')}<div>套餐功能当前已关闭，用户看不到套餐页。请在「支付设置」页开启「套餐功能总开关」。</div></div>`}
    ${groupPlansByCategory(list).map((g) => `
      <div class="section-head mt16" style="margin-top:22px"><div class="section-title">${icon('tag')}${g.category ? esc(g.category) : '未分类'}</div><span class="tiny muted">${g.plans.length} 个</span></div>
      <div class="grid g3">
        ${g.plans.map((p) => `<div class="card plan-card ${p.enabled ? '' : 'disabled'}">
          <div class="row-between"><div class="row" style="gap:7px;align-items:center;min-width:0">
            <div class="plan-title">${esc(p.name)}</div>
            ${p.badge ? `<span class="plan-badge-inline">${esc(p.badge)}</span>` : ''}
          </div>
            <label class="switch" style="flex:none;margin-left:8px"><input type="checkbox" data-plan-toggle="${p.id}" ${p.enabled ? 'checked' : ''}></label></div>
          ${p.subtitle ? `<div class="tiny muted">${esc(p.subtitle)}</div>` : ''}
          <div class="plan-price">¥${esc(p.price)}<small> / ${p.duration_days ? p.duration_days + ' 天' : '长期'}</small></div>
          ${planSpecsHtml(p, true)}
          <div class="row" style="gap:8px">
            <button class="btn btn-sm" data-plan-edit="${p.id}">${icon('edit')}编辑</button>
            <button class="btn btn-sm btn-danger" data-plan-delete="${p.id}" style="margin-left:auto">${icon('trash')}</button>
          </div>
        </div>`).join('')}
      </div>`).join('') || `<div class="card card-pad">${emptyState('wallet', '还没有套餐', '新建一个套餐后，用户就能在套餐页购买。')}</div>`}`;
  state.adminPlans = list;
}

function openPlanEditor(plan) {
  const p = plan || { name: '', subtitle: '', price: '0.00', duration_days: 30, quota_bytes: 0,
    speed_kbps: 0, max_tasks: 0, retention_days: 7, allowed_providers: [], features: [],
    badge: '', category: '', enabled: true, sort: 0 };
  const categories = Array.from(new Set(((state.adminPlans || []).map((x) => x.category || '').filter(Boolean))));
  const provs = ['quark', 'baidu', 'pan123', 'baidu_fnos', 'webdav'];
  const selected = new Set(p.allowed_providers || []);
  const body = `<div class="stack" style="gap:14px">
    <div class="field-row"><div class="field"><label>名称</label><input class="input" id="p-name" value="${esc(p.name)}" placeholder="例如 月度会员"></div>
      <div class="field"><label>角标（可选）</label><input class="input" id="p-badge" value="${esc(p.badge)}" placeholder="推荐"></div></div>
    <div class="field"><label>分类（可自定义）</label>
      <input class="input" id="p-category" list="plan-category-list" value="${esc(p.category)}" placeholder="例如 百度网盘 / 夸克网盘 / 特惠">
      <datalist id="plan-category-list">${categories.map((c) => `<option value="${esc(c)}"></option>`).join('')}</datalist>
      <div class="hint">套餐会按分类分组展示；留空则为「未分类」。</div></div>
    <div class="field"><label>副标题</label><input class="input" id="p-subtitle" value="${esc(p.subtitle)}" placeholder="适合日常下载"></div>
    <div class="field-row">
      <div class="field"><label>价格（元）</label><input class="input" id="p-price" type="number" min="0" step="0.01" value="${esc(p.price)}"></div>
      <div class="field"><label>有效期（天，0 = 长期）</label><input class="input" id="p-days" type="number" min="0" value="${p.duration_days}"></div>
    </div>
    <div class="field-row">
      <div class="field"><label>容量 · 入库（GB，0 不限）</label><input class="input" id="p-quota" type="number" min="0" step="0.1" value="${p.quota_bytes ? (p.quota_bytes / 1073741824).toFixed(2) : 0}"></div>
      <div class="field"><label>容量周期</label>
        <select class="select" id="p-quota-mode">
          <option value="once" ${p.quota_days === -1 ? 'selected' : ''}>一次性（用完为止，不重置）</option>
          <option value="user" ${(!p.quota_days) ? 'selected' : ''}>跟随用户自己的周期</option>
          <option value="days" ${(p.quota_days > 0) ? 'selected' : ''}>每 N 天重置</option>
        </select>
        <div class="row" style="gap:8px;margin-top:8px" id="p-quota-days-wrap">
          <input class="input" id="p-quota-days" type="number" min="1" max="3650" value="${p.quota_days > 0 ? p.quota_days : 1}" style="max-width:120px">
          <span class="tiny muted" style="align-self:center">天</span>
        </div>
        <div class="hint">一次性 = 买一次只给这么多，用完为止；跟随用户 = 和用户自己的配额周期一起归零；每 N 天 = 按 N 天滚动。</div></div>
      <div class="field"><label>下载容量 · 出库（GB，0 不限）</label><input class="input" id="p-egress" type="number" min="0" step="0.1" value="${p.egress_bytes ? (p.egress_bytes / 1073741824).toFixed(2) : 0}"></div>
      <div class="field"><label>下载容量周期</label>
        <select class="select" id="p-egress-mode">
          <option value="once" ${p.egress_days === -1 ? 'selected' : ''}>一次性（用完为止，不重置）</option>
          <option value="user" ${(!p.egress_days) ? 'selected' : ''}>跟随用户自己的周期</option>
          <option value="days" ${(p.egress_days > 0) ? 'selected' : ''}>每 N 天重置</option>
        </select>
        <div class="row" style="gap:8px;margin-top:8px" id="p-egress-days-wrap">
          <input class="input" id="p-egress-days" type="number" min="1" max="3650" value="${p.egress_days > 0 ? p.egress_days : 1}" style="max-width:120px">
          <span class="tiny muted" style="align-self:center">天</span>
        </div></div>
      <div class="field"><label>限速（KB/s，0 不限）</label><input class="input" id="p-speed" type="number" min="0" value="${p.speed_kbps}"><div class="hint">5 MB/s = 5120 KB/s。</div></div>
    </div>
    <div class="field-row">
      <div class="field"><label>最大并发任务（0 不限）</label><input class="input" id="p-tasks" type="number" min="0" value="${p.max_tasks}"></div>
      <div class="field"><label>缓存保留（天）</label><input class="input" id="p-retention" type="number" min="1" value="${p.retention_days}"></div>
    </div>
    <div class="field"><label>可用网盘（不选 = 沿用用户当前权限）</label>
      <div class="row wrap" style="gap:10px">${provs.map((x) => `<label class="check"><input type="checkbox" data-prov="${x}" ${selected.has(x) ? 'checked' : ''}> ${providerLabel(x)}</label>`).join('')}</div>
    </div>
    <div class="field"><label>额外卖点（每行一条）</label><textarea class="textarea" id="p-features" style="min-height:70px">${esc((p.features || []).join('\n'))}</textarea></div>
    <div class="field-row">
      <div class="field"><label>排序（小的在前）</label><input class="input" id="p-sort" type="number" min="0" value="${p.sort}"></div>
      <div class="field"><label>状态</label><label class="check" style="margin-top:8px"><input type="checkbox" id="p-enabled" ${p.enabled ? 'checked' : ''}> 上架</label></div>
    </div>
  </div>`;
  openModal({
    title: plan ? '编辑套餐' : '新建套餐', body, wide: true,
    foot: `<button class="btn btn-ghost" data-modal-close>取消</button><button class="btn btn-primary" id="p-save">${icon('check')}保存</button>`,
    onMount(root) {
      const bindMode = (modeId, wrapId) => {
        const sel = root.querySelector('#' + modeId);
        const wrap = root.querySelector('#' + wrapId);
        const sync = () => { wrap.style.display = sel.value === 'days' ? 'flex' : 'none'; };
        sel.addEventListener('change', sync);
        sync();
      };
      bindMode('p-quota-mode', 'p-quota-days-wrap');
      bindMode('p-egress-mode', 'p-egress-days-wrap');
      root.querySelector('#p-save').addEventListener('click', async () => {
        const payload = {
          name: root.querySelector('#p-name').value.trim(),
          subtitle: root.querySelector('#p-subtitle').value.trim(),
          badge: root.querySelector('#p-badge').value.trim(),
          category: root.querySelector('#p-category').value.trim(),
          price: Number(root.querySelector('#p-price').value || 0),
          duration_days: Number(root.querySelector('#p-days').value || 0),
          quota_bytes: Math.round(Number(root.querySelector('#p-quota').value || 0) * 1073741824),
          quota_days: (() => {
            const mode = root.querySelector('#p-quota-mode').value;
            if (mode === 'once') return -1;
            if (mode === 'user') return 0;
            return Math.max(1, Number(root.querySelector('#p-quota-days').value || 1));
          })(),
          egress_bytes: Math.round(Number(root.querySelector('#p-egress').value || 0) * 1073741824),
          egress_days: (() => {
            const mode = root.querySelector('#p-egress-mode').value;
            if (mode === 'once') return -1;
            if (mode === 'user') return 0;
            return Math.max(1, Number(root.querySelector('#p-egress-days').value || 1));
          })(),
          speed_kbps: Number(root.querySelector('#p-speed').value || 0),
          max_tasks: Number(root.querySelector('#p-tasks').value || 0),
          retention_days: Number(root.querySelector('#p-retention').value || 7),
          sort: Number(root.querySelector('#p-sort').value || 0),
          enabled: root.querySelector('#p-enabled').checked,
          allowed_providers: Array.from(root.querySelectorAll('[data-prov]')).filter((x) => x.checked).map((x) => x.dataset.prov),
          features: root.querySelector('#p-features').value.split('\n').map((x) => x.trim()).filter(Boolean),
        };
        if (!payload.name) { toast('请填写套餐名称', 'error'); return; }
        const btn = root.querySelector('#p-save'); btn.dataset.loading = 'true';
        try {
          if (plan) await api(`/api/admin/plans/${plan.id}`, { method: 'PUT', body: payload });
          else await api('/api/admin/plans', { method: 'POST', body: payload });
          toast('已保存', 'success'); closeModal(); renderAdminPlans();
        } catch (e) { toast(e.message, 'error'); }
        finally { btn.dataset.loading = 'false'; }
      });
    },
  });
}

/* ---------------- admin: orders ---------------- */
async function renderAdminOrders() {
  if (!isAdmin()) { location.hash = '#/dashboard'; return; }
  const seq = ++state.renderSeq;
  $('#view').innerHTML = loadingView('订单');
  let list;
  try { list = await api('/api/admin/orders'); } catch (e) {
    $('#view').innerHTML = `<div class="card card-pad">${emptyState('alert', '加载失败', e.message)}</div>`; return;
  }
  if (seq !== state.renderSeq) return;
  state.adminOrders = list;
  $('#view').innerHTML = `
    ${adminHead('ORDERS', '订单', '手动支付（联系管理员）需要在这里确认到账；在线支付会自动回调开通。', `<button class="btn" data-act="admin-refresh">${icon('refresh')}刷新</button>`)}
    <div class="card"><div class="table-wrap"><table class="table">
      <thead><tr><th>订单号</th><th>用户</th><th>套餐</th><th>金额</th><th>渠道</th><th>状态</th><th>时间</th><th class="th-right">操作</th></tr></thead>
      <tbody>${list.map((o) => `<tr>
        <td class="mono tiny">${esc(o.order_no)}</td>
        <td>${esc(o.username || '-')}</td>
        <td>${esc(o.plan_name)}${o.quantity > 1 ? ` <span class="badge">×${o.quantity}</span>` : ''}</td>
        <td class="mono">¥${esc(o.amount)}${mixedOrderAmounts(o)}</td>
        <td>${esc({ wxpay: '微信', alipay: '支付宝', manual: '手动/扫码' }[o.channel] || o.channel)}</td>
        <td><span class="badge ${o.status === 'paid' ? 'badge-green' : o.status === 'pending' ? 'badge-amber' : 'badge'}">${esc(({paid:'已支付',closed:'已关闭',canceled:'已取消',expired:'已过期',refunded:'已退款'})[o.status] || (o.channel === 'manual' ? '待确认' : '待支付'))}</span></td>
        <td class="tiny muted">${new Date(o.created_at * 1000).toLocaleString('zh-CN')}</td>
        <td class="th-right"><div class="table-actions">
          ${o.status === 'pending' ? `<button class="btn btn-sm btn-primary" data-order-paid="${esc(o.order_no)}">确认到账</button>
            <button class="btn btn-ghost btn-sm" data-order-close="${esc(o.order_no)}">关闭</button>` : ''}
        </div></td></tr>`).join('') || `<tr><td colspan="8">${emptyState('inbox', '还没有订单')}</td></tr>`}</tbody>
    </table></div></div>`;
}

/* ================================================================== */
/* vouchers (券) & announcements                                       */
/* ================================================================== */
function voucherRows(vouchers) {
  if (!vouchers || !vouchers.length) return '';
  return vouchers.map((v) => `<div class="order-row">
    <div><b>${esc(v.title)}</b><div class="tiny muted">${v.kind === 'speed' ? `高速 ${v.speed_kbps} KB/s` : '容量券'} · 共 ${fmtBytes(v.bytes_total)}</div></div>
    <div class="row" style="gap:10px"><span class="mono tiny">已用 ${fmtBytes(v.used_bytes)}</span>
    <span class="badge ${v.remaining_bytes > 0 ? 'badge-green' : 'badge'}">剩 ${fmtBytes(v.remaining_bytes)}</span></div>
  </div>`).join('');
}

async function renderMyGrants() {
  if (!state.me) { renderAuth(); return; }
  const seq = ++state.renderSeq;
  $('#view').innerHTML = loadingView('我的券');
  let d;
  try { d = await api('/api/grants'); } catch (e) {
    $('#view').innerHTML = `<div class="card card-pad">${emptyState('alert', '加载失败', e.message)}</div>`; return;
  }
  if (seq !== state.renderSeq) return;
  const all = d.grants || [];
  const unclaimed = all.filter((g) => g.status === 'pending' && !g.claimed && !g.claim_expired);
  const claimable = all.filter((g) => g.status === 'pending' && g.claimed && !g.expired);
  const active = all.filter((g) => g.status === 'active' && !g.expired);
  const dead = all.filter((g) => g.expired || g.claim_expired);
  const valText = (g) => (g.kind === 'cash' ? g.value_text
    : g.kind === 'speed' ? `${Math.round((g.speed_kbps || 0) / 1024 * 10) / 10} MB/s`
    : fmtBytes(g.bytes_total));
  const card = (g, action) => `<div class="card plan-card">
      ${g.kind === 'speed' ? '<span class="plan-badge">高速</span>' : ''}
      ${g.kind === 'cash' ? '<span class="plan-badge">余额</span>' : ''}
      <div class="plan-title">${esc(g.title)}</div>
      ${g.note ? `<div class="tiny muted">${esc(g.note)}</div>` : ''}
      <div class="plan-price" style="font-size:20px">${esc(valText(g))}</div>
      <div class="tiny muted">${g.claim_until ? `领取期限 ${new Date(g.claim_until * 1000).toLocaleDateString('zh-CN')}` : '领取不限时'}${g.active_days ? ` · 启用后 ${g.active_days} 天有效` : ''}</div>
      ${action}
    </div>`;
  $('#view').innerHTML = `
    <div class="page-head rise"><div><div class="eyebrow">VOUCHERS</div><h1 class="page-title">我的券</h1>
      <div class="page-desc">券要先「领取」再「使用」才生效；生效后优先消耗券的容量，再消耗套餐，最后消耗个人基础配额。</div></div></div>
    ${unclaimed.length ? `<div class="section-head"><div class="section-title">${icon('gift')}待领取（${unclaimed.length}）</div></div>
      <div class="grid g3">${unclaimed.map((g) => card(g, `<button class="btn btn-primary" data-gift-claim="${g.id}">${icon('download')}领取</button>`)).join('')}</div>` : ''}
    ${claimable.length ? `<div class="section-head mt28"><div class="section-title">${icon('ticket')}待使用（${claimable.length}）</div></div>
      <div class="grid g3">${claimable.map((g) => card(g, `<button class="btn btn-primary" data-grant-activate="${g.id}">${icon('check')}使用</button>`)).join('')}</div>` : ''}
    ${active.length ? `<div class="section-head mt28"><div class="section-title">${icon('wallet')}使用中（${active.length}）</div></div>
      <div class="card card-pad">${voucherRows(d.vouchers)}</div>` : ''}
    ${dead.length ? `<div class="section-head mt28"><div class="section-title">${icon('log')}已失效（${dead.length}）</div></div>
      <div class="card card-pad tiny muted">${dead.map((g) => `${esc(g.title)}（${esc(valText(g))}）`).join(' · ')}</div>` : ''}
    ${!all.length ? `<div class="card">${emptyState('ticket', '还没有券', '管理员赠送或签到/抽奖获得后会出现在这里。')}</div>` : ''}`;
}

/* ---------------- announcements popups ---------------- */
function announcementStack(items) {
  let box = document.getElementById('ann-stack');
  if (box) box.remove();
  if (!items || !items.length) return;
  box = document.createElement('div');
  box.id = 'ann-stack';
  box.className = 'ann-stack';
  box.innerHTML = items.map((a, i) => `
    <div class="ann-card" data-ann-id="${a.id}">
      <div class="ann-head"><div class="ann-title">${esc(a.title || '公告')}</div>
        <span class="tiny muted">${a.created_at ? new Date(a.created_at * 1000).toLocaleDateString('zh-CN') : ''}</span></div>
      <div class="ann-body">${esc(a.body || '').replace(/\n/g, '<br>')}</div>
      <div class="ann-foot">
        <button class="btn btn-sm btn-primary" data-ann-close="${a.id}" ${a.require_seconds ? 'disabled' : ''}>
          ${a.require_seconds ? `请阅读 ${a.require_seconds}s` : '我知道了'}
        </button>
      </div>
    </div>`).join('');
  document.body.appendChild(box);
  items.forEach((a) => {
    if (!a.require_seconds) return;
    const btn = box.querySelector(`[data-ann-close="${a.id}"]`);
    let left = a.require_seconds;
    const timer = setInterval(() => {
      left -= 1;
      if (left <= 0) {
        clearInterval(timer);
        if (btn) { btn.disabled = false; btn.textContent = '我知道了'; }
      } else if (btn) { btn.textContent = `请阅读 ${left}s`; }
    }, 1000);
  });
  box.addEventListener('click', async (e) => {
    const btn = e.target.closest('[data-ann-close]');
    if (!btn || btn.disabled) return;
    const id = btn.dataset.annClose;
    try { await api(`/api/announcements/${id}/dismiss`, { method: 'POST' }); } catch (err) { /* ignore */ }
    const card = box.querySelector(`[data-ann-id="${id}"]`);
    if (card) card.remove();
    if (!box.querySelector('.ann-card')) box.remove();
  });
}

let annLoadedFor = 0;
async function showAnnouncements(force) {
  if (!state.me) return;
  if (!force && annLoadedFor === state.me.id) return;
  try {
    const items = await api('/api/announcements');
    annLoadedFor = state.me.id;
    announcementStack(items);
  } catch (e) { /* ignore */ }
}

/* ---------------- admin: grant modal ---------------- */
/* ---------------- 赠送余额 ---------------- */
/* ---------------- 发私信 ---------------- */
function openSendMessageModal(user) {
  openModal({
    title: '发送私信', sub: user.username, wide: true,
    body: `<div class="stack" style="gap:14px">
      <div class="field"><label>标题</label><input class="input" id="msg-title" placeholder="例如 退款处理通知"></div>
      <div class="field"><label>内容</label><textarea class="textarea" id="msg-body" style="min-height:100px" placeholder="发送给用户的内容"></textarea></div>
      <div class="card" style="background:var(--panel-2)"><div class="card-body stack" style="gap:12px">
        <div class="section-title">${icon('gift')}附加赠送（可选）</div>
        <div class="field-row">
          <div class="field"><label>赠送余额（元）</label><input class="input" id="gift-balance" type="number" min="0" step="0.01" value="0"><div class="hint">实时到账</div></div>
          <div class="field"><label>赠送转存容量（GB）</label><input class="input" id="gift-quota" type="number" min="0" step="0.1" value="0"><div class="hint">实时到账</div></div>
        </div>
        <div class="field"><label>赠送下载流量（GB）</label><input class="input" id="gift-egress" type="number" min="0" step="0.1" value="0"><div class="hint">实时到账（服务器 → 用户设备）</div></div>
        <div class="field-row">
          <div class="field"><label>赠送券类型</label>
            <select class="select" id="gift-voucher-kind">
              <option value="">不赠送券</option>
              <option value="quota">转存容量券</option>
              <option value="egress">下载流量券</option>
              <option value="cash">余额券</option>
              <option value="speed">高速券</option>
            </select></div>
          <div class="field"><label>券面额</label>
            <div class="row" style="gap:6px">
              <input class="input" id="gift-voucher-value" type="number" min="0" step="0.1" value="0" style="flex:1">
              <span class="tiny muted" id="gift-voucher-unit" style="align-self:center">GB</span>
            </div></div>
        </div>
        <div class="field-row" id="gift-voucher-extra" style="display:none">
          <div class="field"><label>领取期限（天，0 = 不限）</label><input class="input" id="gift-voucher-claim" type="number" min="0" value="0">
            <div class="hint">超过期限未领取则作废</div></div>
          <div class="field"><label>启用后有效期（天，0 = 长期）</label><input class="input" id="gift-voucher-active" type="number" min="0" value="0">
            <div class="hint">从用户点「使用」起算</div></div>
        </div>
        <div class="hint">用户需在私信里点「领取」再点「使用」才生效；余额和容量为实时到账。</div>
      </div></div>
    </div>`,
    foot: `<button class="btn btn-ghost" data-modal-close>取消</button><button class="btn btn-primary" id="msg-send">${icon('mail')}发送</button>`,
    onMount(root) {
      const kindSel = root.querySelector('#gift-voucher-kind');
      const unit = root.querySelector('#gift-voucher-unit');
      const extra = root.querySelector('#gift-voucher-extra');
      const syncKind = () => {
        const k = kindSel.value;
        extra.style.display = k ? 'flex' : 'none';
        unit.textContent = k === 'cash' ? '元' : k === 'speed' ? 'MB/s' : 'GB';
        if (k === 'speed') { root.querySelector('#gift-voucher-value').value = 5; }
      };
      kindSel.addEventListener('change', syncKind);
      syncKind();
      root.querySelector('#msg-send').addEventListener('click', async () => {
        const title = root.querySelector('#msg-title').value.trim();
        const body = root.querySelector('#msg-body').value.trim();
        if (!body) { toast('请填写内容', 'error'); return; }
        const balance = Number(root.querySelector('#gift-balance').value || 0);
        const quota = Number(root.querySelector('#gift-quota').value || 0);
        const egress = Number(root.querySelector('#gift-egress').value || 0);
        const vKind = kindSel.value;
        const vVal = Number(root.querySelector('#gift-voucher-value').value || 0);
        const payload = { title, body, gift_balance: balance, gift_quota: quota, gift_egress: egress };
        if (vKind && vVal > 0) {
          payload.gift_voucher = {
            kind: vKind,
            bytes: (vKind === 'quota' || vKind === 'egress') ? Math.round(vVal * 1073741824) : 0,
            amount_cents: vKind === 'cash' ? Math.round(vVal * 100) : 0,
            speed_kbps: vKind === 'speed' ? Math.round(vVal * 1024) : 0,
            claim_days: Number(root.querySelector('#gift-voucher-claim').value || 0),
            active_days: Number(root.querySelector('#gift-voucher-active').value || 0),
          };
        }
        const btn = root.querySelector('#msg-send'); btn.dataset.loading = 'true';
        try {
          await api(`/api/admin/users/${user.id}/message`, { method: 'POST', body: payload });
          toast('私信已发送', 'success'); closeModal();
        } catch (e) { toast(e.message, 'error'); }
        finally { btn.dataset.loading = 'false'; }
      });
    },
  });
}

function openGrantBalanceModal(user) {
  openModal({
    title: '赠送余额', sub: user.username,
    body: `<div class="stack" style="gap:14px">
      <div class="card card-pad" style="background:var(--panel-2)"><b>${esc(user.username)}</b>
        <div class="tiny muted" style="margin-top:4px">当前余额 ¥${((user.balance_cents || 0) / 100).toFixed(2)}</div></div>
      <div class="field"><label>赠送金额（元）</label>
        <div class="row wrap" style="gap:8px;margin-bottom:8px">
          ${[5, 10, 20, 50, 100].map((v) => `<button class="btn btn-sm" data-gb-amt="${v}">¥${v}</button>`).join('')}
        </div>
        <input class="input" id="gb-amount" type="number" min="0.01" step="0.01" value="10"></div>
      <div class="field"><label>备注（可选）</label><input class="input" id="gb-note" placeholder="例如 补偿 / 活动赠送"></div>
    </div>`,
    foot: `<button class="btn btn-ghost" data-modal-close>取消</button><button class="btn btn-primary" id="gb-save">${icon('check')}赠送</button>`,
    onMount(root) {
      root.querySelectorAll('[data-gb-amt]').forEach((b) => b.addEventListener('click', () => {
        root.querySelector('#gb-amount').value = b.dataset.gbAmt;
      }));
      root.querySelector('#gb-save').addEventListener('click', async () => {
        const amount = Number(root.querySelector('#gb-amount').value || 0);
        if (!(amount > 0)) { toast('请输入金额', 'error'); return; }
        const note = root.querySelector('#gb-note').value.trim();
        const btn = root.querySelector('#gb-save'); btn.dataset.loading = 'true';
        try {
          await api(`/api/admin/users/${user.id}/balance`, { method: 'POST', body: { amount, note: note || '管理员赠送' } });
          toast('余额已赠送', 'success'); closeModal(); renderAdminUsers();
        } catch (e) { toast(e.message, 'error'); }
        finally { btn.dataset.loading = 'false'; }
      });
    },
  });
}

function openGrantModal(user) {
  const body = `<div class="stack" style="gap:14px">
    <div class="card card-pad" style="background:var(--panel-2)"><b>${esc(user.username)}</b>
      <div class="tiny muted" style="margin-top:4px">基础配额 ${user.quota_bytes ? fmtBytes(user.quota_bytes) : '不限'} · 限速 ${user.speed_kbps ? user.speed_kbps + ' KB/s' : '不限'}</div></div>
    <div class="field"><label>券类型</label>
      <div class="row wrap" style="gap:8px">
        <label class="pay-channel"><input type="radio" name="gkind" value="quota" checked><span>转存容量券</span></label>
        <label class="pay-channel"><input type="radio" name="gkind" value="egress"><span>下载流量券</span></label>
        <label class="pay-channel"><input type="radio" name="gkind" value="cash"><span>余额券</span></label>
        <label class="pay-channel"><input type="radio" name="gkind" value="speed"><span>高速券</span></label>
      </div></div>
    <div class="field-row">
      <div class="field"><label id="g-value-label">容量（GB）</label><input class="input" type="number" min="0" step="0.1" id="g-bytes" value="10"></div>
      <div class="field"><label>高速速度（KB/s，高速券必填）</label><input class="input" type="number" min="0" id="g-speed" value="5120"><div class="hint">5 MB/s = 5120 KB/s</div></div>
    </div>
    <div class="field-row">
      <div class="field"><label>领取期限（天，0 = 不限）</label><input class="input" type="number" min="0" id="g-claim" value="0"><div class="hint">超过期限未领取则作废</div></div>
      <div class="field"><label>启用后有效期（天，0 = 长期）</label><input class="input" type="number" min="0" id="g-active" value="0"><div class="hint">从用户点「使用」起算</div></div>
    </div>
    <div class="field"><label>标题（可选）</label><input class="input" id="g-title" placeholder="例如 新人 20GB 券"></div>
    <div class="field"><label>备注（可选）</label><input class="input" id="g-note" placeholder="给用户看的说明"></div>
    <div class="notice info">${icon('info')}<div>券发放后是「待领取」状态：用户要在「我的券」里先点领取，再点使用才生效。</div></div>
  </div>`;
  openModal({
    title: '赠送券', sub: user.username, body,
    foot: `<button class="btn btn-ghost" data-modal-close>取消</button><button class="btn btn-primary" id="g-save">${icon('check')}赠送</button>`,
    onMount(root) {
      const sync = () => {
        const kind = root.querySelector('input[name=gkind]:checked').value;
        const label = root.querySelector('#g-value-label');
        label.textContent = kind === 'cash' ? '金额（元）' : kind === 'speed' ? '容量（GB）' : '容量（GB）';
        root.querySelector('#g-speed').closest('.field').style.display = kind === 'speed' ? '' : 'none';
      };
      root.querySelectorAll('input[name=gkind]').forEach((r) => r.addEventListener('change', sync));
      sync();
      root.querySelector('#g-save').addEventListener('click', async () => {
        const kind = root.querySelector('input[name=gkind]:checked').value;
        const value = Number(root.querySelector('#g-bytes').value || 0);
        const payload = {
          kind,
          bytes: kind === 'cash' ? 0 : Math.round(value * 1073741824),
          amount: kind === 'cash' ? value : 0,
          claim_days: Number(root.querySelector('#g-claim').value || 0),
          active_days: Number(root.querySelector('#g-active').value || 0),
          speed_kbps: Number(root.querySelector('#g-speed').value || 0),
          title: root.querySelector('#g-title').value.trim(),
          note: root.querySelector('#g-note').value.trim(),
        };
        const btn = root.querySelector('#g-save'); btn.dataset.loading = 'true';
        try {
          await api(`/api/admin/users/${user.id}/grants`, { method: 'POST', body: payload });
          toast('券已发放，等待用户领取并使用', 'success'); closeModal();
        } catch (e) { toast(e.message, 'error'); }
        finally { btn.dataset.loading = 'false'; }
      });
    },
  });
}

/* ---------------- admin: announcements ---------------- */
async function renderAdminAnnouncements() {
  if (!isAdmin()) { location.hash = '#/dashboard'; return; }
  const seq = ++state.renderSeq;
  $('#view').innerHTML = loadingView('公告');
  let list;
  try { list = await api('/api/admin/announcements'); } catch (e) {
    $('#view').innerHTML = `<div class="card card-pad">${emptyState('alert', '加载失败', e.message)}</div>`; return;
  }
  if (seq !== state.renderSeq) return;
  $('#view').innerHTML = `
    ${adminHead('NOTICES', '公告', '用户登录后会依次弹出；多条同时显示时，最新的一条在最上面。',
      `<button class="btn btn-primary" data-act="ann-add">${icon('plus')}新建公告</button>`)}
    <div class="grid g2">
      ${list.map((a) => `<div class="card card-pad">
        <div class="row-between"><div class="section-title">${esc(a.title || '（无标题）')}</div>
          <span class="badge ${a.enabled ? 'badge-green' : 'badge'}">${a.enabled ? '启用' : '停用'}</span></div>
        <div class="tiny muted" style="margin:8px 0;white-space:pre-wrap;line-height:1.6">${esc((a.body || '').slice(0, 200))}</div>
        <div class="row wrap" style="gap:6px">
          <span class="badge">${a.require_seconds ? `须阅读 ${a.require_seconds}s` : '可直接关闭'}</span>
          <span class="badge">${a.hide_days ? `${a.hide_days} 天内不再弹出` : '每次登录都弹出'}</span>
        </div>
        <div class="row" style="gap:8px;margin-top:12px">
          <button class="btn btn-sm" data-ann-edit="${a.id}">${icon('edit')}编辑</button>
          <button class="btn btn-sm btn-danger" data-ann-del="${a.id}" style="margin-left:auto">${icon('trash')}</button>
        </div>
      </div>`).join('') || `<div class="card card-pad">${emptyState('inbox', '还没有公告', '新建一条公告，用户下次登录即可看到。')}</div>`}
    </div>`;
  state.adminAnnouncements = list;
}

function openAnnouncementEditor(item) {
  const a = item || { title: '', body: '', enabled: true, require_seconds: 0, hide_days: 0 };
  openModal({
    title: item ? '编辑公告' : '新建公告', body: `<div class="stack" style="gap:14px">
      <div class="field"><label>标题</label><input class="input" id="a-title" value="${esc(a.title)}" placeholder="例如 会员活动"></div>
      <div class="field"><label>内容</label><textarea class="textarea" id="a-body" style="min-height:120px">${esc(a.body)}</textarea></div>
      <div class="field-row">
        <div class="field"><label>倒计时（秒，0 可立即关闭）</label><input class="input" type="number" min="0" max="600" id="a-sec" value="${a.require_seconds}"></div>
        <div class="field"><label>关闭后多少天不再弹出（0 = 每次登录都弹）</label><input class="input" type="number" min="0" id="a-days" value="${a.hide_days}"><div class="hint">只有用户点了关闭按钮，「N 天不再显示」才生效；没点的话每次登录都会弹出。</div></div>
      </div>
      <div class="switch-row"><div><div class="sr-title">启用</div></div><label class="switch"><input type="checkbox" id="a-enabled" ${a.enabled ? 'checked' : ''}></label></div>
    </div>`,
    foot: `<button class="btn btn-ghost" data-modal-close>取消</button><button class="btn btn-primary" id="a-save">${icon('check')}保存</button>`,
    onMount(root) {
      root.querySelector('#a-save').addEventListener('click', async () => {
        const payload = {
          title: root.querySelector('#a-title').value.trim(),
          body: root.querySelector('#a-body').value.trim(),
          require_seconds: Number(root.querySelector('#a-sec').value || 0),
          hide_days: Number(root.querySelector('#a-days').value || 0),
          enabled: root.querySelector('#a-enabled').checked,
        };
        if (!payload.title && !payload.body) { toast('请填写标题或内容', 'error'); return; }
        try {
          if (item) await api(`/api/admin/announcements/${item.id}`, { method: 'PUT', body: payload });
          else await api('/api/admin/announcements', { method: 'POST', body: payload });
          toast('已保存', 'success'); closeModal(); renderAdminAnnouncements();
        } catch (e) { toast(e.message, 'error'); }
      });
    },
  });
}

/* ---------------- admin: grants list ---------------- */
async function renderAdminGrants() {
  if (!isAdmin()) { location.hash = '#/dashboard'; return; }
  const seq = ++state.renderSeq;
  $('#view').innerHTML = loadingView('赠送券');
  let list;
  try { list = await api('/api/admin/grants'); } catch (e) {
    $('#view').innerHTML = `<div class="card card-pad">${emptyState('alert', '加载失败', e.message)}</div>`; return;
  }
  if (seq !== state.renderSeq) return;
  const label = { pending: '待领取/待使用', active: '使用中', expired: '已过期' };
  const cls = { pending: 'badge-amber', active: 'badge-green', expired: 'badge-rose' };
  $('#view').innerHTML = `
    ${adminHead('GRANTS', '赠送券', '给用户赠送容量/余额/券；券需要用户在「我的券」里先领取再使用才生效。',
      `<button class="btn" data-act="admin-refresh">${icon('refresh')}刷新</button>`)}
    <div class="card"><div class="table-wrap"><table class="table">
      <thead><tr><th>用户</th><th>类型</th><th>容量</th><th>速度</th><th>状态</th><th>领取/时限</th><th>有效期</th><th>时间</th><th class="th-right">操作</th></tr></thead>
      <tbody>${list.map((g) => `<tr>
        <td>${esc(g.username || '-')}</td>
        <td>${esc(g.kind_label)}</td>
        <td class="nowrap">${esc(g.size_text)}</td>
        <td class="nowrap">${g.kind === 'speed' ? g.speed_kbps + ' KB/s' : '-'}</td>
        <td class="tiny muted">${g.claimed ? '已领取' : '未领取'}${g.active_days ? ` · ${g.active_days}天有效` : ''}</td>
        <td><span class="badge ${cls[g.status] || 'badge'}">${label[g.status] || g.status}</span></td>
        <td class="tiny muted">${g.expires_at ? new Date(g.expires_at * 1000).toLocaleDateString('zh-CN') : '长期'}</td>
        <td class="tiny muted">${new Date(g.created_at * 1000).toLocaleDateString('zh-CN')}</td>
        <td class="th-right"><button class="btn btn-ghost btn-sm" data-grant-del="${g.id}" title="删除">${icon('trash')}</button></td>
      </tr>`).join('') || `<tr><td colspan="9">${emptyState('ticket', '还没有发放过券')}</td></tr>`}</tbody>
    </table></div></div>`;
}

/* ================================================================== */
/* legal documents (用户协议 / 隐私政策)                                 */
/* ================================================================== */
function openRegistrationTerms(docs, tab) {
  const box = document.createElement('dialog');
  box.id = 'legal-gate';
  box.className = 'legal-gate';
  box.setAttribute('aria-labelledby', 'legal-title');
  box.innerHTML = `
    <div class="legal-panel">
      <div class="legal-head">
        <div class="legal-title" id="legal-title">请阅读并同意以下条款</div>
        <div class="tiny muted">注册前，请阅读这两份文件（版本 v${esc(docs.version)}）。</div>
      </div>
      <div class="legal-tabs">
        <button class="active" data-legal-tab="terms">${esc(docs.terms.title)}</button>
        <button data-legal-tab="privacy">${esc(docs.privacy.title)}</button>
      </div>
      <div class="legal-body" id="legal-body">${esc(docs.terms.body).replace(/\n/g, '<br>')}</div>
      <div class="legal-foot">
        <button class="btn btn-primary" type="button" data-legal-close>返回注册</button>
      </div>
    </div>`;
  document.body.appendChild(box);
  const tabs = [...box.querySelectorAll('[data-legal-tab]')];
  const text = box.querySelector('.legal-body');
  function select(key) {
    tabs.forEach((btn) => {
      const active = btn.dataset.legalTab === key;
      btn.classList.toggle('active', active);
      btn.setAttribute('aria-pressed', String(active));
    });
    text.textContent = docs[key].body;
    text.scrollTop = 0;
  }
  tabs.forEach((btn) => btn.addEventListener('click', () => select(btn.dataset.legalTab)));
  box.querySelector('[data-legal-close]').addEventListener('click', () => box.close());
  box.addEventListener('close', () => box.remove(), { once: true });
  select(tab);
  box.showModal();
}

function bindRegistrationTerms(form) {
  const section = form.querySelector('.register-legal');
  const status = form.querySelector('#register-legal-status');
  const retry = form.querySelector('#register-legal-retry');
  const controls = form.querySelector('#register-legal-controls');
  const submit = form.querySelector('button[type=submit]');
  let docs = null;
  let agree = null;
  const ready = () => !!docs && (!docs.enabled || !!agree?.checked);
  const sync = () => { submit.disabled = !ready(); };
  async function reload() {
    docs = agree = null;
    section.hidden = false;
    controls.hidden = retry.hidden = true;
    controls.replaceChildren();
    status.hidden = false;
    status.textContent = '正在加载注册条款…';
    sync();
    try {
      const current = await api('/api/legal/registration');
      if (!form.isConnected) return;
      if (!current || typeof current.enabled !== 'boolean' || (current.enabled &&
          (!Number.isInteger(current.version) || !current.terms || !current.privacy))) {
        throw new Error('条款数据不完整');
      }
      docs = current;
      if (!docs.enabled) { section.hidden = true; sync(); return; }
      status.hidden = true;
      controls.hidden = false;
      controls.innerHTML = `<b>请阅读并同意以下条款</b>
        <div class="register-legal-links">
          <button class="btn btn-sm" type="button" data-doc="terms">${esc(docs.terms.title)}</button>
          <button class="btn btn-sm" type="button" data-doc="privacy">${esc(docs.privacy.title)}</button>
        </div>
        <label class="check legal-check"><input type="checkbox" required> 我已阅读并同意以上条款</label>`;
      agree = controls.querySelector('input');
      agree.addEventListener('change', sync);
      controls.querySelectorAll('[data-doc]').forEach((btn) => {
        btn.addEventListener('click', () => openRegistrationTerms(current, btn.dataset.doc));
      });
      sync();
    } catch (e) {
      status.textContent = '无法加载条款，请重试后再注册。';
      retry.hidden = false;
    }
  }
  retry.addEventListener('click', reload);
  reload();
  return { ready, reload, fields: () => docs?.enabled ? { legal_agreed: agree.checked, legal_version: docs.version } : {} };
}

/* ---------------- admin: legal editor card ---------------- */
function legalEditorCard(s) {
  return `<div class="card"><div class="card-head"><div class="section-title">${icon('shield')}用户协议与隐私政策</div></div>
    <div class="card-body stack" style="gap:14px">
      <div class="switch-row"><div><div class="sr-title">注册时必须同意条款</div>
        <div class="sr-desc">启用后，新用户必须在注册时同意当前版本；修改内容会自动提升版本号，不影响已有用户登录。</div></div>
        <label class="switch"><input type="checkbox" id="s-legal-enabled" ${s.legal_enabled ? 'checked' : ''}></label></div>
      <div class="kv"><span class="k">当前版本</span><span class="v mono">v${s.legal_version || 1}</span></div>
      <div class="field"><label>协议标题</label><input class="input" id="s-legal-terms-title" value="${esc(s.legal_terms_title || '用户协议')}"></div>
      <div class="field"><label>协议正文</label>
        <textarea class="textarea" id="s-legal-terms-body" style="min-height:180px;font-family:var(--font)">${esc(s.legal_terms_body || '')}</textarea></div>
      <div class="field"><label>隐私政策标题</label><input class="input" id="s-legal-privacy-title" value="${esc(s.legal_privacy_title || '隐私政策')}"></div>
      <div class="field"><label>隐私政策正文</label>
        <textarea class="textarea" id="s-legal-privacy-body" style="min-height:180px;font-family:var(--font)">${esc(s.legal_privacy_body || '')}</textarea></div>
      <div class="row" style="gap:8px">
        <button class="btn" data-act="legal-preview">${icon('eye')}预览</button>
        <button class="btn btn-primary" data-act="legal-save">${icon('check')}保存协议</button>
        <span class="tiny muted">保存后版本号会自动 +1，所有用户需要重新确认。</span>
      </div>
    </div></div>`;
}

/* ---------------- my orders ---------------- */
function mixedOrderAmounts(o) {
  if (!(o.balance_applied_cents > 0)) return '';
  if (['closed', 'canceled', 'expired'].includes(o.status)) {
    return `<div class="tiny muted">抵扣 ¥${esc(o.balance_applied)} 已退回</div>`;
  }
  if (o.status === 'refunded') return '';
  return `<div class="tiny muted">余额抵扣 ¥${esc(o.balance_applied)}<br>转账差额 ¥${esc(o.external_amount)}</div>`;
}

async function renderMyOrders() {
  if (!state.me) { renderAuth(); return; }
  const seq = ++state.renderSeq;
  $('#view').innerHTML = loadingView('我的订单');
  let list, refunds = [];
  try {
    [list, refunds] = await Promise.all([api('/api/orders'), api('/api/refunds')]);
  } catch (e) {
    $('#view').innerHTML = `<div class="card card-pad">${emptyState('alert', '加载失败', e.message)}</div>`; return;
  }
  if (seq !== state.renderSeq) return;
  state.myOrders = list;
  const online = new Set(['alipay', 'wxpay']);
  const statusOf = (o) => {
    if (o.status === 'pending') return online.has(o.channel) ? '待支付' : '等待确认';
    return { paid: '已支付', refunded: '已退款', closed: '已关闭', canceled: '已取消', expired: '已过期' }[o.status] || o.status;
  };
  const clsOf = (o) => {
    if (o.status === 'pending') return online.has(o.channel) ? 'badge-amber' : 'badge';
    return { paid: 'badge-green', canceled: 'badge', expired: 'badge-rose' }[o.status] || 'badge';
  };
  const pending = list.filter((o) => o.status === 'pending');
  const refundOf = (no) => (refunds || []).find((r) => r.order_no === no);
  $('#view').innerHTML = `
    <div class="page-head rise"><div><div class="eyebrow">ORDERS</div><h1 class="page-title">我的订单</h1>
      <div class="page-desc">扫码付款后把订单号或截图发给管理员，管理员确认到账后套餐会自动开通。</div></div></div>
    ${pending.length ? `<div class="notice info rise">${icon('info')}<div>你有 ${pending.length} 笔等待管理员确认的订单。已付款的把订单号或截图发给管理员；余额抵扣的请只转账差额；还没付的点「查看收款码」重新扫码。</div></div>` : ''}
    <div class="card mt16"><div class="table-wrap"><table class="table">
      <thead><tr><th>订单号</th><th>套餐</th><th>金额</th><th>渠道</th><th>状态</th><th>时间</th><th class="th-right">操作</th></tr></thead>
      <tbody>${list.map((o) => `<tr>
        <td class="mono tiny">${esc(o.order_no)}</td>
        <td>${esc(o.plan_name)}${o.quantity > 1 ? ` <span class="badge">×${o.quantity}</span>` : ''}</td>
        <td class="nowrap">¥${esc(o.amount)}${mixedOrderAmounts(o)}</td>
        <td>${esc(({manual:'手动/扫码',alipay:'支付宝',wxpay:'微信',balance:'余额支付'})[o.channel] || o.channel)}</td>
        <td><span class="badge ${clsOf(o)}">${statusOf(o)}</span></td>
        <td class="tiny muted">${new Date(o.created_at * 1000).toLocaleString('zh-CN')}</td>
        <td class="th-right"><div class="table-actions">
          ${o.status === 'pending' ? `<button class="btn btn-sm ${online.has(o.channel) ? 'btn-primary' : ''}" data-order-pay="${esc(o.order_no)}">${online.has(o.channel) ? '继续支付' : '查看收款码'}</button>
            <button class="btn btn-sm btn-ghost" data-order-cancel="${esc(o.order_no)}">取消</button>` : ''}
          ${o.status === 'paid' && o.kind !== 'topup' && !refundOf(o.order_no)
            ? `<button class="btn btn-sm btn-ghost" data-refund-request="${esc(o.order_no)}">申请退款</button>` : ''}
          ${(() => { const r = refundOf(o.order_no);
            return r ? `<span class="badge ${r.status === 'approved' ? 'badge-green' : r.status === 'rejected' ? 'badge-rose' : 'badge-amber'}">${{approved:'已退款',rejected:'退款被拒',pending:'退款待审',awaiting_payout:'已审核，待打款',legacy_review:'历史退款需人工核对'}[r.status] || esc(r.status)}</span>` : ''; })()}
        </div></td>
      </tr>`).join('') || `<tr><td colspan="7">${emptyState('list', '还没有订单', '去套餐页挑一个吧。')}</td></tr>`}</tbody>
    </table></div></div>`;
}

/* ================================================================== */
/* wallet (余额) & refunds                                             */
/* ================================================================== */
async function renderWallet() {
  if (!state.me) { renderAuth(); return; }
  const seq = ++state.renderSeq;
  $('#view').innerHTML = loadingView('我的钱包');
  let d;
  try { d = await api('/api/wallet'); } catch (e) {
    $('#view').innerHTML = `<div class="card card-pad">${emptyState('alert', '加载失败', e.message)}</div>`; return;
  }
  if (seq !== state.renderSeq) return;
  state.wallet = d;
  const pending = d.pending_topups || [];
  $('#view').innerHTML = `
    <div class="page-head rise"><div><div class="eyebrow">WALLET</div><h1 class="page-title">我的钱包</h1>
      <div class="page-desc">余额可直接购买套餐；选择退至余额的退款会退到这里。</div></div></div>
    <div class="card card-pad rise rise-2">
      <div class="row-between"><div class="tiny muted">当前余额</div>
        ${(d.channels || []).length ? `<button class="btn btn-sm btn-primary" data-act="topup-open">${icon('plus')}充值</button>` : '<span class="tiny muted">暂未开放充值</span>'}</div>
      <div style="font-size:34px;font-weight:750;letter-spacing:-.02em;margin:6px 0">¥${esc(d.balance)}</div>
      ${pending.length ? `<div class="notice" style="margin-top:8px;border-color:rgba(251,191,36,.35);color:var(--amber)">${icon('alert')}<div>有 ${pending.length} 笔充值等待管理员确认。</div></div>` : ''}
    </div>
    ${pending.length ? `<div class="section-head mt24"><div class="section-title">${icon('wallet')}待确认充值</div></div>
      <div class="card"><div class="table-wrap"><table class="table">
        <thead><tr><th>订单号</th><th>金额</th><th>渠道</th><th>时间</th><th class="th-right">操作</th></tr></thead>
        <tbody>${pending.map((o) => `<tr>
          <td class="mono tiny">${esc(o.order_no)}</td><td class="mono">¥${esc(o.amount)}</td>
          <td>${o.channel === 'manual' ? '扫码' : o.channel === 'alipay' ? '支付宝' : '微信'}</td>
          <td class="tiny muted">${new Date(o.created_at * 1000).toLocaleString('zh-CN')}</td>
          <td class="th-right"><button class="btn btn-sm" data-topup-pay="${esc(o.order_no)}">查看收款码</button></td>
        </tr>`).join('')}</tbody></table></div></div>` : ''}
    <div class="section-head mt24"><div class="section-title">${icon('list')}收支明细</div></div>
    <div class="card"><div class="table-wrap"><table class="table">
      <thead><tr><th>类型</th><th>金额</th><th>余额</th><th>说明</th><th>时间</th></tr></thead>
      <tbody>${(d.txns || []).map((t) => `<tr>
        <td>${esc(t.kind_label)}</td>
        <td class="mono" style="color:${t.positive ? 'var(--green)' : 'var(--rose)'}">${t.positive ? '+' : '-'}¥${esc(t.amount)}</td>
        <td class="mono tiny muted">¥${(t.balance_after_cents / 100).toFixed(2)}</td>
        <td class="tiny">${esc(t.note)}</td>
        <td class="tiny muted">${new Date(t.created_at * 1000).toLocaleString('zh-CN')}</td>
      </tr>`).join('') || `<tr><td colspan="5">${emptyState('wallet', '还没有流水记录')}</td></tr>`}</tbody></table></div></div>`;
}

function openTopupModal() {
  const channels = (state.wallet && state.wallet.channels) || [];
  if (!channels.length) { toast('暂未开放充值', 'error'); return; }
  const labels = { manual: '扫码转账（管理员确认）', alipay: '支付宝', wxpay: '微信支付' };
  openModal({
    title: '充值余额', body: `<div class="stack" style="gap:14px">
      <div class="field"><label>金额（元）</label>
        <div class="row wrap" style="gap:8px;margin-bottom:8px">
          ${[10, 20, 50, 100, 200].map((v) => `<button class="btn btn-sm" data-topup-amt="${v}">¥${v}</button>`).join('')}
        </div>
        <input class="input" id="topup-amount" type="number" min="1" step="0.01" value="20"></div>
      <div class="field"><label>支付方式</label>
        <div class="row wrap" style="gap:8px">
          ${channels.filter((c) => Object.hasOwn(labels, c)).map((c, i) => `<label class="pay-channel"><input type="radio" name="topup-ch" value="${c}" ${i === 0 ? 'checked' : ''}><span>${labels[c]}</span></label>`).join('')}
        </div></div>
      <div class="notice info">${icon('info')}<div>扫码转账后把订单号或截图发给管理员；在线支付会自动到账。</div></div>
    </div>`,
    foot: `<button class="btn btn-ghost" data-modal-close>取消</button><button class="btn btn-primary" id="topup-go">去支付</button>`,
    onMount(root) {
      root.querySelectorAll('[data-topup-amt]').forEach((b) => b.addEventListener('click', () => {
        root.querySelector('#topup-amount').value = b.dataset.topupAmt;
      }));
      root.querySelector('#topup-go').addEventListener('click', async () => {
        const amount = Number(root.querySelector('#topup-amount').value || 0);
        const channel = root.querySelector('input[name=topup-ch]:checked')?.value;
        if (!channel) return;
        if (!(amount > 0)) { toast('请输入金额', 'error'); return; }
        try {
          const res = await api('/api/wallet/topup', { method: 'POST', body: { amount, channel } });
          closeModal();
          if (channel === 'manual') openManualPay(res);
          else openPayQr(res);
          renderWallet();
        } catch (e) { toast(e.message, 'error'); }
      });
    },
  });
}

async function openRefundModal(order) {
  // 可用方式由后端按「订单渠道 + 商户凭据是否配置」给出：
  // 在线渠道未接入时不会出现「原路退回」，改为收款码
  let methods = order.refund_methods;
  if (!Array.isArray(methods) || !methods.length) {
    try {
      const list = await api('/api/orders');
      const fresh = (list || []).find((o) => o.order_no === order.order_no);
      if (fresh && Array.isArray(fresh.refund_methods)) methods = fresh.refund_methods;
    } catch (e) { /* ignore */ }
  }
  if (!Array.isArray(methods) || !methods.length) {
    methods = [{ v: 'balance', label: '退至余额', desc: '退回钱包余额' }];
  }
  openModal({
    title: '申请退款', sub: `订单 ${order.order_no}`,
    body: `<div class="stack" style="gap:14px">
      <div class="card card-pad" style="background:var(--panel-2)">
        <div class="row-between"><span>套餐</span><b>${esc(order.plan_name)}</b></div>
        <div class="row-between"><span>金额</span><b class="mono">¥${esc(order.amount)}</b></div>
        <div class="row-between"><span>支付方式</span><span class="tiny">${{manual:'扫码转账',alipay:'支付宝',wxpay:'微信支付',balance:'余额支付'}[order.channel] || '其他'}</span></div>
      </div>
      <div class="field"><label>退款方式</label>
        <div class="stack" style="gap:8px">
          ${methods.map((m, i) => `<label class="pay-channel"><input type="radio" name="refund-method" value="${m.v}" ${i === 0 ? 'checked' : ''}><span>${m.label}<em>${m.desc}</em></span></label>`).join('')}
        </div></div>
      <div class="field" id="refund-qr-wrap" style="display:none">
        <label>收款码</label>
        <div class="row" style="gap:8px;align-items:center">
          <img id="refund-qr-preview" class="qr-thumb" style="display:none" alt="收款码预览">
          <div class="stack" style="gap:6px;flex:1">
            <input type="file" accept="image/png,image/jpeg,image/webp" id="refund-qr-file" style="display:none">
            <button class="btn btn-sm" type="button" data-act="refund-qr-pick">上传收款码</button>
            <div class="hint">PNG/JPEG/WebP，≤ 3MB；管理员会按此码转账。</div>
          </div>
        </div>
      </div>
      <div class="field"><label>退款理由</label><textarea class="textarea" id="refund-reason" style="min-height:80px" placeholder="例如：买错了套餐 / 重复购买"></textarea></div>
    </div>`,
    foot: `<button class="btn btn-ghost" data-modal-close>取消</button><button class="btn btn-primary" id="refund-go">提交申请</button>`,
    onMount(root) {
      let qrData = '';
      const syncMethod = () => {
        const m = root.querySelector('input[name=refund-method]:checked').value;
        root.querySelector('#refund-qr-wrap').style.display = m === 'qr' ? '' : 'none';
      };
      root.querySelectorAll('input[name=refund-method]').forEach((r) => r.addEventListener('change', syncMethod));
      root.querySelector('[data-act="refund-qr-pick"]')?.addEventListener('click', () => root.querySelector('#refund-qr-file').click());
      root.querySelector('#refund-qr-file')?.addEventListener('change', async (ev) => {
        const f = ev.target.files && ev.target.files[0];
        if (!f) return;
        if (f.size > 3 * 1024 * 1024) { toast('图片不能超过 3 MB', 'error'); return; }
        qrData = await new Promise((res, rej) => { const r = new FileReader(); r.onload = () => res(r.result); r.onerror = rej; r.readAsDataURL(f); });
        const img = root.querySelector('#refund-qr-preview');
        img.src = qrData; img.style.display = '';
      });
      root.querySelector('#refund-go').addEventListener('click', async () => {
        const reason = root.querySelector('#refund-reason').value.trim();
        const method = root.querySelector('input[name=refund-method]:checked').value;
        if (reason.length < 2) { toast('请填写退款理由', 'error'); return; }
        if (method === 'qr' && !qrData) { toast('请上传收款码', 'error'); return; }
        try {
          await api('/api/refunds', { method: 'POST', body: { order_no: order.order_no, reason, refund_method: method, qr_account: qrData } });
          toast('已提交，等待管理员审批', 'success'); closeModal(); renderMyOrders();
        } catch (e) { toast(e.message, 'error'); }
      });
    },
  });
}

async function renderAdminRefunds() {
  if (!isAdmin()) { location.hash = '#/dashboard'; return; }
  const seq = ++state.renderSeq;
  $('#view').innerHTML = loadingView('退款审核');
  let list, topups;
  try { [list, topups] = await Promise.all([api('/api/admin/refunds'), api('/api/admin/topups')]); }
  catch (e) { $('#view').innerHTML = `<div class="card card-pad">${emptyState('alert', '加载失败', e.message)}</div>`; return; }
  if (seq !== state.renderSeq) return;
  const pendingTopups = (topups || []).filter((o) => o.status === 'pending');
  const st = { pending: '待审批', awaiting_payout: '已审核，待打款', approved: '已退款', rejected: '已拒绝', legacy_review: '历史退款需人工核对' };
  const cl = { pending: 'badge-amber', awaiting_payout: 'badge-blue', approved: 'badge-green', rejected: 'badge-rose' };
  $('#view').innerHTML = `
    ${adminHead('REFUNDS', '退款与充值审核', '余额退款在审批通过时到账；外部退款需实际打款后再确认。退款完成时收回本单权益。',
      `<button class="btn" data-act="admin-refresh">${icon('refresh')}刷新</button>`)}
    <div class="section-head"><div class="section-title">${icon('wallet')}待确认充值（${pendingTopups.length}）</div></div>
    <div class="card"><div class="table-wrap"><table class="table">
      <thead><tr><th>订单号</th><th>用户</th><th>金额</th><th>渠道</th><th>时间</th><th class="th-right">操作</th></tr></thead>
      <tbody>${pendingTopups.map((o) => `<tr>
        <td class="mono tiny">${esc(o.order_no)}</td><td>${esc(o.username || '-')}</td>
        <td class="mono">¥${(o.amount_cents / 100).toFixed(2)}</td>
        <td>${o.channel === 'manual' ? '扫码' : o.channel === 'alipay' ? '支付宝' : '微信'}</td>
        <td class="tiny muted">${new Date(o.created_at * 1000).toLocaleString('zh-CN')}</td>
        <td class="th-right"><div class="table-actions">
          <button class="btn btn-sm btn-primary" data-topup-paid="${esc(o.order_no)}">确认到账</button>
          <button class="btn btn-sm btn-ghost" data-topup-cancel="${esc(o.order_no)}">关闭</button>
        </div></td></tr>`).join('') || `<tr><td colspan="6">${emptyState('wallet', '没有待确认的充值')}</td></tr>`}</tbody>
    </table></div></div>
    <div class="section-head mt28"><div class="section-title">${icon('list')}退款申请</div></div>
    <div class="card"><div class="table-wrap"><table class="table">
      <thead><tr><th>订单号</th><th>用户</th><th>金额</th><th>方式</th><th>理由</th><th>状态</th><th>时间</th><th class="th-right">操作</th></tr></thead>
      <tbody>${list.map((r) => `<tr>
        <td class="mono tiny">${esc(r.order_no)}</td><td>${esc(r.username || '-')}</td>
        <td class="mono">¥${esc(r.amount)}${r.external_refund_cents > 0 && r.wallet_refund_cents > 0
          ? `<div class="tiny muted">外部退 ¥${esc(r.external_refund)}<br>余额退 ¥${esc(r.wallet_refund)}</div>` : ''}</td>
        <td><div class="stack" style="gap:4px">${esc(r.refund_method_label || '退至余额')}
          ${r.refund_method === 'qr' && r.qr_account ? `<img src="${r.qr_account}" class="qr-thumb" style="width:48px;height:48px;cursor:zoom-in" data-refund-qr="${r.id}" alt="收款码">` : ''}
        </div></td>
        <td class="tiny" style="max-width:200px">${esc(r.reason)}</td>
        <td><span class="badge ${cl[r.status] || 'badge'}">${st[r.status] || r.status}</span>
          ${r.admin_note ? `<div class="tiny muted">${esc(r.admin_note)}</div>` : ''}</td>
        <td class="tiny muted">${new Date(r.created_at * 1000).toLocaleDateString('zh-CN')}</td>
        <td class="th-right"><div class="table-actions">
          ${r.status === 'pending' ? `<button class="btn btn-sm btn-primary" data-refund-approve="${r.id}">同意退款</button>
            <button class="btn btn-sm btn-ghost" data-refund-reject="${r.id}">拒绝</button>` : ''}
          ${r.status === 'awaiting_payout' ? `<button class="btn btn-sm btn-primary" data-refund-confirm="${r.id}">确认已打款</button>` : ''}
        </div></td></tr>`).join('') || `<tr><td colspan="8">${emptyState('inbox', '没有退款申请')}</td></tr>`}</tbody>
    </table></div></div>`;
  state.adminRefunds = list;
  state.adminTopups = topups || [];
}

/* ---------------- 公告中心（右上角铃铛） ---------------- */
async function openAnnouncementCenter() {
  let list;
  try { list = await api('/api/announcements/all'); } catch (e) {
    toast(e.message, 'error'); return;
  }
  if (!list || !list.length) {
    toast('暂无公告', 'info'); return;
  }
  const fmt = (ts) => new Date(ts * 1000).toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' });
  openModal({
    title: '公告中心', sub: `共 ${list.length} 条公告，按时间从新到旧排列`,
    xwide: true,
    body: `<div class="ann-list">${list.map((a) => `
      <div class="ann-item">
        <div class="ann-item-head">
          <div class="ann-item-title">${esc(a.title || '（无标题）')}</div>
          <span class="tiny muted nowrap">${fmt(a.created_at)}</span>
        </div>
        ${a.body ? `<div class="ann-item-body">${esc(a.body).replace(/\n/g, '<br>')}</div>` : ''}

      </div>`).join('')}</div>`,
    foot: `<button class="btn btn-ghost" data-modal-close>关闭</button>`,
  });
}

/* ================================================================== */
/* 站内私信                                                            */
/* ================================================================== */
function giftCard(gifts) {
  if (!gifts || !gifts.length) return '';
  return `<div class="gift-box" style="margin-top:8px">${gifts.map((g) => {
    const active = g.status === 'active';
    const claimed = g.claimed;
    let action = '';
    if (active) action = '<span class="badge badge-green">已生效</span>';
    else if (g.claim_expired) action = '<span class="badge badge-rose">已超领取期限</span>';
    else if (!claimed) action = `<button class="btn btn-sm btn-primary" data-gift-claim="${g.id}">${icon('download')}领取</button>`;
    else action = `<button class="btn btn-sm btn-primary" data-gift-use="${g.id}">${icon('check')}使用</button>`;
    const meta = [];
    if (g.claim_until && !active) meta.push(`领取期限 ${new Date(g.claim_until * 1000).toLocaleDateString('zh-CN')}`);
    if (g.active_days) meta.push(active ? `${g.active_days} 天后过期` : `启用后 ${g.active_days} 天有效`);
    return `<div class="gift-item">
      <div class="gift-icon">${icon('gift')}</div>
      <div class="grow"><div class="gift-title">${esc(g.kind_label)} · ${esc(g.value_text)}</div>
        <div class="tiny muted">${esc(g.title || '')}${meta.length ? ' · ' + meta.join(' · ') : ''}</div></div>
      <div>${action}</div>
    </div>`;
  }).join('')}</div>`;
}

async function renderMessages() {
  if (!state.me) { renderAuth(); return; }
  const seq = ++state.renderSeq;
  $('#view').innerHTML = loadingView('消息');
  let d;
  try { d = await api('/api/messages'); } catch (e) {
    $('#view').innerHTML = `<div class="card card-pad">${emptyState('alert', '加载失败', e.message)}</div>`; return;
  }
  if (seq !== state.renderSeq) return;
  const list = d.messages || [];
  $('#view').innerHTML = `
    <div class="page-head rise"><div><div class="eyebrow">MESSAGES</div><h1 class="page-title">消息</h1>
      <div class="page-desc">管理员发给你的站内消息（退款进度、通知等）。</div></div>
      ${list.length ? `<button class="btn" data-act="messages-read-all">${icon('check')}全部已读</button>` : ''}</div>
    ${list.length ? `<div class="card mt16"><div class="table-wrap"><table class="table">
      <thead><tr><th>标题</th><th>内容</th><th>发送方</th><th>时间</th><th class="th-right">状态</th></tr></thead>
      <tbody>${list.map((m) => `<tr class="${m.read ? '' : 'unread-row'}">
        <td class="nowrap" style="font-weight:${m.read ? '500' : '700'}">${esc(m.title)}</td>
        <td class="tiny" style="max-width:360px;white-space:pre-wrap">${esc(m.body)}${giftCard(m.gifts || [])}</td>
        <td class="nowrap tiny">${esc(m.sender_name || '系统')}</td>
        <td class="nowrap tiny muted">${new Date(m.created_at * 1000).toLocaleString('zh-CN')}</td>
        <td class="th-right">${m.read ? '<span class="tiny muted">已读</span>' : `<button class="btn btn-sm" data-msg-read="${m.id}">${icon('check')}标记已读</button>`}</td>
      </tr>`).join('')}</tbody></table></div></div>`
      : `<div class="card card-pad">${emptyState('mail', '暂无消息', '管理员发来的消息会显示在这里。')}</div>`}`;
}

/* ---------------- 验证邮箱（账户页补验证） ---------------- */
function openBindEmailModal() {
  openModal({
    title: '绑定邮箱', sub: '绑定后可用于邮箱验证码登录与找回',
    body: `<div class="stack" style="gap:14px">
      <div class="notice info">${icon('info')}<div>填写邮箱 → 获取验证码 → 输入验证码完成验证。验证后可用于「邮箱验证码登录」。</div></div>
      <div class="field"><label>邮箱</label>
        <input class="input" id="bind-email" type="email" autocomplete="email" placeholder="you@example.com"></div>
      <div class="field"><label>验证码</label>
        <div class="row" style="gap:8px">
          <input class="input" id="bind-code" inputmode="numeric" maxlength="6" placeholder="6 位验证码" style="flex:1">
          <button class="btn" id="bind-send">获取验证码</button>
        </div>
        <div class="hint" id="bind-hint"></div></div>
    </div>`,
    foot: `<button class="btn btn-ghost" data-modal-close>取消</button>
      <button class="btn btn-primary" id="bind-go">${icon('check')}绑定并验证</button>`,
    onMount(root) {
      const emailInput = root.querySelector('#bind-email');
      const codeInput = root.querySelector('#bind-code');
      const sendBtn = root.querySelector('#bind-send');
      const hint = root.querySelector('#bind-hint');
      let boundEmail = '';

      const ensureBound = async () => {
        const email = emailInput.value.trim();
        if (!email) { toast('请填写邮箱', 'error'); return ''; }
        if (boundEmail === email) return email;
        await api('/api/auth/email/bind', { method: 'POST', body: { email } });
        boundEmail = email;
        if (state.me) state.me.email = email;
        return email;
      };

      sendBtn.addEventListener('click', async () => {
        sendBtn.dataset.loading = 'true';
        try {
          const email = await ensureBound();
          if (!email) return;
          const r = await api('/api/auth/email/verify-code', { method: 'POST', body: { email } });
          let left = (r && r.interval) || 60;
          sendBtn.disabled = true; sendBtn.textContent = `${left}s 后重发`;
          const t = setInterval(() => {
            left -= 1;
            if (left <= 0) { clearInterval(t); sendBtn.disabled = false; sendBtn.textContent = '获取验证码'; }
            else sendBtn.textContent = `${left}s 后重发`;
          }, 1000);
          if (hint) hint.textContent = '验证码已发送，请查收收件箱（含垃圾邮件）。';
        } catch (e) { toast(e.message, 'error'); }
        finally { sendBtn.dataset.loading = 'false'; }
      });

      root.querySelector('#bind-go').addEventListener('click', async () => {
        const code = codeInput.value.trim();
        if (!code) { toast('请输入验证码', 'error'); return; }
        const btn = root.querySelector('#bind-go');
        btn.dataset.loading = 'true';
        try {
          const email = await ensureBound();
          if (!email) return;
          await api('/api/auth/email/verify', { method: 'POST', body: { email, code } });
          toast('邮箱已绑定并验证', 'success');
          closeModal();
          await refreshMe();
          renderAccount();
        } catch (e) { toast(e.message, 'error'); }
        finally { btn.dataset.loading = 'false'; }
      });
    },
  });
}

function openVerifyEmailModal() {
  const email = state.me && state.me.email;
  if (!email) { toast('请先在注册时填写邮箱', 'error'); return; }
  openModal({
    title: '验证邮箱', sub: email,
    body: `<div class="stack" style="gap:14px">
      <div class="notice info">${icon('info')}<div>验证码将发送到 <b>${esc(email)}</b>。</div></div>
      <div class="field"><label>验证码</label>
        <div class="row" style="gap:8px">
          <input class="input" id="verify-code" inputmode="numeric" maxlength="6" placeholder="6 位验证码" style="flex:1">
          <button class="btn" id="verify-send">发送验证码</button>
        </div>
        <div class="hint" id="verify-hint"></div></div>
    </div>`,
    foot: `<button class="btn btn-ghost" data-modal-close>取消</button><button class="btn btn-primary" id="verify-go">验证</button>`,
    onMount(root) {
      root.querySelector('#verify-send').addEventListener('click', async () => {
        const btn = root.querySelector('#verify-send');
        btn.dataset.loading = 'true';
        try {
          const r = await api('/api/auth/email/verify-code', { method: 'POST', body: { email } });
          let left = (r && r.interval) || 60;
          btn.disabled = true; btn.textContent = `${left}s 后重发`;
          const t = setInterval(() => {
            left -= 1;
            if (left <= 0) { clearInterval(t); btn.disabled = false; btn.textContent = '发送验证码'; }
            else btn.textContent = `${left}s 后重发`;
          }, 1000);
        } catch (e) { toast(e.message, 'error'); }
        finally { btn.dataset.loading = 'false'; }
      });
      root.querySelector('#verify-go').addEventListener('click', async () => {
        const code = root.querySelector('#verify-code').value.trim();
        if (!code) { toast('请输入验证码', 'error'); return; }
        try {
          await api('/api/auth/email/verify', { method: 'POST', body: { email, code } });
          toast('邮箱已验证', 'success'); closeModal(); await refreshMe(); renderAccount();
        } catch (e) { toast(e.message, 'error'); }
      });
    },
  });
}

/* ================================================================== */
/* 每日签到（日历）                                                    */
/* ================================================================== */
async function renderCheckin() {
  if (!state.me) { renderAuth(); return; }
  const seq = ++state.renderSeq;
  $('#view').innerHTML = loadingView('签到');
  let d;
  try { d = await api('/api/checkin'); } catch (e) {
    $('#view').innerHTML = `<div class="card card-pad">${emptyState('alert', '加载失败', e.message)}</div>`; return;
  }
  if (seq !== state.renderSeq) return;
  const [y, m] = d.month.split('-').map(Number);
  const firstDow = new Date(y, m - 1, 1).getDay(); // 0=周日
  const cells = [];
  for (let i = 0; i < firstDow; i++) cells.push('');
  for (let day = 1; day <= d.days; day++) cells.push(day);
  $('#view').innerHTML = `
    <div class="page-head rise"><div><div class="eyebrow">CHECK-IN</div><h1 class="page-title">每日签到</h1>
      <div class="page-desc">每天签到一次，连续签到可得更多奖励。</div></div>
      <button class="btn btn-primary" data-act="checkin-do" ${d.signed_today ? 'disabled' : ''}>${d.signed_today ? '今日已签到' : '立即签到'}</button></div>
    <div class="grid g2 mt16">
      <div class="card card-pad">
        <div class="row-between"><div class="section-title">${icon('calendar')}${d.month} 签到日历</div>
          <span class="badge badge-accent">已签到 ${d.count} 天</span></div>
        <div class="cal-grid" style="margin-top:14px">
          ${['日','一','二','三','四','五','六'].map((w) => `<div class="cal-head">${w}</div>`).join('')}
          ${cells.map((day) => day === ''
            ? `<div class="cal-cell"></div>`
            : `<div class="cal-cell ${d.signed[d.month + '-' + String(day).padStart(2,'0')] ? 'signed' : ''} ${day === new Date().getDate() ? 'today' : ''}">${day}${d.signed[d.month + '-' + String(day).padStart(2,'0')] ? `${icon('check')}` : ''}</div>`).join('')}
        </div>
      </div>
      <div class="card card-pad">
        <div class="section-title">${icon('gift')}签到奖励</div>
        <div class="kv" style="margin-top:10px"><span class="k">转存容量范围</span><span class="v">${esc(d.reward_text)}</span></div>
        <div class="kv"><span class="k">下载流量范围</span><span class="v">${esc(d.egress_reward_text || '无')}</span></div>
        <div class="kv"><span class="k">连续签到</span><span class="v">${d.streak || 0} 天</span></div>
        <div class="kv"><span class="k">本月已签到</span><span class="v">${d.count} 天</span></div>
        <div class="notice info" style="margin-top:12px">${icon('info')}<div>签到奖励分「转存容量」和「下载流量」两类，各自在范围内随机，连续签到越久越容易抽到接近上限；发放为券后到「我的券」点击使用才会生效。</div></div>
      </div>
    </div>
    <div class="section-head mt28"><div class="section-title">${icon('list')}签到记录</div><span class="tiny muted">共 ${(d.history || []).length} 条</span></div>
    <div class="card"><div class="table-wrap"><table class="table">
      <thead><tr><th>日期</th><th>转存容量</th><th>下载流量</th><th class="th-right">状态</th></tr></thead>
      <tbody>${(d.history || []).map((h) => `<tr>
        <td class="nowrap">${esc(h.day)}</td>
        <td class="mono">${h.reward_bytes ? esc(h.reward_text) : '—'}</td>
        <td class="mono">${h.egress_bytes ? esc(h.egress_text) : '—'}</td>
        <td class="th-right"><span class="badge badge-green">已签到</span></td>
      </tr>`).join('') || `<tr><td colspan="4">${emptyState('calendar', '还没有签到记录', '点击上方「立即签到」开始。')}</td></tr>`}</tbody>
    </table></div></div>`;
}

/* ================================================================== */
/* 每日抽奖（大转盘）                                                  */
/* ================================================================== */
async function renderLottery() {
  if (!state.me) { renderAuth(); return; }
  const seq = ++state.renderSeq;
  $('#view').innerHTML = loadingView('抽奖');
  let d;
  try { d = await api('/api/lottery'); } catch (e) {
    $('#view').innerHTML = `<div class="card card-pad">${emptyState('alert', '加载失败', e.message)}</div>`; return;
  }
  if (seq !== state.renderSeq) return;
  const prizes = d.prizes || [];
  const seg = 360 / Math.max(1, prizes.length);
  const fs = prizes.length <= 4 ? 14 : prizes.length <= 6 ? 12 : 10;
  $('#view').innerHTML = `
    <div class="page-head rise"><div><div class="eyebrow">LOTTERY</div><h1 class="page-title">每日抽奖</h1>
      <div class="page-desc">每天一次机会，点击转盘中央按钮开始抽奖。</div></div></div>
    <div class="card card-pad" style="display:flex;flex-direction:column;align-items:center;gap:14px">
      <div class="wheel-wrap">
        <div class="wheel-pointer"></div>
        <svg viewBox="0 0 300 300" class="wheel" id="wheel-svg">
          <defs id="wheel-defs"></defs>
          <g id="wheel-segs"></g>
          <circle cx="150" cy="150" r="146" fill="none" stroke="var(--amber)" stroke-width="4"></circle>
          <circle cx="150" cy="150" r="46" fill="url(#hub-grad)" stroke="#fff" stroke-width="3" style="filter:drop-shadow(0 2px 4px rgba(0,0,0,.3))"></circle>
        </svg>
        <button class="wheel-hub" id="spin-btn" data-act="lottery-do" ${d.drawn_today ? 'disabled' : ''}>${d.drawn_today ? '已抽' : '抽奖'}</button>
      </div>
      <div id="lottery-result"></div>
      <div class="notice info" style="max-width:520px">${icon('info')}<div>抽中的容量会自动发放为「容量券」，到「我的券」点击使用后生效。每天仅可抽一次。</div></div>
    </div>
    <div class="section-head mt28"><div class="section-title">${icon('list')}抽奖记录</div><span class="tiny muted">共 ${(d.history || []).length} 条</span></div>
    <div class="card"><div class="table-wrap"><table class="table">
      <thead><tr><th>时间</th><th>中奖奖项</th><th>转存容量</th><th>下载流量</th></tr></thead>
      <tbody>${(d.history || []).map((h) => `<tr>
        <td class="nowrap tiny muted">${new Date(h.created_at * 1000).toLocaleString('zh-CN')}</td>
        <td><b>${esc(h.prize_name)}</b></td>
        <td class="mono">${h.bytes ? esc(h.text) : '—'}</td>
        <td class="mono">${h.egress_bytes ? esc(h.egress_text) : '—'}</td>
      </tr>`).join('') || `<tr><td colspan="4">${emptyState('gift', '还没有抽奖记录', '点击转盘中央按钮开始抽奖。')}</td></tr>`}</tbody>
    </table></div></div>`;
  // 画转盘
  const svg = $('#wheel-svg');
  if (svg) {
    const defs = $('#wheel-defs');
    const g = $('#wheel-segs');
    const palette = [
      ['#FF6B6B','#EE5253'], ['#0ABDE3','#48DBFB'], ['#FECA57','#FF9F43'],
      ['#A29BFE','#6C5CE7'], ['#FF9FF3','#F368E0'], ['#1DD1A1','#10AC84'],
      ['#54A0FF','#2E86DE'], ['#FF9F43','#EE5A24'],
    ];
    let defsHtml = `<linearGradient id="hub-grad" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffe08a"/><stop offset="1" stop-color="#f5a623"/></linearGradient>`;
    let html = '';
    prizes.forEach((p, i) => {
      const c = palette[i % palette.length];
      const gid = `seg-g${i}`;
      defsHtml += `<linearGradient id="${gid}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="${c[0]}"/><stop offset="1" stop-color="${c[1]}"/></linearGradient>`;
      const a0 = (i * seg - 90) * Math.PI / 180;
      const a1 = ((i + 1) * seg - 90) * Math.PI / 180;
      const x0 = 150 + 145 * Math.cos(a0), y0 = 150 + 145 * Math.sin(a0);
      const x1 = 150 + 145 * Math.cos(a1), y1 = 150 + 145 * Math.sin(a1);
      const big = seg > 180 ? 1 : 0;
      const mid = (i * seg + seg / 2) - 90;
      html += `<path d="M150 150 L${x0} ${y0} A145 145 0 ${big} 1 ${x1} ${y1} Z" fill="url(#${gid})" stroke="#fff" stroke-width="1"></path>`;
      // 文字用屏幕水平方向定位在扇区中线半径上，保证任何角度都清晰可读
      const name = (p.name || '奖项').slice(0, 6);
      const gb = (b) => (b >= 1073741824 ? (b / 1073741824).toFixed(1) + 'G' : Math.round(b / 1048576) + 'M');
      const sub = [];
      // 奖项名里已经写了数量时不再重复显示
      if (!/\d/.test(name)) {
        if (p.bytes > 0) sub.push('转存 ' + gb(p.bytes));
        if (p.egress_bytes > 0) sub.push('下载 ' + gb(p.egress_bytes));
      }
      const midRad = (i * seg + seg / 2 - 90) * Math.PI / 180;
      const cos = Math.cos(midRad), sin = Math.sin(midRad);
      const rText = 100;
      const tx = 150 + rText * cos;
      const ty = 150 + rText * sin;
      const lines = [];
      const small = Math.max(9, fs - 4);
      const total = (name ? 1 : 0) + sub.length;
      const gap = small + 2;
      let cursor = -((total - 1) * gap) / 2;
      if (name) { lines.push({ text: name, size: fs, weight: 800, dy: cursor }); cursor += gap; }
      for (const t of sub) { lines.push({ text: t, size: small, weight: 600, dy: cursor }); cursor += gap; }
      for (const ln of lines) {
        html += `<text x="${tx}" y="${ty + ln.dy}" text-anchor="middle" dominant-baseline="middle"
          fill="#ffffff" font-size="${ln.size}" font-weight="${ln.weight}"
          stroke="rgba(0,0,0,.5)" stroke-width="3" paint-order="stroke" stroke-linejoin="round"
          style="pointer-events:none">${esc(ln.text)}</text>`;
      }
    });
    defs.innerHTML = defsHtml;
    g.innerHTML = html;
  }
  // 转盘旋转动画
  const spinBtn = $('#spin-btn');
  spinBtn && spinBtn.addEventListener('click', async () => {
    spinBtn.disabled = true;
    try {
      const r = await api('/api/lottery', { method: 'POST' });
      const idx = prizes.findIndex((p) => p.id === r.prize.id);
      // 指针固定在正上方(-90°)。把目标扇区中心转到 -90° 需要的旋转量：
      // midDeg + R ≡ -90  →  R ≡ -(midDeg + 90) = 90 - (idx*seg + seg/2)
      const center = idx * seg + seg / 2;
      const need = ((360 - center) % 360 + 360) % 360;
      const target = 360 * 6 + need;
      const wheel = $('#wheel-svg');
      if (wheel) {
        wheel.style.transition = 'transform 4.5s cubic-bezier(.12,.8,.18,1)';
        wheel.style.transform = `rotate(${target}deg)`;
      }
      setTimeout(() => {
        const res = $('#lottery-result');
        if (res) res.innerHTML = `<div class="notice ok">${icon('checkCircle')}<div>恭喜抽中「${esc(r.prize.name)}」${r.prize.bytes > 0 ? ' · 转存 ' + esc(r.prize.text) : ''}${r.prize.egress_bytes > 0 ? ' · 下载 ' + esc(r.prize.egress_text) : ''}，券已发放！</div></div>`;
        spinBtn.textContent = '已抽';
      }, 4700);
    } catch (e) { toast(e.message, 'error'); spinBtn.disabled = false; }
  });
}

/* ================================================================== */
/* 管理员：签到/抽奖配置                                              */
/* ================================================================== */
async function renderAdminDaily() {
  if (!isAdmin()) { location.hash = '#/dashboard'; return; }
  const seq = ++state.renderSeq;
  $('#view').innerHTML = loadingView('签到/抽奖');
  let s, prizes;
  try { [s, prizes] = await Promise.all([api('/api/admin/settings'), api('/api/admin/lottery-prizes')]); }
  catch (e) { $('#view').innerHTML = `<div class="card card-pad">${emptyState('alert', '加载失败', e.message)}</div>`; return; }
  if (seq !== state.renderSeq) return;
  state.lotteryPrizes = prizes;
  $('#view').innerHTML = `
    ${adminHead('DAILY', '签到 / 抽奖', '配置每日签到与每日抽奖；关闭后用户界面不再显示对应入口。', '')}
    <div class="grid g2">
      <div class="card"><div class="card-head"><div class="section-title">${icon('calendar')}每日签到</div></div>
        <div class="card-body stack" style="gap:14px">
          <div class="switch-row"><div><div class="sr-title">启用每日签到</div><div class="sr-desc">关闭后用户看不到签到入口。</div></div><label class="switch"><input type="checkbox" data-set="checkin_enabled" data-kind="check" ${s.checkin_enabled !== false ? 'checked' : ''}></label></div>
          <div class="field-row"><div class="field"><label>转存容量下限（GB，0 = 不奖）</label><input class="input" type="number" min="0" step="0.1" data-set="checkin_reward_min_bytes" data-kind="gb" value="${s.checkin_reward_min_bytes ? (s.checkin_reward_min_bytes / 1073741824).toFixed(2) : 0}"></div>
            <div class="field"><label>转存容量上限（GB）</label><input class="input" type="number" min="0" step="0.1" data-set="checkin_reward_max_bytes" data-kind="gb" value="${s.checkin_reward_max_bytes ? (s.checkin_reward_max_bytes / 1073741824).toFixed(2) : 0}"></div></div>
          <div class="field-row"><div class="field"><label>下载流量下限（GB，0 = 不奖）</label><input class="input" type="number" min="0" step="0.1" data-set="checkin_egress_min_bytes" data-kind="gb" value="${s.checkin_egress_min_bytes ? (s.checkin_egress_min_bytes / 1073741824).toFixed(2) : 0}"></div>
            <div class="field"><label>下载流量上限（GB）</label><input class="input" type="number" min="0" step="0.1" data-set="checkin_egress_max_bytes" data-kind="gb" value="${s.checkin_egress_max_bytes ? (s.checkin_egress_max_bytes / 1073741824).toFixed(2) : 0}"></div></div>
          <div class="hint" style="margin-top:-6px">两类奖励各自在范围内随机；连续签到越久越容易接近上限。转存容量用于入库，下载流量用于出库下载。</div>
          <button class="btn btn-primary" data-act="settings-save">${icon('check')}保存签到设置</button>
        </div></div>
      <div class="card"><div class="card-head"><div class="section-title">${icon('gift')}每日抽奖</div></div>
        <div class="card-body stack" style="gap:14px">
          <div class="switch-row"><div><div class="sr-title">启用每日抽奖</div><div class="sr-desc">关闭后用户看不到抽奖入口。</div></div><label class="switch"><input type="checkbox" data-set="lottery_enabled" data-kind="check" ${s.lottery_enabled !== false ? 'checked' : ''}></label></div>
          <button class="btn btn-primary" data-act="settings-save">${icon('check')}保存抽奖开关</button>
        </div></div>
    </div>
    <div class="section-head mt28"><div class="section-title">${icon('gift')}抽奖奖项</div><button class="btn btn-sm btn-primary" data-act="prize-add">${icon('plus')}加奖项</button></div>
    <div class="card"><div class="table-wrap"><table class="table">
      <thead><tr><th>名称</th><th>转存容量</th><th>下载流量</th><th>权重</th><th>状态</th><th class="th-right">操作</th></tr></thead>
      <tbody id="prize-rows"></tbody></table></div></div>
    <div class="row mt16"><button class="btn btn-primary" data-act="prizes-save">${icon('check')}保存全部奖项</button></div>`;
  paintPrizeRows();
}

function paintPrizeRows() {
  const rows = $('#prize-rows');
  if (!rows) return;
  const prizes = state.lotteryPrizes || [];
  rows.innerHTML = prizes.map((p) => `<tr>
    <td><input class="input" data-pz="name" value="${esc(p.name)}" data-id="${p.id}" style="min-width:120px"></td>
    <td><input class="input" type="number" min="0" step="0.1" data-pz="bytes" value="${p.bytes ? (p.bytes / 1073741824).toFixed(2) : 0}" style="width:90px"> GB</td>
    <td><input class="input" type="number" min="0" step="0.1" data-pz="egress" value="${p.egress_bytes ? (p.egress_bytes / 1073741824).toFixed(2) : 0}" style="width:90px"> GB</td>
    <td><input class="input" type="number" min="1" data-pz="weight" value="${p.weight}" style="width:70px"></td>
    <td><span class="badge ${p.enabled ? 'badge-green' : 'badge'}">${p.enabled ? '启用' : '停用'}</span></td>
    <td class="th-right"><button class="btn btn-ghost btn-sm" data-prize-del="${p.id}">${icon('trash')}</button></td>
  </tr>`).join('') || `<tr><td colspan="6">${emptyState('gift', '还没有奖项，点击上方加奖项')}</td></tr>`;
}

/* ================================================================== */
/* 用户工单                                                            */
/* ================================================================== */
const TICKET_CATS = [['bug', '功能异常'], ['billing', '支付 / 退款'], ['quota', '额度 / 限速'],
  ['account', '账号 / 登录'], ['provider', '网盘下载'], ['other', '其他']];
const TICKET_STATUS_CLASS = { open: 'badge-amber', replied: 'badge-blue', closed: 'badge-green' };

function ticketStatusBadge(t) {
  return `<span class="badge ${TICKET_STATUS_CLASS[t.status] || ''}">${esc(t.status_label || t.status)}</span>`;
}

async function renderTickets() {
  if (!state.me) { renderAuth(); return; }
  const seq = ++state.renderSeq;
  $('#view').innerHTML = loadingView('工单');
  let d;
  try { d = await api('/api/tickets'); } catch (e) {
    $('#view').innerHTML = `<div class="card card-pad">${emptyState('alert', '加载失败', e.message)}</div>`; return;
  }
  if (seq !== state.renderSeq) return;
  const list = (d && d.tickets) || [];
  $('#view').innerHTML = `
    <div class="page-head rise"><div><div class="eyebrow">SUPPORT</div><h1 class="page-title">工单</h1>
      <div class="page-desc">遇到问题可以提交工单，管理员回复后会同时发站内消息通知你。</div></div>
      <button class="btn btn-primary" data-act="ticket-new">${icon('plus')}提交工单</button></div>
    ${list.length ? `<div class="card mt16"><div class="table-wrap"><table class="table">
      <thead><tr><th>标题</th><th>分类</th><th>状态</th><th>回复</th><th>更新时间</th></tr></thead>
      <tbody>${list.map((t) => `<tr data-ticket-open="${t.id}" style="cursor:pointer">
        <td><b>${esc(t.subject)}</b><div class="tiny muted">#${t.id}</div></td>
        <td class="nowrap tiny">${esc(t.category_label)}</td>
        <td>${ticketStatusBadge(t)}</td>
        <td class="tiny">${t.reply_count || 0} 条</td>
        <td class="nowrap tiny muted">${new Date(t.updated_at * 1000).toLocaleString('zh-CN')}</td>
      </tr>`).join('')}</tbody></table></div></div>`
      : `<div class="card mt16">${emptyState('lifeBuoy', '还没有工单', '遇到问题点击右上角「提交工单」。')}</div>`}`;
}

function openTicketNewModal() {
  openModal({
    title: '提交工单', sub: '描述越清楚，处理越快',
    body: `<div class="stack" style="gap:14px">
      <div class="field"><label>问题分类</label>
        <select class="select" id="tk-cat">${TICKET_CATS.map(([v, l]) => `<option value="${v}">${l}</option>`).join('')}</select></div>
      <div class="field"><label>标题</label>
        <input class="input" id="tk-subject" maxlength="120" placeholder="一句话说明问题，例如：夸克下载速度很慢"></div>
      <div class="field"><label>详细描述</label>
        <textarea class="textarea" id="tk-body" style="min-height:130px" placeholder="发生了什么？哪个链接/订单号？什么时间？可以看到什么提示？"></textarea></div>
    </div>`,
    foot: `<button class="btn btn-ghost" data-modal-close>取消</button>
      <button class="btn btn-primary" id="tk-submit">${icon('check')}提交工单</button>`,
    onMount(root) {
      root.querySelector('#tk-submit').addEventListener('click', async () => {
        const subject = root.querySelector('#tk-subject').value.trim();
        const body = root.querySelector('#tk-body').value.trim();
        if (!subject) { toast('请填写标题', 'error'); return; }
        if (!body) { toast('请描述问题', 'error'); return; }
        const btn = root.querySelector('#tk-submit'); btn.dataset.loading = 'true';
        try {
          await api('/api/tickets', { method: 'POST', body: {
            subject, body, category: root.querySelector('#tk-cat').value } });
          toast('工单已提交，管理员会尽快处理', 'success');
          closeModal(); renderTickets();
        } catch (e) { toast(e.message, 'error'); }
        finally { btn.dataset.loading = 'false'; }
      });
    },
  });
}

async function openTicketDetail(ticketId, admin = false) {
  let t;
  try { t = await api(admin ? `/api/admin/tickets/${ticketId}` : `/api/tickets/${ticketId}`); }
  catch (e) { toast(e.message, 'error'); return; }
  const replies = t.replies || [];
  const closed = t.status === 'closed';
  openModal({
    title: `工单 #${t.id} · ${t.subject}`, sub: `${admin ? `${esc(t.username)} · ` : ''}${esc(t.category_label)} · ${esc(t.status_label)}`,
    wide: true,
    body: `<div class="stack" style="gap:12px">
      <div class="card card-pad" style="background:var(--panel-2)">
        <div class="tiny muted" style="margin-bottom:6px">${new Date(t.created_at * 1000).toLocaleString('zh-CN')} 提交</div>
        <div style="white-space:pre-wrap;line-height:1.65">${esc(t.body)}</div>
      </div>
      ${replies.length ? replies.map((r) => `<div class="ticket-reply ${r.author_role === 'admin' ? 'from-admin' : ''}">
        <div class="tr-head"><b>${esc(r.author_name)}</b>${r.author_role === 'admin' ? '<span class="badge badge-accent">管理员</span>' : ''}
          <span class="tiny muted">${new Date(r.created_at * 1000).toLocaleString('zh-CN')}</span></div>
        <div class="tr-body">${esc(r.body)}</div>
      </div>`).join('') : '<div class="tiny muted" style="text-align:center">暂无回复</div>'}
      ${closed ? '<div class="notice info">' + icon('info') + '<div>工单已关闭。</div></div>'
        : `<div class="field"><label>${admin ? '回复用户（会同时发站内消息）' : '追加说明'}</label>
            <textarea class="textarea" id="tk-reply" style="min-height:80px" placeholder="输入回复内容…"></textarea></div>`}
    </div>`,
    foot: `${admin && !closed ? `<button class="btn btn-ghost" id="tk-close" style="margin-right:auto">${icon('x')}关闭工单</button>` : ''}
      <button class="btn btn-ghost" data-modal-close>关闭窗口</button>
      ${!closed ? `<button class="btn btn-primary" id="tk-send">${icon('send')}发送</button>` : ''}`,
    onMount(root) {
      const send = root.querySelector('#tk-send');
      if (!admin && t.unread && t.last_admin_reply_id) {
        api(`/api/tickets/${t.id}/read`, { method: 'POST', body: { reply_id: t.last_admin_reply_id } })
          .then(async () => { await refreshMe(); if (state.route === 'tickets') renderTickets(); })
          .catch((err) => toast(err.message, 'error'));
      }
      if (send) send.addEventListener('click', async () => {
        const body = root.querySelector('#tk-reply').value.trim();
        if (!body) { toast('请填写内容', 'error'); return; }
        send.dataset.loading = 'true';
        try {
          await api(admin ? `/api/admin/tickets/${t.id}/reply` : `/api/tickets/${t.id}`, {
            method: 'POST', body: { body } });
          toast('已发送', 'success');
          closeModal();
          if (admin) { await refreshMe(); renderAdminTickets(); } else { await refreshMe(); renderTickets(); }
        } catch (e) { toast(e.message, 'error'); send.dataset.loading = 'false'; }
      });
      const closeBtn = root.querySelector('#tk-close');
      if (closeBtn) closeBtn.addEventListener('click', async () => {
        try {
          await api(`/api/admin/tickets/${t.id}/close`, { method: 'POST' });
          toast('工单已关闭', 'success');
          closeModal(); await refreshMe(); renderAdminTickets();
        } catch (e) { toast(e.message, 'error'); }
      });
    },
  });
}

async function renderAdminTickets(filter = state.ticketFilter || '') {
  if (!isAdmin()) { location.hash = '#/dashboard'; return; }
  state.ticketFilter = filter;
  const seq = ++state.renderSeq;
  $('#view').innerHTML = loadingView('工单');
  let list = [];
  try {
    const d = await api('/api/admin/tickets' + (filter ? `?status=${filter}` : ''));
    list = (d && d.tickets) || [];
  } catch (e) { $('#view').innerHTML = `<div class="card card-pad">${emptyState('alert', '加载失败', e.message)}</div>`; return; }
  if (seq !== state.renderSeq) return;
  const filters = [['', '全部'], ['open', '待处理'], ['replied', '已回复'], ['closed', '已关闭']];
  $('#view').innerHTML = `
    <div class="page-head rise"><div><div class="eyebrow">TICKETS</div><h1 class="page-title">工单</h1>
      <div class="page-desc">普通用户提交的问题；回复会同时给用户发一条站内消息。</div></div>
      <button class="btn" data-act="admin-refresh">${icon('refresh')}刷新</button></div>
    <div class="row wrap" style="gap:8px;margin-bottom:12px">
      ${filters.map(([v, l]) => `<button class="btn btn-sm ${filter === v ? 'btn-primary' : ''}" data-ticket-filter="${v}">${l}</button>`).join('')}
    </div>
    ${list.length ? `<div class="card"><div class="table-wrap"><table class="table">
      <thead><tr><th>用户</th><th>标题</th><th>分类</th><th>状态</th><th>回复</th><th>更新时间</th><th class="th-right">操作</th></tr></thead>
      <tbody>${list.map((t) => `<tr data-ticket-open="${t.id}" style="cursor:pointer">
        <td class="nowrap">${esc(t.username || ('用户' + t.user_id))}</td>
        <td><b>${esc(t.subject)}</b><div class="tiny muted">#${t.id}</div></td>
        <td class="tiny nowrap">${esc(t.category_label)}</td>
        <td>${ticketStatusBadge(t)}</td>
        <td class="tiny">${t.reply_count || 0} 条</td>
        <td class="nowrap tiny muted">${new Date(t.updated_at * 1000).toLocaleString('zh-CN')}</td>
        <td class="th-right"><button class="btn btn-sm" data-ticket-open="${t.id}">${icon('mail')}查看</button></td>
      </tr>`).join('')}</tbody></table></div></div>`
      : `<div class="card">${emptyState('lifeBuoy', '没有工单', '用户提交工单后会出现在这里。')}</div>`}`;
}
