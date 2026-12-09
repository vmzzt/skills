#!/usr/bin/env node
// Audit a rendered page against the design system rules, measured in the browser (computed styles).
//
// Usage: node audit-render.mjs --url <url> [--width 1440] [--height 900] [--scheme dark|light]
//                              [--rules rules.json] [--out report.md]
// rules.json (all optional):
// { "fontSizes": [12,14,16,20,28], "radii": [0,6,10,14,9999], "spacing": [0,4,8,12,16,20,24,32,48],
//   "minTarget": 44, "minBodyContrast": 4.5, "minLargeContrast": 3.0, "minBodyFontSize": 14 }
// Reports: font-size histogram (values outside the scale), distinct radii (outside the set),
// paddings/gaps off the spacing scale, text contrast below minimum (against the nearest opaque
// background), interactive targets smaller than minTarget, horizontal overflow.
// Exit 1 when any rule fails, 2 on bad input. Needs `playwright` (project or NODE_PATH).
if (process.argv.slice(2).some((a) => a === '-h' || a === '--help')) { console.log('usage: node audit-render.mjs --url <url> [--width 1440] [--height 900] [--scheme dark|light] [--rules rules.json]'); process.exit(0); }
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';

const argv = process.argv.slice(2);
const arg = (k, d) => { const i = argv.indexOf(`--${k}`); return i >= 0 ? argv[i + 1] : d; };
const url = arg('url');
if (!url) { console.error('usage: node audit-render.mjs --url <url> [--rules rules.json]'); process.exit(2); }
const rules = arg('rules') ? JSON.parse(fs.readFileSync(arg('rules'), 'utf8')) : {};
let chromium;
try { ({ chromium } = createRequire(path.join(process.cwd(), 'noop.js'))('playwright')); }
catch { console.error('playwright not found: install it in the project or set NODE_PATH'); process.exit(2); }

const browser = await chromium.launch();
const page = await browser.newPage({
  viewport: { width: Number(arg('width', 1440)), height: Number(arg('height', 900)) },
  colorScheme: arg('scheme', 'light'),
});
await page.goto(url, { waitUntil: 'networkidle' });
const r = await page.evaluate((cfg) => {
  const parse = (c) => { const m = c.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[ ,/]+/).filter(Boolean).map(Number); return { r: p[0], g: p[1], b: p[2], a: p[3] ?? 1 }; };
  const lin = (v) => { v /= 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
  const lum = (c) => 0.2126 * lin(c.r) + 0.7152 * lin(c.g) + 0.0722 * lin(c.b);
  const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  const bgOf = (el) => { for (let n = el; n; n = n.parentElement) { const c = parse(getComputedStyle(n).backgroundColor); if (c && c.a >= 0.99) return c; } return { r: 255, g: 255, b: 255, a: 1 }; };
  const visible = (el) => { const b = el.getBoundingClientRect(); const s = getComputedStyle(el); return b.width > 0 && b.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const label = (el) => `${el.tagName.toLowerCase()}${el.id ? '#' + el.id : ''}${el.className && typeof el.className === 'string' ? '.' + el.className.trim().split(/\s+/).slice(0, 2).join('.') : ''}`;
  const out = { sizes: {}, radii: {}, spacing: {}, contrast: [], targets: [], small: [] };
  for (const el of document.querySelectorAll('body *')) {
    if (!visible(el)) continue;
    const s = getComputedStyle(el);
    const hasText = [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim());
    if (hasText) {
      const fs = parseFloat(s.fontSize);
      out.sizes[fs] = (out.sizes[fs] || 0) + 1;
      const fg = parse(s.color);
      if (fg) {
        const large = fs >= 24 || (fs >= 18.66 && Number(s.fontWeight) >= 700);
        const min = large ? cfg.minLargeContrast : cfg.minBodyContrast;
        const cr = ratio(fg, bgOf(el));
        if (cr < min) out.contrast.push(`${label(el)} "${el.textContent.trim().slice(0, 30)}" ${cr.toFixed(2)}:1 < ${min}:1`);
      }
      if (fs < cfg.minBodyFontSize && !['small', 'sup', 'sub', 'kbd', 'code'].includes(el.tagName.toLowerCase())) out.small.push(`${label(el)} ${fs}px`);
    }
    const rad = parseFloat(s.borderTopLeftRadius);
    if (rad) out.radii[rad] = (out.radii[rad] || 0) + 1;
    for (const p of ['paddingTop', 'paddingRight', 'paddingBottom', 'paddingLeft', 'rowGap', 'columnGap']) {
      const v = parseFloat(s[p]); if (v) out.spacing[v] = (out.spacing[v] || 0) + 1;
    }
    if (el.matches('a[href], button, input, select, textarea, [role=button], [role=link], [tabindex]:not([tabindex="-1"])')) {
      const b = el.getBoundingClientRect();
      if (b.width < cfg.minTarget || b.height < cfg.minTarget) out.targets.push(`${label(el)} ${Math.round(b.width)}x${Math.round(b.height)}`);
    }
  }
  out.overflow = document.documentElement.scrollWidth > window.innerWidth;
  return out;
}, { minTarget: rules.minTarget ?? 44, minBodyContrast: rules.minBodyContrast ?? 4.5, minLargeContrast: rules.minLargeContrast ?? 3, minBodyFontSize: rules.minBodyFontSize ?? 12 });
await browser.close();

const off = (hist, allowed) => (allowed ? Object.keys(hist).map(Number).filter((v) => !allowed.includes(v)) : []);
const sec = [];
let fails = 0;
const add = (title, items) => { sec.push(`## ${title} (${items.length})\n${items.slice(0, 40).map((i) => `- ${i}`).join('\n') || '- none'}`); fails += items.length ? 1 : 0; };
sec.push(`# Render audit\n${url} | ${arg('width', 1440)}x${arg('height', 900)} | ${arg('scheme', 'light')}\n\nFont sizes used: ${Object.entries(r.sizes).map(([k, v]) => `${k}px x${v}`).join(', ')}`);
add('Font sizes outside the scale', off(r.sizes, rules.fontSizes).map((v) => `${v}px (${r.sizes[v]} elements)`));
add('Radii outside the set', off(r.radii, rules.radii).map((v) => `${v}px (${r.radii[v]})`));
add('Spacing outside the scale', off(r.spacing, rules.spacing).map((v) => `${v}px (${r.spacing[v]})`));
add('Text below contrast minimum', r.contrast);
add(`Interactive targets below ${rules.minTarget ?? 44}px`, r.targets);
add('Text below minimum font size', r.small);
add('Horizontal overflow', r.overflow ? ['page wider than viewport'] : []);
const report = `${sec.join('\n\n')}\n\n${fails ? `FAIL: ${fails} rule(s) broken` : 'OK: render follows the design system rules'}\n`;
if (arg('out')) fs.writeFileSync(arg('out'), report);
console.log(report);
process.exit(fails ? 1 : 0);
