// Node 单测：外观纯逻辑（不需要浏览器 / DSH）。
// 运行：node tests/test_appearance.mjs
import assert from 'node:assert/strict';
import * as AP from '../ui/appearance.js';

let n = 0;
function ok(name, fn) {
  fn();
  n += 1;
  console.log(`  ✓ ${name}`);
}

console.log('外观系统单测');

ok('6 个暗色预设，值与插件一致', () => {
  assert.equal(AP.DARK_PRESETS.length, 6);
  const ids = AP.DARK_PRESETS.map((p) => p.id);
  assert.deepEqual(ids, ['default', 'midnight', 'ocean', 'forest', 'rose', 'monochrome']);
  const midnight = AP.DARK_PRESETS.find((p) => p.id === 'midnight').colors;
  assert.equal(midnight.background, '#1b1e2c');
  assert.equal(midnight.panel, '#232737');
  assert.equal(midnight.accent, '#7c9cff');
});

ok('默认外观派生 CSS 变量齐全', () => {
  const built = AP.buildAppearance(AP.cloneDefault());
  for (const key of ['--ac-bg', '--ac-panel', '--ac-text', '--ac-text-2',
    '--ac-text-3', '--ac-accent', '--ac-on-accent', '--ac-panel-rgba',
    '--ac-glass-blur', '--ac-aurora', '--ac-hover']) {
    assert.ok(built.vars[key], `缺变量 ${key}`);
  }
  assert.match(built.vars['--ac-glass-blur'], /px$/);
  assert.ok(built.vars['--ac-aurora'].includes('radial-gradient'));
});

ok('所有预设满足 WCAG 派生目标', () => {
  for (const preset of AP.DARK_PRESETS) {
    const s = AP.applyPreset(AP.cloneDefault(), preset.id);
    const built = AP.buildAppearance(s);
    const c = built.meta.contrast;
    assert.ok(c.primary >= 4.5, `${preset.id} primary ${c.primary}`);
    assert.ok(c.secondary >= 7 - 1e-6, `${preset.id} secondary ${c.secondary}`);
    assert.ok(c.tertiary >= 4.5 - 1e-6, `${preset.id} tertiary ${c.tertiary}`);
    assert.ok(c.onAccent >= 4.5 - 1e-6, `${preset.id} onAccent ${c.onAccent}`);
  }
});

ok('导出 / 导入往返一致', () => {
  const s = AP.applyPreset(AP.cloneDefault(), 'ocean');
  const json = AP.exportScheme(s);
  const parsed = AP.parseScheme(json);
  assert.deepEqual(parsed, s.dark);
  const raw = JSON.parse(json);
  assert.equal(raw.version, 1);
  assert.deepEqual(raw.dark, raw.colors);
});

ok('导入非法 JSON / 非法颜色会报错', () => {
  assert.throws(() => AP.parseScheme('not json'), /JSON/);
  assert.throws(() => AP.parseScheme('{"colors":{"accent":"red"}}'), /不合法/);
  assert.throws(() => AP.parseScheme('{"foo":1}'), /缺少/);
});

ok('浅色方案被拒（深色约束）', () => {
  const s = AP.cloneDefault();
  s.dark.background = '#ffffff';
  assert.ok(AP.validateDark(s).length > 0);
  s.dark.background = '#151517';
  s.dark.panel = '#eeeeee';
  assert.ok(AP.validateDark(s).length > 0);
});

ok('数值夹取与预设 custom 语义', () => {
  const s = AP.sanitizeAppearance({
    dark: { background: '#1b1e2c' },
    surfaceAlpha: 9, glassBlur: -5, scrim: 2,
  });
  assert.equal(s.surfaceAlpha, 1);
  assert.equal(s.glassBlur, 0);
  assert.equal(s.scrim, 1);
  const custom = { ...s, preset: 'custom' };
  assert.equal(AP.applyPreset(custom, 'rose').preset, 'rose');
  assert.equal(AP.applyPreset(custom, 'rose').dark.background, '#291a21');
});

ok('对比度工具', () => {
  assert.ok(AP.contrastRatio('#ffffff', '#000000') > 20);
  assert.ok(AP.contrastRatio('#A78BFA', '#151517') > 4.5);
  assert.equal(AP.normalizeHex('#ABC'), '#aabbcc');
  assert.equal(AP.withAlpha('#000000', 0.5), 'rgba(0, 0, 0, 0.500)');
});

console.log(`\n通过 ${n} 项`);
