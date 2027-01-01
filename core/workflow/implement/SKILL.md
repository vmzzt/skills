---
name: implement
description: >-
  Implements an approved spec with the minimal code that turns red tests green, and owns clean code
  and refactoring: clear names, small functions, errors never swallowed (a catch that returns empty
  on failure is a code question, not a bug hunt), refactoring (rename, extract, move, change
  signature) only under green, local gate once. Gate G5. Use when the spec and red tests exist, or
  to refactor; a whole task is fast-lane or deliver-task. Gatilhos: "implementa (spec já aprovada)",
  "refatora", "código limpo", "code smell", "esse catch que devolve vazio está certo?", "make the
  tests pass".
---

# implement

Commands here run as `"$SKILLS_DIR/<skill>/scripts/<file>"`. If `$SKILLS_DIR` is unset (a subagent, a fresh shell), run first `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`: the folder that holds this skill and its siblings, taken from the path as loaded (never `..`, `cd` or `realpath`: the skill folder is a symlink into its group).

Minimal implementation against tests that already exist and fail. The spec says what; the red tests
say when it is done; the finish line says whether the world agrees.

## Preconditions (refuse to start without them)

- Spec approved by the owner when G2 applies: `"$SKILLS_DIR/deliver-task/scripts/check_matrix.py" <matrix> --stage code
  --spec <spec> --base <base>` exits 0 (add `--g2-skipped` when G2 was not selected).
- Red tests from `tdd` (G4) exist for the scenarios of this slice, and they fail for the right reason.
- Module rule green (`software-architecture` step 6) when the boundary moves.
- Decision records written for every irreversible choice.
- Bug: root cause found by `debugging` and written in one line. No fix from a theory.
- Refactor only (no behavior change asked): no spec and no red test; the first two lines do not apply.
  Run Step 1, then Step 3 with the area tests green (none guards the code: a characterization test
  first), then Steps 5 and 6. A change of behavior found on the way is a new task.

## Step 1. Worktree and baseline

1. New worktree from the updated base (`branch.worktree_cmd` or `git worktree add`), branch named by
   `branch.pattern`. Never work on top of someone else's working copy.
2. Confirm the fetch succeeded (read the exit code). A stale base makes every later proof false.
3. Baseline: run the pre-PR scope (not only the area) once per base SHA and store the failing test
   names and the log next to the matrix (`baseline-<sha>.md` and its log), keyed by the SHA, the gate commands, the runtime versions, the
   lockfile hash and the environment config of the run; a task reuses it only when every key matches
   its worktree, else it runs the baseline again. A red found there enters
   the matrix as `pre-existing on <sha>` at minute zero, with the owner decision (separate fix task or
   a documented exception); never "fixed" inside this PR. When the local gate covers what the team CI
   does not (end-to-end, script tests), tell the owner once, with the list, as a CI finding.
4. Build output per worktree (no shared build dir with another agent): a shared one lets another
   agent's build replace your binary between build and test, and the proof becomes false.
5. Load check (`environments.load_check`) before anything heavy; start only the services the task uses.
6. Dependency install in a worktree: in a project with husky, `HUSKY=0` goes on the install only
   (`HUSKY=0 npm ci`), never on a commit or a push. After any install, reinstall the hooks of the
   project (`pre-commit install` or its setup command) and check `git config core.hooksPath` still
   equals `commit.hooks_path` (empty: the value read before the install); moved: restore it with the project setup, then audit every commit
   made since the install (author, AI marks, gitleaks) before any push.

## Step 2. Scenario loop

For each scenario of the slice, in the order of the spec:

1. Run its red test. Confirm the failure message is the behavior, not an import or type error.
2. Write the code that makes it green. Before moving on, list each new function, branch and
   parameter with the test that exercises it; delete any with no test.
3. Run the test of the area and the typecheck of changed files only (`gate.area_tests`,
   `gate.typecheck_changed`). Read the last line of the runner. Never the full suite here.
4. Refactor only under green, one move at a time, inside the scope of the task (Step 3).
5. Mark the matrix row `in code` with the test name.
6. Error handling: name the test of each row of the spec's error-state table (timeout, 5xx, 409,
   malformed body, ...) as `path::name` before its branch is written; a row with no test yet gets
   its name here and is written red by `tdd` first. An external write that is retried carries an
   idempotency key in this slice, never later.

New behavior found mid-way that no scenario covers: stop, add the scenario through `spec-bdd`
(delta OK from the owner if it changes scope), then continue. Never implement it silently.

## Step 3. Clean code and refactoring (method: `references/clean-code.md`)

Every rule is checkable on the diff; the linter of the adapter enforces what it can (run it, do not
restate it in review).

Rules CC-1 to CC-23 (names with intent and unit that a search finds, small functions, visible side effects, no swallowed catch, no fake success, errors with context and no sensitive value, comments say why and from where, typed borders, one rule in one place, predictable paths): table and method in `references/clean-code.md`.

Recurring defects (`references/recurring-defects.md`): check then act, partial failure residue,
validation against the documented contract, UI state, ordering and pagination, platform assumptions,
stale proof, duplicate helper, count instead of existence. Each row that applies to the diff has its
test, named in the matrix row.

Safe refactoring (green first, one named move per step, behavior and structure in separate commits, smell outside scope becomes a tracker item; smells by the linter rules of `references/tools.md`): `references/clean-code.md` section 2.

## Step 4. Triggers that add work

External call with money or availability (timeout, transient-only retry, idempotency key), risky behavior (flag off by default), schema change (additive, idempotent backfill), new failure path (log plus metric), screen (the approved design), external input (data), destructive command (alone, target checked): what each requires is in `references/refactoring.md`.

## Step 5. Local gate (once per code state)

When every scenario of the slice is green:

```
"$SKILLS_DIR/implement/scripts/run_gate.sh" <logdir> area -- <gate.area_tests with all touched areas>
"$SKILLS_DIR/implement/scripts/run_gate.sh" <logdir> types -- <gate.typecheck_changed>
"$SKILLS_DIR/implement/scripts/run_gate.sh" <logdir> modules -- <gate.module_rule>
```

- `<logdir>`: one folder outside the worktree (`mktemp -d`, once), never a path git lists as untracked.
- After `--` goes one program with its arguments. A profile command with `&&`, `|`, `;` or a variable
  prefix (`CI=1 ...`) goes whole as `-- bash -eo pipefail -c '<command>'`; pasted bare, only its first
  part is logged and judged. A single quote inside it: put the command in a script file and run
  `-- bash -eo pipefail <file>`. `-e` stops at the first command that fails: a check that may exit
  non-zero by design goes in an `if` or takes `|| true`.
- A gate key the profile leaves empty: ask once; still empty, skip that line and report
  `not covered: <key>, empty in the profile`.

`run_gate.sh` saves the full log, prints `exit=N` and the last lines, and returns the real exit code.
Read `exit=0` before going on. Never pipe a gate into `grep` or `tail` and chain a commit with `&&`
after it: the commit follows the exit code of the filter.

Formatter and autofix: run them only on the files the slice touched (pass the file list, never the whole tree). After they run, `git diff --name-only` shows no file outside the scope; any other file is reverted and the fix narrowed. `ownership.py` of `plan-and-execute` catches a file with no owner. Final diff: no speculative abstraction, dead code, TODO, drive-by refactor, swallowed error or weakened test.

Each function: `"$SKILLS_DIR/quality-gate/scripts/function_delta.py" --repo <worktree> --base origin/<base>` exits 0. With
`quality.baseline`, `quality-gate` steps 1 and 3: `ratchet: ok`.

The full suite, project lint, quality server and dependency audit run once, in the pre-PR check
(`gate.pre_pr`) during `ship`, not here. A correction round (review, client-sim, QA) collects all
fixes first, then checks once for the round, whole or delta as `ship` Step 1 "Pre-PR check" says.

## Step 6. Commits

- Conventional Commits, language and accent from `commit.language`, one subject per commit, body says why.
- Identity from the profile; never pass an author on the command line to work around it.
- AI marks per `commit.ai_marks` (default forbidden: no co-author trailer, no session trailer).
- Read `git diff --name-only` before each commit: no temporary files, dumps, backups, evidence.
- Never touch the version number (`commit.version_file_owner`) or a lockfile without a reason in the PR.
- Refactoring a big file never goes in the same PR as a fix.
- Commits stay local until the owner OK of `ship`; only the push waits for it. Here prepare the list (subject
  and files of each commit); `review` Step 0 and `ship` Step 1 make the commit. Before that, commit locally
  only where the plan asks for it to resume from: the Commit step of a task, the end of a batch or a front, each refactoring move (the list of moves is its
  plan), the exact commit a build needs (`release-install`).

## Step 7. Subagents

- Implementation in volume goes to `standard`; decisions and root cause stay with `strong`.
- Each subagent gets: the worktree path, the scenarios it owns, the red tests, the files it may touch,
  and a done criterion that is exhaustive and checkable.
- Parallel subagents never share a worktree, never use `git stash` (the stash is shared across all
  worktrees of a clone), never share a build output directory.
- Their claims are verified by the diff and by running the tests, never by their report.

## Go (G5)

Every scenario of the slice green, area gate `exit=0`, typecheck `exit=0`, module rule `exit=0` (or the
`not covered` line of an empty key), clean code rules hold on the diff (linter of `references/tools.md`
clean on the changed files; no linter in the project: `not covered: linter, none configured`), each applicable recurring-defect row
has its test, `ratchet: ok` when the profile has a baseline, comments, docstrings and docs that describe the changed lines updated or removed, no new workaround or "do not change" comment (a constraint is a type, test or check; a comment stays only for an outside constraint we cannot change, with its source linked), matrix rows updated, midpoint estimate checked (deviation above 30%: stop and tell the owner).
