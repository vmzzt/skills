#!/usr/bin/env node
// Audit a rendered page against the design system rules, measured in the browser (computed styles).
//
// Usage: node audit-render.mjs --url <url> [--width 1440] [--height 900] [--scheme dark|light]
//                              [--rules rules.json] [--out report.md]
// rules.json (all optional):
// { "fontSizes": [12,14,16,20,28], "radii": [0,6,10,14,9999], "spacing": [0,4,8,12,16,20,24,32,48],
//   "minTarget": 44, "minBodyContrast": 4.5, "minLargeContrast": 3.0, "minBodyFontSize": 14 }
// Reports: font-size histogram (values outside the scale), distinct radii (outside the set),
// paddings/gaps off the spacing scale, text contrast below minimum (text and background as painted: any
// color notation, translucent layers and opacity; inactive controls are exempt, WCAG 1.4.3), interactive
// targets smaller than minTarget (a link in a sentence is exempt, WCAG 2.5.8), horizontal overflow.
// Text over a background image or gradient, or hidden by opacity 0, is listed as not measured and named in
// the verdict line. An image placed behind the text by position is not seen: check it by eye.
// Exit 1 when any rule fails, 2 on bad input, when the page does not open or shows no text. Needs `playwright` (project or NODE_PATH).
if (process.argv.slice(2).some((a) => a === '-h' || a === '--help')) { console.log('usage: node audit-render.mjs --url <url> [--width 1440] [--height 900] [--scheme dark|light] [--rules rules.json]'); process.exit(0); }
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';

const argv = process.argv.slice(2);
const bad = (msg) => { console.error(`bad input: ${msg}`); process.exit(2); };
const OPTIONS = ['--url', '--width', '--height', '--scheme', '--rules', '--out'];
for (let i = 0; i < argv.length; i += 2) {
  if (!OPTIONS.includes(argv[i])) bad(`unknown option ${argv[i]}; the options are ${OPTIONS.join(', ')}`);
  if (argv[i + 1] === undefined || argv[i + 1].startsWith('--')) bad(`missing value for ${argv[i]}`);
}
const arg = (k, d) => { const i = argv.indexOf(`--${k}`); return i >= 0 ? argv[i + 1] : d; };
const url = arg('url');
if (!url) { console.error('usage: node audit-render.mjs --url <url> [--rules rules.json]'); process.exit(2); }
if (!['light', 'dark'].includes(arg('scheme', 'light'))) bad(`--scheme takes light or dark, got ${arg('scheme')}`);
for (const k of ['width', 'height']) if (!(Number(arg(k, 1)) > 0)) bad(`--${k} must be a positive number, got ${arg(k)}`);
const RULES = ['fontSizes', 'radii', 'spacing', 'minTarget', 'minBodyContrast', 'minLargeContrast', 'minBodyFontSize'];
let rules = {};
if (arg('rules')) {
  try { rules = JSON.parse(fs.readFileSync(arg('rules'), 'utf8')); } catch (e) { bad(`--rules ${arg('rules')}: ${e.message}`); }
  if (!rules || typeof rules !== 'object' || Array.isArray(rules)) bad(`--rules ${arg('rules')}: not a JSON object`);
  const typo = Object.keys(rules).find((k) => !RULES.includes(k));
  if (typo) bad(`--rules ${arg('rules')}: unknown rule ${typo}; the rules are ${RULES.join(', ')}`);
}
let chromium;
try { ({ chromium } = createRequire(path.join(process.cwd(), 'noop.js'))('playwright')); }
catch { console.error('playwright not found: install it in the project or set NODE_PATH'); process.exit(2); }

const browser = await chromium.launch();
const page = await browser.newPage({
  viewport: { width: Number(arg('width', 1440)), height: Number(arg('height', 900)) },
  colorScheme: arg('scheme', 'light'),
});
// a page that polls is never idle: wait for the load, then at most IDLE_MS for the network to go quiet, and
// say when it did not
const IDLE_MS = 10000;
async function open(pg, address) {
  await pg.goto(address);
  try { await pg.waitForLoadState('networkidle', { timeout: IDLE_MS }); } catch (e) {
    if (e.name !== 'TimeoutError') throw e;
    console.error(`note: ${pg.url()} kept the network busy for ${IDLE_MS / 1000} s (polling or a slow request); the page was measured as it was then`);
  }
}
try { await open(page, url); } catch (e) {
  await browser.close();
  bad(`cannot open ${url}: ${String(e.message).split('\n')[0]}`);
}
const r = await page.evaluate((cfg) => {
  // The browser paints each color on one pixel, over black and over white: every notation reads the same
  // way. A pixel is { r, g, b, a } with r, g and b already multiplied by a.
  const ctx = Object.assign(document.createElement('canvas'), { width: 1, height: 1 }).getContext('2d', { willReadFrequently: true });
  const paint = (c, base) => { ctx.fillStyle = base; ctx.fillRect(0, 0, 1, 1); ctx.fillStyle = c; ctx.fillRect(0, 0, 1, 1); return ctx.getImageData(0, 0, 1, 1).data; };
  const seen = new Map();
  const pixel = (c) => {
    if (!seen.has(c)) { const k = paint(c, '#000'), w = paint(c, '#fff'); seen.set(c, { r: k[0], g: k[1], b: k[2], a: 1 - (w[0] - k[0] + w[1] - k[1] + w[2] - k[2]) / 765 }); }
    return seen.get(c);
  };
  const over = (f, b) => ({ r: f.r + b.r * (1 - f.a), g: f.g + b.g * (1 - f.a), b: f.b + b.b * (1 - f.a), a: f.a + b.a * (1 - f.a) });
  const fade = (p, o) => ({ r: p.r * o, g: p.g * o, b: p.b * o, a: p.a * o });
  const lin = (v) => { v /= 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
  const lum = (c) => 0.2126 * lin(c.r) + 0.7152 * lin(c.g) + 0.0722 * lin(c.b);
  const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  // text and background as painted, from the element to the page: each parent goes under what its
  // children painted, and its opacity fades both
  const painted = (el) => {
    let text = pixel(getComputedStyle(el).color), bg = { r: 0, g: 0, b: 0, a: 0 }, image = false, shown = 1;
    for (let n = el; n; n = n.parentElement) {
      const s = getComputedStyle(n), c = pixel(s.backgroundColor), o = Number(s.opacity);
      if (s.backgroundImage !== 'none' && bg.a < 0.99) image = true;
      text = fade(over(text, c), o); bg = fade(over(bg, c), o); shown *= o;
    }
    const white = { r: 255, g: 255, b: 255, a: 1 };
    return { text: over(text, white), bg: over(bg, white), image, shown };
  };
  // a link in a line that also has text of its own is as tall as the line allows (WCAG 2.5.8, inline)
  const inlineOf = (n) => getComputedStyle(n).display === 'inline';
  const lineText = (n) => [...n.childNodes].some((k) => (k.nodeType === 3 ? /[\p{L}\p{N}]/u.test(k.textContent) : k.nodeType === 1 && !k.matches('a, button') && inlineOf(k) && lineText(k)));
  const inSentence = (el) => { if (!el.matches('a[href], [role=link]') || !inlineOf(el)) return false; let p = el.parentElement; while (p.parentElement && inlineOf(p)) p = p.parentElement; return lineText(p); };
  const visible = (el) => { const b = el.getBoundingClientRect(); const s = getComputedStyle(el); return b.width > 0 && b.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const label = (el) => `${el.tagName.toLowerCase()}${el.id ? '#' + el.id : ''}${el.className && typeof el.className === 'string' ? '.' + el.className.trim().split(/\s+/).slice(0, 2).join('.') : ''}`;
  const out = { sizes: {}, radii: {}, spacing: {}, contrast: [], unmeasured: [], targets: [], small: [] };
  for (const el of document.querySelectorAll('body *')) {
    if (!visible(el)) continue;
    const s = getComputedStyle(el);
    const hasText = [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim());
    if (hasText) {
      const fs = parseFloat(s.fontSize);
      out.sizes[fs] = (out.sizes[fs] || 0) + 1;
      const { text, bg, image, shown } = painted(el);
      const name = `${label(el)} "${el.textContent.trim().slice(0, 30)}"`;
      if (shown === 0) out.unmeasured.push(`${name} opacity 0`);
      else if (image) out.unmeasured.push(`${name} over an image or gradient`);
      else if (!el.closest(':disabled, [aria-disabled=true]')) {
        const large = fs >= 24 || (fs >= 18.66 && Number(s.fontWeight) >= 700);
        const min = large ? cfg.minLargeContrast : cfg.minBodyContrast;
        const cr = ratio(text, bg);
        if (cr < min) out.contrast.push(`${name} ${cr.toFixed(2)}:1 < ${min}:1`);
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
      if (inSentence(el)) continue;
      if (b.width < cfg.minTarget || b.height < cfg.minTarget) out.targets.push(`${label(el)} ${Math.round(b.width)}x${Math.round(b.height)}`);
    }
  }
  out.overflow = document.documentElement.scrollWidth > window.innerWidth;
  return out;
}, { minTarget: rules.minTarget ?? 44, minBodyContrast: rules.minBodyContrast ?? 4.5, minLargeContrast: rules.minLargeContrast ?? 3, minBodyFontSize: rules.minBodyFontSize ?? 12 });
await browser.close();
if (!Object.keys(r.sizes).length) bad(`${url} shows no text: nothing was measured (did the app render?)`);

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
let gap = '';
if (r.unmeasured.length) {
  sec.push(`## Contrast not measured (${r.unmeasured.length})\n${r.unmeasured.slice(0, 40).map((i) => `- ${i}`).join('\n')}`);
  gap = `; not covered: contrast of ${r.unmeasured.length} text element(s), check by eye`;
}
const report = `${sec.join('\n\n')}\n\n${fails ? `FAIL: ${fails} rule(s) broken` : 'OK: render follows the design system rules'}${gap}\n`;
if (arg('out')) fs.writeFileSync(arg('out'), report);
console.log(report);
process.exit(fails ? 1 : 0);
