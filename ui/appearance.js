/* 外观系统：移植自 dsh-ui-appearance v0.1.25（MIT © 2026 TQSY114514）
 * https://github.com/TQSY114514/dsh-ui-appearance
 *
 * 移植的是纯逻辑：6 色角色、暗色预设、mixHex/withAlpha/WCAG 对比度、
 * 次级/三级文字派生、配色方案 JSON 互导。
 * 适配到 ACC MoTeC 助手：输出 --ac-* CSS 变量，供 style.css 使用。
 * 本文件不直接触碰 DOM（applyAppearance 除外），便于 Node 单测。
 */

export const ROLES = ['accent', 'background', 'panel', 'input', 'text', 'border'];
export const ROLE_LABELS = {
  accent: '主色',
  background: '背景',
  panel: '面板',
  input: '输入框',
  text: '文字',
  border: '边框',
};

export const DARK_PRESETS = [
  {
    id: 'default', label: '默认',
    colors: { accent: '#679efe', background: '#151517', panel: '#232324', input: '#2c2c2e', text: '#fafaf9', border: '#333338' },
  },
  {
    id: 'midnight', label: '午夜',
    colors: { accent: '#7c9cff', background: '#1b1e2c', panel: '#232737', input: '#202435', text: '#e6e9f4', border: '#343a52' },
  },
  {
    id: 'ocean', label: '海洋',
    colors: { accent: '#4fc3f7', background: '#0c2231', panel: '#12303f', input: '#0f2a38', text: '#e1f1fa', border: '#1e455c' },
  },
  {
    id: 'forest', label: '森林',
    colors: { accent: '#81c784', background: '#12241b', panel: '#183026', input: '#152b21', text: '#e7f0ea', border: '#2b4637' },
  },
  {
    id: 'rose', label: '玫瑰',
    colors: { accent: '#f48fb1', background: '#291a21', panel: '#36232d', input: '#2e1f27', text: '#f7e9ee', border: '#4a3340' },
  },
  {
    id: 'monochrome', label: '单色',
    colors: { accent: '#b4b4b9', background: '#17171a', panel: '#202025', input: '#1c1c20', text: '#eeeef0', border: '#333338' },
  },
];

export const DEFAULT_APPEARANCE = {
  version: 1,
  preset: 'default',
  dark: { ...DARK_PRESETS[0].colors },
  surfaceAlpha: 0.80,
  sidebarAlpha: 0.70,
  modalAlpha: 0.90,
  inputAlpha: 0.72,
  glassBlur: 16,
  backgroundOpacity: 0.85,
  backgroundBlur: 18,
  scrim: 0.45,
};

const BOUNDS = {
  surfaceAlpha: [0.35, 1],
  sidebarAlpha: [0.35, 1],
  modalAlpha: [0.5, 1],
  inputAlpha: [0.35, 1],
  glassBlur: [0, 20],
  backgroundOpacity: [0, 1],
  backgroundBlur: [0, 30],
  scrim: [0, 1],
};

const DARK_BASE = '#151517';
const LIGHT_INK = '#fafaf9';
const DARK_INK = '#0f1115';
const HEX_RE = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i;

/* ------------------------------------------------------------------ 色值 */
export function isHexColor(v) {
  return typeof v === 'string' && HEX_RE.test(v.trim());
}

export function normalizeHex(v) {
  let s = String(v || '').trim().toLowerCase();
  if (!isHexColor(s)) return '';
  if (s.length === 4) s = '#' + s[1] + s[1] + s[2] + s[2] + s[3] + s[3];
  return s;
}

export function parseHex(v) {
  const h = normalizeHex(v).slice(1);
  return {
    r: parseInt(h.slice(0, 2), 16),
    g: parseInt(h.slice(2, 4), 16),
    b: parseInt(h.slice(4, 6), 16),
  };
}

function formatHex({ r, g, b }) {
  const to = (c) => Math.max(0, Math.min(255, Math.round(c))).toString(16).padStart(2, '0');
  return '#' + to(r) + to(g) + to(b);
}

export function mixHex(value, base, weight) {
  const a = parseHex(value);
  const b = parseHex(base);
  const w = Math.max(0, Math.min(1, Number(weight) || 0));
  return formatHex({
    r: a.r + (b.r - a.r) * w,
    g: a.g + (b.g - a.g) * w,
    b: a.b + (b.b - a.b) * w,
  });
}

export function withAlpha(value, alpha) {
  if (value === 'transparent') return 'transparent';
  const { r, g, b } = parseHex(value);
  const a = Math.max(0, Math.min(1, Number(alpha)));
  return `rgba(${r}, ${g}, ${b}, ${a.toFixed(3)})`;
}

function linear(c) {
  return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
}

export function relativeLuminance(value) {
  const h = normalizeHex(value);
  if (!h) return 0;
  const r = parseInt(h.slice(1, 3), 16) / 255;
  const g = parseInt(h.slice(3, 5), 16) / 255;
  const b = parseInt(h.slice(5, 7), 16) / 255;
  return 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b);
}

export function isDarkColor(value) {
  return relativeLuminance(value) < 0.18;
}

export function contrastRatio(a, b) {
  const la = relativeLuminance(a);
  const lb = relativeLuminance(b);
  const hi = Math.max(la, lb);
  const lo = Math.min(la, lb);
  return (hi + 0.05) / (lo + 0.05);
}

export function onInk(label) {
  return contrastRatio(label, LIGHT_INK) >= contrastRatio(label, DARK_INK) - 0.5
    ? LIGHT_INK : DARK_INK;
}

/** 在 [0, stock] 里二分找仍满足 target 的最大混合权重（朝 base）。 */
function a11yLabelStep(text, base, surf, target, stock) {
  if (!text || !surf) return text;
  if (contrastRatio(text, surf) < target) return onInk(surf);
  const candidate = mixHex(text, base, stock);
  if (contrastRatio(candidate, surf) >= target) return candidate;
  let lo = 0;
  let hi = stock;
  for (let i = 0; i < 24; i += 1) {
    const mid = (lo + hi) / 2;
    if (contrastRatio(mixHex(text, base, mid), surf) >= target) lo = mid;
    else hi = mid;
  }
  return mixHex(text, base, lo);
}

function deriveStep(label, surf, target, stockLight, stockDark) {
  const darkLabel = isDarkColor(label);
  const base = darkLabel ? '#ffffff' : DARK_BASE;
  const stock = darkLabel ? stockLight : stockDark;
  return a11yLabelStep(label, base, surf, target, stock);
}

/* -------------------------------------------------------------- 设置清洗 */
export function cloneDefault() {
  return JSON.parse(JSON.stringify(DEFAULT_APPEARANCE));
}

function clamp(v, lo, hi, fallback) {
  const n = Number(v);
  if (!Number.isFinite(n)) return fallback;
  return Math.max(lo, Math.min(hi, n));
}

export function sanitizeAppearance(raw) {
  const out = cloneDefault();
  if (!raw || typeof raw !== 'object') return out;
  if (raw.dark && typeof raw.dark === 'object') {
    for (const role of ROLES) {
      const v = raw.dark[role];
      if (isHexColor(v)) out.dark[role] = normalizeHex(v);
    }
  }
  if (typeof raw.preset === 'string' && raw.preset) out.preset = raw.preset;
  for (const [key, [lo, hi]] of Object.entries(BOUNDS)) {
    out[key] = clamp(raw[key], lo, hi, out[key]);
  }
  return out;
}

export function presetById(id) {
  return DARK_PRESETS.find((p) => p.id === id) || null;
}

export function applyPreset(settings, id) {
  const p = presetById(id);
  if (!p) return settings;
  return { ...settings, preset: id, dark: { ...p.colors } };
}

export function validateDark(settings) {
  const errors = [];
  if (!isDarkColor(settings.dark.background)) errors.push('背景色太亮（本应用只支持深色外观）');
  if (!isDarkColor(settings.dark.panel)) errors.push('面板色太亮（本应用只支持深色外观）');
  return errors;
}

/* ------------------------------------------------------------ 令牌派生 */
export function buildAppearance(settings) {
  const dark = settings.dark;
  const base = DARK_BASE;
  const panel = dark.panel;
  const background = dark.background;
  const surfaceAlpha = settings.surfaceAlpha;

  const effectiveSurface = mixHex(panel, background, 1 - surfaceAlpha);
  const layer2 = mixHex(panel, base, 0.08);
  const layer3 = mixHex(panel, base, 0.14);
  const sidebar = mixHex(panel, base, 0.04);

  const textContrast = contrastRatio(dark.text, effectiveSurface);
  const text = textContrast >= 4.5 ? dark.text : onInk(effectiveSurface);
  const text2 = deriveStep(text, effectiveSurface, 7, 0.38, 0.16);
  const text3 = deriveStep(text, effectiveSurface, 4.5, 0.58, 0.53);

  const accent = dark.accent;
  const accentHover = mixHex(accent, '#ffffff', 0.12);
  const onAccent = onInk(accent);
  const border = dark.border;
  const borderStrong = mixHex(border, text, 0.12);
  const hover = withAlpha(mixHex(panel, '#ffffff', 0.06),
    Math.min(1, surfaceAlpha + 0.05));
  const hoverStrong = withAlpha(mixHex(panel, '#ffffff', 0.10),
    Math.min(1, surfaceAlpha + 0.08));

  const aurora = [
    `radial-gradient(1100px 720px at 6% -12%, ${withAlpha(accent, 0.30)}, transparent 64%)`,
    `radial-gradient(900px 640px at 102% 4%, ${withAlpha(mixHex(accent, '#7c3aed', 0.55), 0.22)}, transparent 60%)`,
    `radial-gradient(1000px 760px at 62% 112%, ${withAlpha(mixHex(accent, '#0f766e', 0.55), 0.16)}, transparent 64%)`,
    'linear-gradient(180deg, #080a10 0%, #0b0e15 58%, #080a10 100%)',
  ].join(', ');

  const vars = {
    '--ac-bg': background,
    '--ac-panel': panel,
    '--ac-layer-2': layer2,
    '--ac-layer-3': layer3,
    '--ac-sidebar': sidebar,
    '--ac-input': dark.input,
    '--ac-border': border,
    '--ac-border-strong': borderStrong,
    '--ac-border-soft': withAlpha(border, 0.55),
    '--ac-text': text,
    '--ac-text-2': text2,
    '--ac-text-3': text3,
    '--ac-accent': accent,
    '--ac-accent-hover': accentHover,
    '--ac-on-accent': onAccent,
    '--ac-hover': hover,
    '--ac-hover-strong': hoverStrong,
    '--ac-panel-rgba': withAlpha(panel, surfaceAlpha),
    '--ac-layer2-rgba': withAlpha(layer2, Math.min(1, surfaceAlpha * 0.92)),
    '--ac-layer3-rgba': withAlpha(layer3, Math.min(1, surfaceAlpha * 0.96)),
    '--ac-sidebar-rgba': withAlpha(sidebar, settings.sidebarAlpha),
    '--ac-modal-rgba': withAlpha(layer2, settings.modalAlpha),
    '--ac-menu-rgba': withAlpha(layer3, 0.985),
    '--ac-input-rgba': withAlpha(dark.input, settings.inputAlpha),
    '--ac-surface-alpha': String(surfaceAlpha),
    '--ac-sidebar-alpha': String(settings.sidebarAlpha),
    '--ac-modal-alpha': String(settings.modalAlpha),
    '--ac-input-alpha': String(settings.inputAlpha),
    '--ac-glass-blur': `${settings.glassBlur}px`,
    '--ac-bg-blur': `${settings.backgroundBlur}px`,
    '--ac-bg-opacity': String(settings.backgroundOpacity),
    '--ac-scrim': String(settings.scrim),
    '--ac-aurora': aurora,
  };

  return {
    vars,
    meta: {
      effectiveSurface,
      contrast: {
        primary: contrastRatio(text, effectiveSurface),
        secondary: contrastRatio(text2, effectiveSurface),
        tertiary: contrastRatio(text3, effectiveSurface),
        onAccent: contrastRatio(onAccent, accent),
      },
    },
  };
}

export function applyAppearance(settings, root = document.documentElement) {
  const built = buildAppearance(settings);
  for (const [k, v] of Object.entries(built.vars)) root.style.setProperty(k, v);
  root.dataset.preset = settings.preset || 'custom';
  return built;
}

/* ------------------------------------------------------- 配色 JSON 互导 */
export function exportScheme(settings) {
  const colors = { ...settings.dark };
  return JSON.stringify({ version: 1, colors, dark: colors }, null, 2);
}

export function parseScheme(text) {
  let raw;
  try {
    raw = JSON.parse(String(text || ''));
  } catch {
    throw new Error('不是合法 JSON');
  }
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
    throw new Error('配色方案根节点必须是对象');
  }
  const source = (raw.dark && typeof raw.dark === 'object') ? raw.dark
    : (raw.colors && typeof raw.colors === 'object') ? raw.colors : null;
  if (!source) throw new Error('缺少 colors / dark 字段');
  const colors = {};
  let n = 0;
  for (const role of ROLES) {
    if (source[role] === undefined) continue;
    if (source[role] === '') continue;
    if (!isHexColor(source[role])) throw new Error(`角色 ${role} 的颜色不合法`);
    colors[role] = normalizeHex(source[role]);
    n += 1;
  }
  if (n === 0) throw new Error('没有可用的颜色角色');
  return colors;
}
