# Adapter: Rust

How a Rust workspace fulfills the core skills (`tdd`, `software-architecture` module rule, `secure-review`,
`debugging` bisect). Commands assume a Cargo workspace; replace `<crate>` and paths.

## Paths

Every command below runs from the root of your project. `$SKILLS_DIR` is the skills folder the
installer linked (`~/.claude/skills` for Claude Code, `~/.agents/skills` for Codex, or your
`--target`); `install/install.sh` prints the exact `export SKILLS_DIR=...` line at the end. This
adapter is `$SKILLS_DIR/_adapters/rust/`; a core script is `$SKILLS_DIR/<skill>/scripts/<file>`
(installed with `--prefix P`: `$SKILLS_DIR/P<skill>/scripts/<file>`).

## Summary line to read

`test result: ok. N passed; 0 failed; M ignored` (one per test binary). Read every one; `ignored`
counts must not grow without a reason.

## Tests by area

| Need | Command |
|---|---|
| One crate | `cargo test -p <crate>` |
| One test or module path | `cargo test -p <crate> <module::test_name>` |
| One integration test file | `cargo test -p <crate> --test <file_stem>` |
| Doc tests only | `cargo test -p <crate> --doc` |
| Full suite (once per final code state, at the gate) | `cargo test --workspace --all-features --locked` |
| Flaky check | `"$SKILLS_DIR/tdd/scripts/flaky.sh" -n 10 -- cargo test -p <crate> <name> -- --test-threads=1` |

Layers: unit tests in `#[cfg(test)] mod tests` next to the code; integration in `<crate>/tests/`;
contract fixtures in a shared `fixtures/` read with `include_str!`; property-based with `proptest` only
if already a dependency.

Proof runs that start a built binary: use a target directory owned by the worktree
(`CARGO_TARGET_DIR=<worktree>/target`), never one shared with another worktree or agent.

## Lint, format, types

```bash
cargo fmt --all -- --check
cargo clippy --workspace --all-targets --all-features --locked -- -D warnings
cargo check --workspace --all-targets --locked
```

## Module rule (software-architecture, step 6)

- Unit: one crate per module side: `<name>-api` (traits, DTOs, errors), `<name>-impl`, `kernel`
  crates for pure types, binary crates as `root`.
- Gate: the compiler. A crate can only use what its `Cargo.toml` lists, so the allowed directions are
  the `[dependencies]` of each crate; a new edge between workspace crates is read in review.

- External crates: `cargo deny check bans` with `deny.toml` (`cp "$SKILLS_DIR/_adapters/rust/deny.example.toml" deny.toml`) (for example, only one `impl`
  crate may wrap the HTTP client).
- Inside a crate, module visibility (`pub(crate)`, private modules) keeps internals hidden; the
  public surface of an `-api` crate is reviewed like a contract.

## Mutation

Tool: `cargo-mutants`.

```bash
git diff -U0 <merge-base> > target/change.diff
cargo mutants --in-diff target/change.diff -p <crate> --timeout 120
```

Surviving mutants on changed lines: add a test or write why the mutant is equivalent. Not installed
in the project: open a follow-up task; the manual regression proof (`tdd` step 5) still applies.

## Coverage

```bash
cargo llvm-cov --workspace --lcov --output-path target/lcov.info   # add --branch on a nightly toolchain for branch coverage
cargo llvm-cov report --summary-only
```

Coverage is read for changed lines; it is a consequence of tests per rule, not a target.

## Quality metrics (quality-gate)

Measure from the project root (`quality-gate` step 1). Complexity with lizard (`pip install lizard`),
module size by the core script:

```bash
mkdir -p .quality
python3 "$SKILLS_DIR/quality-gate/scripts/metrics.py" --root . --ext .rs --run-lizard --out .quality/current.json
```

Add to the same `metrics.py` call when the project has them:

| Metric | Report | Flag |
|---|---|---|
| Coverage | `cargo llvm-cov --workspace --lcov --output-path target/lcov.info` (with `--branch` on a nightly toolchain for `branch_coverage_pct`) writes lcov | `--coverage <report>` |
| Duplication | `npx jscpd src --reporters json --output .quality` writes `.quality/jscpd-report.json` | `--jscpd .quality/jscpd-report.json` |
| Warnings | `cargo clippy --message-format short > .quality/clippy.log 2>&1 && grep -cE ':[0-9]+:[0-9]+: warning' .quality/clippy.log`; no number printed is `not measured` | `--warnings <n>` |

Alternative complexity tool: clippy `cognitive_complexity` as a local guard; the gate still reads lizard. It is
not the count of `function_delta.py` (`quality-gate` step 3), which reads the tree `rustc` prints, with nothing to build.

## Security (secure-review)

| Check | Command |
|---|---|
| Advisories | `cargo audit` or `cargo deny check advisories` |
| Licenses, sources, bans | `cargo deny check licenses sources bans` |
| Locked build | `cargo build --locked` (lockfile is the source of truth) |
| `unsafe` added | `git diff <merge-base> -- '*.rs' \| grep -n '^+.*unsafe'`: each block needs a `// SAFETY:` comment and a test |
| Panics on input | `unwrap()`/`expect()` on data from outside: review as DoS |
| Fail-open config | `env::var(..).unwrap_or("...")` used for secrets or auth flags |

## Versioning

Version in `Cargo.toml` (`[workspace.package] version` when shared). Tag `v<version>` after the proof
on target; `cargo build --release --locked` artifacts kept per tag.
