# Quality metrics: tools, limits and CI wiring

## The metrics and where each comes from

| Metric | Better | Source | Default limit |
|---|---|---|---|
| `branch_coverage_pct` | higher | lcov (`BRF`/`BRH`) or Cobertura XML (`branch-rate` with `branches-valid` above 0), from the adapter coverage command with branches on | none (ratchet only) |
| `coverage_pct` | higher | lcov (`LF`/`LH`) or Cobertura XML (`line-rate`), from the adapter coverage command | none (ratchet only) |
| `max_ccn` | lower | `lizard --csv`, highest cyclomatic complexity of any function | `quality.limits.ccn`: worse only above it |
| `functions_over_ccn` | lower | `lizard --csv`, functions above `quality.limits.ccn` | 10 |
| `max_module_lines` | lower | `metrics.py`, non-blank lines of the biggest source file | `quality.limits.module_lines`: worse only above it |
| `modules_over_lines` | lower | `metrics.py`, files above `quality.limits.module_lines` | 300 |
| `duplication_pct` | lower | `jscpd --reporters json`, `statistics.total.percentage` | none (ratchet only) |
| `warnings` | lower | linter count from the adapter | none (ratchet only) |

Per file, `metrics.py` also records `lines` and `max_ccn`, so the gate catches a file that grows even
when the totals hide it (a big file grew while another shrank).

The table is of the whole code base. Each function of a change is `function_delta.py`: cognitive complexity, base
against now, limit 15, on the compiler of the project (`references/cognitive.md`).

Not metrics of the gate, on purpose: the number of tests (it barely tracks bugs found and invites
volume), and a mutation score (it belongs to the change, `tdd` step 8, reported raw).

Moving an existing gate to branch coverage: turn branches on in the coverage command, measure, and
run `ratchet.py tighten`; it adds `branch_coverage_pct` at its measured value (a new measurement only
adds a check). From then on, a drop in branch coverage fails even when line coverage rose.

## Why these tools

- `lizard` reads Python, TypeScript and JavaScript, C#, Rust, Java, Go and more with one CSV format,
  so the core needs one parser. A project that already runs a language tool (radon, ESLint
  `complexity`, a .NET analyzer, clippy `cognitive_complexity`) may keep it, if the adapter converts
  its output to the lizard CSV columns or reports `functions_over_ccn` as a number.
- `jscpd` covers every language in the adapters with the same JSON report.
- Both are open source and run offline in seconds on a typical service.

## Choosing limits

- 10 per function is the common cyclomatic ceiling (McCabe); above 15 a function needs more tests
  than a reviewer reads. 300 non-blank lines per file keeps a module readable in one pass.
- A limit is a ceiling for new code and a ratchet for old code: existing files above the limit are
  recorded in the baseline and may only shrink.
- Change a limit only through `decision-record`, never inside a feature change.

## Lizard CSV columns

`NLOC, CCN, token, PARAM, length, location, file, function, long_name, start, end`. `metrics.py` reads
column 2 (CCN) and column 7 (file). `--run-lizard` passes absolute paths. For a report made by hand, run
lizard from the same folder as `metrics.py`: relative paths in the CSV are read from the current folder.

## CI wiring (with `delivery-pipeline`)

1. One job, after the tests that write the coverage report, on every pull request.
2. Steps: measure (`quality-gate` step 1), then the check block of `references/measure.md`.
3. Upload `.quality/current.json`, the lizard CSV, the jscpd report and the coverage summary as
   artifacts, so an agent fixes the rows from the artifact instead of rerunning the suite.
4. The job is required for merge. `continue-on-error` or `|| true` on it is a Critical finding.
5. Target time: under 60 seconds after the tests. A slower gate gets skipped by people.

## Sources

- Thomas J. McCabe, "A Complexity Measure", IEEE Transactions on Software Engineering, 1976.
- lizard: https://github.com/terryyin/lizard (MIT).
- jscpd: https://github.com/kucherenko/jscpd (MIT).
- The ratchet idea (a gate that blocks any regression and a baseline moved only toward better) is
  common practice in static analysis adoption; "clean as you code" in quality servers applies the
  same rule to new code.
