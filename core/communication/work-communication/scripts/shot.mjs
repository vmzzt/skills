#!/usr/bin/env node
// Capture a real screen of the running app, once per theme, and record it in a manifest.
//
// Usage: node shot.mjs --url <url> --name <before|after|...> --build <commit or tag> --build-url <url> --out <dir>
//                      [--themes light,dark] [--width 1440] [--height 900] [--scale 1] [--full-page]
//                      [--storage-state auth.json] [--steps steps.json] [--wait-for <css>]
//                      [--browser-path <chromium binary>]
// Writes <out>/<name>-<theme>.png and appends one entry per file to <out>/shots.json:
//   file, name, theme, url, build, buildUrl, buildObserved, width, height, scale, fullPage, stepsSha256,
//   sha256, capturedAt.
// --build names the build on screen (the commit of the base for before, of the PR for after);
// --build-url is a page of the running app that prints its build, read with no redirect followed (a version route, a page with the
// commit): it is read in the capture context and buildObserved records the --build value only when
// the app reports it, else what the app said. check_shots.py refuses a pair whose two sides come from
// the same build, or a side whose build the app did not report. --build-url, every "goto" step and the
// page at capture stay on the origin of --url (another server never names the build on screen): a
// --build-url or a step on another origin is exit 2, a page that ends on another origin is exit 1.
// steps.json drives the same state in the "before" and the "after" build: a list of actions, or
//   { "common": [...], "light": [...], "dark": [...] }. Action: {"goto": "/path"} | {"click": "<css>"} |
//   {"fill": "<css>", "value": "..."} | {"press": "Enter"} | {"waitFor": "<css>"} | {"waitMs": 500}.
// The page is never edited: no injected CSS, no DOM change, no cropping. Animations are reduced.
// Needs `playwright` or `playwright-core` (project or NODE_PATH). Exit 0 ok, 1 capture failed, 2 bad input.
const argv = process.argv.slice(2);
const USAGE = 'usage: node shot.mjs --url <url> --name <name> --build <commit> --build-url <url> --out <dir> [--themes light,dark] [--width 1440] '
  + '[--height 900] [--scale 1] [--full-page] [--storage-state FILE] [--steps FILE] [--wait-for CSS] [--browser-path BIN]';
if (argv.some((a) => a === '-h' || a === '--help')) { console.log(USAGE); process.exit(0); }
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { createRequire } from 'node:module';

const bad = (msg) => { console.error(`shot: ${msg}`); console.error(USAGE); process.exit(2); };
const VALUED = ['url', 'name', 'build', 'build-url', 'out', 'themes', 'width', 'height', 'scale', 'storage-state', 'steps', 'wait-for', 'browser-path'];
const FLAGS = ['full-page'];
const given = new Set();
for (let i = 0; i < argv.length; i += 1) {
  const k = argv[i].replace(/^--/, '');
  if (!argv[i].startsWith('--') || ![...VALUED, ...FLAGS].includes(k)) bad(`unknown option ${argv[i]}`);
  if (given.has(k)) bad(`${argv[i]} given more than once`);
  given.add(k);
  if (VALUED.includes(k)) { if (argv[i + 1] === undefined) bad(`missing value for ${argv[i]}`); i += 1; }
}
const arg = (k, d) => { const i = argv.indexOf(`--${k}`); return i >= 0 ? argv[i + 1] : d; };
const url = arg('url');
const name = arg('name');
const out = arg('out');
const build = String(arg('build', '') || '').trim();
const buildUrl = arg('build-url');
if (!url || !name || !out || !build || !buildUrl) bad('--url, --name, --build, --build-url and --out are required');
if (!/^https?:\/\//.test(url)) bad(`--url must start with http:// or https:// (got ${url})`);
if (!/^[A-Za-z0-9._-]+$/.test(name)) bad('--name takes letters, digits, dot, dash or underscore');
const origin = new URL(url).origin;
const sameOrigin = (u) => { try { return new URL(u, url).origin === origin; } catch { return false; } };
if (!sameOrigin(buildUrl)) bad(`--build-url must be on the same origin as --url (${origin}); got ${buildUrl}`);
const buildPage = new URL(buildUrl, url).href;
const themes = String(arg('themes', 'light,dark')).split(',').map((t) => t.trim()).filter(Boolean);
if (!themes.length || themes.some((t) => !['light', 'dark'].includes(t))) bad('--themes takes light, dark or light,dark');
const num = (k, d) => { const v = Number(arg(k, d)); if (!Number.isFinite(v) || v <= 0) bad(`--${k} must be a positive number`); return v; };
const width = num('width', 1440);
const height = num('height', 900);
const scale = num('scale', 1);
const fullPage = argv.includes('--full-page');
const readJson = (file, what) => {
  try { return JSON.parse(fs.readFileSync(file, 'utf8')); } catch (e) { bad(`cannot read ${what} ${file}: ${e.code || 'not valid JSON'}`); }
  return null;
};
const storage = arg('storage-state');
if (storage && !fs.existsSync(storage)) bad(`storage state ${storage} does not exist`);
const stepsFile = arg('steps');
let steps = { common: [] };
let stepsSha256 = null;
if (stepsFile) {
  const raw = readJson(stepsFile, 'steps file');
  steps = Array.isArray(raw) ? { common: raw } : raw;
  if (!steps || typeof steps !== 'object') bad('steps file must be a list or an object of lists');
  stepsSha256 = crypto.createHash('sha256').update(fs.readFileSync(stepsFile)).digest('hex');
  const all = Object.values(steps).flatMap((l) => (Array.isArray(l) ? l : []));
  const away = all.find((x) => x && x.goto !== undefined && !sameOrigin(String(x.goto)));
  if (away) bad(`step goto must stay on the same origin as --url (${origin}); got ${away.goto}`);
}
const waitFor = arg('wait-for');

let chromium;
const req = createRequire(path.join(process.cwd(), 'noop.js'));
for (const mod of ['playwright', 'playwright-core']) {
  try { ({ chromium } = req(mod)); break; } catch { /* try the next one */ }
}
if (!chromium) bad('playwright not found: install it in the project or set NODE_PATH');

fs.mkdirSync(out, { recursive: true });
const manifestPath = path.join(out, 'shots.json');
const manifest = fs.existsSync(manifestPath) ? readJson(manifestPath, 'manifest') : [];
if (!Array.isArray(manifest)) bad(`${manifestPath} is not a list`);

// a page that polls is never idle: wait for the load, then at most IDLE_MS for the network to go quiet, and
// say when it did not
const IDLE_MS = 10000;
async function open(pg, address) {
  await pg.goto(address);
  try { await pg.waitForLoadState('networkidle', { timeout: IDLE_MS }); } catch (e) {
    if (e.name !== 'TimeoutError') throw e;
    console.error(`note: ${pg.url()} kept the network busy for ${IDLE_MS / 1000} s (polling or a slow request); pass --wait-for <css> for data that comes later`);
  }
}

async function run(page, actions) {
  for (const a of actions || []) {
    if (a.goto) await open(page, new URL(a.goto, url).href);
    else if (a.click) await page.click(a.click);
    else if (a.fill) await page.fill(a.fill, String(a.value ?? ''));
    else if (a.press) await page.keyboard.press(a.press);
    else if (a.waitFor) await page.waitForSelector(a.waitFor);
    else if (a.waitMs) await page.waitForTimeout(Number(a.waitMs));
    else throw new Error(`unknown step ${JSON.stringify(a)}`);
  }
}

const launch = arg('browser-path') ? { executablePath: arg('browser-path') } : {};
let browser;
let code = 0;
try {
  browser = await chromium.launch(launch);
  for (const theme of themes) {
    const ctx = await browser.newContext({
      viewport: { width, height }, deviceScaleFactor: scale, colorScheme: theme, reducedMotion: 'reduce',
      ...(storage ? { storageState: storage } : {}),
    });
    // the build the running app reports, read where the capture happens (same session)
    // no redirect is followed: a /go route of the same origin that answers 3xx to another server is not
    // what this app reports
    const res = await ctx.request.get(buildPage, { maxRedirects: 0 });
    const moved = res.status() >= 300 && res.status() < 400;
    const reported = moved ? `redirect ${res.status()} to ${res.headers().location || '?'}` : (await res.text()).trim();
    const buildObserved = !moved && new URL(res.url()).origin === origin
      && new Set(reported.split(/[^A-Za-z0-9._+-]+/)).has(build) ? build : reported.slice(0, 80);
    if (moved) console.error(`shot: ${buildUrl} answered a redirect (${res.status()}); pass the page that prints the build`);
    if (buildObserved !== build) console.error(`shot: the app at ${buildUrl} does not report build ${build}`);
    const page = await ctx.newPage();
    await open(page, url);
    await run(page, steps.common);
    await run(page, steps[theme]);
    if (waitFor) await page.waitForSelector(waitFor);
    if (new URL(page.url()).origin !== origin) throw new Error(`the page left ${origin} (now ${page.url()})`);
    const file = `${name}-${theme}.png`;
    const buf = await page.screenshot({ path: path.join(out, file), fullPage, animations: 'disabled' });
    const entry = {
      file, name, theme, url, build, buildUrl: buildPage, buildObserved, width, height, scale, fullPage, stepsSha256,
      sha256: crypto.createHash('sha256').update(buf).digest('hex'), capturedAt: new Date().toISOString(),
    };
    const i = manifest.findIndex((m) => m.file === file);
    if (i >= 0) manifest[i] = entry; else manifest.push(entry);
    console.log(`shot: ${file} ${width}x${height} ${theme}${fullPage ? ' full page' : ''}`);
    await ctx.close();
  }
  fs.writeFileSync(manifestPath, `${JSON.stringify(manifest, null, 2)}\n`);
} catch (e) {
  console.error(`shot: capture failed: ${String(e.message || e).split('\n')[0]}`);
  code = 1;
} finally {
  if (browser) await browser.close();
}
process.exit(code);
