#!/usr/bin/env node
// Put real captures side by side in one numbered board for a PR or a card: title on top, a colored
// label bar over each screen, a caption of up to 2 lines under it. The screens are not edited:
// each image must be in <dir>/shots.json (written by shot.mjs) with the same sha256, or the board
// is refused. The board scales the screens down to fit; it never crops them.
//
// Usage: node board.mjs --dir <dir> --title "1. Order list: empty state" --out <dir>/board-1.png
//                       --left <file> --left-label BEFORE [--left-caption "line 1|line 2"]
//                       [--right <file> --right-label AFTER [--right-caption "..."]]
//                       [--kind change|neutral] [--browser-path <chromium binary>]
// --kind change (default): left bar orange, right bar green (before and after).
// --kind neutral: both bars blue (two steps of a flow, two roles, or one expected result).
// Needs `playwright` or `playwright-core`. Exit 0 ok, 1 render failed, 2 bad input or untracked image.
const argv = process.argv.slice(2);
const USAGE = 'usage: node board.mjs --dir <dir> --title TEXT --out FILE --left FILE --left-label TEXT '
  + '[--left-caption "a|b"] [--right FILE --right-label TEXT [--right-caption "a|b"]] [--kind change|neutral]';
if (argv.some((a) => a === '-h' || a === '--help')) { console.log(USAGE); process.exit(0); }
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { createRequire } from 'node:module';

const bad = (msg) => { console.error(`board: ${msg}`); console.error(USAGE); process.exit(2); };
const VALUED = ['dir', 'title', 'out', 'left', 'left-label', 'left-caption', 'right', 'right-label', 'right-caption', 'kind', 'browser-path'];
const FLAGS = [];
const given = new Set();
for (let i = 0; i < argv.length; i += 1) {
  const k = argv[i].replace(/^--/, '');
  if (!argv[i].startsWith('--') || ![...VALUED, ...FLAGS].includes(k)) bad(`unknown option ${argv[i]}`);
  if (given.has(k)) bad(`${argv[i]} given more than once`);
  given.add(k);
  if (VALUED.includes(k)) { if (argv[i + 1] === undefined) bad(`missing value for ${argv[i]}`); i += 1; }
}
const arg = (k, d) => { const i = argv.indexOf(`--${k}`); return i >= 0 ? argv[i + 1] : d; };
const dir = arg('dir');
const title = arg('title');
const out = arg('out');
if (!dir || !title || !out || !arg('left') || !arg('left-label')) bad('--dir, --title, --out, --left and --left-label are required');
const kind = arg('kind', 'change');
if (!['change', 'neutral'].includes(kind)) bad('--kind takes change or neutral');
let manifest;
try { manifest = JSON.parse(fs.readFileSync(path.join(dir, 'shots.json'), 'utf8')); } catch (e) {
  bad(`cannot read ${path.join(dir, 'shots.json')}: ${e.code || 'not valid JSON'}`);
}
if (!Array.isArray(manifest)) bad('shots.json must be a list');
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const panel = (side, color) => {
  const file = arg(side);
  if (!file) return null;
  const entry = manifest.find((m) => m.file === file);
  if (!entry) bad(`${file} is not in shots.json: only screens captured by shot.mjs go on a board`);
  let buf;
  try { buf = fs.readFileSync(path.join(dir, file)); } catch (e) { bad(`cannot read ${file}: ${e.code}`); }
  if (crypto.createHash('sha256').update(buf).digest('hex') !== entry.sha256) bad(`${file} changed after capture (sha256 differs)`);
  const label = arg(`${side}-label`);
  if (!label) bad(`--${side}-label is required with --${side}`);
  const caption = String(arg(`${side}-caption`, '')).split('|').slice(0, 2).map(esc).join('<br>');
  return `<figure><div class="bar" style="background:${color}">${esc(label)}</div>`
    + `<img src="data:image/png;base64,${buf.toString('base64')}"><figcaption>${caption}</figcaption></figure>`;
};
const [leftColor, rightColor] = kind === 'change' ? ['#b45309', '#15803d'] : ['#1d4ed8', '#1d4ed8'];
const panels = [panel('left', leftColor), panel('right', rightColor)].filter(Boolean);
const html = `<!doctype html><meta charset="utf-8"><style>
body{margin:0;padding:28px;background:#fff;font-family:system-ui,sans-serif;color:#111;width:${panels.length * 720 + 60}px}
h1{font-size:32px;margin:0 0 24px}.row{display:flex;gap:28px}
figure{margin:0;width:720px}.bar{color:#fff;font-weight:700;font-size:24px;padding:8px 12px;text-transform:uppercase}
img{display:block;width:100%;border:2px solid #9ca3af;box-sizing:border-box}
figcaption{font-size:19px;line-height:1.45;margin-top:10px}</style>
<h1>${esc(title)}</h1><div class="row">${panels.join('')}</div>`;

let chromium;
const req = createRequire(path.join(process.cwd(), 'noop.js'));
for (const mod of ['playwright', 'playwright-core']) {
  try { ({ chromium } = req(mod)); break; } catch { /* try the next one */ }
}
if (!chromium) bad('playwright not found: install it in the project or set NODE_PATH');
let browser;
let code = 0;
try {
  browser = await chromium.launch(arg('browser-path') ? { executablePath: arg('browser-path') } : {});
  const page = await browser.newPage({ viewport: { width: panels.length * 720 + 116, height: 600 } });
  await page.setContent(html);
  await page.screenshot({ path: out, fullPage: true });
  console.log(`board: ${out} (${panels.length} screen${panels.length > 1 ? 's' : ''}, ${kind})`);
} catch (e) {
  console.error(`board: render failed: ${String(e.message || e).split('\n')[0]}`);
  code = 1;
} finally {
  if (browser) await browser.close();
}
process.exit(code);
