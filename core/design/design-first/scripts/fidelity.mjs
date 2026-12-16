#!/usr/bin/env node
// Prove design fidelity on the real render: measure computed styles against the approved design spec,
// take the render screenshot in the same state, and compose it side by side with the design export.
// With an approved HTML prototype, the prototype IS the spec: the same selectors are measured on the
// prototype and on the app, in the same viewport and state, and the app must match.
//
// Usage: node fidelity.mjs --spec spec.json --out <dir> [--design design.png] [--url <override>]
//                          [--prototype <approved prototype url or .html file>]
// Needs the `playwright` package (resolved from the project or NODE_PATH) and an installed browser.
//
// spec.json:
// {
//   "url": "http://localhost:3000/settings",
//   "viewport": { "width": 1440, "height": 900 },
//   "colorScheme": "dark",            // "dark" | "light"
//   "reducedMotion": "no-preference", // or "reduce"
//   "fullPage": true,
//   "tolerancePx": 1,                 // allowed delta for px values
//   "before": [ { "action": "click", "selector": "#open-panel" } ],   // optional: reach the state
//   "prototype": "proto/settings-v3.html",   // optional (or --prototype): the APPROVED prototype
//   "prototypeSha256": "<sha256>",           // required with a prototype: the bytes opened (path, file: or
//                                            // http URL, with or without ?state=) must have this sha256
//   "elements": [
//     { "name": "page title", "selector": "h1",
//       "expect": { "font-size": "28px", "font-weight": "600", "line-height": "34px", "color": "#f2f2f2" } },
//     { "name": "primary button", "selector": "button[data-variant=primary]", "state": "hover",
//       "expect": { "background-color": "#ffc15e", "border-radius": "6px", "height": "36px" } }
//   ]
// }
// "height"/"width" are measured from the bounding box. "state": "hover" | "focus" applies before measuring.
// With a prototype, an element may list "props": ["font-size", "color", ...] instead of "expect": the
// expected values are measured on the prototype (same selector, or "prototypeSelector"). An explicit
// "expect" value wins over the prototype value. The prototype screenshot is the left side of
// side-by-side.png when --design is not given. The "before" steps run on the prototype too.
// Exit 0 when every expectation holds, 1 on any mismatch or missing element, 2 on bad input.
const USAGE = 'usage: node fidelity.mjs --spec spec.json --out <dir> [--design design.png] [--url <url>] [--prototype <url|file.html>]';
if (process.argv.slice(2).some((a) => a === '-h' || a === '--help')) { console.log(USAGE); process.exit(0); }
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import crypto from 'node:crypto';
import { fileURLToPath, pathToFileURL } from 'node:url';

const args = Object.fromEntries(
  process.argv.slice(2).reduce((acc, cur, i, all) => (cur.startsWith('--') ? [...acc, [cur.slice(2), all[i + 1]]] : acc), []),
);
if (!args.spec || !args.out) {
  console.error(USAGE);
  process.exit(2);
}
let spec;
try {
  spec = JSON.parse(fs.readFileSync(args.spec, 'utf8'));
} catch (e) {
  console.error(`bad input: ${args.spec}: ${e.message}`);
  process.exit(2);
}
if (!Array.isArray(spec.elements) || spec.elements.length === 0) {
  console.error('bad input: spec.elements is empty; a fidelity check with nothing to measure proves nothing');
  process.exit(2);
}
const url = args.url || spec.url;
const protoArg = args.prototype || spec.prototype;
let protoUrl = null;
// The prototype opened must be the approved bytes, whatever form the input takes (path, path with
// ?state=, file: URL, http URL): the hash of the approval record is required and checked first.
const sha256 = (buf) => crypto.createHash('sha256').update(buf).digest('hex');
const refuse = (msg) => { console.error(`bad input: ${msg}`); process.exit(2); };
if (protoArg) {
  if (!/^[0-9a-f]{64}$/i.test(String(spec.prototypeSha256 || ''))) {
    refuse('a prototype needs "prototypeSha256" in the spec: the sha256 of the approval record');
  }
  let bytes;
  if (/^https?:/.test(protoArg)) {
    try {
      const res = await fetch(protoArg);
      if (!res.ok) refuse(`prototype ${protoArg} answered ${res.status}`);
      bytes = Buffer.from(await res.arrayBuffer());
    } catch (e) { refuse(`prototype ${protoArg} cannot be read: ${e.message}`); }
    protoUrl = protoArg;
  } else {
    const file = /^file:/.test(protoArg) ? fileURLToPath(protoArg.replace(/[?#].*$/, '')) : protoArg.replace(/[?#].*$/, '');
    if (!fs.existsSync(file) || !fs.statSync(file).isFile()) refuse(`prototype ${protoArg} not found`);
    bytes = fs.readFileSync(file);
    const suffix = /^file:/.test(protoArg) ? '' : protoArg.slice(file.length);
    protoUrl = /^file:/.test(protoArg) ? protoArg : pathToFileURL(path.resolve(file)).href + suffix;
  }
  const sha = sha256(bytes);
  if (sha !== spec.prototypeSha256.toLowerCase()) {
    refuse(`${protoArg} sha256 ${sha.slice(0, 12)} is not the approved prototype ${spec.prototypeSha256.slice(0, 12)}`);
  }
}
if (!protoUrl && spec.elements.some((el) => !el.expect)) {
  console.error('bad input: an element without "expect" needs a prototype (--prototype or spec.prototype)');
  process.exit(2);
}
let chromium;
try {
  ({ chromium } = createRequire(path.join(process.cwd(), 'noop.js'))('playwright'));
} catch {
  try { ({ chromium } = await import('playwright')); } catch {
    console.error('playwright not found: install it in the project or set NODE_PATH');
    process.exit(2);
  }
}
const tol = spec.tolerancePx ?? 1;
fs.mkdirSync(args.out, { recursive: true });

const toHex = (v) => {
  const m = String(v).match(/rgba?\(\s*(\d+)[,\s]+(\d+)[,\s]+(\d+)(?:[,\s/]+([\d.]+))?\s*\)/);
  if (!m) return String(v).trim().toLowerCase();
  const hex = [m[1], m[2], m[3]].map((n) => Number(n).toString(16).padStart(2, '0')).join('');
  const a = m[4] !== undefined && Number(m[4]) < 1 ? Math.round(Number(m[4]) * 255).toString(16).padStart(2, '0') : '';
  return `#${hex}${a}`;
};
const norm = (v) => String(v).trim().toLowerCase();
const compare = (prop, expected, actual) => {
  if (/color/.test(prop)) return { ok: toHex(actual) === toHex(expected), shown: toHex(actual) };
  const e = parseFloat(expected), a = parseFloat(actual);
  if (/px$/.test(norm(expected)) && !Number.isNaN(a)) return { ok: Math.abs(e - a) <= tol, shown: `${a}px`, delta: (a - e).toFixed(1) };
  return { ok: norm(actual) === norm(expected), shown: norm(actual) };
};

const browser = await chromium.launch();
const context = await browser.newContext({
  viewport: spec.viewport || { width: 1440, height: 900 },
  colorScheme: spec.colorScheme || 'light',
  reducedMotion: spec.reducedMotion || 'no-preference',
});
const page = await context.newPage();
const rows = [];
let failures = 0;
const reach = async (pg) => {
  for (const step of spec.before || []) {
    if (step.action === 'click') await pg.click(step.selector);
    if (step.action === 'hover') await pg.hover(step.selector);
    if (step.action === 'wait') await pg.waitForSelector(step.selector);
  }
};
const measure = async (loc, state, props) => {
  if (state === 'hover') await loc.hover();
  if (state === 'focus') await loc.focus();
  return loc.evaluate((node, ps) => {
    const cs = getComputedStyle(node);
    const box = node.getBoundingClientRect();
    return Object.fromEntries(ps.map((p) => [p, p === 'height' ? `${box.height}px` : p === 'width' ? `${box.width}px` : cs.getPropertyValue(p)]));
  }, props);
};
try {
  if (protoUrl) {
    const proto = await context.newPage();
    await proto.goto(protoUrl, { waitUntil: 'networkidle' });
    await reach(proto);
    await proto.screenshot({ path: path.join(args.out, 'prototype.png'), fullPage: spec.fullPage !== false });
    for (const el of spec.elements) {
      const props = [...new Set([...(el.props || []), ...Object.keys(el.expect || {})])];
      const loc = proto.locator(el.prototypeSelector || el.selector).first();
      if ((await loc.count()) === 0) {
        rows.push([el.name, el.prototypeSelector || el.selector, '(prototype element)', 'present', 'MISSING IN PROTOTYPE', '', 'FAIL']);
        failures++;
        el.skip = true;
        continue;
      }
      el.expect = { ...(await measure(loc, el.state, props)), ...(el.expect || {}) };
      if (el.state) await proto.mouse.move(0, 0);
    }
    await proto.close();
  }
  await page.goto(url, { waitUntil: 'networkidle' });
  await reach(page);
  await page.screenshot({ path: path.join(args.out, 'render.png'), fullPage: spec.fullPage !== false });

  for (const el of spec.elements || []) {
    if (el.skip) continue;
    const loc = page.locator(el.selector).first();
    if ((await loc.count()) === 0) {
      rows.push([el.name, el.selector, '(element)', 'present', 'MISSING', '', 'FAIL']);
      failures++;
      continue;
    }
    const measured = await measure(loc, el.state, Object.keys(el.expect || {}));
    for (const [prop, expected] of Object.entries(el.expect || {})) {
      const r = compare(prop, expected, measured[prop]);
      if (!r.ok) failures++;
      rows.push([el.name, el.selector, prop, /color/.test(prop) ? toHex(expected) : expected, r.shown, r.delta ?? '', r.ok ? 'ok' : 'FAIL']);
    }
    if (el.state) await page.mouse.move(0, 0);
  }
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  rows.push(['page', 'html', 'horizontal overflow', 'none', overflow ? 'yes' : 'none', '', overflow ? 'FAIL' : 'ok']);
  if (overflow) failures++;

  const left = args.design && fs.existsSync(args.design) ? args.design : protoUrl ? path.join(args.out, 'prototype.png') : null;
  if (left) {
    const b64 = (p) => `data:image/png;base64,${fs.readFileSync(p).toString('base64')}`;
    const side = await context.newPage();
    await side.setViewportSize({ width: 2 * (spec.viewport?.width || 1440) + 48, height: 200 });
    await side.setContent(`<body style="margin:0;background:#808080;font:14px sans-serif">
      <div style="display:flex;gap:16px;padding:16px;align-items:flex-start">
      <figure style="margin:0"><figcaption>${left === args.design ? 'design' : 'approved prototype'}</figcaption><img src="${b64(left)}" style="display:block;max-width:${spec.viewport?.width || 1440}px"></figure>
      <figure style="margin:0"><figcaption>render</figcaption><img src="${b64(path.join(args.out, 'render.png'))}" style="display:block;max-width:${spec.viewport?.width || 1440}px"></figure>
      </div></body>`);
    await side.screenshot({ path: path.join(args.out, 'side-by-side.png'), fullPage: true });
  }
} finally {
  await browser.close();
}

const header = '| element | selector | property | design | render | delta | result |\n|---|---|---|---|---|---|---|\n';
const body = rows.map((r) => `| ${r.join(' | ')} |`).join('\n');
const meta = `${protoUrl ? `Prototype: ${protoArg}${spec.prototypeSha256 ? ` (sha256 ${spec.prototypeSha256.slice(0, 12)})` : ''}\n` : ''}State: ${url} | ${JSON.stringify(spec.viewport || {})} | scheme ${spec.colorScheme || 'light'} | motion ${spec.reducedMotion || 'no-preference'}\n\n`;
const report = `${meta}${header}${body}\n\n${failures ? `FAIL: ${failures} mismatch(es)` : 'OK: render matches the design spec'}\n`;
fs.writeFileSync(path.join(args.out, 'report.md'), report);
fs.writeFileSync(path.join(args.out, 'measured.json'), JSON.stringify(rows, null, 2));
console.log(report);
process.exit(failures ? 1 : 0);
