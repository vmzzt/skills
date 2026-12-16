# Measure

Detail moved from `SKILL.md`; read it at the step that cites this file.

## Measure

Run from the project root, in this order, and save every report under `.quality/` (ignored by git,
except `baseline.json`):

1. Complexity: `lizard <src> -l <language> --csv > .quality/lizard.csv` (or the adapter tool).
2. Coverage: the adapter coverage command with branch coverage on (for example `--cov-branch` in
   pytest, the lcov reporter of jest and vitest, `--branch` of cargo llvm-cov on a nightly
   toolchain), writing lcov or Cobertura XML.
3. Duplication: `npx jscpd <src> --reporters json --output .quality` (writes `jscpd-report.json`).
4. Warnings: the linter count the adapter gives (one number).
5. Normalize: `"$SKILLS_DIR/quality-gate/scripts/metrics.py" --root <src> --ext <exts> --lizard .quality/lizard.csv --coverage
   <report> --jscpd .quality/jscpd-report.json --warnings <n> --max-ccn <limit> --max-lines <limit>
   --out .quality/current.json`.

A tool that is not installed: the metric is absent from the measurement, and the report says
`not measured: <metric>`. Never type a number by hand into a measurement file.

## Introduce the gate (its own change)

1. Measure (step 1) on the current target branch head, with no other code change.
2. `"$SKILLS_DIR/quality-gate/scripts/ratchet.py" init --current .quality/current.json --out .quality/baseline.json`.
3. Add the CI job (`delivery-pipeline`) that runs step 1 and step 3 on every PR.
4. Prove it: `"$SKILLS_DIR/quality-gate/scripts/ratchet.py" check --baseline .quality/baseline.json --current
   .quality/current.json --introducing` exits 0 (baseline equals today's measurement).
5. Open the change with only these files: baseline, CI job, ignore rule, one line in the repo docs.

The baseline never holds a target ("coverage 80"): a target in the first baseline turns every open
PR red for debt it did not create. Targets come later, one tightening change at a time (step 4).
