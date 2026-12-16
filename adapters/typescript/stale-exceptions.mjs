#!/usr/bin/env node
// EX-3: fail when an entry in module-exceptions.json is no longer needed (no such dependency exists).
// Usage: npx depcruise src --config .dependency-cruiser.cjs --output-type json | node stale-exceptions.mjs
import fs from 'node:fs';

if (process.argv.slice(2).some((a) => a === '-h' || a === '--help')) {
  console.log('usage: npx depcruise src --config .dependency-cruiser.cjs --output-type json | node stale-exceptions.mjs\n'
    + 'Reads dependency-cruiser JSON on stdin and module-exceptions.json from the working directory.\n'
    + 'Exit 1 when an exception is no longer needed (EX-3) or dependency-cruiser reported an error,\n'
    + '2 on bad input or a graph that read nothing (not covered).');
  process.exit(0);
}
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const { moduleOf, loadExceptions } = require('./module-layout.cjs');

const input = fs.readFileSync(0, 'utf8');
let result;
try { result = JSON.parse(input); } catch { console.error('not covered: expected dependency-cruiser JSON on stdin'); process.exit(2); }
// A graph that read nothing is not covered, never "no stale exception" (an empty object used to pass).
if (!result || typeof result !== 'object' || !Array.isArray(result.modules) || result.modules.length === 0
    || !result.summary || typeof result.summary !== 'object') {
  console.error('not covered: no dependency-cruiser graph on stdin (needs "modules" with at least one entry and "summary")');
  process.exit(2);
}
// Every entry and the error counter must be what dependency-cruiser writes; a missing field is not
// zero and an entry with no source read nothing (not covered).
const notCovered = (why) => { console.error(`not covered: ${why}`); process.exit(2); };
if (!Number.isInteger(result.summary.error) || result.summary.error < 0) {
  notCovered('summary.error is not a count (dependency-cruiser always writes it)');
}
// Keep the verdict of the producer: rule errors found by dependency-cruiser fail this step too.
const producerErrors = result.summary.error;
const edges = new Set();
let classified = 0;
for (const [i, m] of result.modules.entries()) {
  if (!m || typeof m.source !== 'string' || !m.source) notCovered(`modules[${i}] has no source`);
  // dependency-cruiser writes "dependencies" on every module, [] when it has none: absent read nothing
  const deps = m.dependencies;
  if (!Array.isArray(deps)) notCovered(`modules[${i}].dependencies is missing or not a list`);
  for (const [j, d] of deps.entries()) {
    if (!d || typeof d.resolved !== 'string' || !d.resolved) notCovered(`modules[${i}].dependencies[${j}] has no resolved path`);
  }
  const from = moduleOf(m.source);
  if (!from) continue;
  classified += 1;
  for (const d of deps) {
    const to = moduleOf(d.resolved);
    if (to && to !== from) edges.add(`${from} -> ${to}`);
  }
}
if (!classified) notCovered('no module of the graph is under the module layout (check ROOT in module-layout.cjs)');
let exceptions;
try { exceptions = loadExceptions(); } catch (e) { console.error(e.message); process.exit(1); }
const stale = exceptions.filter((e) => !edges.has(`${e.from} -> ${e.to}`));
console.log(`module edges: ${edges.size} | exceptions: ${exceptions.length} | stale: ${stale.length}`);
for (const e of stale) console.log(`EX-3 exception ${e.from} -> ${e.to} is not needed anymore; delete it`);
if (producerErrors) console.log(`FAIL dependency-cruiser reported ${producerErrors} error(s): the module rule failed`);
process.exit(stale.length || producerErrors ? 1 : 0);
