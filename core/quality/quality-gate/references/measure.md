# Measure

Detail moved from `SKILL.md`; read it at the step that cites this file.

## Measure

Run from the project root, in this order, and save every report under `.quality/` (ignored by git,
except `baseline.json`):

1. Complexity: `metrics.py --run-lizard` (step 5) runs `lizard --csv` on exactly the measured modules
   (`pip install lizard`); a report made by hand (`--lizard <file>`) gives no `max_ccn` to a module it has no row for.
2. Coverage: the adapter coverage command with branch coverage on (for example `--cov-branch` in
   pytest, the lcov reporter of jest and vitest, `--branch` of cargo llvm-cov on a nightly
   toolchain), writing lcov or Cobertura XML.
3. Duplication: `npx jscpd <src> --reporters json --output .quality` (writes `jscpd-report.json`).
4. Warnings: the linter count the adapter gives (one number). A linter that is missing or crashed leaves
   an empty report, and an empty report counts 0: with no report or a failed run, `not measured`, never 0.
5. Normalize: `"$SKILLS_DIR/quality-gate/scripts/metrics.py" --root <src> --ext <exts> --run-lizard --coverage
   <report> --jscpd .quality/jscpd-report.json --warnings <n> --max-ccn <limit> --max-lines <limit>
   --out .quality/current.json`.

With `--run-lizard`, a module with no function row has no function (`max_ccn` 0): lizard read it. An
extension of `--ext` that lizard has no reader for (`.mts`, `.svelte`, `.sh`) is exit 2: leave it out. A
report file (`--lizard`) does not say what it read: a module with no row gets no `max_ccn`, and an empty
report needs `--no-functions`; any line that is not a function row is exit 2. Keep `--root`, `--ext` and `--exclude` of the baseline: the measurement records them and the
ratchet fails on another scope or on a file still in the tree that the measurement left out.

Pin the version of `lizard`, `jscpd` and the linter in the project (`npx jscpd@<version>`): a new version
moves a metric with no change of code.

A tool that is not installed: the metric is absent from the measurement, and the report says
`not measured: <metric>` (`--run-lizard` without lizard: exit 2 with the languages and what to install). Never
type a number by hand into a measurement file.

## Introduce the gate (its own change)

1. Measure (step 1) on the current target branch head, with no other code change.
2. `"$SKILLS_DIR/quality-gate/scripts/ratchet.py" init --current .quality/current.json --out .quality/baseline.json`.
3. Add the CI job (`delivery-pipeline`) that runs step 1 and then this block on every PR. Only the change
   that adds the gate finds no baseline on the target and takes the `--introducing` path:

   ```bash
   set -e
   git fetch -q origin <target>        # a failed fetch stops the job
   check() { "$SKILLS_DIR/quality-gate/scripts/ratchet.py" check --baseline .quality/baseline.json --current .quality/current.json "$@"; }
   if [ -n "$(git ls-tree FETCH_HEAD .quality/baseline.json)" ]; then
     git show FETCH_HEAD:.quality/baseline.json > .quality/base-baseline.json
     check --base-baseline .quality/base-baseline.json
   else
     check --introducing
   fi
   ```
4. Prove it: `"$SKILLS_DIR/quality-gate/scripts/ratchet.py" check --baseline .quality/baseline.json --current
   .quality/current.json --introducing` exits 0 (baseline equals today's measurement).
5. Open the change with only these files: baseline, CI job, ignore rule, one line in the repo docs.

The baseline never holds a target ("coverage 80"): a target in the first baseline turns every open
PR red for debt it did not create. Targets come later, one tightening change at a time (step 4).
