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
//                       [--left-crop x,y,w,h] [--right-crop x,y,w,h]
//                       [--themes light,dark --left-name before --right-name after]   (instead of --left/--right)
// --left-crop / --right-crop (pixels of the capture): beside the whole capture the board shows the cut, zoomed, with an
// outline. The whole capture stays on the board and the file stays as captured: board.mjs never writes to it. The
// outline is drawn on the board, never on the capture. Each panel prints the sha256 of its capture (stdout and the
// line under the panel), so the reader can prove the file in the PR is the one on the board.
// --themes (default light,dark; the profile `delivery.board_themes` chooses): with --left-name / --right-name the files
// are <name>-<theme>.png from shots.json, and one board per theme is written: <out stem>-<theme>.png.
// --kind change (default): left bar orange, right bar green (before and after).
// --kind neutral: both bars blue (two steps of a flow, two roles, or one expected result).
// Needs `playwright` or `playwright-core`. Exit 0 ok, 1 render failed, 2 bad input or untracked image.
const argv = process.argv.slice(2);
const USAGE = 'usage: node board.mjs --dir <dir> --title TEXT --out FILE --left FILE --left-label TEXT '
  + '[--left-caption "a|b"] [--right FILE --right-label TEXT [--right-caption "a|b"]] [--kind change|neutral] '
  + '[--left-crop x,y,w,h] [--right-crop x,y,w,h] [--themes light,dark --left-name N --right-name N]';
if (argv.some((a) => a === '-h' || a === '--help')) { console.log(USAGE); process.exit(0); }
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { createRequire } from 'node:module';

const bad = (msg) => { console.error(`board: ${msg}`); console.error(USAGE); process.exit(2); };
const VALUED = ['dir', 'title', 'out', 'left', 'left-label', 'left-caption', 'right', 'right-label', 'right-caption', 'kind', 'browser-path',
  'left-crop', 'right-crop', 'themes', 'left-name', 'right-name'];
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
const byName = arg('left-name') !== undefined || arg('right-name') !== undefined || arg('themes') !== undefined;
if (byName && (arg('left') || arg('right'))) bad('--left/--right and --left-name/--right-name/--themes exclude each other');
if (!dir || !title || !out || !(arg('left') || arg('left-name')) || !arg('left-label')) {
  bad('--dir, --title, --out, --left (or --left-name) and --left-label are required');
}
if (byName && !arg('left-name')) bad('--themes needs --left-name');
const kind = arg('kind', 'change');
if (!['change', 'neutral'].includes(kind)) bad('--kind takes change or neutral');
const themes = String(arg('themes', 'light,dark')).split(',').map((t) => t.trim()).filter(Boolean);
if (!themes.length || themes.some((t) => !['light', 'dark'].includes(t))) bad('--themes takes light, dark or light,dark');
let manifest;
try { manifest = JSON.parse(fs.readFileSync(path.join(dir, 'shots.json'), 'utf8')); } catch (e) {
  bad(`cannot read ${path.join(dir, 'shots.json')}: ${e.code || 'not valid JSON'}`);
}
if (!Array.isArray(manifest)) bad('shots.json must be a list');
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const parseCrop = (side) => {
  const v = arg(`${side}-crop`);
  if (v === undefined) return null;
  const n = v.split(',').map((x) => Number(x));
  if (n.length !== 4 || n.some((x) => !Number.isInteger(x) || x < 0) || n[2] === 0 || n[3] === 0) bad(`--${side}-crop takes x,y,w,h in whole pixels (got ${v})`);
  return n;
};
const crops = { left: parseCrop('left'), right: parseCrop('right') };
const shas = [];
const panel = (side, color, file, suffix) => {
  if (!file) return null;
  const entry = manifest.find((m) => m.file === file);
  if (!entry) bad(`${file} is not in shots.json: only screens captured by shot.mjs go on a board`);
  let buf;
  try { buf = fs.readFileSync(path.join(dir, file)); } catch (e) { bad(`cannot read ${file}: ${e.code}`); }
  const sha = crypto.createHash('sha256').update(buf).digest('hex');
  if (sha !== entry.sha256) bad(`${file} changed after capture (sha256 differs)`);
  shas.push(`${file} sha256 ${sha}`);
  const label = arg(`${side}-label`);
  if (!label) bad(`--${side}-label is required with --${side}`);
  const caption = String(arg(`${side}-caption`, '')).split('|').slice(0, 2).map(esc).join('<br>');
  const src = `data:image/png;base64,${buf.toString('base64')}`;
  const foot = `<div class="sha">${esc(file)} sha256 ${sha}</div>`;
  const crop = crops[side];
  let shown = `<img src="${src}">`;
  let width = 720;
  if (crop) {
    if (buf.readUInt32BE(12) !== 0x49484452) bad(`${file} is not a PNG: a crop needs the size of the capture`);
    const [W, H] = [buf.readUInt32BE(16), buf.readUInt32BE(20)];
    const [x, y, w, h] = crop;
    if (x + w > W || y + h > H) bad(`--${side}-crop ${crop.join(',')} is outside the capture (${W}x${H})`);
    const zoom = 380 / w;
    width = 980;
    shown = `<div class="pair"><div class="whole" style="width:560px"><img src="${src}"><div class="box" style="left:${x / W * 100}%;top:${y / H * 100}%;`
      + `width:${w / W * 100}%;height:${h / H * 100}%"></div></div>`
      + `<div class="cut" style="width:380px;height:${Math.round(h * zoom)}px;background-image:url(${src});`
      + `background-size:${Math.round(W * zoom)}px ${Math.round(H * zoom)}px;background-position:-${Math.round(x * zoom)}px -${Math.round(y * zoom)}px"></div></div>`;
  }
  return { width, html: `<figure style="width:${width}px"><div class="bar" style="background:${color}">${esc(label)}${suffix}</div>${shown}`
    + `<figcaption>${caption}</figcaption>${foot}</figure>` };
};
const [leftColor, rightColor] = kind === 'change' ? ['#b45309', '#15803d'] : ['#1d4ed8', '#1d4ed8'];
const boardHtml = (panels, heading) => `<!doctype html><meta charset="utf-8"><style>
body{margin:0;padding:28px;background:#fff;font-family:system-ui,sans-serif;color:#111;width:${panels.reduce((a, p) => a + p.width + 28, 32)}px}
h1{font-size:32px;margin:0 0 24px}.row{display:flex;gap:28px;align-items:flex-start}
figure{margin:0}.bar{color:#fff;font-weight:700;font-size:24px;padding:8px 12px;text-transform:uppercase}
img{display:block;width:100%;border:2px solid #9ca3af;box-sizing:border-box}
.pair{display:flex;gap:20px;align-items:flex-start}.whole{position:relative}
.box{position:absolute;border:4px solid #e11d48;box-sizing:border-box;pointer-events:none}
.cut{border:4px solid #e11d48;box-sizing:content-box;background-repeat:no-repeat}
figcaption{font-size:19px;line-height:1.45;margin-top:10px}.sha{font:12px monospace;color:#374151;margin-top:6px;word-break:break-all}</style>
<h1>${esc(heading)}</h1><div class="row">${panels.map((p) => p.html).join('')}</div>`;
// one board, or one per theme when the panels are chosen by name
const jobs = byName
  ? themes.map((t) => ({
    out: out.replace(/(\.[^./]+)?$/, (ext) => `-${t}${ext || '.png'}`),
    heading: `${title} [${t}]`,
    left: `${arg('left-name')}-${t}.png`,
    right: arg('right-name') ? `${arg('right-name')}-${t}.png` : undefined,
    suffix: ` (${t})`,
  }))
  : [{ out, heading: title, left: arg('left'), right: arg('right'), suffix: '' }];
const boards = jobs.map((j) => ({
  ...j,
  panels: [panel('left', leftColor, j.left, j.suffix), panel('right', rightColor, j.right, j.suffix)].filter(Boolean),
}));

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
  for (const b of boards) {
    const width = b.panels.reduce((a, p) => a + p.width + 28, 116);
    const page = await browser.newPage({ viewport: { width, height: 600 } });
    await page.setContent(boardHtml(b.panels, b.heading));
    await page.screenshot({ path: b.out, fullPage: true });
    console.log(`board: ${b.out} (${b.panels.length} screen${b.panels.length > 1 ? 's' : ''}, ${kind})`);
  }
  for (const line of shas) console.log(`board: capture ${line}`);
} catch (e) {
  console.error(`board: render failed: ${String(e.message || e).split('\n')[0]}`);
  code = 1;
} finally {
  if (browser) await browser.close();
}
process.exit(code);
