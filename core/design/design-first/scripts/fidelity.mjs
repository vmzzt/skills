#!/usr/bin/env node
// Prove design fidelity on the real render: measure computed styles against the approved design spec,
// take the render screenshot in the same state, and compose it side by side with the design export.
// With an approved HTML prototype, the prototype IS the spec: the same selectors are measured on the
// prototype and on the app, in the same viewport and state, and the app must match.
//
// Usage: node fidelity.mjs --spec spec.json --out <dir> [--design design.png] [--url <override>]
//                          [--prototype <approved prototype url or .html file>]
//        node fidelity.mjs --digest <prototype.html>   # the digest of the approval record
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
//   "before": [ { "action": "click", "selector": "#open-panel" } ],   // optional: reach the state, in order:
//                                     // click | hover | wait (selector), fill (selector, value), press (value: a key)
//   "prototype": "proto/settings-v3.html",   // optional (or --prototype): the APPROVED prototype
//   "prototypeSha256": "<digest>",           // required with a prototype: `panel.py --digest` (or
//                                            // `fidelity.mjs --digest`) of the HTML and the local files it
//                                            // loads; the browser opens a snapshot of exactly those bytes.
//                                            // An HTTP prototype is fetched with its query (?state=...);
//                                            // a request outside the checked bytes is aborted and FAILS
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
// Exit 0 when every expectation holds, 1 on any mismatch or missing element, 2 on bad input or when a page
// does not open, does not reach the state, or the prototype shows another theme than "colorScheme".
const USAGE = 'usage: node fidelity.mjs --spec spec.json --out <dir> [--design design.png] [--url <url>] [--prototype <url|file.html>]';
if (process.argv.slice(2).some((a) => a === '-h' || a === '--help')) { console.log(USAGE); process.exit(0); }
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';

const sha256 = (buf) => crypto.createHash('sha256').update(buf).digest('hex');
// Digest of the prototype as rendered: the HTML and every local file it loads (src, poster, srcset,
// object data and link href, CSS url() and @import, followed through CSS, HTML and scripts), every local
// file a script or the page names in a string literal, and every other file under its folder, pages
// included, except hidden names: a script may build the name of what it loads at run time. A navigation
// link (a or area href) is not a load. A page alone in its folder keeps its plain sha256. Same algorithm
// as panel.py bundle_digest (old layout and symlinks refused the same way). read(abs) returns the bytes
// (file or HTTP); tryRead(abs) returns null when there is no such file; list(root) gives the folder (null
// over HTTP: the server lists nothing, so a file the page does not name is missing there and the digest
// differs: fail closed).
const TAG = /<([a-zA-Z][\w-]*)\b([^>]*)>/gs;
const ATTR = /(?<![\w-])(src|href|poster|data|srcset)\s*=\s*["']([^"']+)["']/gi;
const NAV = new Set(['a', 'area', 'base', 'form']);
const REF_CSS = /url\(\s*["']?([^"')]+?)["']?\s*\)|@import\s+["']([^"']+)["']/gi;
const LITERAL = /["'`]([^"'`\s<>(){}]+\.[A-Za-z0-9]{1,5})(?:[?#][^"'`\s]*)?["'`]/g;
const SCANNED = /\.(html?|css|js|mjs)$/;
const isLink = (p) => { try { return fs.lstatSync(p).isSymbolicLink(); } catch { return false; } };
// one folder per prototype (references/prototype.md); same rule as panel.py check_layout
const OLD_LAYOUT = new Set(['panel', 'panel.md', 'approval.md']);
const checkLayout = (main) => {
  const root = path.dirname(main);
  const old = fs.readdirSync(root).filter((n) => OLD_LAYOUT.has(n) || (n.startsWith('before-') && n.endsWith('.png'))).sort();
  if (['directions', 'approved'].includes(path.basename(root)) || old.length) {
    const why = old.length ? `${old.join(', ')} next to the page` : `the page sits in ${path.basename(root)}/ itself`;
    throw new Error(`old layout (${why}): move the page to directions/<name>/index.html or approved/v<n>/index.html, one folder per prototype (references/prototype.md)`);
  }
};
// every file under the folder, pages included, except hidden names (same rule as panel.py folder_files);
// a symlink is refused, never followed nor skipped
const folderFiles = (root) => {
  const out = [];
  const walk = (dir) => {
    const entries = fs.readdirSync(dir, { withFileTypes: true }).filter((e) => !e.name.startsWith('.'));
    for (const e of entries) {
      if (e.isSymbolicLink()) throw new Error(`${path.relative(root, path.join(dir, e.name))}: symlink in the prototype folder; copy the file`);
    }
    for (const e of entries.sort((x, y) => (x.name < y.name ? -1 : 1))) {
      const p = path.join(dir, e.name);
      if (e.isDirectory()) walk(p); else out.push(p);
    }
  };
  walk(root);
  return out;
};
const htmlRefs = (text) => {
  const out = [];
  for (const [, tag0, attrs] of text.matchAll(TAG)) {
    const tag = tag0.toLowerCase();
    for (const [, name0, value] of attrs.matchAll(ATTR)) {
      const name = name0.toLowerCase();
      if ((name === 'href' && NAV.has(tag)) || (name === 'data' && tag !== 'object')) continue;
      if (name === 'srcset') out.push(...value.split(',').filter((x) => x.trim()).map((x) => x.trim().split(/\s+/)[0]));
      else out.push(value);
    }
  }
  return out;
};
const REMOTE = /^[a-z][a-z0-9+.-]*:/i;
async function bundleDigest(main, read, sep = path.sep, join = path.join, dirname = path.dirname, normalize = path.normalize,
  tryRead = async (p) => { try { return fs.statSync(p).isFile() ? fs.readFileSync(p) : null; } catch { return null; } },
  list = folderFiles) {
  const root = dirname(main);
  if (list) {
    if (isLink(main)) throw new Error(`${path.basename(main)}: symlink; copy the page into its folder`);
    checkLayout(main);
  }
  const files = new Map(); const bytes = new Map(); const remote = new Set(); const todo = [[main, null]];
  const inside = (q) => q === root || q.startsWith(root + sep);
  const resolve = (r0, base) => {
    const r = r0.split('#')[0].split('?')[0];
    if (!r) return null;
    return normalize(r.startsWith('/') ? join(root, r.replace(/^\/+/, '')) : join(base, r));
  };
  while (todo.length) {
    const [p, known] = todo.pop();
    if (files.has(p)) continue;
    const data = known || await read(p);
    files.set(p, sha256(data)); bytes.set(p, data);
    const low = p.toLowerCase();
    if (!SCANNED.test(low) && p !== main) continue;
    const text = data.toString('utf8');
    const refs = /\.(css|js|mjs)$/.test(low) ? [] : htmlRefs(text);
    if (!/\.(js|mjs)$/.test(low)) refs.push(...[...text.matchAll(REF_CSS)].map((m) => m[1] || m[2]));
    for (let r of refs) {
      r = r.trim();
      if (REMOTE.test(r) || r.startsWith('//')) {
        if (!/^(data|mailto|tel|javascript|about):/i.test(r)) remote.add(r);
        continue;
      }
      const q = resolve(r, dirname(p));
      if (q === null) continue;
      if (!inside(q)) throw new Error(`${r}: leaves the folder of the prototype`);
      if (list && isLink(q)) throw new Error(`${r}: symlink in the prototype folder; copy the file`);
      todo.push([q, null]);
    }
    if (low.endsWith('.css')) continue;
    for (const [, r] of text.matchAll(LITERAL)) {  // a name in a script: followed only when the file exists
      if (REMOTE.test(r) || r.startsWith('//')) continue;
      for (const q of new Set([resolve(r, dirname(p)), resolve(r, root)])) {
        if (q === null || !inside(q) || files.has(q) || (list && isLink(q))) continue;
        const got = await tryRead(q);
        if (got) todo.push([q, got]);
      }
    }
  }
  for (const q of list ? list(root) : []) {  // what a script loads by a built name
    if (files.has(q)) continue;
    const data = await read(q);
    files.set(q, sha256(data)); bytes.set(q, data);
  }
  if (files.size === 1 && remote.size === 0) return { digest: files.get(main), bytes, root };
  const lines = [`main\t${main.slice(root.length + 1)}\n`, ...[...files].map(([k, v]) => `${k.slice(root.length + 1).split(sep).join('/')}\t${v}\n`).sort()];
  lines.push(...[...remote].map((u) => `remote\t${u}\n`).sort());
  return { digest: sha256(Buffer.from(lines.join(''), 'utf8')), bytes, root };
}
const MIME = {
  '.html': 'text/html', '.htm': 'text/html', '.css': 'text/css', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
  '.gif': 'image/gif', '.webp': 'image/webp', '.avif': 'image/avif', '.ico': 'image/x-icon', '.woff': 'font/woff',
  '.woff2': 'font/woff2', '.ttf': 'font/ttf', '.otf': 'font/otf', '.txt': 'text/plain', '.xml': 'application/xml',
};
const readFile = async (p) => {
  try { return fs.readFileSync(p); } catch (e) { throw new Error(`${p}: ${e.code}`); }
};
if (process.argv[2] === '--digest') {
  if (process.argv.length !== 4) { console.error('usage: node fidelity.mjs --digest <prototype.html>'); process.exit(2); }
  try { console.log((await bundleDigest(path.resolve(process.argv[3]), readFile)).digest); process.exit(0); }
  catch (e) { console.error(`bad input: cannot digest the prototype: ${e.message}`); process.exit(2); }
}
const args = Object.fromEntries(
  process.argv.slice(2).reduce((acc, cur, i, all) => (cur.startsWith('--') ? [...acc, [cur.slice(2), all[i + 1]]] : acc), []),
);
const OPTIONS = ['spec', 'out', 'design', 'url', 'prototype'];
const typo = Object.keys(args).find((k) => !OPTIONS.includes(k));
if (typo) { console.error(`bad input: unknown option --${typo}\n${USAGE}`); process.exit(2); }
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
const STEPS = { click: ['selector'], hover: ['selector'], wait: ['selector'], fill: ['selector', 'value'], press: ['value'] };
if (spec.before !== undefined && !Array.isArray(spec.before)) { console.error('bad input: before is not a list of steps'); process.exit(2); }
for (const step of spec.before || []) {
  const needs = Object.hasOwn(STEPS, step?.action) ? STEPS[step.action] : null;
  if (!needs || needs.some((k) => step[k] === undefined)) {
    console.error(`bad input: before step ${JSON.stringify(step)}: ${needs ? `${step.action} needs ${needs.join(' and ')}` : `action is one of ${Object.keys(STEPS).join(', ')}`}`);
    process.exit(2);
  }
}
const url = args.url || spec.url;
const protoArg = args.prototype || spec.prototype;
let protoUrl = null;
// The prototype opened must be the approved bytes, whatever form the input takes (path, path with
// ?state=, file: URL, http URL): the hash of the approval record is required and checked first.
const refuse = (msg) => { console.error(`bad input: ${msg}`); process.exit(2); };
// The browser opens exactly the bytes whose digest was checked: a file prototype is served from a private
// http origin (http://prototype.invalid/) with the bytes read for the check; an HTTP prototype is served
// from the bytes fetched for the check. Any other request is aborted and fails.
let protoRoutes = null;
if (protoArg) {
  if (!/^[0-9a-f]{64}$/i.test(String(spec.prototypeSha256 || ''))) {
    refuse('a prototype needs "prototypeSha256" in the spec: the digest of the approval record (panel.py --digest)');
  }
  let checked;
  if (/^https?:/.test(protoArg)) {
    // the page the browser opens is the URL with its query (?state=empty may be another page on the
    // server): those bytes are fetched, digested under the path of the approved file, and served
    const opened = protoArg.replace(/#.*$/, '');
    const main = opened.replace(/\?.*$/, '');
    const types = new Map();
    const readUrl = async (u) => {
      const res = await fetch(u === main ? opened : u);
      if (!res.ok) throw new Error(`${u} answered ${res.status}`);
      types.set(u === main ? opened : u, res.headers.get('content-type') || '');
      return Buffer.from(await res.arrayBuffer());
    };
    const tryUrl = async (u) => { try { return await readUrl(u); } catch { return null; } };
    const urlJoin = (a, b) => new URL(b, a.endsWith('/') ? a : `${a}/`).href;
    const urlDir = (u) => u.slice(0, u.lastIndexOf('/'));
    try { checked = await bundleDigest(main, readUrl, '/', urlJoin, urlDir, (u) => u, tryUrl, null); }
    catch (e) { refuse(`prototype ${protoArg} cannot be read: ${e.message}`); }
    protoRoutes = new Map([...checked.bytes].map(([u, b]) => [u === main ? opened : u, b]));
    protoRoutes.types = types;
    protoUrl = protoArg;
  } else {
    const file = /^file:/.test(protoArg) ? fileURLToPath(protoArg.replace(/[?#].*$/, '')) : protoArg.replace(/[?#].*$/, '');
    if (!fs.existsSync(file) || !fs.statSync(file).isFile()) refuse(`prototype ${protoArg} not found`);
    try { checked = await bundleDigest(path.resolve(file), readFile); }
    catch (e) { refuse(`prototype ${protoArg} cannot be read: ${e.message}`); }
    // never file://: the browser blocks fetch() there, and a page that loads its data by a built name
    // would be measured without it. The checked bytes are served from a private http origin instead.
    const origin = 'http://prototype.invalid/';
    const rel = (abs) => abs.slice(checked.root.length + 1).split(path.sep).join('/');
    protoRoutes = new Map([...checked.bytes].map(([abs, b]) => [new URL(rel(abs), origin).href, b]));
    protoRoutes.types = new Map([...protoRoutes.keys()].map((u) => [u, MIME[path.extname(new URL(u).pathname).toLowerCase()] || '']));
    const suffix = (protoArg.match(/[?#].*$/) || [''])[0];
    protoUrl = new URL(rel(path.resolve(file)), origin).href + suffix;
  }
  if (checked.digest !== spec.prototypeSha256.toLowerCase()) {
    refuse(`${protoArg} digest ${checked.digest.slice(0, 12)} is not the approved prototype ${spec.prototypeSha256.slice(0, 12)}`
      + (/^https?:/.test(protoArg) ? ' (over HTTP only the files the page names are read; pass the approved file, with ?state= if needed)' : ''));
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
let themeNote = '';
let failures = 0;
const unverified = new Set();
// a page that polls is never idle: wait for the load, then at most IDLE_MS for the network to go quiet, and
// say when it did not
const IDLE_MS = 10000;
async function open(pg, address) {
  await pg.goto(address);
  try { await pg.waitForLoadState('networkidle', { timeout: IDLE_MS }); } catch (e) {
    if (e.name !== 'TimeoutError') throw e;
    console.error(`note: ${pg.url()} kept the network busy for ${IDLE_MS / 1000} s (polling or a slow request); it was measured as it was then: add a wait step for data that comes later`);
  }
}
const reach = async (pg) => {
  for (const step of spec.before || []) {
    if (step.action === 'click') await pg.click(step.selector);
    if (step.action === 'fill') await pg.fill(step.selector, String(step.value));
    if (step.action === 'press') await pg.keyboard.press(String(step.value));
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
    if (protoRoutes) {  // serve the checked bytes, never a second fetch of the server
      await proto.route('**/*', (route) => {
        const full = route.request().url().replace(/#.*$/, '');
        const u = protoRoutes.has(full) ? full : full.replace(/\?.*$/, '');
        if (protoRoutes.has(u)) {
          const type = protoRoutes.types.get(u);
          return route.fulfill({ body: protoRoutes.get(u), ...(type ? { contentType: type } : {}) });
        }
        // a request the digest did not check (data a script builds the URL of, another page): the
        // render would no longer be the approved bytes
        unverified.add(full);
        return route.abort();
      });
    }
    await open(proto, protoUrl);
    await reach(proto);
    const theme = await proto.evaluate(() => document.documentElement.getAttribute('data-theme'));
    if (!spec.colorScheme && theme === 'dark') {
      themeNote = ' (the prototype shows the dark theme and the spec has no "colorScheme", so the app was opened in light)';
    }
    if (spec.colorScheme && ['light', 'dark'].includes(theme) && theme !== spec.colorScheme) {
      throw new Error(`the prototype shows the ${theme} theme and the spec asks for ${spec.colorScheme}: open it with its own switch `
        + `(an artboard of the canvas: --prototype "<file>.html?theme=${spec.colorScheme}")`);
    }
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
    for (const u of unverified) {
      rows.push(['prototype request', u, '(not in the checked bytes)', 'served from the digest', 'ABORTED', '', 'FAIL']);
      failures++;
    }
    await proto.close();
  }
  await open(page, url);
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
} catch (e) {  // nothing was measured to the end: no verdict, no report
  await browser.close();
  console.error(`bad input: ${String(e.message || e).split('\n')[0]}`);
  process.exit(2);
}
await browser.close();

const header = '| element | selector | property | design | render | delta | result |\n|---|---|---|---|---|---|---|\n';
const body = rows.map((r) => `| ${r.join(' | ')} |`).join('\n');
const meta = `${protoUrl ? `Prototype: ${protoArg}${spec.prototypeSha256 ? ` (sha256 ${spec.prototypeSha256.slice(0, 12)})` : ''}\n` : ''}State: ${url} | ${JSON.stringify(spec.viewport || {})} | scheme ${spec.colorScheme || 'light'} | motion ${spec.reducedMotion || 'no-preference'}\n\n`;
const report = `${meta}${header}${body}\n\n${failures ? `FAIL: ${failures} mismatch(es)${themeNote}` : 'OK: render matches the design spec'}\n`;
fs.writeFileSync(path.join(args.out, 'report.md'), report);
fs.writeFileSync(path.join(args.out, 'measured.json'), JSON.stringify(rows, null, 2));
console.log(report);
process.exit(failures ? 1 : 0);
