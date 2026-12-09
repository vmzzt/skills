#!/usr/bin/env node
// EX-3: fail when an entry in module-exceptions.json is no longer needed (no such dependency exists).
// Usage: npx depcruise src --config .dependency-cruiser.cjs --output-type json | node stale-exceptions.mjs
import fs from 'node:fs';

if (process.argv.slice(2).some((a) => a === '-h' || a === '--help')) {
  console.log('usage: npx depcruise src --config .dependency-cruiser.cjs --output-type json | node stale-exceptions.mjs\n'
    + 'Reads dependency-cruiser JSON on stdin and module-exceptions.json from the working directory.\n'
    + 'Exit 1 when an exception is no longer needed (EX-3), 2 on bad input.');
  process.exit(0);
}
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const { moduleOf, loadExceptions } = require('./module-layout.cjs');

const input = fs.readFileSync(0, 'utf8');
let result;
try { result = JSON.parse(input); } catch { console.error('expected dependency-cruiser JSON on stdin'); process.exit(2); }
const edges = new Set();
for (const m of result.modules || []) {
  const from = moduleOf(m.source);
  if (!from) continue;
  for (const d of m.dependencies || []) {
    const to = moduleOf(d.resolved || '');
    if (to && to !== from) edges.add(`${from} -> ${to}`);
  }
}
let exceptions;
try { exceptions = loadExceptions(); } catch (e) { console.error(e.message); process.exit(1); }
const stale = exceptions.filter((e) => !edges.has(`${e.from} -> ${e.to}`));
console.log(`module edges: ${edges.size} | exceptions: ${exceptions.length} | stale: ${stale.length}`);
for (const e of stale) console.log(`EX-3 exception ${e.from} -> ${e.to} is not needed anymore; delete it`);
process.exit(stale.length ? 1 : 0);
