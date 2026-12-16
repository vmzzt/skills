// dependency-cruiser config enforcing the core module rules (software-architecture module rule MR-0 to MR-6).
// Copy to the repo root as `.dependency-cruiser.cjs`, with module-layout.cjs and module-exceptions.json.
// Gate:
//   npx depcruise src --config .dependency-cruiser.cjs
//   npx depcruise src --config .dependency-cruiser.cjs --output-type json | node stale-exceptions.mjs   (EX-3)
const { ROOT, TEST_FILE, prefixOf, loadExceptions } = require('./module-layout.cjs');

const exceptions = loadExceptions();
const API = `^${ROOT}/modules/([^/]+)/api/`;
const IMPL = `^${ROOT}/modules/([^/]+)/impl/`;
const ANY_API = `^${ROOT}/modules/[^/]+/api/`;
const ANY_IMPL = `^${ROOT}/modules/[^/]+/impl/`;
const KERNEL = `^${ROOT}/kernel/`;
const APP = prefixOf('app');
const TEST_SUPPORT = prefixOf('test-support');
const CLASSIFIED = `(${ANY_API}|${ANY_IMPL}|${KERNEL}|${APP.slice(1)}|${TEST_SUPPORT.slice(1)})`;

const base = [
  // A test file is classified by its folder like any file (module-rule.md: tests follow the rules of
  // the module they test); a test outside every module is unclassified.
  { name: 'MR-0-unclassified', comment: 'Every source file belongs to a module side (api, impl, kernel, app, test-support).',
    from: { path: `^${ROOT}/`, pathNot: [CLASSIFIED] }, to: {} },
  { name: 'MR-0-test-support-only-tests', comment: 'Only test files and test-support use the fakes of test-support.',
    from: { path: `^${ROOT}/`, pathNot: [TEST_FILE, TEST_SUPPORT] }, to: { path: TEST_SUPPORT } },
  { name: 'MR-1-no-circular', comment: 'No dependency cycles.', from: {}, to: { circular: true } },
  { name: 'MR-2-api-no-other-api', comment: 'An api module does not depend on another api.',
    from: { path: API }, to: { path: ANY_API, pathNot: `^${ROOT}/modules/$1/api/` } },
  { name: 'MR-3-impl-no-other-impl', comment: 'An impl depends on other modules through their api.',
    from: { path: IMPL }, to: { path: ANY_IMPL, pathNot: `^${ROOT}/modules/$1/impl/` } },
  { name: 'MR-4-api-no-impl', comment: 'An api never knows its implementations or the root.',
    from: { path: ANY_API }, to: { path: [ANY_IMPL, APP] } },
  { name: 'MR-5-kernel-only-kernel', comment: 'Kernel depends only on kernel.',
    from: { path: KERNEL }, to: { path: `^${ROOT}/`, pathNot: [KERNEL, TEST_SUPPORT] } },
  { name: 'MR-6-no-root', comment: 'Nothing depends on the composition root.',
    from: { pathNot: APP }, to: { path: APP } },
];

// Exceptions: the excepted "from" module is removed from the generic rule and gets its own copy of
// the rule with the excepted targets added to to.pathNot. Nothing else is relaxed.
function applyExceptions(rules) {
  const out = [];
  for (const rule of rules) {
    const fromRe = rule.from.path ? new RegExp(rule.from.path) : null;
    const byFrom = new Map();
    for (const e of exceptions) {
      const sample = prefixOf(e.from).replace(/^\^/, '').replace(/\\/g, '');
      if (!fromRe || fromRe.test(sample)) byFrom.set(e.from, [...(byFrom.get(e.from) || []), prefixOf(e.to)]);
    }
    // MR-0 (classification) and MR-1 (cycles) never take exceptions.
    if (byFrom.size === 0 || rule.to.circular || rule.name.startsWith('MR-0')) { out.push(rule); continue; }
    const fromNot = [].concat(rule.from.pathNot || [], [...byFrom.keys()].map(prefixOf));
    out.push({ ...rule, from: { ...rule.from, pathNot: fromNot } });
    for (const [mod, targets] of byFrom) {
      const name = mod.replace(/-(api|impl)$/, '');
      const toNot = [].concat(rule.to.pathNot || [], targets).map((p) => String(p).replace('$1', name));
      out.push({ ...rule, name: `${rule.name}:${mod}`, from: { path: prefixOf(mod) }, to: { ...rule.to, pathNot: toNot } });
    }
  }
  return out.map((r) => ({ severity: 'error', ...r }));
}

module.exports = {
  forbidden: applyExceptions(base),
  options: {
    doNotFollow: { path: 'node_modules' },
    exclude: { path: '(^|/)(dist|build|coverage)/' },
    tsPreCompilationDeps: true,
    tsConfig: { fileName: 'tsconfig.json' },
    enhancedResolveOptions: { exportsFields: ['exports'], conditionNames: ['import', 'require', 'node', 'default'] },
  },
};
