#!/usr/bin/env node
// Put real captures side by side in one numbered board for a PR or a card: title on top, a colored
// label bar over each screen, a caption of up to 2 lines under it. The screens are not edited:
// each image must be in <dir>/shots.json (written by shot.mjs) with the same sha256, or the board
// is refused. The board scales the screens down to fit; the capture file is never cropped or written (a zoomed cut is
// drawn beside the whole capture, see --left-crop).
//
// Usage: node board.mjs --dir <dir> --title "1. Order list: empty state" --out <dir>/board-1.png
//                       --left <file> --left-label BEFORE [--left-caption "line 1|line 2"]
//                       [--right <file> --right-label AFTER [--right-caption "..."]]
//                       [--kind change|neutral] [--browser-path <chromium binary>]
//                       [--left-crop x,y,w,h] [--right-crop x,y,w,h]
//                       [--themes light,dark --left-name before --right-name after]   (instead of --left/--right)
//                       [--html-out FILE]   (write the board as HTML and stop: no browser, for tests and review)
// An output that is the same file as a capture, as shots.json or as an input is refused (exit 2) before anything is written.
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
  + '[--left-crop x,y,w,h] [--right-crop x,y,w,h] [--themes light,dark --left-name N --right-name N] [--html-out FILE]';
if (argv.some((a) => a === '-h' || a === '--help')) { console.log(USAGE); process.exit(0); }
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { createRequire } from 'node:module';
import { boardHtml, boardJobs, collisions, panelHtml } from './board_layout.mjs';

const bad = (msg) => { console.error(`board: ${msg}`); console.error(USAGE); process.exit(2); };
const VALUED = ['dir', 'title', 'out', 'left', 'left-label', 'left-caption', 'right', 'right-label', 'right-caption', 'kind', 'browser-path',
  'left-crop', 'right-crop', 'themes', 'left-name', 'right-name', 'html-out'];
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
  const label = arg(`${side}-label`);
  if (!label) bad(`--${side}-label is required with --${side}`);
  const crop = crops[side];
  let W = 0;
  let H = 0;
  if (crop) {
    if (buf.readUInt32BE(12) !== 0x49484452) bad(`${file} is not a PNG: a crop needs the size of the capture`);
    [W, H] = [buf.readUInt32BE(16), buf.readUInt32BE(20)];
    const [x, y, w, h] = crop;
    if (x + w > W || y + h > H) bad(`--${side}-crop ${crop.join(',')} is outside the capture (${W}x${H}, scale ${entry.scale || 1}; the crop counts pixels of the file)`);
  }
  shas.push(`${file} sha256 ${sha}${entry.scale ? ` scale ${entry.scale}` : ''}`);
  return panelHtml({ file, sha, label, color, suffix, caption: arg(`${side}-caption`, ''), src: `data:image/png;base64,${buf.toString('base64')}`, W, H, crop });
};
const [leftColor, rightColor] = kind === 'change' ? ['#b45309', '#15803d'] : ['#1d4ed8', '#1d4ed8'];
if (crops.right && !(arg('right') || arg('right-name'))) bad('--right-crop needs a right panel (--right or --right-name)');
const jobs = boardJobs({ out, title, left: arg('left'), right: arg('right'), leftName: arg('left-name'), rightName: arg('right-name'), themes });
// Nothing is written over a capture, shots.json or an input: compare the real path of every output with every input.
const real = (p) => {
  const abs = path.resolve(p);
  try { return path.join(fs.realpathSync(path.dirname(abs)), path.basename(abs)); } catch { return abs; }
};
const realFile = (p) => { try { return fs.realpathSync(p); } catch { return real(p); } };
const protectedPaths = [...manifest.map((m) => realFile(path.join(dir, m.file))), realFile(path.join(dir, 'shots.json')),
  ...[arg('left'), arg('right')].filter(Boolean).map((f) => realFile(path.join(dir, f)))];
const outputs = [...jobs.map((j) => real(j.out)), ...(arg('html-out') ? [real(arg('html-out'))] : [])];
const clash = collisions(outputs.map((o) => realFile(o)), protectedPaths);
if (clash.length) bad(`output ${clash[0]} is a capture or an input: nothing was written`);
const boards = jobs.map((j) => ({
  ...j,
  panels: [panel('left', leftColor, j.left, j.suffix), panel('right', rightColor, j.right, j.suffix)].filter(Boolean),
}));
if (arg('html-out')) {
  fs.writeFileSync(arg('html-out'), boards.map((b) => boardHtml(b.panels, b.heading)).join('\n<!-- next board -->\n'));
  for (const line of shas) console.log(`board: capture ${line}`);
  console.log(`board: html ${arg('html-out')} (${boards.length} board${boards.length > 1 ? 's' : ''}, no render)`);
  process.exit(0);
}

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
