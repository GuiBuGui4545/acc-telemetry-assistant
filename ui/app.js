/* ACC MoTeC 助手 · 前端状态机
 * 数据来自 window.pywebview.api.*；外观来自 ./appearance.js。
 */
import * as AP from './appearance.js?v=0.2.1';

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

const state = {
  app: { name: 'ACC MoTeC 助手', version: '0.2.1' },
  dir: '',
  sessions: [],
  tracks: [],
  track: '',
  selected: new Set(),
  drivers: [],
  catalog: { tracks: [], cars: [] },
  carOptions: [],
  driverOptions: [],
  carFilter: new Set(),
  driverFilter: new Set(),
  showDups: false,
  infoPath: '',
  result: null,
  appearance: AP.cloneDefault(),
  background: null,
  busy: false,
  lastExport: '',
  ready: false,
};

const RANGES = [
  ['surfaceAlpha', '面板不透明度', 0.35, 1, 0.01, 'pct'],
  ['sidebarAlpha', '侧栏不透明度', 0.35, 1, 0.01, 'pct'],
  ['modalAlpha', '弹窗不透明度', 0.5, 1, 0.01, 'pct'],
  ['inputAlpha', '输入框不透明度', 0.35, 1, 0.01, 'pct'],
  ['glassBlur', '毛玻璃强度', 0, 20, 1, 'px'],
  ['backgroundOpacity', '背景不透明度', 0, 1, 0.01, 'pct'],
  ['backgroundBlur', '背景模糊', 0, 30, 1, 'px'],
  ['scrim', '背景遮罩', 0, 1, 0.01, 'pct'],
];

/* ------------------------------------------------------------------ 工具 */
function el(tag, cls = '', text = '') {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text) n.textContent = text;
  return n;
}

function fmtRange(key, v, kind) {
  if (kind === 'px') return `${Math.round(v)} px`;
  return `${Math.round(v * 100)}%`;
}

function toast(msg, kind = 'info', ms = 4200) {
  const box = $('#toasts');
  const t = el('div', `toast ${kind}`, msg);
  box.append(t);
  setTimeout(() => { t.style.opacity = '0'; t.style.transform = 'translateY(6px)'; }, ms - 250);
  setTimeout(() => t.remove(), ms);
}

function setBusy(on, text = '正在分析…') {
  state.busy = on;
  $('#loading').classList.toggle('hidden', !on);
  $('#loading-text').textContent = text;
  const trackBtn = $('#track-select');
  if (trackBtn) trackBtn.disabled = on;
  updateSelectionUI();
}

function updateSelectionUI() {
  const n = state.selected.size;
  $('#sel-count').textContent = String(n);
  const btn = $('#btn-analyze');
  btn.disabled = state.busy || n === 0;
  btn.title = n ? `分析 ${n} 个文件` : '先选会话';
}

/* ------------------------------------------------------------------ 背景 */
function applyAppearance() {
  AP.applyAppearance(state.appearance);
  document.documentElement.style.setProperty(
    '--ac-bg-image', state.background ? `url("${state.background}")` : 'none');
}

/* ------------------------------------------------------------------ 赛道 */
const UNKNOWN_TRACK = '__unknown__';

function trackKeyOf(s) {
  return (s.ok && s.track) ? s.track : UNKNOWN_TRACK;
}

function trackLabelOf(s) {
  return s.ok ? (s.track_label || s.track || '未知赛道') : '认不出';
}

function buildTrackIndex() {
  const map = new Map();
  for (const s of state.sessions) {
    const key = trackKeyOf(s);
    let t = map.get(key);
    if (!t) {
      t = { key, label: trackLabelOf(s), count: 0, latest: 0, ok: Boolean(s.ok) };
      map.set(key, t);
    }
    t.count += 1;
    t.latest = Math.max(t.latest, Number(s.mtime) || 0);
  }
  state.tracks = [...map.values()].sort(
    (a, b) => (b.latest - a.latest) || a.label.localeCompare(b.label, 'zh-CN'));
  if (!state.tracks.some((t) => t.key === state.track)) {
    state.track = state.tracks.length ? state.tracks[0].key : '';
  }
  renderTrackPicker();
}

function activeTrack() {
  return state.tracks.find((t) => t.key === state.track) || null;
}

function renderTrackPicker() {
  const btn = $('#track-select');
  const menu = $('#track-menu');
  if (!btn || !menu) return;
  const cur = activeTrack();
  $('#track-current').textContent = cur ? cur.label : '没有赛道';
  btn.disabled = !cur || state.busy;
  const open = !menu.classList.contains('hidden');
  btn.setAttribute('aria-expanded', String(open));
  menu.textContent = '';
  for (const t of state.tracks) {
    const item = document.createElement('button');
    item.type = 'button';
    item.className = 'track-item' + (t.key === state.track ? ' active' : '');
    item.dataset.track = t.key;
    item.setAttribute('role', 'option');
    item.setAttribute('aria-selected', String(t.key === state.track));
    item.append(el('span', 'track-item-name', t.label),
                el('span', 'track-item-count', String(t.count)));
    item.addEventListener('click', (e) => {
      e.stopPropagation();
      switchTrack(t.key);
    });
    menu.append(item);
  }
}

function openTrackMenu() {
  if (state.busy || !state.tracks.length) return;
  renderTrackPicker();
  $('#track-menu').classList.remove('hidden');
  $('#track-select').setAttribute('aria-expanded', 'true');
  document.body.classList.add('track-menu-open');
}

function closeTrackMenu() {
  const menu = $('#track-menu');
  if (!menu) return;
  menu.classList.add('hidden');
  $('#track-select').setAttribute('aria-expanded', 'false');
  document.body.classList.remove('track-menu-open');
}

async function switchTrack(key) {
  if (state.busy || key === state.track) { closeTrackMenu(); return; }
  state.track = key;
  closeTrackMenu();
  state.selected.clear();
  buildTrackIndex();
  buildFilters();
  renderSessions();
  const cur = activeTrack();
  const latest = state.sessions.find((s) => trackKeyOf(s) === key && s.ok);
  if (!latest) {
    showEmpty('这一条赛道没有可用会话',
      cur && cur.key === UNKNOWN_TRACK
        ? '这些文件名认不出，无法分析；请确认 ACC 的 .ld 命名。'
        : '这条赛道目前没有能解析的场次。',
      state.dir || '');
    updateSelectionUI();
    return;
  }
  state.selected.add(latest.path);
  renderSessions();
  closeTrackMenu();
  try { await apiCall('save_last_track', key); } catch (e) { /* 设置保存失败不阻断 */ }
  await analyze();
  closeTrackMenu();
}

/* ------------------------------------------------------------------ 筛选 */
const DRIVER_NONE = '__none__';
const PREFS = {
  car: 'accre.carFilter',
  driver: 'accre.driverFilter',
  dups: 'accre.showDups',
};

function readPrefs() {
  try {
    state.carFilter = new Set(JSON.parse(localStorage.getItem(PREFS.car) || '[]'));
    state.driverFilter = new Set(JSON.parse(localStorage.getItem(PREFS.driver) || '[]'));
    state.showDups = localStorage.getItem(PREFS.dups) === '1';
  } catch (e) { /* 偏好损坏就当没有 */ }
}

function savePrefs() {
  try {
    localStorage.setItem(PREFS.car, JSON.stringify([...state.carFilter]));
    localStorage.setItem(PREFS.driver, JSON.stringify([...state.driverFilter]));
    localStorage.setItem(PREFS.dups, state.showDups ? '1' : '0');
  } catch (e) { /* 隐私模式忽略 */ }
}

function trackSessions() {
  return state.sessions.filter((s) => trackKeyOf(s) === state.track);
}

function badge(text, kind) {
  return el('span', `badge badge-${kind}`, text);
}

function renderChipRow(selector, options, active, onToggle) {
  const box = $(selector);
  if (!box) return;
  box.textContent = '';
  if (!options.length) {
    box.append(el('span', 'chip-empty', '—'));
    return;
  }
  for (const opt of options) {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'chip' + (active.has(opt.key) ? ' active' : '');
    b.setAttribute('aria-pressed', String(active.has(opt.key)));
    b.append(el('span', 'chip-label', opt.label),
             el('span', 'chip-count', String(opt.count)));
    b.addEventListener('click', () => onToggle(opt.key));
    box.append(b);
  }
}

function buildFilters() {
  const base = trackSessions();
  const cars = new Map();
  for (const s of base) {
    if (!s.car) continue;
    const item = cars.get(s.car) || { key: s.car, label: s.car_label || s.car, count: 0 };
    item.count += 1;
    cars.set(s.car, item);
  }
  state.carOptions = [...cars.values()]
    .sort((a, b) => b.count - a.count || a.label.localeCompare(b.label, 'zh-CN'));
  const drivers = new Map();
  for (const s of base) {
    const key = s.driver || DRIVER_NONE;
    const item = drivers.get(key)
      || { key, label: s.driver || '未设车手', count: 0 };
    item.count += 1;
    drivers.set(key, item);
  }
  state.driverOptions = [...drivers.values()]
    .sort((a, b) => b.count - a.count || a.label.localeCompare(b.label, 'zh-CN'));
  const carKeys = new Set(state.carOptions.map((o) => o.key));
  const driverKeys = new Set(state.driverOptions.map((o) => o.key));
  state.carFilter = new Set([...state.carFilter].filter((k) => carKeys.has(k)));
  state.driverFilter = new Set([...state.driverFilter].filter((k) => driverKeys.has(k)));
  renderChipRow('#car-filter', state.carOptions, state.carFilter,
    (key) => toggleFilter('car', key));
  renderChipRow('#driver-filter', state.driverOptions, state.driverFilter,
    (key) => toggleFilter('driver', key));
  $('#dup-count').textContent = String(base.filter((s) => s.is_dup).length);
  $('#show-dups').checked = state.showDups;
  savePrefs();
}

function toggleFilter(kind, key) {
  const active = kind === 'car' ? state.carFilter : state.driverFilter;
  if (active.has(key)) active.delete(key);
  else active.add(key);
  buildFilters();
  renderSessions();
}

function filteredRows() {
  const q = ($('#search').value || '').trim().toLowerCase();
  return trackSessions().filter((s) => {
    if (state.carFilter.size && !state.carFilter.has(s.car || '')) return false;
    if (state.driverFilter.size) {
      const key = s.driver || DRIVER_NONE;
      if (!state.driverFilter.has(key)) return false;
    }
    if (!state.showDups && s.is_dup) return false;
    if (!q) return true;
    const hay = [s.name, s.display_name, s.car_label, s.driver, s.date, s.time,
      s.track_label].filter(Boolean).join(' ').toLowerCase();
    return hay.includes(q);
  });
}

/* ------------------------------------------------------------------ 会话 */
function sessionRow(s) {
  const row = document.createElement('button');
  row.type = 'button';
  row.className = 'session-row'
    + (state.selected.has(s.path) ? ' selected' : '')
    + (s.ok ? '' : ' bad')
    + (s.is_dup ? ' dup' : '')
    + (s.analyzed ? ' analyzed' : '');
  row.dataset.path = s.path;
  row.title = s.path + (s.reason ? '\\n' + s.reason : '');
  row.setAttribute('role', 'option');
  row.setAttribute('aria-selected', String(state.selected.has(s.path)));

  const check = el('span', 'check');
  check.setAttribute('aria-hidden', 'true');

  const main = el('span', 'session-main');
  const title = el('span', 'session-title', s.display_name || s.name);
  const meta = el('span', 'session-meta');
  meta.append(document.createTextNode(`${s.size_mb} MB`));
  if (s.best_lap_str) meta.append(badge(`最快 ${s.best_lap_str}`, 'best'));
  if (s.is_dup) meta.append(badge('重复', 'dup'));
  if (!s.ok) meta.append(badge('待识别', 'warn'));
  if (s.manual) meta.append(badge('手动', 'manual'));
  main.append(title, meta);

  const edit = el('span', 'row-edit', '✎');
  edit.title = '文件信息：手动指定赛道/车型、修改车手';
  edit.setAttribute('role', 'button');
  edit.setAttribute('aria-label', `编辑 ${s.name}`);
  edit.addEventListener('click', (e) => {
    e.stopPropagation();
    openInfo(s.path);
  });

  row.append(check, main, edit);
  row.addEventListener('click', () => toggleSelect(s));
  return row;
}

function renderSessions() {
  const rows = filteredRows();
  const cur = activeTrack();
  $('#session-count').textContent = String(cur ? cur.count : 0);
  $('#dir-chip').textContent = state.dir || '—';
  $('#dir-chip').title = state.dir || '';
  const list = $('#session-list');
  list.textContent = '';
  if (!rows.length) {
    const why = !state.sessions.length ? '没有找到 .ld'
      : (trackSessions().length ? '没有匹配的会话' : '这条赛道没有会话');
    list.append(el('div', 'list-empty', why));
    updateSelectionUI();
    renderSelectedPanel();
    return;
  }
  const grouped = state.carFilter.size === 0;
  const ordered = grouped
    ? [...rows].sort((a, b) => (a.car_label || '~').localeCompare(
      b.car_label || '~', 'zh-CN') || (b.mtime - a.mtime))
    : rows;
  const frag = document.createDocumentFragment();
  let lastCar = null;
  for (const s of ordered) {
    if (grouped) {
      const car = s.car_label || '未知车型';
      if (car !== lastCar) {
        lastCar = car;
        frag.append(el('div', 'group-head', car));
      }
    }
    frag.append(sessionRow(s));
  }
  list.append(frag);
  updateSelectionUI();
  renderSelectedPanel();
}

function toggleSelect(s) {
  if (!s.ok) {
    toast(s.reason || '这个文件还认不出，点右侧 ✎ 手动指定', 'err');
    openInfo(s.path);
    return;
  }
  if (state.selected.has(s.path)) state.selected.delete(s.path);
  else state.selected.add(s.path);
  const row = $(`.session-row[data-path="${CSS.escape(s.path)}"]`);
  if (row) {
    row.classList.toggle('selected', state.selected.has(s.path));
    row.setAttribute('aria-selected', String(state.selected.has(s.path)));
  }
  updateSelectionUI();
  renderSelectedPanel();
}

/* ------------------------------------------------------------------ 已选清单 */
function renderDriverDatalist() {
  const box = $('#driver-names');
  if (!box) return;
  box.textContent = '';
  for (const name of state.drivers || []) {
    const o = document.createElement('option');
    o.value = name;
    box.append(o);
  }
}

function renderSelectedPanel() {
  const panel = $('#selected-panel');
  if (!panel) return;
  const items = state.sessions.filter((s) => state.selected.has(s.path));
  panel.classList.toggle('hidden', !items.length);
  $('#selected-count').textContent = String(items.length);
  const list = $('#selected-list');
  list.textContent = '';
  for (const s of items) {
    const row = el('div', 'selected-item');
    row.append(el('span', 'selected-name', s.display_name || s.name));
    if (s.best_lap_str) row.append(badge(`最快 ${s.best_lap_str}`, 'best'));
    if (s.is_dup) row.append(badge('重复', 'dup'));
    list.append(row);
  }
  renderDriverDatalist();
}

async function applyBulkDriver(clear) {
  const paths = [...state.selected];
  if (!paths.length) { toast('先勾选文件', 'info'); return; }
  const name = clear ? '' : ($('#bulk-driver-input').value || '').trim();
  try {
    const r = clear
      ? await apiCall('clear_driver', paths)
      : await apiCall('set_driver', paths, name);
    if (!r || !r.ok) {
      toast((r && r.error && r.error.message) || '设置车手失败', 'err');
      return;
    }
    mergeSessions(r.sessions || []);
    if (r.drivers) state.drivers = r.drivers;
    if (!clear) $('#bulk-driver-input').value = name;
    buildFilters();
    renderSessions();
    toast(clear ? '已清除车手' : `已设车手：${name || '（空）'}`, 'ok');
  } catch (e) {
    toast(`设置车手失败：${e.message}`, 'err');
  }
}

function mergeSessions(rows) {
  if (!rows || !rows.length) return;
  const byPath = new Map(rows.map((r) => [r.path, r]));
  state.sessions = state.sessions.map((s) => byPath.get(s.path) || s);
}

/* ------------------------------------------------------------------ 文件信息 */
function fillCatalogSelectors() {
  const tracks = [...(state.catalog.tracks || [])]
    .sort((a, b) => a.label.localeCompare(b.label, 'zh-CN'));
  const cars = [...(state.catalog.cars || [])]
    .sort((a, b) => a.label.localeCompare(b.label, 'zh-CN'));
  const tsel = $('#info-track');
  const csel = $('#info-car');
  tsel.textContent = '';
  csel.textContent = '';
  for (const t of tracks) {
    const o = document.createElement('option');
    o.value = t.key;
    o.textContent = t.label;
    tsel.append(o);
  }
  for (const c of cars) {
    const o = document.createElement('option');
    o.value = c.key;
    o.textContent = `${c.label}（${c.class || '其他'}）`;
    csel.append(o);
  }
  const anyCar = document.createElement('option');
  anyCar.value = '';
  anyCar.textContent = '（不指定车型）';
  csel.prepend(anyCar);
}

function openInfo(path) {
  const s = state.sessions.find((x) => x.path === path);
  if (!s) return;
  state.infoPath = path;
  fillCatalogSelectors();
  $('#info-name').textContent = s.name;
  const tsel = $('#info-track');
  const csel = $('#info-car');
  const driver = $('#info-driver');
  if (s.track && ![...tsel.options].some((o) => o.value === s.track)) {
    const o = document.createElement('option');
    o.value = s.track;
    o.textContent = s.track_label || s.track;
    tsel.append(o);
  }
  if (s.car && ![...csel.options].some((o) => o.value === s.car)) {
    const o = document.createElement('option');
    o.value = s.car;
    o.textContent = s.car_label || s.car;
    csel.append(o);
  }
  tsel.value = s.track || '';
  csel.value = s.car || '';
  driver.value = s.driver || '';
  const hints = [];
  if (s.reason) hints.push(s.reason);
  for (const line of s.evidence || []) hints.push(line);
  if (s.track_source) hints.push(`赛道来源：${s.track_source}`);
  if (s.confidence) hints.push(`置信度：${s.confidence}`);
  $('#info-hint').textContent = hints.join('\\n');
  $('#info-modal').classList.remove('hidden');
  driver.focus();
}

function closeInfo() {
  state.infoPath = '';
  $('#info-modal').classList.add('hidden');
}

async function saveInfo() {
  const path = state.infoPath;
  if (!path) return;
  const track = $('#info-track').value;
  const car = $('#info-car').value;
  const driver = ($('#info-driver').value || '').trim();
  if (!track) { toast('先选一条赛道', 'err'); return; }
  try {
    const current = state.sessions.find((x) => x.path === path);
    const changed = !current || !current.ok
      || track !== (current.track || '') || car !== (current.car || '');
    let row = current;
    if (changed) {
      const r = await apiCall('classify_override', path, track, car);
      if (!r || !r.ok) {
        toast((r && r.error && r.error.message) || '保存失败', 'err');
        return;
      }
      row = r.session;
    }
    if (row && driver !== (row.driver || '')) {
      const d = await apiCall('set_driver', [path], driver);
      if (d && d.ok) {
        row = (d.sessions || []).find((x) => x.path === path) || row;
        if (d.drivers) state.drivers = d.drivers;
      }
    }
    if (row) mergeSessions([row]);
    buildFilters();
    renderSessions();
    closeInfo();
    toast('已保存', 'ok');
  } catch (e) {
    toast(`保存失败：${e.message}`, 'err');
  }
}

async function clearOverride() {
  const path = state.infoPath;
  if (!path) return;
  try {
    const r = await apiCall('clear_override', path);
    if (r && r.ok && r.session) mergeSessions([r.session]);
    buildFilters();
    renderSessions();
    closeInfo();
    toast('已清除手动指定', 'info');
  } catch (e) {
    toast(`清除失败：${e.message}`, 'err');
  }
}

function applyAnalyzeResult(res) {
  const updates = new Map();
  for (const src of res.sources || []) {
    if (!src.path) continue;
    updates.set(src.path, {
      best_lap_ms: src.best_lap_ms || null,
      best_lap_str: src.best_lap_str || '',
      driver: src.driver || '',
      analyzed: Boolean(src.best_lap_ms),
    });
  }
  state.sessions = state.sessions.map((s) => (
    updates.has(s.path) ? { ...s, ...updates.get(s.path) } : s));
  if (res.drivers) state.drivers = res.drivers;
  buildFilters();
  renderSessions();
}

/* ------------------------------------------------------------------ 结果 */
function showEmpty(title, text, hint = '') {
  $('#result').classList.add('hidden');
  $('#empty-state').classList.remove('hidden');
  $('#empty-state h1').textContent = title;
  $('#empty-state p').textContent = text;
  $('#empty-hint').textContent = hint;
}

function renderWarnings(list) {
  const box = $('#warnings');
  box.textContent = '';
  for (const w of list || []) {
    const n = el('div', 'warning' + (w.code === 'duplicate_sessions' ? ' info' : ''));
    const icon = el('span', 'wi', w.code === 'duplicate_sessions' ? 'ℹ' : '!');
    const p = el('p', '', w.message || '');
    n.append(icon, p);
    box.append(n);
  }
  box.classList.toggle('hidden', !(list && list.length));
}

function lapChip(lap) {
  const c = el('div', `lap-chip rank-${lap.rank}`);
  const mark = el('span', 'lap-mark',
    lap.rank === 1 ? '①' : lap.rank === 2 ? '②' : lap.rank === 3 ? '③' : '·');
  mark.style.color = lap.color;
  const time = el('span', 'lap-time', lap.time_str);
  const meta = el('span', 'lap-meta', `分段 ${lap.segment} · ${Math.round(lap.distance_m)} m`);
  c.append(mark, time, meta);
  c.title = `${lap.time_str} · ${lap.source}`;
  return c;
}

function chartCard(chart, lap) {
  const card = document.createElement('article');
  card.className = 'chart-card';
  card.dataset.rank = String(chart.rank);
  card.tabIndex = 0;
  const head = el('header', 'chart-card-head');
  const dot = el('span', `rank-dot r${chart.rank}`);
  const unit = chart.channel === 'speed' ? 'km/h' : '%';
  const title = el('span', 'chart-card-title',
    `第 ${chart.rank} 快 · ${channelLabel(chart.channel)} (${unit})`);
  const meta = el('span', 'chart-card-meta',
    lap ? `${lap.time_str} · 分段 ${lap.segment}` : '');
  head.append(dot, title, meta);
  const body = el('div', 'chart-body');
  body.innerHTML = chart.svg;
  card.append(head, body);
  const open = () => openChartModal(
    chart.id, `第 ${chart.rank} 快 · ${channelLabel(chart.channel)} (${unit})`);
  card.addEventListener('click', open);
  card.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(); }
  });
  return card;
}

function channelLabel(ch) {
  return ch === 'speed' ? '速度' : ch === 'throttle' ? '油门' : '刹车';
}

function renderResult(res) {
  state.result = res;
  $('#empty-state').classList.add('hidden');
  $('#result').classList.remove('hidden');

  const first = res.sources.find((s) => s.ok) || {};
  const title = `${res.track.label}${first.car_label ? ' · ' + first.car_label : ''}`;
  $('#result-title').textContent = title;
  const nOk = res.sources.filter((s) => s.ok).length;
  const nLaps = res.laps.length;
  const drivers = [...new Set(res.sources.filter((s) => s.ok)
    .map((s) => s.driver).filter(Boolean))];
  $('#result-sub').textContent =
    `${nOk} 个文件 · 合格圈 ${nLaps} 个 · 解析 ${res.elapsed_ms} ms`
    + (drivers.length ? ` · 车手 ${drivers.join(' / ')}` : '')
    + (res.sources.some((s) => !s.ok) ? ` · ${res.sources.filter((s) => !s.ok).length} 个失败` : '');

  const chips = $('#lap-chips');
  chips.textContent = '';
  for (const lap of res.laps) chips.append(lapChip(lap));

  renderWarnings(res.warnings);

  const grid = $('#chart-grid');
  grid.textContent = '';
  const byId = new Map(res.charts.single.map((c) => [c.id, c]));
  for (const ch of ['speed', 'throttle', 'brake']) {
    for (const lap of res.laps) {
      const chart = byId.get(`rank${lap.rank}_${ch}`);
      if (chart) grid.append(chartCard(chart, lap));
    }
  }

  const overlay = $('#overlay-body');
  overlay.innerHTML = res.charts.overlay.svg;
  overlay.tabIndex = 0;
  overlay.setAttribute('role', 'button');
  overlay.setAttribute('aria-label', '放大三圈叠加图');
  const openOverlay = () => openChartModal(
    'overlay', '三圈叠加 · 速度 / 油门 / 刹车');
  overlay.onclick = openOverlay;
  overlay.onkeydown = (e) => {
    if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); openOverlay(); }
  };
  $('#axis-note').textContent = `按 1 m 对齐 · 截到最短圈 ${res.axis.distance_m} m`;

  $('#result-foot').textContent = '紫=最快 · 绿=第二 · 黄=第三';

  const colors = { 1: '紫', 2: '绿', 3: '黄' };
  $('#overlay-body').title = res.laps.map((l) => `${colors[l.rank] || l.rank} ${l.time_str}`).join(' / ');
}

/* ------------------------------------------------------------------ 灯箱 / 看图工具 */
let modalToken = 0;

const MIN_ZOOM = 1;
const MAX_ZOOM = 8;
const WHEEL_STEP = 1.12;
const BUTTON_STEP = 1.25;
const INITIAL_ZOOM = { overlay: 2.0, single: 1.5 };

const viewer = {
  el: null, stage: null, chartId: '', zoom: 1, tx: 0, ty: 0,
  dragging: false, moved: false, drag: null, abort: null,
  suppressBackdrop: false,
};

function viewerActive() {
  return Boolean(viewer.el && viewer.stage
    && !$('#chart-viewer').classList.contains('hidden')
    && !$('#modal').classList.contains('hidden'));
}

function updateZoomUI() {
  const level = $('#zoom-level');
  if (!viewerActive()) {
    level.textContent = '—';
    $('#zoom-out').disabled = true;
    $('#zoom-in').disabled = true;
    $('#zoom-fit').disabled = true;
    return;
  }
  level.textContent = `${Math.round(viewer.zoom * 100)}%`;
  $('#zoom-out').disabled = viewer.zoom <= MIN_ZOOM + 1e-6;
  $('#zoom-in').disabled = viewer.zoom >= MAX_ZOOM - 1e-6;
  $('#zoom-fit').disabled = viewer.zoom <= MIN_ZOOM + 1e-6;
}

function setZoomControls(enabled) {
  if (!enabled) {
    $('#zoom-out').disabled = true;
    $('#zoom-in').disabled = true;
    $('#zoom-fit').disabled = true;
    $('#zoom-level').textContent = '—';
    return;
  }
  updateZoomUI();
}

function applyViewerPosition() {
  if (!viewer.stage) return;
  viewer.stage.style.left = `${viewer.tx}px`;
  viewer.stage.style.top = `${viewer.ty}px`;
}

function clampViewer() {
  if (!viewer.el || !viewer.stage) return;
  const vw = viewer.el.clientWidth;
  const vh = viewer.el.clientHeight;
  const sw = viewer.stage.offsetWidth;
  const sh = viewer.stage.offsetHeight;
  if (!vw || !vh) return;
  if (sw <= vw) viewer.tx = (vw - sw) / 2;
  else viewer.tx = Math.min(0, Math.max(vw - sw, viewer.tx));
  if (sh <= vh) viewer.ty = (vh - sh) / 2;
  else viewer.ty = Math.min(0, Math.max(vh - sh, viewer.ty));
}

function layoutViewer() {
  if (!viewerActive()) return;
  const vw = viewer.el.clientWidth;
  if (!vw) return;
  viewer.stage.style.width = `${vw * viewer.zoom}px`;
  clampViewer();
  applyViewerPosition();
  updateZoomUI();
}

function setZoomAt(nextZoom, anchorX, anchorY) {
  if (!viewerActive()) return;
  const old = viewer.zoom;
  const next = Math.max(MIN_ZOOM, Math.min(MAX_ZOOM, nextZoom));
  if (Math.abs(next - old) < 1e-4) return;
  const px = Number.isFinite(anchorX) ? anchorX : viewer.el.clientWidth / 2;
  const py = Number.isFinite(anchorY) ? anchorY : viewer.el.clientHeight / 2;
  const cx = (px - viewer.tx) / old;
  const cy = (py - viewer.ty) / old;
  viewer.zoom = next;
  // 直接改 SVG 的布局宽度而不是 transform，放大后文字/曲线重新渲染，保持清晰。
  viewer.stage.style.width = `${viewer.el.clientWidth * next}px`;
  viewer.tx = px - cx * next;
  viewer.ty = py - cy * next;
  clampViewer();
  applyViewerPosition();
  updateZoomUI();
}

function zoomBy(factor, anchorX, anchorY) {
  setZoomAt(viewer.zoom * factor, anchorX, anchorY);
}

function fitViewer() {
  if (!viewerActive()) return;
  viewer.zoom = 1;
  viewer.tx = 0;
  viewer.ty = 0;
  layoutViewer();
}

function onWheel(e) {
  if (!viewerActive()) return;
  e.preventDefault();
  e.stopPropagation();
  const rect = viewer.el.getBoundingClientRect();
  const factor = e.deltaY < 0 ? WHEEL_STEP : 1 / WHEEL_STEP;
  setZoomAt(viewer.zoom * factor,
    e.clientX - rect.left, e.clientY - rect.top);
}

function onMouseDown(e) {
  if (!viewerActive() || e.button !== 0) return;
  e.preventDefault();
  e.stopPropagation();
  viewer.dragging = true;
  viewer.moved = false;
  viewer.suppressBackdrop = false;
  viewer.drag = {
    x: e.clientX, y: e.clientY,
    tx: viewer.tx, ty: viewer.ty,
  };
  viewer.el.classList.add('dragging');
}

function onMouseMove(e) {
  if (!viewer.dragging || !viewer.drag) return;
  const dx = e.clientX - viewer.drag.x;
  const dy = e.clientY - viewer.drag.y;
  if (Math.abs(dx) > 3 || Math.abs(dy) > 3) {
    viewer.moved = true;
    viewer.suppressBackdrop = true;
  }
  viewer.tx = viewer.drag.tx + dx;
  viewer.ty = viewer.drag.ty + dy;
  clampViewer();
  applyViewerPosition();
}

function stopDrag() {
  if (!viewer.dragging) return;
  viewer.dragging = false;
  viewer.drag = null;
  viewer.el?.classList.remove('dragging');
  // 先让 mouseup 后的 click 读到 suppressBackdrop，再清掉，避免拖到背景误关 modal。
  setTimeout(() => {
    if (!viewer.dragging) viewer.suppressBackdrop = false;
  }, 0);
}

function onMouseUp() {
  if (!viewer.dragging) return;
  stopDrag();
}

function onResize() {
  if (!viewerActive()) return;
  viewer.stage.style.width = `${viewer.el.clientWidth * viewer.zoom}px`;
  clampViewer();
  applyViewerPosition();
  updateZoomUI();
}

function setupViewerEvents() {
  viewer.abort?.abort();
  const ac = new AbortController();
  viewer.abort = ac;
  viewer.el.addEventListener('wheel', onWheel, { passive: false, signal: ac.signal });
  viewer.el.addEventListener('mousedown', onMouseDown, { signal: ac.signal });
  window.addEventListener('mousemove', onMouseMove, { signal: ac.signal });
  window.addEventListener('mouseup', onMouseUp, { signal: ac.signal });
  window.addEventListener('blur', stopDrag, { signal: ac.signal });
  window.addEventListener('resize', onResize, { signal: ac.signal });
}

function teardownViewer() {
  viewer.abort?.abort();
  viewer.abort = null;
  viewer.el?.classList.remove('dragging');
  viewer.dragging = false;
  viewer.moved = false;
  viewer.drag = null;
  viewer.suppressBackdrop = false;
  if (viewer.stage) viewer.stage.textContent = '';
  viewer.el = null;
  viewer.stage = null;
  viewer.chartId = '';
  viewer.zoom = 1;
  viewer.tx = 0;
  viewer.ty = 0;
  $('#chart-viewer').classList.add('hidden');
  $('#chart-hint').classList.add('hidden');
  $('#modal-loading').classList.add('hidden');
  $('#modal-error').classList.add('hidden');
  $('#modal-error').textContent = '';
  setZoomControls(false);
}

function showModalLoading() {
  teardownViewer();
  $('#modal-loading').classList.remove('hidden');
  setZoomControls(false);
}

function showModalError(message) {
  teardownViewer();
  $('#modal-error').textContent = message || '展开图渲染失败';
  $('#modal-error').classList.remove('hidden');
  setZoomControls(false);
}

function mountViewer(id) {
  viewer.el = $('#chart-viewer');
  viewer.stage = $('#chart-stage');
  viewer.chartId = id;
  viewer.zoom = id === 'overlay' ? INITIAL_ZOOM.overlay : INITIAL_ZOOM.single;
  viewer.tx = 0;
  viewer.ty = 0;
  $('#modal-loading').classList.add('hidden');
  $('#modal-error').classList.add('hidden');
  viewer.el.classList.remove('hidden');
  $('#chart-hint').classList.remove('hidden');
  setupViewerEvents();
  layoutViewer();
  setZoomControls(true);
  // 等一帧拿到最终布局（字体/滚动条就绪后再 clamp 一次）。
  requestAnimationFrame(() => {
    if (viewer.el && viewer.chartId === id
      && !$('#modal').classList.contains('hidden')) {
      layoutViewer();
    }
  });
}

async function openChartModal(id, title) {
  const token = ++modalToken;
  $('#modal-title').textContent = title || '图表';
  showModalLoading();
  $('#modal').classList.remove('hidden');
  try {
    const r = await apiCall('chart_svg', id);
    if (token !== modalToken) return;
    if (!r || !r.ok) {
      showModalError((r && r.error && r.error.message) || '展开图渲染失败');
      toast((r && r.error && r.error.message) || '展开图渲染失败', 'err');
      return;
    }
    if (r.title) $('#modal-title').textContent = r.title;
    $('#chart-stage').innerHTML = r.svg;
    mountViewer(id);
  } catch (e) {
    if (token !== modalToken) return;
    showModalError(`展开图渲染失败：${e.message}`);
    toast(`展开图渲染失败：${e.message}`, 'err');
  }
}

function closeModal() {
  modalToken += 1;
  teardownViewer();
  $('#modal').classList.add('hidden');
}

/* ------------------------------------------------------------------ 操作 */
async function apiCall(name, ...args) {
  if (!apiReady() || !window.pywebview.api[name]) {
    const ok = await waitReady();
    if (!ok || !window.pywebview.api[name]) {
      throw new Error('pywebview API 不可用');
    }
  }
  return window.pywebview.api[name](...args);
}

async function analyze() {
  if (state.busy) return;
  const paths = [...state.selected];
  if (!paths.length) { toast('先选一场', 'info'); return; }
  setBusy(true, '正在解析 .ld、切圈、出图…');
  try {
    const res = await apiCall('analyze', paths);
    if (!res || !res.ok) {
      const err = (res && res.error) || { message: '分析失败' };
      const detail = err.detail && err.detail.tracks
        ? '：' + err.detail.tracks.map((t) => t.label).join(' / ') : '';
      showEmpty('分析未完成', (err.message || '分析失败') + detail,
        '换一场，或只勾选同一条赛道的文件。');
      toast(err.message || '分析失败', 'err');
      return;
    }
    applyAnalyzeResult(res);
    renderResult(res);
  } catch (e) {
    toast(`分析失败：${e.message}`, 'err');
  } finally {
    setBusy(false);
  }
}

async function exportAll() {
  if (state.busy || !state.result) return;
  setBusy(true, '正在导出 10 张图…');
  try {
    const r = await apiCall('export_all');
    if (r && r.ok) {
      state.lastExport = r.dir;
      toast(`已导出到 ${r.dir}`, 'ok', 6000);
    } else {
      toast((r && r.error && r.error.message) || '导出失败', 'err');
    }
  } catch (e) {
    toast(`导出失败：${e.message}`, 'err');
  } finally {
    setBusy(false);
  }
}

async function exportOverlay() {
  if (state.busy || !state.result) return;
  setBusy(true, '正在导出叠加图…');
  try {
    const r = await apiCall('export_overlay');
    if (r && r.ok) {
      state.lastExport = r.dir || state.lastExport;
      toast(`叠加图已导出：${r.path}`, 'ok', 6000);
    } else {
      toast((r && r.error && r.error.message) || '导出失败', 'err');
    }
  } catch (e) {
    toast(`导出失败：${e.message}`, 'err');
  } finally {
    setBusy(false);
  }
}

async function chooseFolder() {
  try {
    const r = await apiCall('choose_folder');
    if (!r || !r.ok) return;
    state.dir = r.dir;
    state.sessions = r.sessions || [];
    if (r.drivers) state.drivers = r.drivers;
    state.track = '';
    state.selected.clear();
    buildTrackIndex();
    buildFilters();
    renderSessions();
    const latest = state.sessions.find((s) => trackKeyOf(s) === state.track && s.ok);
    if (latest) { state.selected.add(latest.path); renderSessions(); await analyze(); }
    else showEmpty('没有可用的 .ld', '这个文件夹里没有能认出的 ACC .ld 文件。', state.dir);
  } catch (e) {
    toast(`选择文件夹失败：${e.message}`, 'err');
  }
}

async function refresh() {
  try {
    const r = await apiCall('scan', state.dir);
    if (!r || !r.ok) { toast((r && r.error && r.error.message) || '刷新失败', 'err'); return; }
    const keep = new Set([...state.selected]);
    state.dir = r.dir;
    state.sessions = r.sessions || [];
    if (r.drivers) state.drivers = r.drivers;
    buildTrackIndex();
    buildFilters();
    state.selected = new Set([...keep].filter(
      (p) => state.sessions.some((s) => s.path === p && trackKeyOf(s) === state.track)));
    renderSessions();
    toast(`已刷新：${state.sessions.length} 个 .ld`, 'info');
  } catch (e) {
    toast(`刷新失败：${e.message}`, 'err');
  }
}

/* ------------------------------------------------------------------ 外观 */
function renderAppearancePanel() {
  const body = $('#appearance-body');
  body.textContent = '';

  // 1) 预设
  const s1 = el('section', 'ap-section');
  s1.append(el('h3', '', '预设主题'));
  const grid = el('div', 'preset-grid');
  for (const p of AP.DARK_PRESETS) {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'preset-card';
    b.dataset.preset = p.id;
    const sw = el('div', 'preset-swatches');
    for (const role of ['background', 'panel', 'accent', 'text']) {
      const i = document.createElement('i');
      i.style.background = p.colors[role];
      sw.append(i);
    }
    b.append(sw, el('span', 'preset-name', p.label));
    b.addEventListener('click', () => {
      state.appearance = AP.applyPreset(state.appearance, p.id);
      applyAppearance(); syncAppearancePanel(); scheduleSave();
    });
    grid.append(b);
  }
  s1.append(grid);
  body.append(s1);

  // 2) 主题颜色
  const s2 = el('section', 'ap-section');
  s2.append(el('h3', '', '主题颜色'));
  const rows = el('div', 'color-rows');
  for (const role of AP.ROLES) {
    const row = el('div', 'color-row');
    row.append(el('label', '', AP.ROLE_LABELS[role]));
    const color = document.createElement('input');
    color.type = 'color';
    color.id = `ap-color-${role}`;
    const hex = document.createElement('input');
    hex.type = 'text';
    hex.className = 'hex-input';
    hex.id = `ap-hex-${role}`;
    hex.spellcheck = false;
    hex.maxLength = 7;
    hex.addEventListener('change', () => {
      if (!AP.isHexColor(hex.value)) { toast('颜色格式应为 #rrggbb', 'err'); syncAppearancePanel(); return; }
      setRole(role, AP.normalizeHex(hex.value));
    });
    color.addEventListener('input', () => setRole(role, color.value, true));
    row.append(color, hex);
    rows.append(row);
  }
  s2.append(rows);
  body.append(s2);

  // 3) 界面
  const s3 = el('section', 'ap-section');
  s3.append(el('h3', '', '界面'));
  for (const [key, label, min, max, step, kind] of RANGES) {
    const row = el('div', 'range-row');
    const top = el('div', 'range-top');
    top.append(el('label', '', label));
    const val = el('span', 'range-val');
    val.id = `ap-val-${key}`;
    top.append(val);
    const range = document.createElement('input');
    range.type = 'range';
    range.id = `ap-${key}`;
    range.min = String(min);
    range.max = String(max);
    range.step = String(step);
    range.addEventListener('input', () => {
      state.appearance[key] = Number(range.value);
      applyAppearance();
      val.textContent = fmtRange(key, Number(range.value), kind);
      scheduleSave();
    });
    row.append(top, range);
    s3.append(row);
  }
  body.append(s3);

  // 4) 背景
  const s4 = el('section', 'ap-section');
  s4.append(el('h3', '', '背景'));
  const bgHint = el('p', 'ap-hint');
  bgHint.id = 'ap-bg-hint';
  const bgActions = el('div', 'bg-actions');
  const pick = document.createElement('button');
  pick.type = 'button'; pick.className = 'btn small'; pick.textContent = '选择图片';
  pick.addEventListener('click', chooseBackground);
  const clear = document.createElement('button');
  clear.type = 'button'; clear.className = 'btn small ghost'; clear.textContent = '清除背景';
  clear.addEventListener('click', clearBackground);
  bgActions.append(pick, clear);
  s4.append(bgActions, bgHint);
  body.append(s4);

  // 5) 配色方案
  const s5 = el('section', 'ap-section');
  s5.append(el('h3', '', '配色方案'));
  const area = document.createElement('textarea');
  area.className = 'scheme-area';
  area.id = 'ap-scheme';
  area.placeholder = '粘贴配色 JSON';
  const msg = el('div', 'ap-error');
  msg.id = 'ap-msg';
  const schemeActions = el('div', 'bg-actions');
  const exp = document.createElement('button');
  exp.type = 'button'; exp.className = 'btn small'; exp.textContent = '导出';
  exp.addEventListener('click', () => {
    area.value = AP.exportScheme(state.appearance);
    area.focus(); area.select();
    navigator.clipboard?.writeText(area.value).then(
      () => { msg.textContent = '已复制到剪贴板'; msg.className = 'ap-error ok'; },
      () => { msg.textContent = '已生成，请手动复制'; msg.className = 'ap-error'; },
    );
  });
  const imp = document.createElement('button');
  imp.type = 'button'; imp.className = 'btn small'; imp.textContent = '导入';
  imp.addEventListener('click', () => importScheme(area.value, msg));
  const reset = document.createElement('button');
  reset.type = 'button'; reset.className = 'btn small ghost'; reset.textContent = '恢复默认';
  reset.addEventListener('click', resetAppearance);
  schemeActions.append(exp, imp, reset);
  s5.append(area, schemeActions, msg);
  body.append(s5);

  syncAppearancePanel();
}

function setRole(role, hex, quiet = false) {
  const next = JSON.parse(JSON.stringify(state.appearance));
  next.dark[role] = hex;
  next.preset = 'custom';
  // 只允许暗色背景/面板：拖到浅色时直接回退，不把「深色主题」破坏掉
  const errs = AP.validateDark(next);
  if (errs.length) {
    if (!quiet) toast(errs[0], 'err');
    syncAppearancePanel();
    return;
  }
  state.appearance = next;
  applyAppearance();
  syncAppearancePanel();
  scheduleSave();
}

function syncAppearancePanel() {
  const a = state.appearance;
  $$('.preset-card').forEach((b) => b.classList.toggle('active', b.dataset.preset === a.preset));
  for (const role of AP.ROLES) {
    const c = $(`#ap-color-${role}`);
    const h = $(`#ap-hex-${role}`);
    if (c) c.value = a.dark[role];
    if (h) h.value = a.dark[role];
  }
  for (const [key, , , , , kind] of RANGES) {
    const r = $(`#ap-${key}`);
    const v = $(`#ap-val-${key}`);
    if (r) r.value = String(a[key]);
    if (v) v.textContent = fmtRange(key, a[key], kind);
  }
  const hint = $('#ap-bg-hint');
  if (hint) hint.textContent = state.background ? '已设置背景图' : '未设置背景图';
}

let saveTimer = null;
function scheduleSave() {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(saveAppearance, 260);
}

async function saveAppearance() {
  try {
    const r = await apiCall('save_appearance', state.appearance);
    if (r && r.ok && r.appearance) state.appearance = AP.sanitizeAppearance(r.appearance);
  } catch (e) {
    /* 保存失败不打断操作；首次 bootstrap 前也会走到这里 */
  }
}

async function chooseBackground() {
  try {
    const r = await apiCall('choose_background');
    if (!r || !r.ok) {
      if (r && r.canceled) return;
      toast((r && r.error && r.error.message) || '选择背景失败', 'err');
      return;
    }
    state.background = r.data_url;
    applyAppearance();
    syncAppearancePanel();
    toast(`背景已更新（${r.width}×${r.height}）`, 'ok');
  } catch (e) {
    toast(`选择背景失败：${e.message}`, 'err');
  }
}

async function clearBackground() {
  try {
    await apiCall('clear_background');
    state.background = null;
    applyAppearance();
    syncAppearancePanel();
    toast('背景已清除', 'info');
  } catch (e) {
    toast(`清除背景失败：${e.message}`, 'err');
  }
}

function importScheme(text, msg) {
  try {
    const colors = AP.parseScheme(text);
    const next = JSON.parse(JSON.stringify(state.appearance));
    Object.assign(next.dark, colors);
    next.preset = 'custom';
    const errs = AP.validateDark(next);
    if (errs.length) throw new Error(errs[0]);
    state.appearance = next;
    applyAppearance();
    syncAppearancePanel();
    scheduleSave();
    msg.textContent = '已导入配色';
    msg.className = 'ap-error ok';
  } catch (e) {
    msg.textContent = `导入失败：${e.message}`;
    msg.className = 'ap-error';
  }
}

async function resetAppearance() {
  state.appearance = AP.cloneDefault();
  state.background = null;
  applyAppearance();
  syncAppearancePanel();
  try { await apiCall('clear_background'); } catch (e) { /* ignore */ }
  scheduleSave();
  toast('已恢复默认外观', 'ok');
}

function openDrawer() {
  $('#appearance-drawer').classList.remove('hidden');
  $('#appearance-drawer').setAttribute('aria-hidden', 'false');
  $('#drawer-scrim').classList.remove('hidden');
  requestAnimationFrame(() => $('#appearance-drawer').classList.add('open'));
  syncAppearancePanel();
}
function closeDrawer() {
  const d = $('#appearance-drawer');
  d.classList.remove('open');
  d.setAttribute('aria-hidden', 'true');
  $('#drawer-scrim').classList.add('hidden');
  setTimeout(() => d.classList.add('hidden'), 240);
}

/* ------------------------------------------------------------------ 启动 */
function bindEvents() {
  $('#btn-analyze').addEventListener('click', analyze);
  $('#btn-folder').addEventListener('click', chooseFolder);
  $('#btn-empty-folder').addEventListener('click', chooseFolder);
  $('#btn-refresh').addEventListener('click', refresh);
  $('#search').addEventListener('input', renderSessions);
  $('#car-filter-clear').addEventListener('click', () => {
    state.carFilter.clear(); buildFilters(); renderSessions();
  });
  $('#driver-filter-clear').addEventListener('click', () => {
    state.driverFilter.clear(); buildFilters(); renderSessions();
  });
  $('#show-dups').addEventListener('change', (e) => {
    state.showDups = Boolean(e.target.checked);
    savePrefs();
    renderSessions();
  });
  $('#selected-clear').addEventListener('click', () => {
    state.selected.clear(); renderSessions();
  });
  $('#bulk-driver-apply').addEventListener('click', () => applyBulkDriver(false));
  $('#bulk-driver-clear').addEventListener('click', () => applyBulkDriver(true));
  $('#info-close').addEventListener('click', closeInfo);
  $('#info-save').addEventListener('click', saveInfo);
  $('#info-clear-override').addEventListener('click', clearOverride);
  $('#info-modal').addEventListener('click', (e) => {
    if (e.target === $('#info-modal')) closeInfo();
  });
  $('#btn-export-all').addEventListener('click', exportAll);
  $('#btn-export-overlay').addEventListener('click', exportOverlay);
  $('#btn-open-export').addEventListener('click', async () => {
    if (!state.lastExport) { toast('还没有导出过', 'info'); return; }
    try { await apiCall('open_path', state.lastExport); } catch (e) { toast(e.message, 'err'); }
  });
  $('#btn-appearance').addEventListener('click', openDrawer);
  $('#btn-close-appearance').addEventListener('click', closeDrawer);
  $('#drawer-scrim').addEventListener('click', closeDrawer);
  $('#track-select').addEventListener('click', (e) => {
    e.stopPropagation();
    const menu = $('#track-menu');
    if (menu.classList.contains('hidden')) openTrackMenu();
    else closeTrackMenu();
  });
  $('#track-menu').addEventListener('click', (e) => e.stopPropagation());
  document.addEventListener('click', () => closeTrackMenu());
  $('#zoom-out').addEventListener('click', () => zoomBy(1 / BUTTON_STEP));
  $('#zoom-in').addEventListener('click', () => zoomBy(BUTTON_STEP));
  $('#zoom-fit').addEventListener('click', fitViewer);
  $('#modal-close').addEventListener('click', closeModal);
  $('#modal').addEventListener('click', (e) => {
    if (e.target !== $('#modal')) return;
    if (viewer.suppressBackdrop) { viewer.suppressBackdrop = false; return; }
    closeModal();
  });
  document.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape') return;
    if (!$('#info-modal').classList.contains('hidden')) { closeInfo(); return; }
    if (!$('#track-menu').classList.contains('hidden')) { closeTrackMenu(); return; }
    if (!$('#modal').classList.contains('hidden')) { closeModal(); return; }
    if (!$('#appearance-drawer').classList.contains('hidden')) closeDrawer();
  });
}

function apiReady() {
  return Boolean(window.pywebview && window.pywebview.api
    && Object.keys(window.pywebview.api).length > 0);
}

function waitReady() {
  // 不依赖 pywebviewready 的时序：pywebview 6 在极快加载时可能先派发事件、
  // 后挂上 api 方法。这里轮询到真有方法为止（最多 8 s）。
  return new Promise((resolve) => {
    const started = Date.now();
    const tick = () => {
      if (apiReady()) { resolve(true); return; }
      if (Date.now() - started > 8000) { resolve(false); return; }
      setTimeout(tick, 50);
    };
    tick();
  });
}

async function init() {
  bindEvents();
  renderAppearancePanel();
  applyAppearance();
  showEmpty('把 3 个最快圈画出来',
    '正在连接本地分析引擎…', '');
  const ok = await waitReady();
  if (!ok) {
    showEmpty('没有连接到本地引擎',
      '请用 ACC MoTeC 助手.exe 启动，而不是直接打开 index.html。',
      '若从 exe 启动仍看到这句话，请查看 %LOCALAPPDATA%\\ACCMoTeC助手\\logs 下的日志。');
    return;
  }
  try {
    const boot = await apiCall('bootstrap');
    if (boot && boot.app) {
      state.app = boot.app;
      $('#brand-version').textContent = `v${boot.app.version || '0.2.1'}`;
      $('#foot-version').textContent = `v${boot.app.version || '0.2.1'}`;
    }
    state.dir = (boot && boot.dir) || '';
    state.sessions = (boot && boot.sessions) || [];
    state.track = (boot && boot.last_track) || '';
    state.drivers = (boot && boot.drivers) || [];
    state.catalog = (boot && boot.catalog) || { tracks: [], cars: [] };
    readPrefs();
    if (boot && boot.appearance) state.appearance = AP.sanitizeAppearance(boot.appearance);
    state.background = (boot && boot.background) || null;
    applyAppearance();
    renderAppearancePanel();
    buildTrackIndex();
    buildFilters();
    renderSessions();
    const latest = state.sessions.find(
      (s) => trackKeyOf(s) === state.track && s.ok);
    if (latest) {
      state.selected.add(latest.path);
      renderSessions();
      await analyze();
    } else if (state.sessions.length === 0) {
      showEmpty('没有找到 .ld',
        '默认的 MoTeC 目录里没有文件。选一个放 .ld 的文件夹。',
        state.dir || '');
    } else {
      showEmpty('没有能分析的 .ld',
        '当前赛道没有能解析的场次；可以在左侧切换赛道，或确认文件名格式。',
        state.dir || '');
    }
  } catch (e) {
    showEmpty('启动失败', String(e.message || e), '请查看日志后重试。');
    toast(`启动失败：${e.message}`, 'err');
  }
}

init();
