# Adapter: Python

How a Python project (web APIs, workers, CLIs) fulfills the core skills. The profile says the package
manager (`uv`, `poetry`, `pip`) and how to activate the environment; prefix commands accordingly
(`uv run pytest ...`).

## Paths

Every command below runs from the root of your project. `$SKILLS_DIR` is the skills folder the
installer linked (`~/.claude/skills` for Claude Code, `~/.agents/skills` for Codex, or your
`--target`); `install/install.sh` prints the exact `export SKILLS_DIR=...` line at the end. This
adapter is `$SKILLS_DIR/_adapters/python/`; a core script is `$SKILLS_DIR/<skill>/scripts/<file>`
(installed with `--prefix P`: `$SKILLS_DIR/P<skill>/scripts/<file>`).

## Summary line to read

pytest: `==== N passed, M skipped in Xs ====` (or `N failed`). Never `-q` on proof runs; never
`|| true`. `skipped` must not grow without a reason written in the test.

## Tests by area

| Need | Command |
|---|---|
| One folder or file | `pytest tests/unit/<area>` |
| One test by name | `pytest tests/unit/<area> -k "<name>"` |
| Integration (real database engine) | `pytest tests/integration/<area>` |
| e2e of the API | `pytest tests/e2e/<file>` with the app started by the fixture |
| Full suite (once per final code state) | `pytest` |
| Random order, to expose shared state | `pytest -p randomly` if `pytest-randomly` is installed; print the seed |
| Flaky check | `"$SKILLS_DIR/tdd/scripts/flaky.sh" -n 10 -- pytest tests/unit/<file>` |

Layers: pure rules and validation models in unit tests; repositories against the real engine
(container or in-memory build of the same engine); routes with the framework test client plus auth
and permission per role; contract fixtures shared as files. Property-based with `hypothesis` only if
already a dependency. Time: freeze the clock with the project's tool; waits poll with a deadline.

## Lint, format, types

```bash
ruff check <changed files or .>
ruff format --check <changed files or .>
mypy <package>            # or: pyright, as the profile says
```

## Module rule (software-architecture, step 6)

- Layout: `<pkg>/modules/<name>/api/`, `<pkg>/modules/<name>/impl/`, `<pkg>/kernel/`, `<pkg>/main.py`
  (composition root; more roots via `--root-modules`).
- Tool: import-linter. Config: paste `$SKILLS_DIR/_adapters/python/importlinter.example.toml` into
  `pyproject.toml` (`cat "$SKILLS_DIR/_adapters/python/importlinter.example.toml" >> pyproject.toml`).
- Exceptions: `ignored_imports` entries (import-linter 2.18 or later; `ignore_imports` before it, and the
  helper reads both) in the MR-3 contract (or the contract they relax), each with the
  trailing comment `# reason: <text>; until: YYYY-MM-DD`, one entry per line as a one-line string.
  The helper reads the values with the TOML parser, so an entry in another string form without its
  comment fails EX-1. Unused entries fail natively (EX-3).
- Runtime of the helper: Python 3.11 or later (it reads `pyproject.toml` with `tomllib`). On an older
  Python install the `tomli` package (`pip install tomli`) in the environment that runs the gate, or
  run the gate with a 3.11 interpreter; without either it exits 2 (`bad input`), never a silent pass.
  An annotation counts only on the entry it sits on, inside the same contract table.
- Gate:

```bash
lint-imports --no-cache
python3 "$SKILLS_DIR/_adapters/python/check_module_rules.py" --pyproject pyproject.toml --package-dir src/<pkg> --root-modules main
```

- Read the contract summary: `Contracts: N kept, 0 broken.` and `OK` from the second script.

## Mutation

Tool: mutmut (3.x). Configure the files to mutate in `pyproject.toml`, limited to the change:

```toml
[tool.mutmut]
paths_to_mutate = ["src/<pkg>/modules/orders/impl/charge.py"]
tests_dir = ["tests/unit/orders"]
```

```bash
mutmut run
mutmut results        # surviving mutants
mutmut show <name>    # the diff of one mutant
```

Surviving mutants on changed lines: add a test or write why the mutant is equivalent. Not installed:
follow-up task; the manual regression proof (`tdd` step 5) still applies.

## Coverage

```bash
pytest tests/unit/<area> --cov=<pkg> --cov-branch --cov-report=term-missing --cov-report=xml
```

Read the missing lines of changed files; coverage follows from tests per rule.

## Quality metrics (quality-gate)

Measure from the project root (`quality-gate` step 1). Complexity with lizard (`pip install lizard`),
module size by the core script:

```bash
mkdir -p .quality
python3 "$SKILLS_DIR/quality-gate/scripts/metrics.py" --root . --ext .py --run-lizard --out .quality/current.json
```

Add to the same `metrics.py` call when the project has them:

| Metric | Report | Flag |
|---|---|---|
| Coverage | `pytest --cov=<pkg> --cov-branch --cov-report=xml` writes `coverage.xml` (Cobertura) | `--coverage <report>` |
| Duplication | `npx jscpd src --reporters json --output .quality` writes `.quality/jscpd-report.json` | `--jscpd .quality/jscpd-report.json` |
| Warnings | `ruff check src --exit-zero --output-format concise > .quality/ruff.log && grep -cE ':[0-9]+:[0-9]+:' .quality/ruff.log`; no number printed is `not measured` | `--warnings <n>` |

Alternative complexity tool: radon (`radon cc -s -j src`) if the project already uses it; convert to the lizard CSV columns.

Each function of a change (`function_delta.py`, `quality-gate` step 3) is read with the `ast` of the `python3` that runs
the script: a file in a newer syntax is `not measured`, so run it with the Python of the project.

## Security (secure-review)

| Check | Command |
|---|---|
| Advisories | `pip-audit` in the project environment (or `pip-audit -r requirements.txt`) |
| Lock honored | `uv sync --frozen`, `poetry install --sync`, or `pip install --require-hashes -r requirements.txt` |
| SAST | `semgrep scan --metrics=off --config p/python <changed files>`; `bandit -r <pkg>` if the project uses it |
| Fail-open config | `os.environ.get("X", "literal")` or `getenv(...) or "literal"` for secrets or auth flags; settings models must make secrets required |
| Injection | SQL built with f-strings, `subprocess` with `shell=True`, `pickle`/`yaml.load` on input, `eval` |
| Consumers | a pinned dependency change is run by every consumer in its own environment (README install on each OS the team uses, container image, CI) |

## Versioning

Version in `pyproject.toml` (`[project] version`); tag `v<version>` after the proof on target; build
artifacts (`uv build` or `python -m build`) kept per tag.
