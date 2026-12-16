// Module layout and exceptions shared by .dependency-cruiser.cjs and stale-exceptions.mjs.
// Copy next to the dependency-cruiser config and adjust ROOT and the prefixes to the project.
//
// Layout (one folder per module side):
//   src/modules/<name>/api/**   -> module "<name>-api"   (contracts, ports, DTOs; no I/O)
//   src/modules/<name>/impl/**  -> module "<name>-impl"  (implements its api; depends on other apis)
//   src/kernel/**               -> module "kernel"       (pure shared types)
//   src/main.ts, src/app/**     -> module "app"          (composition root)
//   src/test-support/**         -> module "test-support" (fakes; only test files may import it)
// A test file belongs to the module of its folder and follows its rules (module-rule.md section 1).
//
// Exceptions file (versioned, next to this file): module-exceptions.json
//   [{ "from": "orders-impl", "to": "payments-impl", "reason": "...", "until": "2027-03-31" }]
// EX-1 (missing reason/until) and EX-2 (expired) throw when the config loads, so the gate fails.
const fs = require('node:fs');
const path = require('node:path');

const ROOT = 'src';
const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

function prefixOf(moduleName) {
  if (moduleName === 'kernel') return `^${ROOT}/kernel/`;
  if (moduleName === 'app') return `^${ROOT}/(main\\.[cm]?[jt]sx?$|app/)`;
  if (moduleName === 'test-support') return `^${ROOT}/test-support/`;
  const m = moduleName.match(/^(.+)-(api|impl)$/);
  if (!m) throw new Error(`unknown module name "${moduleName}" (expected <name>-api, <name>-impl, kernel, app, test-support)`);
  return `^${ROOT}/modules/${esc(m[1])}/${m[2]}/`;
}

function moduleOf(file) {
  const f = file.replace(/\\/g, '/');
  let m = f.match(new RegExp(`^${ROOT}/modules/([^/]+)/(api|impl)/`));
  if (m) return `${m[1]}-${m[2]}`;
  if (new RegExp(`^${ROOT}/kernel/`).test(f)) return 'kernel';
  if (new RegExp(`^${ROOT}/(main\\.[cm]?[jt]sx?$|app/)`).test(f)) return 'app';
  if (new RegExp(`^${ROOT}/test-support/`).test(f)) return 'test-support';
  return null;
}

function loadExceptions(file = path.join(__dirname, 'module-exceptions.json'), today = new Date()) {
  if (!fs.existsSync(file)) return [];
  const list = JSON.parse(fs.readFileSync(file, 'utf8'));
  const day = today.toISOString().slice(0, 10);
  for (const [i, e] of list.entries()) {
    if (!e.from || !e.to || !e.reason || !e.until) throw new Error(`EX-1 exception #${i + 1}: needs from, to, reason, until`);
    if (!/^\d{4}-\d{2}-\d{2}$/.test(e.until)) throw new Error(`EX-1 exception #${i + 1}: until must be YYYY-MM-DD`);
    if (e.until < day) throw new Error(`EX-2 exception ${e.from} -> ${e.to} expired on ${e.until}`);
    prefixOf(e.from); prefixOf(e.to);
  }
  return list;
}

const TEST_FILE = '\\.(spec|test)\\.[cm]?[jt]sx?$';

module.exports = { ROOT, TEST_FILE, prefixOf, moduleOf, loadExceptions };
