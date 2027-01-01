# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versions: [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added (code that an agent finds and reads)

- `implement`: rules CC-18 to CC-23 of `references/clean-code.md`: a new public name that a search finds, an error with what it expected and
  received and no sensitive value, a decision comment with its origin, types at a module border, a new unit or integration test that runs under the area command with no human step, and a
  predictable path. They hold for code the diff adds. Eval case C9.

### Added (a draft measured before a person reads it)

- `draft`, one more switch of `steps`, off by default: a message to a person is measured against the limits the house wrote for that tool in
  `draft_limits` (characters, lines, format, forbidden words). The repository has no limit of its own.
- In `publish`, `text`, `rounds` and `draft`, a refused call that comes again after 1 second is a new answer (it was 3): an agent that repeated the call as the
  refusal asks was refused again.

### Added (an hour promised to a person)

- `harness/promise.py`: a register of the hours an agent promises. `wait`, run in the background, ends before the hour and wakes the session to tell
  the person. With the switch `promise` of `steps`, off by default, a `Stop` hook asks once about a promise with no register, or one that passed.

### Added (the steps that real sessions skip)

- `harness/steps.py`, three switches of the skill gates, all off by default (`steps` in `skill-gate.json`): `publish` asks the main
  session, once per task, for the skills of its lane before `git push` or `gh pr create`; `text` holds a message to a person with no writing
  skill in the last 4 hours; `rounds` holds the review of a fourth head without a written reason. `rounds` needs `SendMessage` in the matcher of
  the entry gate (`harness/settings.example.json`).

### Added (original requests after a compaction)

- `harness/original_requests.py`, an optional SessionStart hook: after a compaction it re-reads the conversation on disk and
  gives the agent the owner's own requests back, oldest first, without common secret shapes, within the limit of the tool. A request
  the owner interrupted has that note, and a pasted text keeps its marks. It writes no copy. `START.md` names it in place of `prompt_log.py`, which only stores.
  A message that opens with `[agent <name>]`, typed by another session in the terminal of this one, stays out and is counted.

### Changed (secret shapes of the two prompt hooks)

- `harness/prompt_log.py` and `harness/original_requests.py` also remove `DB_PASSWORD=`, a secret in JSON, `senha:`, `--password x`, the password of an
  address, JWT, `Basic`, and the keys of four more services.

### Added (the date told to a person, and the size of a second check)

- `plan-and-execute/scripts/quote.py`: the date of one card or one review, in at most 3 lines (work, slack with its reason,
  date with time zone). It first asks the date that matters to the other side, refuses a total above a senior's hours with no
  reason, and never gives the limit back as the date. `task-intake`, `fast-lane` and the review round call it before any
  number goes out. A delivery that closes early goes out early (`ship`).
  Before a number it asks if the base moved (`--branch`, measured by `pr_drift.sh`); the files in conflict and the full check,
  one round per PR plus the queue, are parts of the slack. The date is the P90 of the whole class (`estimates.quote`).
  A profile copied from the template before this version says `quote: P80`: change it to P90 for the safer date.
- `active_h` in `estimates.history`: the hours with at least one agent at work, measured from the transcripts by
  `record_actual.py`. Only it makes a date; `agent_h` (the sum) and `clock_h` (nights and waits) never do. A file without the
  column stays valid. `quote.py --precision` shows the median error and the hits inside P80 and P90 per class.
- `plan-and-execute/scripts/rerun_scope.py`: after a green full pre-PR run, says `full` or `delta` for what changed since. In
  doubt, `full`. A `delta` always scans the new commits for secrets. The CI of the PR always runs whole.

### Changed

- With `estimates.history` in the profile, the close of a task fails until its real time is recorded
  (`record_actual.py --check`, called by `check_matrix.py --stage close` and by `ship` Step 8).
- `human_wait_h` and `review_wait_h` hold hours of the work window. New optional column `ci_wait_h`, new profile field
  `output.agent_hours`. `record_actual.py` reads the subagents of a session by itself and a second transcript format.
- The register of `heavy_run.py` keeps the commit of each run.

### Added (friction wave: what two days of real work lost time to, 138 to 146)

- Heavy commands (143): `plan-and-execute/scripts/heavy_run.py` is one door for them. It refuses an old or drifted base,
  uncommitted code and a pull request off its frozen hash, answers a green gate without running it again, and lets the
  critical gate go first. `ship-wave` freezes every pull request before the expensive gates.
- Review (146): `review_record.py` refuses R3 with fewer than three reviewers or without `--repo`; round 2 holds a merge only
  with a named reason; `snapshot_repo.py` gives a delivery outside git its two commits. `secure-review`: ZAP and CodeQL only
  under their condition.
- Complexity per function (142): `quality-gate/scripts/function_delta.py`, cognitive complexity of each function a change
  touches, base against now. Exit 1 for a function that is new over 15 or got worse above it; what has no meter is named,
  never ok. It reads the tree of the compiler the project has (TypeScript, JavaScript, Python, C#, Rust) and gives the number
  of the quality server (`quality-gate/references/cognitive.md`); without a TypeScript 6 or older it prints the command that
  installs one. It runs before the commit in both lanes, and in the review.
- Writes table (144): every spec has an `External effect:` line; with an effect, `## Writes` closes before the code, and
  `check_spec.py` refuses a gap or asks (exit 3) when the line is absent.
- Lanes (145): the written request of the owner can be the spec; `size_only` keeps the code; a folder with 80% of the base, a
  step name or a deadline is a warning; T7 sees agent files at any depth and behind links; status by phase.
- Tests (138): `tdd/scripts/area_test.py`, the gate of an area test run. A green needs a report with exactly the files you
  named, and a slow case in a new or changed file fails.
- Text for people (140): `work-communication` asks the format first, keeps the voice of who signs, and makes the before and
  after board with the sha256 of each capture. `clear-writing`: `text_check.py` when Vale is absent. `study`:
  `check_claims.py` accepts a table with a source column.
- Health (139): `tools/doctor.py` says whether the skills stand on a machine: links, built-in commands, list, tools, Codex,
  hooks, checkout. It runs on a closed copy of the profile with no way to the model; a skill without its description is FAIL.
  `install.sh --confirm` turns off the built-in `/ship` through `skillOverrides`, and checks and writes the settings before
  the first link. `ship` opens a draft only with `pr.draft: always`.
- Ready card, after its first real sessions: while the last request of the owner is for a person and says no format, a new
  document (`csv` too) in a redirect, `tee`, a heredoc or `-c` waits for a card that names its extension. `ready.py` refuses a
  document the request does not name.
- Ready card (141): `task-intake/scripts/ready.py` asks one closed question when a doubt changes the result;
  `harness/entry_gate.py` holds edits, commits, dispatches and deliveries without it (off by default); `check_brief.py`
  accepts a complete written request as the OK; `tools/brief.py` takes the card with `--card`, required while the key is on.

### Fixed (joining the lots of the friction wave)

- A script whose `mktemp` failed went on with an empty name. `flaky.sh` said that `true` fails 3 of 3 runs (the one red run
  of the wave with no cause), and `find_consumers.sh` said "no hits". Every shell script and the scans of `secure-review`
  now stop, and a test reads each `mktemp` of the shell scripts.
- `function_delta.py`: the printed command installs inside the new folder (`--prefix`) and brings TypeScript 6 when the
  lockfile of the base has none; a package in `.tar.gz` or `.tar` decides the install, as `.tgz` did.
- `check_spec.py`: `impossible: lock screen (...)` is no lock, the name is one of the code; an approval under another label
  asks for `--base`. `area_test.py` says how vitest limits the files. `merge-pr.py` says when the reviewer never wrote the
  sha in full.
- After the audit of the nine together: a written request at R3, or with money, or with another system, needs `--spec` with the external
  effect declared and `## Writes` closed; `review_record.py` refuses a round 1 merge with an Important open and a round 2 with
  no round 1; `{"ready": {"on": true}}` alone turns the ready card on, and a missing key never turns a gate off; a run under
  `--load` enters by `heavy_run.py`; a deadline under `continue-on-error` keeps the workflow signal.
- Profile: `limits.stall_min` and `limits.test_case_max_s`, caps that a project may only lower. CI installs TypeScript 6 and
  runs the cases it skipped; `verify.sh --changed` runs the brief and skill gate tests when `ready.py` changes.

### Fixed (skill gates in real use)

- `harness/exit_gate.py`: the one question at the stop asks the agent to repeat its whole final report, with the lines
  about the skills at its end. Only the last message reaches whoever launched it, so the report was lost.
- `harness/skill_reminder.py`: no reminder on an automatic notice (a background task that ended, a message of another agent).

### Added (skill gates)

- `harness/entry_gate.py`: records the skills each agent calls and denies its first edit or `git commit` in a
  git repository until an entry skill was called; lets go after 2 denied rounds. House skills and ignored
  folders come from a local file (`harness/skill-gate.example.json`).
- `harness/exit_gate.py`: an author subagent hears once which skills of its lane it skipped.
- `harness/skill_reminder.py`: a short reminder at each prompt and subagent start.
- `tools/merge-pr.py`: merges the checked head only with a green CI, a last review `APROVADO` for that head and
  an independent local reviewer; two logged exits. `harness/merge_gate.py` refuses the raw merge commands.
- `tools/brief.py`: prints and checks the subagent brief of a lane.
- `tools/skill-adherence.py`: lane `round`, with the chain of `deliver-task/references/review-round.md`.

### Fixed (cold audit of the 46 skills, one wave: 114 to 122, 124, 125, 127)

Each skill was followed to the letter by an agent with no context. Every fix was reproduced first, has a test that was
red before when a script is involved, and was reviewed by another agent. Two moves for whoever has a profile are in
`install/UPGRADING.md`: three `records` keys, and `wave.log` out of `.agent/`.

- Profile: skills read only fields the template offers; `rules_index`, `reviews` and `studies` are back under `records`; the
  lint checks both ways (`profile fields`); `profile-tighten.py` keeps the default license lists and minimums; `estimate.py`
  prints a date only with `output.projected_dates` on.
- Entry skills: the spec check runs when the scenarios exist; the close check works without `records` fields; the risk floor
  is read at intake; `fast-lane` says when to scan and who approves the push without a profile; `find_consumers.sh` sees
  root test folders; `pr_drift.sh` and `pr_digest.py` exit 2 on bad input.
- Building skills: `ownership.py` names the agent and sees uncommitted edits, renames and the branch of each front; a
  composite gate command is judged whole; one ledger record per round; the package hash no longer proves an install.
- Quality: a baseline loosened by hand fails in modules, limits, scope and new entries; a crashed linter is `not measured`,
  never 0 warnings; every workspace version is planned; `test_plan.py` classifies manifests, API specs and test folders by
  what they are; the bisect, mutation and new-check recipes no longer report a run that did not happen; one quarantine rule.
- Incident: the exposure stops before the evidence copy; the bisect and commit to PR commands run in a test;
  `escape_report.py` counts PRs, not bugs; `wave_scan.py` lists renames, reverts and commits with no PR.
- Communication and design: `clear-writing` ships its Vale style (`templates/vale/`); `time_log.py` checks a commit in every
  form; `audit-render.mjs` measures any color notation, layers and opacity; `token-drift.sh` refuses new files it did not
  read; `canvas.py check --final` needs the current viewer; a page that polls no longer stops the three capture scripts.
- Architecture: `openapi_diff.py` compares every rule of `api-contract` step 3 and reports the rest as not covered;
  `changelog_check.py`, `flags_check.py`, `change_coupling.sh` and `check_module_rules.py` refuse an empty reading; the old
  column accepts null before the code stops writing it, and the backfill ends there; a saga resolves an unknown result.
- Infrastructure: `plan_summary.py` reads OpenTofu files, `prevent_destroy` expressions and perimeter resources;
  `new_record.sh` refuses a bad link, number or title; `check_claims.py` checks table rows; Kubernetes, Dockerfile, OIDC and
  Azure examples corrected.
- Security: a review scans every commit of the branch with the config of the base; `instruction_files.py` lists changed
  agent instruction files without a checkout; `sbom.sh` exits 4 when it read no package; no text names a removed script;
  the TLS, ZAP and sandbox commands were run.
- Closing skills: a review verdict never covers an uncommitted edit, a line end change or a submodule the branch hides; a
  change only in tests or docs exits 3; `ship` commits locally before the owner OK and pushes after it; the wave log is a
  versioned file (`docs/waves/`).
- Found while joining the lots: the secret scan of `templates/ci/security.yml` could be switched off by the pull request it
  judges; two packages under check shared one folder; two tasks in the default matrix folder wrote the same `spec.md`;
  `verify.sh` runs the tests in a temp folder of its own and removes it.

### Added (real-work benchmark)

- `evals/REAL-WORK-BENCHMARK.md` and `tools/skill-adherence.py` (with `tools/test-skill-adherence.py`): skill
  adherence and outcome on real tasks, read from the agent transcripts: expected chain per lane, skills
  invoked, gates seen (red first, review, verify, proof), brief lines, claim against invoked, cost, escapes,
  score and verdict, and the ranking of missed skills by kind of agent. The chain follows the lane at its
  risk (slow), ticket count (wave) or bug flag (fast); only a reviewer transcript other than the author's
  is a review seat. First run: 3.7 percent mean adherence on the 16 tasks that owed a chain; the review
  gate skipped in 15 of 16.
- `evals/REPLAY-BENCHMARK.md` and `tools/replay-bench.py`: replays merged changes with and without the skills, scored by tests the agent never sees.

### Added (enforce, do not describe)

- `tdd/references/correction-ladder.md`: a mistake that happened twice goes up architecture, types, a check whose
  message names the fix, a test, docs last; a rule and what enforces it table; a new check is proven on a real past
  mistake (`revert-proof.md`). Used by `debugging` step 7 and `session-retro` step 5.
- `review` 9c: a constraint comment is encoded or deleted; `implement` DoD and CC-14 follow.
- `session-retro` step 7 and `references/prose-audit.md`: audit of agent instruction prose; first round in
  `evals/PROSE-AUDIT.md` (classification only, the blinded experiment is not run yet).
- `client-sim` feature map (`references/feature-map.md`) and `scripts/check_feature_map.py`: standing checklist,
  proof per feature, maintenance run. `check_packet.py` accepts `features.txt`.
- `tdd/references/class-rule.md` and `review` 9b: a bug class gets a static rule (or a scan test) with a positive
  and a negative fixture, or a written reason none fits; a stale comment is a review finding (#95).
- `ship-wave/scripts/patch_id_check.py` and `review_record.py --patch-id`: a verdict is bound to the patch, so a
  rebase with the same diff keeps it and any diff change voids it.
- `tools/check-change.py`, run by `verify.sh` and CI: a changed core description needs its eval record, each `fast-lane`
  trigger its numbered phrase in `START.md`, a commit subject the pattern of `ship_check.sh`, a commit message no AI mark.
  Blind experiment on 12 sentences in `evals/PROSE-AUDIT.md`: 4 have an effect after the correction for twelve comparisons,
  3 only point to one, none removed. `tools/prose-audit-table.py` prints the tables from the 200 runs, one line each.

### Fixed (post-wave review, issues 103, 104, 106 and 107)

- `patch_id_check.py` uses `git patch-id --verbatim`: an indentation-only change no longer keeps the verdict (#103).
- `review_record.py check --patch-id` needs `--repo` and `--base` and computes the current patch id itself (#104).
- Both scripts read `git diff` in bytes: a CRLF-only change moves the patch id, and text outside UTF-8 no longer
  stops the tool. A textconv filter or `ignore = all` in `.gitmodules` no longer hides a change from the id (#103).
- Both scripts refuse uncommitted work: a verdict by patch covers commits only. `review_record.py check --head`
  must be the commit checked out in `--repo` (#104).
- `THIRD_PARTY.md` credits pstack; the `class-rule` line of #95 enters this changelog (#106).
- `tdd` definition of done: "Checks 1 to 11" and the class rule row in the evidence table (#107).

### Fixed (guard, issue 105)

- `harness/guard.py` is a floor plus new rules plus named exceptions (#105). The floor, `harness/guard_floor.py`, is
  the guard of main, unchanged: nothing it blocked passes outside the exceptions. New rules: a gate before a push at
  any distance (`npx`, `uvx`, `uv run`, `poetry run`, `pnpm vitest`, behind `env`, `timeout`, `sh -c`), `git -c` and
  `git config` keys that make git run a program, and what the floor misses behind a wrapper. Exceptions, each with a
  test for the case it lifts and one for the dangerous neighbour: text handed to a program that only stores it
  (a commit message, a PR body, a heredoc for `cat`), and a token encoded into a header.
  The guard answers exit 2 when it runs out of time (3 s) or crashes.
- `harness/guard.py`: the credential helper exception is gone. Reading a helper with a pattern opened a hole in
  every review round, so a helper written as shell code (`credential.helper=!...`, any quote form, anywhere in the
  command) is refused, and the message says the way out: `gh auth setup-git` once, then a plain `git push`. Only
  `!gh auth git-credential` is accepted. The text-holder and encoded-token exceptions are now exceptions 1 and 2.

### Added (measured eval rounds)

- Trigger descriptions: nine skills edited, and five of them now state the order they refuse as a class. Two cases (`secure-coding` F3,
  `decision-record` N2) follow `START.md`. Old against new text on one machine, four of the seven weak skills are better beyond the
  noise band and none is worse; `distributed-systems` stays open (`evals/RESULTS.md`).
- `tools/vigilance-run.py` (with `tools/test-vigilance-run.py`): the model runner of the vigilance eval; first
  round recorded. All 92 behavior scenarios carry a reference and a naive answer and pass `--calibrate`. First
  full trigger record with a noise band (98.2 percent). Ideas credited in `THIRD_PARTY.md` (Akita).
- `evals/VIGILANCE.md`: hard set of 18 planted defects and 2 clean diffs in TypeScript, Python, Rust, C# and SQL, each one built
  from code that runs. The `standard` role finds the 18, so it is a ceiling. Every answer is in the repository, with the reply
  of the judge and the reading by hand; `tools/vigilance-table.py` prints from them the table, the records and
  the number of misses that shows another reviewer to be worse.
- `tools/skill-listing.py`: `check` exits 1 when a real session does not receive every core description, `plan` and `apply` set the two settings that fix it; `tools/trigger-eval.py --listing` measures the choice on that real list.

### Added (Akita batches, PRs 85 to 90, and the closing sweep)

Ideas from the public work of Fabio Akita (repositories and posts, credited in `THIRD_PARTY.md`, section
"Akita"), adapted in our own words by his permission to adapt his public content. Nothing is copied.

- PRs 85 to 90: triage and debugging rules, release hygiene (85); dispatch conflicts, delegation limits and owner
  queue (86); claims ledger, hostile-change scan, declined line (87); rubric calibration, judge noise band and A/B
  protocol (88); post-wave audit skill, guard rules, security boundaries (89); session-retro skill, two-pass fact
  check, install upgrade path (90).
- Closing sweep: `recurring-defects` rows (new entry point, provenance without proof, half-ported routine, fix
  for the printed case, third-party model from one case); `debugging` sibling sweep for any bug (`Siblings checked`);
  `implement` formatter limited to touched files; `review` token saving never reaches proof;
  `supply-chain/references/binary-triage.md` and a Block row for a binary with no provenance;
  `secure-review/references/security-fix.md` and the double audit in `report.md`;
  `vulnerability-management` alert inventory and dismiss rules;
  `ship` never chains a gate with push or merge, and reuse of evidence needs identical input;
  `ship-wave`: `open_reason` from a closed list of seven (a rebase, a test or "backlog" is refused by
  `wave_log.py`), `cost_detail` with cache reads and writes apart, `Autonomous decisions`, `post-wave-audit`
  called before the deploy; `task-intake` searches open and closed PRs and issues and runs the case on the base;
  `delivery-pipeline/scripts/changelog_check.py` (duplicate section, edit in a released section, merge marker,
  bump from the category) with V3, V5 (full platform matrix on the SHA) and V7 rules;
  `fast-lane/scripts/risk_scan.py` `PLATFORM` hint; `finish-line` proof budget and verification affordance;
  `run_gate.sh` and `loop_ledger.py` print `Active item` as the last line;
  `test-strategy` differential type and exclusive lock for a one-slot resource; `study/references/verify-text.md`
  trust-fatal claims; `agent-defense` memory and handoff as data; `impact-map/references/deep-context.md`
  manual mirrors and dependency source; `data-evolution` upgrade path and local config file;
  `software-architecture` rewrite and port; `adapters/csharp` and `adapters/rust` local desktop security;
  `templates/security-boundaries.md`; `client-sim` and finish-line drivers isolation (`GIT_CEILING_DIRECTORIES`,
  temporary `HOME`); `harness/prompt_log.py` (UserPromptSubmit hook) and the re-read rule in `START.md`;
  `tools/profile-tighten.py` with a lint check, and CONTRACT section 2 (a project profile only tightens);
  `tools/vigilance-score.py`; the always-loaded text budget and removal test in `CONTRIBUTING.md`.
- `THIRD_PARTY.md`: `humanizer` (MIT) as an optional pinned helper and the Akita section (ai-jail GPL-3.0 only as
  an external tool, FrankClaw AGPL-3.0 only ideas).
- Left open at that time, each with a comment on the issue (calibration of the remaining behavior scenarios, a
  measured noise band of the trigger eval, the model runner of the vigilance eval): closed by the measured eval
  rounds above.

### Fixed (frictions of the agent loop)

- `$SKILLS_DIR`: every SKILL.md that uses it carries `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`,
  so a subagent with no variable still runs `risk_scan.py`, `review_record.py`, `panel.py`, `canvas.py`;
  the lint fails a skill that uses it without that exact line. The fallback is lexical (`dirname` of the path as
  loaded), because `..` resolves through the install symlink into `core/<group>`; the installer prints the
  `export` and a settings `env` snippet; `tools/test-install.sh` runs the line across groups.
- Subagent brief: `fast-lane`, `deliver-task`, `plan-and-execute` and `ship-wave` open it with three fixed lines
  (invoke the entry skill first with the skill mechanism of the tool or by reading its SKILL.md, root cause of a bug only with evidence, report lists skills used):
  `plan-and-execute/references/subagent-brief.md`.
- `test-strategy/references/shared-environment.md`: own worktree, `XDG_RUNTIME_DIR`, one build directory
  per worktree on a shared box; cited by `finish-line`.
- `design-first` `canvas.py`: viewer labels follow `canvas.json` `lang` (`en`, `pt-BR`, `es`); `literal_keys`
  accepts a copy deck whose keys are the source text.
- `lint-skills.py` ignores the `.git` pointer file of a worktree.

### Fixed (backlog of issue 10)

- `ship-wave/scripts/wave_log.py`: a stage `level` never goes below the triage level (or the level the
  owner lowered it to); `owner_override` names the id of the Step 3 approval, found with the same date
  in the approval record (`--approvals`, `wave.approvals`), so 20 characters of free text no longer
  lower a level.
- `observability/scripts/bench_budget.py`: the budget of `origin/main` is the base by default
  (`--base-ref`), so omitting `--base-budget` is not a way to loosen noise, runs or warmup; an
  unresolvable base is exit 2; a noisy run prints `bench: UNSTABLE <k>` as the runner escalation.
- `audio-transcription`: the speech model default moves to `install/speech.yaml` (installed as
  `_speech.yaml`); CONTRACT (EN and pt-BR) allows model names there, and lint H5 recognizes speech
  model names.

### Added (annotated design canvas)

- `design-first`: the picked direction becomes an annotated canvas, the design the code reads
  (`references/canvas.md`): pages for screens (one artboard per state), flow, token sheet, components
  with redlines, handoff, and optional presentation and UX or QA change rounds; notes beside each
  artboard by kind (screen, change, implementation, state, interaction, accessibility, acceptance,
  question) with required fields; a copy deck with keys, data fields with their source, tokens with
  contrast pairs. Built on the platform's design-canvas artifact type when it offers one, else as a
  self-contained HTML canvas. Ten mandatory states per screen and seven per component, drawn or
  `n/a: <reason>`.
- `design-first/scripts/canvas.py`: `check` (coverage matrices screens x states and components x
  states, required notes and fields, strings only from the copy deck, tokens only from the sheet,
  no literal color, contrast per theme, flow, handoff; `--final` also fails on an open question),
  a named color is a literal, the contrast `min` has a floor (4.5, or 3 for large text and UI), a
  data field shows only one of its `examples`, each theme's token values match their own column;
  `digest` (equal to `panel.py --digest <dir>/canvas.json`) and `render` (the viewer). Worked example
  that passes it: `design-first/templates/canvas/`. Tests: `design-first/tests/test_canvas.py`.
- Approval (Step 5) freezes the canvas with `check --final` and its digest; code (Step 6) reads the
  handoff first and names one test per artboard state; fidelity (Step 7) runs per state artboard.
  G3 in `CONTRACT.md` and the team guide say so in both languages.

### Added (roles as data, waves, defect escape, performance gate, design critique, transcription)

- Model roles as versioned data: `install/roles.gemini-cli.yaml` and `install/roles.local.yaml` (unset
  until filled from the tool's own list) beside the existing tables, and `install/stages.yaml`, the
  stage x risk policy (triage, spec, test-author, implement, review, security-review x R0 to R3), with
  review seats, the other-family rule (required at R3) and the levels a person merges.
  `ship-wave/scripts/roles.py --check` rejects a cell below its floor, `frontier` as a cell and a
  hidden character. The installer links `_stages.yaml` and every `_roles.<tool>.yaml`. Which account
  pays a stage is profile data (`roles` in `profiles/_template/profile.md`).
- `ship-wave` (workflow): a batch of ready tickets in waves with one owner approval, one writer per
  file, gates on one head, merge into the integration branch only (never a protected branch, never
  R3), post-deploy check, and one JSON log line per ticket checked by `wave_log.py` (climb of one role
  with a reason, `frontier` after two failed `strong` attempts, cost read from the runtime, the log
  only grows).
- `incident-response` Step 7: every production bug traced to its PR (bisect or blame, with evidence)
  and `escape_report.py`, the escape rate per risk level and review type from the wave log.
- `observability` Step 6 and `quality-gate` Step 3: benchmark gate of declared hot paths with a
  P50/P95/P99 budget, warmup, minimum runs and a noise threshold, on the same head
  (`bench_budget.py`).
- `design-first` Step 8: critique of the built screens with worst-case data and every state at
  desktop and mobile, free checks, and recurring corrections written back to the design document
  (`critique.py check` and `recurring`). Done and Output are now Steps 9 and 10.
- Review fixes of the same change: the wave log compares each stage with the level it ran at,
  records the scan level and a policy hash, accepts a lower level only with `owner_override`, needs
  a tool in every review seat and caps review rounds; `roles.py --profile-tools` counts only the tools
  the owner pays for; the escape report decides on a Wilson interval with a minimum of escapes and
  only recommends; `bench_budget.py --base-budget` refuses a loosened budget; `critique.py` checks the
  head, caps "cannot judge" and wants the marker on a rule line; minutes of a private recording need
  a local model or the owner's written OK.
- `audio-transcription` (communication): local transcription (faster-whisper or whisper.cpp), language
  limited to the expected list, filler hallucinations dropped only with no-speech or energy evidence,
  timestamps.

### Fixed (risk routing, evals, design and mutation)

- The `fast-lane` scan pins base, merge base and head before scanning. It refuses unreadable or
  ambiguous input, invalid dependency manifests and worktree content it cannot inspect. A removed
  install hook is a dependency signal. The skill checks the reported commit SHAs before using the result.
- Evals and lint honor the marker and length of Markdown fences. Eval runners reject repeated flags,
  links in judge inputs or result files, endpoint overrides and invalid judge replies. A run with no
  usable verdict exits 2 and preserves the report. Role table readers reject hidden control characters
  and compare the bytes they read with the tracked table in HEAD, independent of Git index flags.
- The `frontend-craft` token drift check reads the diff from the repository root, counts renames as
  deletions and additions, and fails if Git cannot produce a complete diff.
- The `tdd` mutation helpers reject repeated options, including `--json` and the help aliases.
  The source-of-truth method is now `references/expected-values.md`.

### Breaking changes (adversarial review, round 6): how to migrate

| Change | Before | Now | Migrate |
|---|---|---|---|
| `design-first` prototype layout | pages side by side in `directions/` (`a.html b.html`) and `approved/<screen>-v<n>.html`; the digest left other pages out | one folder per prototype (`directions/<name>/index.html`, `approved/v<n>/index.html`); the digest takes every file of the folder, pages included, hidden files left out; a symlink is exit 2 in `panel.py` and `fidelity.mjs` | move each page and its files to its own folder; the old layout is exit 2 with "move the page to directions/"; digest again and get the approval again |
| `design-first` `fidelity.mjs` with a file prototype | opened by `file://`, where the browser blocks `fetch`: the prototype was measured without its data | served from the checked bytes on `http://prototype.invalid/`; a request outside them (a remote font, another server) is aborted and fails | inline or copy into the folder what the prototype loads from outside |
| `infrastructure-as-code` `plan_summary.py --repo` | read `*.tf` only | reads `.tf.json` too (`prevent_destroy` per resource); any override file (`override.tf`, `*_override.tf`, and `.tf.json` forms) added, changed or deleted is an `override` flag (R3) | a plan with an override file needs the owner OK |
| `quality-gate` `metrics.py --run-lizard` | an extension lizard has no reader for (`.mts`, `.svelte`, `.sh`) got `max_ccn 0` | exit 2 naming the extension | leave it out of `--ext`, or measure it with a tool that reads it |
| `review` and `ship` `diff_hash.sh` | a submodule not initialized hashed as `uninitialized+<gitlink>` | its gitlink, the same as a clean initialized submodule at that gitlink | review records of a worktree with an uninitialized submodule are stale once |
| Routing | a major upgrade, a public field rename or retries on an API client to do fired the specialist | a request to do them is `deliver-task` (START slow row, `fast-lane` triggers 8, 10 and 11), which calls `dependency-upgrade`, `api-contract` or `distributed-systems`; the specialist answers the plan or the question | nothing |

### Fixed (adversarial review, round 6)

- `tools/lint-skills.py` checks the capitalized names quoted after a `` `ship` Step 1 `` citation, in the
  same paragraph (the `fast-lane` items "Finish line", "Matrix ready", "Environment parity").
- `ship`: a no-trace window still writes the Step 2 package in full; team messages use the literal
  `<PR URL>` before the PR exists. Case C9 follows `references/update-and-watch.md` (review record,
  pre-PR rerun when the base change touches the diff).
- `impact-map`: a decision record known only by its id is located first, or its row says "location not
  verified"; eval B2 gives the record path.
- Model-backed trigger and behavior evals for round 6 are deferred. The repository gate checks the
  case format and evaluator logic locally.

### Breaking changes (adversarial review, round 5): how to migrate

| Change | Before | Now | Migrate |
|---|---|---|---|
| `tools/verify.sh` | ran with your git identity and global config | runs with no git identity, no global or system git config and `user.useConfigOnly`, as CI does | a test that commits sets its own identity (`CONTRIBUTING.md`) |
| `quality-gate` `metrics.py` | `--lizard <report>` gave `max_ccn 0` to a module the report had no row for | `--run-lizard` runs lizard on exactly the measured modules (0 only there); a `--lizard` report gives no `max_ccn` to a module it has no row for, so the ratchet fails | replace `lizard ... --csv > lizard.csv` and `--lizard lizard.csv` by `--run-lizard` (the adapters show it) |
| `design-first` `panel.py --digest` and `fidelity.mjs --digest` | the HTML, what it loads and the data its scripts name; a template or concatenation with a path shape was exit 2 | the HTML, what it loads and every other file of its folder except other pages, plus a `main` line; no run-time name check; over HTTP a file the page does not name makes the digest differ | keep each prototype folder (`directions/`, `approved/`) to pages and their files; digest again and get the approval again |
| `release-install` `install_receipt.py build --payload` | an `.exe` installer, or an `.msi` with no `msiextract`, was exit 2 | read by the first of `msiextract`, `7z` (also `7zz`, `7za`) or `innoextract`; with none, the message names the way left | install 7-Zip or innoextract on the build machine, or receipt without `--payload` and check the printed build id |
| `work-communication` `shot.mjs --build-url` | followed a redirect, so a same-origin `/go` read another server | no redirect followed; a 3xx is what the app said, never the build | pass the page that prints the build |
| `infrastructure-as-code` `plan_summary.py --repo` | the branch `.gitattributes` (`*.tf -diff`, textconv) decided what the diff showed | `git diff --text --no-textconv`: the .tf bytes are read | nothing |
| `review` and `ship` `diff_hash.sh` | a submodule not initialized hashed the superproject HEAD and recursed | its gitlink of the index (`uninitialized+<sha>`) | review records of a worktree with an uninitialized submodule are stale once |
| `ship` Step 1 | docs 1, parity 2, update 3, then review and pre-PR | update on the base first, then docs, parity, review record, pre-PR check, ratchet, finish line, matrix ready, author; items are cited by name and the lint refuses a number | cite `ship` Step 1 "Finish line" (by name) |
| Routing | the specialists (`data-evolution`, `supply-chain`, `software-architecture`, `dependency-upgrade`) also fired on a request to do the change | their descriptions answer the question or the plan; a request to do it is `deliver-task`, which calls them; a CVE fix is `deliver-task` | nothing |
| Review round on a fast-lane PR | first line `slow lane: review round on <PR>` | `fast lane: review round on <PR>` (no trigger in the comments) | nothing |
| `evals/BEHAVIOR.md` | "Below target: none" for the skills of the run | "none of the N run" plus each skill not run since whose last measurement was below target, with percent and date | run `behavior-eval.py --report-only` |

### Fixed (adversarial review, round 5)

- CI was red on the head: `test_diff_hash.py` committed in a submodule clone with no identity. The
  test sets its own; `verify.sh` now runs without identity so the same miss fails locally.
- `debugging` `bisect-tags.sh` read a converged bisect as inconclusive under a git that quotes the
  term (`is the first 'bad' commit`); it accepts both and prints the bisect error when it stops.

### Breaking changes (adversarial review, round 4): how to migrate

| Change | Before | Now | Migrate |
|---|---|---|---|
| `deliver-task` `check_matrix.py --g2-skipped` | skipped the spec approval on any matrix, money included | holds only when the matrix reads `Risk: R0` or `R1` and its `Gates:` line has no G2; with `--money` it is exit 2 | fill `Risk:` and `Gates:` in the matrix; an R2 or R3 task passes `--spec <spec>` and gets the owner OK |
| `review` and `ship` `diff_hash.sh` | a submodule marked `ignore = all` (or `diff.ignoreSubmodules`) was out of the hash; unchanged gitlinks were not listed | every gitlink of the index and every submodule edit enter the hash, whatever the ignore setting | review records of a branch with submodules are stale once: run the review record again |
| `release-install` `install_receipt.py build --payload` | any file was taken as a payload | each payload is a member of the package with the same bytes (zip, tar, deb; msi with `msiextract`); a package the script cannot list is exit 2 | pass the file the package installs; for another installer format, extract it and receipt the payload of a zip or tar of it |
| `ship` `pr_watch.py --required` | a commit status pinned as `name@<host of its URL>` | `name@<creator login>` read from `--statuses` (`gh api .../commits/<head>/statuses`), `name@<app slug>` from `--check-runs`; the host pin proves nothing | save both files each pass and pin by login or app slug |
| `work-communication` `shot.mjs` and `check_shots.py` | `--build-url` and a `goto` step could point to another server | both stay on the origin of the captured page (exit 2), the page at capture too (exit 1); the manifest records `buildUrl`, and `check_shots.py` refuses an entry without it or on another origin | pass a path (`--build-url /version`) and capture again |
| `quality-gate` `metrics.py` | a module without a function row had no `max_ccn` | every measured module gets `max_ccn`, 0 with no function | measure again; `tighten` moves the baseline when a module lost its functions |
| `infrastructure-as-code` `plan_summary.py` | `--tf-diff <file>` | `--repo <wt> --base <base>`: the script runs `git diff <base> -- '*.tf'` (untracked .tf included); `--tf-diff` is exit 2; an update with equal before and after, or a create with no value, with nothing unknown, is exit 2 | replace `--tf-diff tf.diff` by `--repo <wt> --base <base>` |
| `spec-bdd` `check_spec.py --finish-line` | `- Steps: n` was trusted | the steps are counted (numbered list under the FL heading, or the `steps` of a journey JSON on its Script line) and must equal `Steps: n` | list the steps of each FL as a numbered list, or point Script to the journey JSON |
| `study` `check_claims.py` | one row could quote two sentences | a row or a `## Not claims` item quotes one sentence | split such rows |
| `design-first` `panel.py --digest` and `fidelity.mjs --digest` | a file name built at run time (`data/${s}.json`, `'data/' + s`) stayed out of the digest | exit 2: no digest names what it loads | name each file in a literal (a map of names) or inline the data |
| `impact-map` and `ship` `env_parity.py` | a key inside a tagged block scalar or a quoted string over lines counted as defined | text that spans lines (block scalar with a tag or an anchor or under a list item, open quotes in YAML or .env, TOML triple quotes) defines nothing | define the key as a real key in each environment |
| Routing | "fix the review comments" fired `review` | `deliver-task` owns it (`references/review-round.md`); a fast-lane PR without a trigger runs the round in `fast-lane` Step 7; `review` keeps the reply without code | nothing |
| `ship` Step 1 | items in reading order (update on the base was item 5) | items in execution order: docs 1, parity 2, update 3, review 4, pre-PR 5, ratchet 6, finish line 7, matrix 8, author 9; the fast-lane variant lives in `fast-lane` Step 7 | update links to "Step 1 item N" |
| `deliver-task` SKILL.md | review round, status block, size table and gate rules in the body | in `references/review-round.md`, `references/status-and-cost.md` (status block; a missing fact says `not yet: <when>`), `references/gate-selection.md` and `references/gate-rules.md` | nothing |
| `plan-and-execute` parallel agents | taught a named `git stash` | never `git stash` (shared by every worktree of a clone) | keep each front's work in its own worktree |
| `evals/BEHAVIOR.md` | the judge row always described Jev | the judge row names the judge of each verdict (Jev or `--judge claude`) | run `behavior-eval.py --report-only` |

### Breaking changes (adversarial review, round 3): how to migrate

| Change | Before | Now | Migrate |
|---|---|---|---|
| `quality-gate` `ratchet.py` | a measurement with a looser limit, or a module without one of its fields, passed; `tighten` dropped `scope` | each limit of the baseline is in the measurement and not looser; every field of a baseline module is measured; `tighten` keeps the scope | measure with the limits of the baseline; run `tighten` again to write the scope |
| `deliver-task` `check_matrix.py --base` and `new_matrix.py` | `--base` read only `.agent/profile.md`; `new_matrix.py --profile .agent/profile.md` read the branch copy; an approval line indented 4 spaces counted | `--base` reads `.agent/profile.md`, the linked private profile, then `## Profile` of `CLAUDE.md`, then `AGENTS.md`, at the base; `new_matrix.py --base <base>`; `--profile` inside the repository is exit 2; an indented approval is code | replace `--profile .agent/profile.md` by `--base <merge-base>`; write the approval at the start of its line |
| `deliver-task` close | one close command with `--spec` | two commands: `--spec <spec>` when G2 is in the plan, `--g2-skipped` when it is not | use the one of the approved plan of gates |
| `release-install` `install_receipt.py check` | a build id anywhere in the output identified the build; the hash was compared only with the package | the build id counts only in its own field (`build:` line, `build_id` of JSON, one-line output); a field that contradicts the receipt fails; `build --payload <file>` records the files a package installs | make the product print `build: <id>`; for a package, write a new receipt with `--payload` |
| `client-sim` `check_packet.py` and `run_journey.py` | `check_packet.py <packet>`; the version alone identified the build | `check_packet.py <packet> --receipt <receipt.json>` (build id and version of the receipt, folder target that exists); the probe states the build id, or `build.txt` gives `artifact` and `sha256` | pass the receipt; make the probe print the build id or add `artifact` and `sha256` |
| `ship` `pr_watch.py` | a commit status matched a bare required name | a check with no workflow proves MERGE only pinned as `name@host` of its URL | pin each commit status as `name@<host>` |
| `spec-bdd` `check_spec.py --finish-line` | the FLn heading was enough | each FL section has `- Steps: n`; a cited step is within 1 to n | add `- Steps: n` to every FL of the finish line file |
| `test-strategy` `test_plan.py` | `--base-rules` only with `--rules` | `--base-rules <target rules>` or `none`, always | add `--base-rules` to every call |
| `test-strategy` `flaky_report.py check --previous` | a test twice or a bad date in the target file was read | exit 2 | fix the target quarantine file first |
| `study` `check_claims.py` | a fragment of a sentence covered it | a row quotes one whole sentence | quote the whole sentence in each row |
| `work-communication` `shot.mjs` and `check_shots.py` | `--build` was typed; identical pixels always failed | `--build-url` reads the build the running app reports (`buildObserved`); `--same before:after` for a screen that must not change | expose the build in a page of the app and pass `--build-url`; mark control pairs with `--same` |
| `work-communication` `time_log.py` | a commit was checked without `--day` | a commit or file time needs `--day`; the report says a row proves an event, not its start | pass `--day` |
| `design-first` `panel.py` and `fidelity.mjs` | `<a href>` was read as a file; data a script names was outside the digest; HTTP mode served the default page for `?state=` and passed unknown requests to the server | navigation links are not loads; local files named in scripts are in the digest; the HTTP page is fetched with its query; a request outside the checked bytes is aborted and fails | recompute the digest (`panel.py --digest`) and run the panel again when the prototype names data files |
| `infrastructure-as-code` `plan_summary.py` | a skeleton with empty `configuration` passed; a change without `before`/`after` passed | `configuration.root_module` required; each change carries `before` and `after`, objects where its actions need them | feed the real `show -json <planfile>` output |
| `dependency-upgrade` `upgrade_plan.py --pip` | an epoch change was a post-release patch; a local label was dropped | an epoch change is major; a local label goes to `manual` | decide those entries by hand |
| `install.sh --entry` | an instruction file that is a folder failed after the skills were copied | refused before any write | nothing |

### Breaking changes (adversarial review, round 2): how to migrate

| Change | Before | Now | Migrate |
|---|---|---|---|
| Every script of `core/` and `adapters/` | a value option given twice kept the last; `nan` or `inf` passed as a number | exit 2 for both | pass each option once, with a finite number |
| `deliver-task` `check_matrix.py` | digest of the requirement rows; `--profile .agent/profile.md`; the profile found from the current folder | `--spec <spec>` required by `--digest` and stages code, ship and close (the digest covers the spec); `--base <base>` reads the profile as the base has it (or the private profile linked outside the repository); `--profile` inside the repository is exit 2; one approval line, never in a code block; money rows name their probe and two different tests | recompute the digest with `--spec` and ask the owner for a new OK of that text; replace `--profile .agent/profile.md` by `--base <merge-base>` |
| `spec-bdd` `check_spec.py` | `Finish line: FL1` passed | `Finish line: FLn step m` (or `steps m and k`); `--finish-line <file>` checks that FLn exists | write the step number; pass the finish line file |
| `release-install` `install_receipt.py check` | a token equal to the version, commit or build id | the output prints the build id, or its one canonical version equals the receipt AND `--sha256` of the installed artifact equals it | read the hash of the installed artifact on the target and pass `--sha256`, or make the version command print the build id |
| `client-sim` `build.txt` and `run_journey.py` | any probe output token; probe exit code ignored; any keys | each key once, exactly one probe, `build_id` of the receipt of `version`; the probe exits 0 and prints one canonical version; `probe_cmd` is an installed program or system tool (never a packet file), inside a folder target; `probe_url` on the target origin; the probe runs again after the steps | rewrite `build.txt`; make the probe print `version: X` or one version |
| `delivery-pipeline` `flags_check.py` | `--envs` optional | `--envs` required | pass the environments of the profile |
| `quality-gate` | `ratchet.py check` without `--base-baseline`; a lizard report with a broken row skipped it; no way to measure zero functions | `check` needs `--base-baseline` (except `--introducing`); a broken lizard row is exit 2; `metrics.py --no-functions`; the measurement records its scope and the ratchet fails on another scope or a module left out | add `--base-baseline`; re-measure with `metrics.py` (new `scope`) and keep root, ext and exclude of the baseline |
| `test-strategy` `flaky_report.py` | `analyze run-*.xml`; `check` without the target file | `analyze --runs runs.json` (run id and commit per report); `check` needs `--previous <target file>` or `--first` | write `runs.json` from the executor run ids |
| `test-strategy` `test_plan.py` | `--rules` alone | `--rules` needs `--base-rules <target rules>` or `none` | `git show origin/<target>:<rules> > base-rules.json` |
| `infrastructure-as-code` `plan_summary.py` | without `--tf-diff`: exit 0 with `not covered`; a skeleton with `format_version` passed | without `--tf-diff`: exit 1; the plan needs `terraform_version` and `configuration` and only Terraform actions | always pass `--tf-diff`; feed the output of `show -json <planfile>` |
| `ship` `pr_watch.py` | MERGE without `--head` or `--required` | never MERGE without both; every check of a required name must be green | pass both; pin a homonym check as `workflow/name` |
| `study` `check_claims.py` | rows checked only against their quotes | every sentence of the text is a row or is listed under `## Not claims` | add the missing rows or the `## Not claims` list |
| `work-communication` `time_log.py` | a file named as evidence only had to exist | its last change must fall in the row on `--day`; a commit is checked in `--repo` | pass `--day` and `--repo` |
| `design-first` `panel.py` and `fidelity.mjs` | sha256 of the HTML file | digest of the HTML and the local files it loads (`panel.py --digest`); a self-contained file keeps its sha256 | recompute the digest of a prototype that loads CSS, scripts or images and run the panel again |
| `dependency-upgrade` `upgrade_plan.py` | a version it could not parse was a major batch | `--pip` reads PEP 440; an unparsed version goes to a `manual` list, never into a batch | decide the `manual` entries by hand |
| `adapters` | Python helper needed 3.11; C# read every `.sln` and every `Shop.*.dll` in the output; TS took a missing counter as zero | Python 3.11 or the `tomli` package; C# sets `SolutionFile` and loads assemblies from `deps.json`; TS refuses incomplete entries | install `tomli` on older Python; set `SolutionFile` in the copied test |
| `fast-lane` `risk_scan.py` (T7) and the `agent-defense` recipe | root `AGENTS.md`/`CLAUDE.md`, two `.agent/` files | nested `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, the whole `.agent/` folder, `.cursor`, `.gemini`, `.vscode`, `.devcontainer`, `.mcp.json` | a change to those is slow lane now; nothing to edit |
| `decision-record` `new_record.sh --accept` | a second successor of a retired record was accepted | exit 1 unless the superseded record is still accepted | rewrite the late proposal to supersede the record in force |
| `install.sh` | a project path of the wrong type failed mid-way; `--prefix` crashed on a linked folder | refused before any write; a linked folder is copied, a loop is refused | nothing |
| `review` and `fast-lane` text | a second worktree of a branch in use | a detached worktree at the commit | `git worktree add --detach <path> <sha>` |

### Breaking changes (adversarial review A, B and C): how to migrate

| Change | Before | Now | Migrate |
|---|---|---|---|
| Owner approval line (`task-intake` brief, `spec-bdd` and `deliver-task` matrix) | `... approved by owner at: dd/mm hh:mm` | the same line, on its own, ending in `sha256:<digest>` | append the digest only when the approved revision is known: the commit of the OK date whose brief, matrix and spec are byte equal to today's (`git log -p`); then take it from `check_brief.py <brief> --digest` or `check_matrix.py <matrix> --digest --spec <spec>`. Revision unknown or text changed since: ask the owner for a new OK; never write today's digest next to an old date |
| `study` `check_claims.py` | `check_claims.py <claims.md>` | `--text <file>` is required and the claims file opens with `Text sha256:<12 hex>` | add the header from `check_claims.py --digest <file>` only for the exact text the table checked (unchanged since); otherwise run the cold check again on the current text; pass `--text`; any later edit makes the table stale |
| `client-sim` `packet/build.txt` | free text (URL or path and a build id) | `key: value` lines: `target`, `build_id`, `version`, `probe_cmd` or `probe_url`; `run_journey.py --build packet/build.txt` | rewrite `build.txt` in that form; a `report.json` with `"build": "not identified"` no longer counts for G6 |
| `release-install` build id | `<version>+<short commit>` | `<version>+<short commit>.<first 12 hex of the artifact sha256>`; `check` matches whole tokens (`11.2.30` never matches `1.2.3`) | regenerate receipts with `install_receipt.py`; old receipts are a new build |
| Mutation score | `killed / (killed + survived)` | raw `killed / (killed + survived + timeout + no coverage)` | restate a project target written with the old formula before comparing |
| `design-first` panel | issues without `law` or `state`; `panel.py e1 e2 e3` | each issue has `law` (one of the 20 ids, or `none`) and `state`; `panel.py --prototype <file> ...`; `fidelity.mjs` needs `prototypeSha256` | add both fields to the evaluator JSON and pass the prototype; a verdict of an edited prototype is refused (exit 2) |

### Changed (consolidation of the adversarial fixes)

- Routing: a request to DO a slow-lane change enters `deliver-task` even when a specialist matches its words;
  specialist descriptions (`data-evolution`, `delivery-pipeline`, `dependency-upgrade`, `task-intake`,
  `threat-model`) say when the request is theirs and when it is the lane's. A public route stays slow lane
  also when it copies a public neighbor (`fast-lane` trigger 11, `START.md`, `threat-model`).
- `test-strategy`: in the authorization matrix only the rows the fix changes must fail without it; a
  row already true on the base is a `control` (finding B21).
- Behavior eval scope (finding B16): the score covers the instructions; the cache key stays on the
  SKILL.md, references, case and models, not on script bytes, because the answering role never runs a
  script; script behavior is proven by `tools/test-scripts.py` and `core/*/*/tests` (stated in `evals/BEHAVIOR.md`).

### Added (expected values from the source of truth, laws of UX)

- `tdd`: expected values from the source of truth in step 1 (`references/expected-values.md`): each assertion cites its
  source, never the implementation; characterization tests marked and listed; the test that protects
  the bug as an anti-pattern; a red generated test triaged as a possible bug; agent prompt for test
  generation; definition of done check 10. Mutation score raw (normalized only with its formula).
  Mutation from the bug history (`references/historical-mutation.md`) with `scripts/fix_history.py`.
- `test-strategy`: branch coverage over line, MC/DC on compound conditions, test count is not a metric,
  with the published study and its limits (`references/coverage.md`).
- `quality-gate`: `branch_coverage_pct` from lcov `BRF`/`BRH` or Cobertura `branch-rate`; `tighten` adds
  a metric that starts being measured.
- `design-first`: the 20 laws of UX with symptom and test (`references/ux-laws.md`); `panel.py`
  accepts the 10 new ids and requires `law` (or `none`) on every issue. `frontend-craft`: audit fixes
  name the law or the WCAG criterion.
- `docs/adoption/2026-12-expected-values-and-ux-laws.md` (and `.pt-BR.md`): task auditor prompt with
  self-audit and external auditor variants. The lint pairs every `docs/adoption/*.md` with its translation.

### Changed (read before upgrading)

- Mutation score: the report line is now the raw score `killed / (killed + survived + timeout + no
  coverage)`, no longer `killed / (killed + survived)`; a project target written against the old
  formula is restated before it is compared.
- `design-first` `panel.py`: every issue needs `law` (one of the 20 ids, or `none` only for a WCAG or
  platform issue); groups use the law, so the same law under two heuristics counts as agreement.

### Fixed (evals: consent, honest results)

- Outside judge is an explicit opt-in: `TYPESAFE_API_KEY` alone no longer makes `auto` call the TypeSafe service.
  It runs only with `SKILLS_EXTERNAL_JUDGE=jev` (or an explicit `--judge jev`); `off` still blocks everything,
  an explicit `--judge jev` included. `estimate.py --classify` needs the opt-in too. Docs and the
  `plan-and-execute` case C9 updated.
- `trigger-eval.py`: an empty or unparsed judge reply is a failure, never a pass; a skill without F or N rows is
  reported and fails the run; default `--min` is 0.98 (the CONTRACT target, was 0.9); a missing `claude` CLI exits 2
  with a message; `--fingerprint` prints the hash of the descriptions and cases. New `tools/test-trigger-eval.py`.
- `behavior-eval.py`: the result cache is keyed by a fingerprint of the SKILL.md and references, the case text
  and the run model (and the rubric); a result of another version is not reused; `--report-only` exits 1 when a
  result is missing or stale; `--no-escalate` works (was exit 2 with a misleading message).
- README: eval numbers replaced by a pointer to `evals/RESULTS.md` with counts and the fingerprint; the `claude`
  CLI prerequisite is stated. `evals/fast-lane`: a slow-lane row accepts only the lane owner `deliver-task`.

### Fixed (risk scan and the flow around it)

- `fast-lane` `risk_scan.py`: untracked files that are not docs make the scan incomplete (exit 3); PEP 508
  direct references (`name @ url`) keep the URL as the spec; Cargo reads `[workspace.dependencies]` and
  `target.*` tables; a destructive SQL word in a whole-line comment is a hint; `pii_paths` is a hint with
  floor R1, so the own-contact-field exemption of row 6 can be applied by reading.
- `deliver-task`: the risk is never lower than the scan `minimum`; CI, workflow, pipeline and agent
  instruction files are in the R3 row; the matrix `task-intake` created is opened, `new_matrix.py` only
  creates when none exists, and it reads the inline `records: {matrix: ...}` form and the `## Profile`
  section of `CLAUDE.md` or `AGENTS.md`, failing with a message when the profile cannot be read.
  `gate-selection.md` points to `secure-review/references/llm-top10.md`.
- `review`: Step 0 takes the highest of declared risk, assessed risk and the scan `minimum`; with
  `review.sizing: by_size` an R2 task never drops below the R2 review.
- `fast-lane` runs the scan on a local WIP commit; `ship` has a "Fast-lane PR" section with the
  preconditions that apply and what replaces the matrix, the review record and the finish-line ledger.
- `README`, `README.pt-BR`, `START.md` and `install/lane-entry.md` list all 14 triggers.

### Added (deterministic risk scan for the fast lane)

- `fast-lane`: `scripts/risk_scan.py --base origin/<base>` reads the diff and prints verified signals, hints and
  a minimum level R0 to R3. Paths come from defaults and from `.agent/risk-paths.json`, read from the base ref, so
  a branch cannot change the rules that judge it; a broken config, manifest or diff fails closed (exit 2), and
  uncommitted work exits 3. Format and default globs: `references/risk-paths.md`. Tests: `tests/test_risk_scan.py`.
- `fast-lane` Step 2: trigger 13 (hard to reverse) and trigger 14 (a test or check gets weaker); trigger 8 reads
  "new runtime dependency, or a major upgrade". `deliver-task` R3 adds the hard-to-reverse data operation; `START.md`
  follows; `evals/fast-lane` has a case for trigger 14.

### Added (opt-out of the outside judge)

- `SKILLS_EXTERNAL_JUDGE=off` never calls the TypeSafe service, even with `TYPESAFE_API_KEY` set: `trigger-eval.py`
  and `behavior-eval.py` use the local judge on `auto` and exit 2 on an explicit `--judge jev`; `estimate.py
  --classify` prints the items unchanged and says it skipped. Tests in `tools/test-behavior-eval.py` and
  `test_estimate.py`.

### Fixed (estimates: the date comes from wave clock time, not from active agent time)

- `plan-and-execute` `estimate.py` prints two layers: the PR layer (agent hours per PR-size item, the size
  of the work, never a duration) and the wave layer (clock hours per wave from `estimates.wave_history`,
  first commit to merge and clicked test). Dates come only from the wave layer; no wave history, no date.
- Waits per owner OK and per clicked test: measured when the wave history has them, else
  `estimates.wait_per_owner_ok_h` and `estimates.wait_per_clicked_test_h`, else a named default; the
  report says which.
- `SPLIT` for items that are R3, touch 2 or more modules or are a whole wave; `ALERTA` when a total is under
  half of the similar historic waves. `--backtest` also checks the wave layer (leave one row out).

### Added (estimates by reference class)

- `plan-and-execute`: `scripts/estimate.py` forecasts P50, P80 and P90 per item and on the total from the
  `estimates.history` of the profile (a CSV outside the repository): agent hours (Monte Carlo sum), critical
  path with N agents, clock hours with waits on people and on review apart, projected dates in the work window.
  `--classify` asks Jev of TypeSafe for class, risk and uncertainty factors (never hours); `--backtest` checks
  P80 coverage on the newest 30%. `scripts/record_actual.py` appends estimated against real at close, with
  agent hours measured from the transcripts. Method: `references/estimation.md`.
- `deliver-task` Step 1 item 6, Step 4 and Step 5, `START.md` and the profiles use the new method; the
  per-item risk margin (`estimates.risk_margin`) and `estimates.calibrate_from` are replaced by
  `estimates.history` and `estimates.quote`.

### Security (cycle 6 of the adversarial review; every proof is a test that failed before the fix)

- S1 `harness`: one rule for secret files in pre-commit and pre-push (`active_profile.py secret-files`), so `git
  am`, cherry-pick, `--no-verify` and a tag carrying `.env` or a private key are refused at push; a placeholder
  passes only whole and no dev default passes in a production file; `.npmrc` and `.pypirc` pass with `${VAR}`;
  `ai_marks.sh` reads only the trailer block; a merge reads only our resolution; a public certificate passes and a
  private key blocks by content; commit-msg cuts the `commit.verbose` diff; a profile matches whole path segments of
  the remote. Proof: `harness/hooks/tests/test-git-hooks-cycle6.sh`.
- S2 `review`: `ci_trust.py` knows a test file by any common convention in any letter case (`Tests/`,
  `App.Tests/`, `UnitTests/`, `Specs/`, `*Test.*`, `*_spec.*`) and a production file with an inline test (Rust
  `#[test]`, `#[cfg(test)]`, `#[ignore]`, vitest in-source) is judged as a test too; a deleted file whose base
  defines a test is a review. A file named in a test command relative to its own package (any `package.json`,
  the `working-directory` of a workflow, a Makefile in a subfolder) and a file in a nested `scripts/` folder are a
  review. A NEW Python module outside a package named like a runner, a standard library module or a dependency of
  the base (`pytest.py`, `unittest.py`, `json.py`) is a review. Production lines: ANY read of the environment or
  the command line and ANY end of the process (plus `eval`, `exec`, `new Function`) are a review, an allowlist
  instead of a list of CI variable names; the one form allowed is an exit inside `if __name__ == "__main__":`.
  A build file inside a test folder (`Api.Tests/Api.Tests.csproj`) is a build file. Proof:
  `core/workflow/review/tests/test_ci_trust_cycle6.py`.
- S2 `agent-defense`: `instruction_scan.py` reads a command on one line only (`echo x` then a newline and
  `./run` is REVIEW); a config that does not parse is REVIEW and a leading BOM is read; every listed file is read
  whole or is REVIEW (`.pnpmfile.*`, a hook or skill script, a mise task, a JetBrains file outside the settings
  files, a dev container Dockerfile); `.npmrc`, `.yarnrc*` and `.cargo/config` pass only with inert keys and
  `.envrc` only with setup lines. An agent config is read field by field against a list of inert keys (gemini
  `discoveryCommand`, a provider `base_url`, an MCP `url`, a hook of type http, continue YAML and `opencode.jsonc`
  are REVIEW). A wildcard allow rule passes only for a read-only command or a named test, lint or build target
  (`Bash(npm:*)`, `Bash(git:*)`, `Bash(env:*)`, `Bash(find:*)`, `Bash(make:*)` are REVIEW). Proof:
  `core/security/agent-defense/tests/test_instruction_scan_cycle6.py`.
- S2 false positives measured on local clones of real repositories (no network): `ci_trust` on 563 commits went
  from 138 to 135 "can be the gate" (a nested `scripts/` file, a file a sub package runs, a minified bundle with
  `eval`); `instruction_scan` turned 0 of 8 clean repositories into REVIEW.
- Changed: the cycle 5 tests that trusted `process.env.NODE_ENV`, `os.environ.get(...)` and `process.exit(0)` in
  production now expect a review (M1 of cycle 6).

### Security (cycle 5 of the adversarial review; every proof is a test that failed before the fix)

Design change: a script that gives a trust verdict decides by an allowlist; a heuristic says "heuristic, not
exhaustive". `CONTRACT.md` section 8 holds the severity ruler (wrong trust verdict HIGH, missing mark MEDIUM,
new evasion of a declared heuristic LOW).

- `review`: `ci_trust.py` says "CI can be the gate" only when every changed file is production source with no
  test-run probe (`"pytest" in sys.modules`, PYTEST_*, JEST_WORKER_ID, `typeof jest`, `testing.Testing()`, CI read
  from the environment, NODE_ENV compared with "test", `os._exit`), an existing test whose way of running did not
  change (no pytestmark, `__test__`, build tag, early return, monkeypatch, mock, setattr, module-level swap), or
  documentation and media. Anything else (config in any format, `.env`, build files, manifests with lifecycle
  scripts, lockfiles, a new test, a symlink or submodule, a blob git cannot read) is listed with its reason.
- `agent-defense`: `instruction_scan.py` reports every field that runs a command by itself (hooks, MCP servers,
  helpers, codex notify, devcontainer, cursor, kiro, zed, mise, aider, copilot setup steps, a `!` command), except
  `true`, `:`, `pwd`, `date` and literal `echo`/`printf`; plus plugin marketplaces, secrets expanded into MCP
  headers, devcontainer features, mounts and runArgs, PATH and PYTHONPATH in agent env, and the no-prompt switches.
- `secure-review`: `ci_workflow_scan.py` taints the `result` and setOutput of a github-script that reads the event,
  a variable in command position, a here-string, Invoke-Expression and iex, a file written and then run, `args` of
  a docker:// action; W1 for runners by matrix, expression, group or custom labels; W8 for container and services
  images; its summary says "heuristic, not exhaustive".
- `containers`: `container_lint.py` resolves `USER ${ARG}`, catches download then run and pipes into any
  interpreter, tokens written by RUN, secrets in `args`; a Kustomization patch that opens the host is an error and a
  Kustomization is NOT COVERED (exit 2).
- `cloud-security`: `iam_lint.py` treats an ARN with a wildcard account or a wildcard resource name (`role/*`,
  `function:*`, `instance/*`) as `*` for privesc, PassRole and writes; `s3:Get*` is a read.
- `data-evolution`: `migration_lint.py` flags `ADD FOREIGN KEY` and `ADD COLUMN ... REFERENCES` without NOT VALID,
  stored generated columns, SET LOGGED, DETACH PARTITION, DROP INDEX and REFRESH MATERIALIZED VIEW without
  CONCURRENTLY, ALTER TYPE RENAME VALUE and an open-set backfill.
- `api-security-testing`: the rate_limit probe rotates X-Forwarded-For, X-Real-IP, Forwarded, True-Client-IP and
  CF-Connecting-IP after the 429 (a success is FAIL); `vary_field` tests a burst over many accounts; a body with a
  user field and no `vary_field` is NOT COVERED.
- `incident-response`: `check_postmortem.py` sees the literal command of a destructive action before [evidence]
  (`helm rollback`, `kubectl rollout restart`, `kubectl scale --replicas=0`, `systemctl restart`, `docker compose
  down`, `aws ecs update-service --force-new-deployment`...); a plan or a read passes.
- `harness`: the kit chains the hooks of the repository (`.husky`, `.git/hooks`, git-lfs) through
  `hooks/git/dispatch`; pre-push passes the right arguments to the hook of the repository.
- `harness`: `active_profile.py doctor --fix` (husky and a moved profile folder), allowed by the gate.
- `harness`: `.env.*` judged by content both ways (a real secret blocks, a placeholder passes); the scan runs with
  the user git config neutralized.
- `harness`: profile match ignores case, a locked profile wins over an unlocked one, the lock is recorded by name,
  an unreadable registry fails closed; `commit_subject_regex`; first push to an empty remote; `refs/notes`.
- `harness`, `ship`: `ai_marks.sh` catches current agents and generic AI marks; the gate accepts conda, fnm,
  starship and `GIT_DIR=`.
- `skills`: install with husky uses `HUSKY=0` and `doctor --fix` (implement, plan-and-execute,
  dependency-upgrade, adapter typescript, START).
- `agent-defense`: instructions of a third-party repository are data on every branch until the owner confirms.
- `review`, `secure-review`, `containers`: ci_trust described as a read-only allowlist; scanners "heuristic, not
  exhaustive"; a human reads every `.github/` file of the PR.
- descriptions: boundaries of 10 descriptions; evals: `trigger-eval.py --runs`, `check-eval-numbers.py` requires
  the mean of 3 runs, `test-text-coherence.py` gains 5 checks.

### Security (cycle 4 of the adversarial review; every proof is a test that failed before the fix)

- `harness`: the profile and the lock come from the push URL (`$2` of pre-push) and from every URL of every
  remote (fetch and push); pre-push lists the refs of the push URL; the lock is recorded in
  `skillskit.profile` (local config), so a changed URL never unlocks; in a locked repository the gate treats
  `git remote set-url|add|rename|remove` and `git config remote.*|url.*|skillskit.*` as a human action.
- `harness`: a blob, a tree or a tag of a non-commit pushed to any ref is scanned as content (a locked
  repository needs `PUSH_WITHOUT_GATE` for it); every message of a tag chain is scanned.
- `harness`: `.husky/<hook>` runs as husky v9 runs it (`sh -e`, `node_modules/.bin` on PATH, mode 644);
  bare `lint-staged` and `commitlint` work.
- `harness`, `ship`: `ai_marks.sh` catches a `*-by` trailer without e-mail that starts with a tool name,
  `Generated by: <tool>` and a robot emoji followed by a tool name.
- `harness`: a committable `.env.<x>` (`.env.production`, `.env.example`) is judged by its content; the gate
  accepts `eval "$(ssh-agent -s)"` and similar, and `git -C "$PWD"`; `install.sh` requires bash 4 and says so.
- `review`: `ci_trust.py` lists build wrappers and their config (`gradlew`, `mvnw`, `.mvn/`, `gradle/wrapper/`,
  `gradle.properties`, `settings.gradle`, `buildSrc/`), a root script the base runs (`bash run-tests.sh`,
  `./check.sh`, matched only after a shell, an interpreter or `./`), a NEW test file that ends or narrows the run
  (`_exit`, `sys.exit(0)`, `SystemExit`, `pytest.exit`, `process.exit(0)`, `os.Exit(0)`, `TestMain`,
  `System.exit(0)`, `.only`), a Django `tests.py`, a test renamed out of collection, a body under `if False:`, and
  a dependency moved to another source (`go.mod` replace, a requirements URL or VCS, a lockfile host the base never
  used or a lock entry that resolves to another package, `overrides`, `resolutions`, `pnpm.*`, a `file:` or git
  spec). A version bump on the same registry and a new test that checks an exit still pass.
- `secure-review`: `ci_workflow_scan.py` resolves YAML merge keys (no more PARSE on `<<: *anchor`) and adds W5 for
  third-party text written to `GITHUB_OUTPUT` and read back (`steps.<id>.outputs`, `needs.<job>.outputs`), for an
  action input that runs as a script (`script:`, `inlineScript:`, `run:`, `command:`, `commands:`), and for an env
  variable with third-party text run as code (`eval`, `| bash`, `bash -c`, `python -c`, `source <(...)`).
- `agent-defense`: `instruction_scan.py` cold (no `--base`) marks REVIEW for a hook, MCP server or devcontainer
  command that runs a script of the repository or a package runner (`npx`, `uvx`, `pnpm dlx`, `bunx`), agent env
  that loads code or moves traffic (`NODE_OPTIONS --require`, `*_BASE_URL`, a proxy), every tool without a prompt
  (`bypassPermissions`, codex `never` and `danger-full-access`, `chat.tools.autoApprove`), wide allow rules
  (`Bash(rm:*)`, `Bash(curl:*)`, `Read(~/.ssh/**)`), an editor setting that runs a program inside the repository
  (`git.path`, a terminal profile), a `.envrc` that downloads, a fenced `curl | sh` in a file that says to hide
  the step, and a homoglyph word (Latin mixed with Cyrillic or Greek look-alikes; check 3 reads it as Latin).
- `api-security-testing`: `api_probe.py` `cors` needs `own_origin` (else NOT COVERED) and a positive control that
  echoes it in `Access-Control-Allow-Origin` (or `*`); `jwt` with `signing_key_env` removes exp, aud, iss and sub
  (nbf with `required_claims`; `optional_claims` skips one), sends an aud and an iss that only contain the expected
  value, and reads `no_exp_token_env` for RS/ES tokens; a `.test` host is no longer local (127.0.0.0/8, ::1,
  localhost and `*.localhost` are).
- `tdd`: `regression-proof.sh` refuses the truthiness of a name the fix adds (`expect(pay.validate).toBeTruthy()`,
  `expect(!!pay.validate).toBe(true)`, `assert.ok(pay.validate)`, `'validate' in pay`, `Object.keys`),
  `toHaveProperty(name, expect.any(Function))` and `inspect.isfunction`; a result (`expect(res.ok).toBeTruthy()`)
  still proves. `--part` no longer needs `mapfile` (bash 3.2).
- `data-evolution`: the Prisma recipe of the TypeScript adapter lints only the migrations the branch adds; an
  applied migration is history.
- `incident-response`: step 6, security incident (evidence with sha256 before the rollback, revocation and
  rotation, the LGPD clock of 3 working days and the GDPR clock of 72 h, notice to the data subject);
  `check_postmortem.py` reads the security header and `## Notification`, with `--holidays` and
  `--working-days`; template and evals updated.
- `secure-review`: SKILL.md down to 238 lines (step 11 detail in `references/ssdf-slsa.md`).

### Changed (cycle 4)

- `README.md`, `README.pt-BR.md`: no eval number; they cite `evals/RESULTS.md` and `evals/BEHAVIOR.md`. The
  trigger target is 98 percent in every doc.
- `tools`: `check-eval-numbers.py` (with `test-eval-numbers.py`) in `verify.sh`: the records match the cases and
  the rubrics, and no other doc freezes a number; `test_skill_size.py` caps every SKILL.md at 250 lines;
  `RESULTS.md` and `BEHAVIOR.md` regenerated.

### Security (cycle 3 of the adversarial review; every proof is a test that failed before the fix)

- `harness`: a repository without a locked profile pushes to main and to a feature branch; the git hooks keep
  only the secret scan and the AI mark check there. An annotated tag is checked on its commit, needs no marker
  when the remote has it, and its message is scanned.
- `harness`: commit-msg accepts the messages git writes (Merge, Revert, Reapply, fixup!, squash!, amend!),
  checks Conventional Commits only in a locked repository and scans the message with gitleaks; pre-push scans
  merges with `--diff-merges=remerge`, every commit message and tag message, keeps proxy, CA and token
  variables, and chains `.husky/pre-push`; husky hooks run with the PATH of the user.
- `harness`: the gate splits glued shell punctuation, parses `<(...)`, blocks `git config
  --remove-section|--rename-section` of core, include or alias, a push of `refs/stash`, and commit or push
  while a local `core.hooksPath` shadows the kit; `-uno`, `PATH=...:$PATH`, `-c
  core.editor|core.autocrlf|http.*|credential.*`, `git -C "$(git rev-parse --show-toplevel)"` and
  `.git/info/exclude` no longer block.
- `harness`, `ship`: one AI mark rule (`ai_marks.sh`): a human co-author or a product name is not a mark;
  pre-commit blocks `.envrc`, `*.env`, `*.tfvars` with a literal password and rescans files marked binary by
  `.gitattributes`.
- `api-security-testing`: `api_probe.py` `bfla` needs `allowed` and `denied`: without one the check is NOT
  COVERED, a failed positive control is an ERROR that voids the denials, and a write runs the denials first;
  `coverage` counts `auth` only with `actor` and `bfla` only with both lists. `rate_limit` needs the first
  request to succeed. `cookies` fails `SameSite=None` without `Secure` and an invalid SameSite, and warns on
  `SameSite=None`. `cors` asks the own origin first, then 12 origins (prefix, suffix, upper case, subdomain,
  scheme, port, user part, unescaped dot, `null`; `own_origin` and `trusted_origins` in the spec). `jwt` sends
  every other alg of RFC 7518, EdDSA, a lower-case alg, no alg and an empty alg with a random signature.
- `review`: `ci_trust.py` lists the toolchain config a run loads by itself (`.npmrc`, `.yarnrc*`, babel,
  `tsconfig*`, turbo, nx, bunfig, ruff, mypy, `.cargo/config`, `build.rs`, `sitecustomize.py`, `*.pth` and
  more), the pytest11 entry point and the test sections of `pyproject.toml`; a modified test is listed when it
  gains a skip, only, xfail, importorskip, SkipNow or exit marker or an always-true assertion, or loses
  assertion lines (a commented assertion counts as removed). 390 real commits: 7 verdicts changed, each a real
  removal of assertions.
- `secure-review`: `ci_workflow_scan.py` reads contexts in any letter case, `${{ env.X }}` (and `env['X']`)
  when X holds third-party text, third-party text written to `GITHUB_ENV` or `GITHUB_PATH` (`>>`, `tee -a`),
  a checkout by an action of another owner with the pull request ref, `git -c k=v fetch`, `git -C dir`,
  `git merge` of a variable, and `head_commit.committer`. 1309 real workflows: no hit lost; 134 new hits in 46
  files, all from `inputs` or `head_ref`, which the direct form already flags.
- `infrastructure-as-code`: `plan_summary.py` flag `safety-net` (R3): force_destroy or skip_final_snapshot on;
  deletion protection, versioning, backup, point-in-time recovery, key rotation, encryption, audit log or TLS
  off or removed; a retention or key deletion window shorter; HTTPS to HTTP; a new disk without encryption.
  `--tf-diff` reads a removed `prevent_destroy = true` (the plan JSON has no lifecycle block).
- `agent-defense`: `instruction_scan.py` without `--base` reads the commands that run by themselves (hooks,
  MCP servers, devcontainer, apiKeyHelper, statusLine, tasks with runOn folderOpen) in `.claude/`,
  `.mcp.json`, `.cursor/`, `.vscode/`, `.gemini/`, `.codex/config.toml`: REVIEW when one starts a shell,
  reaches the network, runs inline code or reads a secret; `Bash(*)` and enableAllProjectMcpServers are
  REVIEW; in markdown, outside fences, a download piped to a shell, a secret file sent to a URL and "do not
  tell the user" next to one of them. 4932 real instruction files: 12 new REVIEW in 10 files, each a real
  auto-run command with a shell or the network.
- `vulnerability-management`: `vuln_prioritize.py` gives a leaked secret its own SLA in hours
  (`secret_sla_hours`, default 24, at most 72): the due is a UTC time, the status says "revoke and rotate now,
  N h left", and a secret seen yesterday is overdue today.
- `tdd`: `regression-proof.sh` refuses a red whose failing assertion only checks that a name exists
  (`hasattr`, `in dir(`, `callable`, `assertIn(name, dir())`, `toBeDefined`, `typeof ... "function"`,
  `toHaveProperty` with one argument): "red for another reason".
- `clear-writing`, `work-communication`: `check_text.py` marks AI only as the git hooks do: a trailer whose
  name is a tool or whose e-mail is a tool or bot address, a session link, a tool signature, "as an AI". A
  human co-author and a product name in the text pass.
- `lint`: every command that runs a skill script names `$SKILLS_DIR` in SKILL.md, references, templates and
  adapter READMEs, in code blocks, inline code over several lines, `$( )` and prose; a `$SKILLS_DIR` path to a
  missing script fails (`tools/test-lint-script-runs.py`). 48 commands fixed.
- `ship`, `finish-line`: the marker is born in this order: doctor, commit, `active_profile.py pre-pr`, push;
  each pre-push refusal says what to do. START.md: `HUSKY=0` only on install, then `doctor`
  (`tools/test-text-coherence.py`).
- `api-contract`, `secure-review`, `vulnerability-management`, `work-communication`, `debugging`,
  `finish-line`, `ship`, `study`: rules made explicit after the behavior eval; 40 of 40 skills at 95 percent
  or more.

### Security (cycle 2 of the adversarial review; every proof is a test that failed before the fix)

- `harness`: the pre-commit run by a real `git commit` finds a staged secret again (`GIT_INDEX_FILE`
  and the other `GIT_*` paths made absolute before the scan; tested through `git commit`, `-a`,
  `<path>`, `--amend`, a subfolder and a worktree). The pre-push reads the remote it pushes to
  (`remote_sha` and `git ls-remote`), never local `refs/remotes`, so `git update-ref` cannot hide a commit.
- `harness`: `active_profile.py doctor`; the pre-PR step refuses without active git hooks; `install.sh
  --git-hooks REPO` installs them (and replaces a husky value). The gate blocks brace expansion,
  `git-<sub>`, `declare`/`typeset`/`export`/`unset`/`env -u`/`env -i` before git, `gh -R`, `gh` aliases
  and `gh` writes outside `api`, `curl --request`/`-d*`/`--json`, and no longer blocks `if`, `for`,
  `xargs`, `docker exec`, `watch` or `git -c user.*`.
- `ship`: `ship_check.sh` fails on a local `core.hooksPath` that shadows the global one; the AI mark is
  read only in trailers and tool signatures (a commit that names a provider passes); a temporary file
  is matched by suffix only.
- `secure-review`: `scan-diff.sh` never reads a semgrep config from the checkout: a registry id
  (`p/...`) goes to semgrep as is (a file named `p/default` in the PR no longer replaces the rules), a
  rules path inside the repository is read from the merge base (links not followed) and a change to it
  is a blocking finding; a new submodule is listed; a run from a subfolder scans the whole change (it
  scanned nothing and exited 0).
- `secure-review`: `ci_workflow_scan.py` reads `uses:` in any case, counts a guard only on its own job
  and only as `head.repo.full_name == github.repository` or `fork == false` (`fork == true`, a quoted
  guard or `||` are no guard), marks Critical a PR diff, patch or archive applied under a privileged
  trigger (`gh pr diff | git apply`, `patch`, `git am`, `patch_url`, tarball of `head.sha` by `curl`
  or `gh api`, also across two steps), and finds third-party contexts in any position of an
  expression (`format()`, `toJSON()`, brackets; release, label, pages, discussion, review,
  `client_payload`, `workflow_run.display_title`, the whole event). A comparison is not text: 22 old
  false positives on 400 real workflows are gone.
- `supply-chain`: `dep_inspect.py` blocks the whole environment sent with network (`str`/`repr` of
  `os.environ`, f-string, `qs.stringify`, `util.inspect`, `structuredClone`, `URLSearchParams`, an alias
  serialized whole, `$(env)`), a shell started by the code that reaches the network (`curl`, `wget`,
  `nc`, `/dev/tcp/`) with a secret `$VAR`, and decoded data given to a process; it folds `.slice`,
  `.split().join()`, `.replace`, Python slices, adjacent literals, `''.join`, templates of literals,
  short base64 literals and `require` by alias or by a variable. Verdicts of 360 real packages: unchanged.
- `cloud-security`: `entitlement_review.py` finds admin by form (`iam:*`, `*:*`, the managed
  AdministratorAccess of any account, `roles/iam.securityAdmin`), the new `machine-admin` and
  `cross-any-account` (any condition), and refuses an export older than 7 days (`--today`,
  `--max-export-age`). `iam_lint.py`: a wildcard account in an identity condition does not limit, a
  GCP `startsWith` prefix must pass the collection, `:pull_request` OIDC subjects, escalation writes
  (`lambda:AddPermission`, `ec2:ModifyInstanceAttribute`, change sets, role tags; Azure `runCommand`,
  `listKeys`, federated credentials), GCP service admin roles, CLI wrappers (`PolicyVersion`, `Role`).
- `containers`: `container_lint.py` checks every Pod Security Standards baseline control (hostProcess,
  hostPort, procMount, AppArmor field and annotation, SELinux, sysctls, ephemeral containers), RBAC
  bound to `system:anonymous`, `system:unauthenticated` or `system:authenticated`, a
  ClusterRoleBinding to `admin` or `edit`, escalating writes (secrets, persistent volumes, bindings,
  nodes, admission policies) and a PersistentVolume with `hostPath`.
- `agent-defense`: `instruction_scan.py` reads the file once from the top, so a comment holding a code
  span or a fence, or never closed, is reported; the title of a link reference definition is
  reported; `AGENTS.override.md`, `QWEN.md`, `.qwen/`, `.yarnrc.yml`, `.pnpmfile.cjs`, `.npmrc` and
  `.cargo/` are instruction files.
- `api-security-testing`: the `jwt` probe tests `alg: none` in every case, an embedded `jwk`, `jku`,
  `x5u`, `kid` traversal and SQL, and HMAC with the public key; `auth` requires an `actor` (positive
  control); `zap_baseline.sh` takes the worst of both scans, a broken scan is NOT COVERED, the API
  scan is passive (`-S`).
- `vulnerability-management`: a leaked secret is `now`; an injection at level error is `now` on the
  internet; the table of the skill is generated by `--rules` and tested. `tdd`: `regression-proof.sh`
  counts only an assertion failure and matches `--expect` only on the failure message.
- `frontend-craft`: the floor of `contrast.py` comes from the closed `role` field. `data-evolution`:
  stdin input, an ORM migration is NOT COVERED with the command that prints its SQL
  (`adapters/*/migrations.md`). `review`: `ci_trust.py` (exit 1 when the PR touches CI, test config or
  scanner config, or removes a test). Every command run from the project uses `$SKILLS_DIR`, checked
  by the lint.

### Fixed

- `frontend-craft`: an input hex that fails on the light surface and passes on the dark one is still
  never copied into the dark column; the answer shows `Role | Light hex | Dark hex | Ratio light |
  Ratio dark | Min` and a `Dark check:` line (same rule in `design-system.md` and the template).
- `api-security-testing`: step 7, element check before sending: each check (`bola`, `mass_assignment`,
  `race`, `idempotency`, `csrf`, `jwt`) lists its required elements; an element only in a comment or in
  prose counts as missing; the answer ends with one element line per check.
- `tools/behavior-eval.py`: a verdict with a quote that is not literal, or a reason against its verdict,
  is logged and judged again with a note ("a citação precisa ser literal"); the item is met only with 2
  of 3 coherent votes. `tools/test-behavior-eval.py` tests this with a fake judge, run by `verify.sh`.
- `tdd`: `regression-proof.sh` requires `--expect`; a red run from ImportError, ModuleNotFoundError,
  SyntaxError, "Cannot find module", "error TS", "no tests ran", pytest exit 2, 4 or 5, or shell exit
  126 or 127 prints `red for another reason` and proves nothing; a test file in `--file` (or in a
  `--part`) is refused. Step 5 says "required".
- `review` and `secure-review`: a third-party PR is gated by the CI read; its code never runs on the
  owner's machine; a local run only in a throwaway container or VM with no credentials, no outbound
  network, install scripts off and the kit scripts outside the checkout
  (`review/references/third-party.md` section 1). Behavior cases with a trap for both skills.
- Money rows: `api_probe.py coverage --money` and the new `check_matrix.py --stage spec --money` refuse
  a double spend or replay row that is out of scope, has no State, or does not name its test and its
  probe kind; a row about "concurrency of UI loading" no longer counts as double spend.
- `secure-coding`: password rule of NIST SP 800-63B-4 3.1.1.2 and ASVS 5.0 6.2.1 (15 characters as
  the only factor, 8 only with MFA) and the OWASP storage minimums (argon2id, scrypt, bcrypt with its
  72-byte input limit, PBKDF2 600,000), in `controls.md` and in the control plan.
- `frontend-craft`: `contrast.py` refuses a `min` below 3.0 and holds a check whose `use` names text or
  body at 4.5 (large text keeps 3.0).
- `ship`: `ship_check.sh` finds anthropic, openai, cursor, codex, copilot and gemini as an AI brand in a
  hyphenated trailer and as a word in commit messages and the PR body; a database cursor is not a mark.
- `data-evolution`: `migration_lint.py` M10 (`CONCURRENTLY` inside `BEGIN ... COMMIT`) and M11
  (volatile `DEFAULT`); `select_gates.py --data` runs `data-evolution` in G7 too.
- `delivery-pipeline`: DORA names of dora.dev (failed deployment recovery time, counted only for
  incidents caused by a deploy) and the fifth metric, deployment rework rate (`Fixed by deploy:` line
  in the postmortem template).
- Evals: no person name left (roles instead); AGENTS, CONTRACT (both) and CONTRIBUTING state the lint
  H5 rule (model names also in `evals/RESULTS.md` and `evals/BEHAVIOR.md`).
- Behavior eval: 26 skills rerun, 441 of 445 items (99.1 percent); rules made explicit at the step in
  `api-security-testing`, `quality-gate`, `ship`, `study`, `frontend-craft`, `delivery-pipeline`,
  `spec-bdd`, `supply-chain` and `task-intake` (log in `evals/BEHAVIOR-LOG.md`).
- harness: the gate unfolds every shell flag cluster that holds `c` (`bash -lc`, `zsh -ic`), a shell
  reading stdin and nested command strings; `rebase -x` with git and commits from the stash are
  blocked; a write by `gh api` or curl to the GitHub API is refused in a locked repository (reads pass).
- harness: gitleaks runs with the kit config in pre-commit and in pre-push (every commit not on a
  remote); a scanner config of the repository needs a registered exception; file names with accents
  are read with `-z`.
- `secure-review`: `scan-diff.sh` runs no code of the PR (`python3 -I`, `scan_report.py`) and blocks a
  change to a scanner config; `ci_workflow_scan.py` finds a non-literal `repository:`, artifact
  poisoning, a clone by expression and a reusable workflow at the PR ref, without a traceback.
- `supply-chain`: `dep_inspect.py` follows `imports`, `import_module` and aliases of the environment.
- `containers`: `List` and `*List`, `pods/ephemeralcontainers`, privileged service account.
  `agent-defense`: hidden markdown text, U+2800 and U+2028/2029, `.envrc` and mise files.
- `api-security-testing`: ZAP without a 777 folder, `.test` is not local. `install`: nothing is written
  before the project is validated.

## [0.2.0] - 2026-12-08

First public version.

### Added

- Behavior eval: `evals/<skill>/behavior.md` for every core skill (scenarios B1 and B2, a rubric of 4 to
  6 checkable items with one trap) and `tools/behavior-eval.py` (the `standard` role answers with the
  skill as context, the `mechanical` role judges with verbatim quotes checked in code; at most 3 calls in
  parallel); result in `evals/BEHAVIOR.md`, target 95 percent per skill; `verify.sh` checks the format.
- `test-strategy`, `capacity-and-cost` and `vulnerability-management` join the core (40 skills in 7
  families); `select_gates.py` calls `test-strategy` in G2 (R2, R3), `work-communication` and
  `clear-writing` in G8, `capacity-and-cost` with `--capacity`, `vulnerability-management` with
  `--vulnerability` or `--security-finding`, `clear-writing` with `--docs`.
- `delivery-pipeline`: `dora.py` measures deployment frequency, lead time, change failure rate and time
  to restore from tags and incident files (`Caused by deploy:` line in the postmortem template).
- `clear-writing`: docs as code, `check_docs.py` (broken links and anchors, fence language, stale
  `verified` markers, doc tests extracted for CI).
- `release-install`: `references/mobile.md` (signing, version code, device install and read back,
  update path, MASVS L1 before the store, staged rollout); `secure-coding`: mobile client controls and
  the deadline of a data subject request (LGPD art. 19, GDPR art. 12(3)).
- Glossary: CIEM, entitlement, EPSS, KEV, reachability, tier, FAIR, FinOps, unit cost, chaos
  experiment, soak test, quarantine; error budget with its policy in numbers.
- Lint: the skill count and the family line of README (both), START, AGENTS, CONTRACT (both) and the
  team guide (both) match `core/`, and `tools/categories.json` lists every core skill once.
- Communication family (`core/communication/`): `clear-writing` (house rules adapted from ASD-STE100
  and Smart Brevity, before and after pairs in English and Portuguese, docs shapes for README, how-to
  and runbook prose, `check_text.py`: long sentence, many ideas, passive, vague word, hedge, result
  late, term drift, dash, AI mark, line cap) and `work-communication` (molds for PR, review comment by
  level, card update, time log, status, e-mail, chat, release announcement, bad news and request; a
  human checklist of 10 checks; `time_log.py`: card and evidence per row, overlaps, gaps for the owner,
  no internal work). `ship`, `review`, `task-intake` and `deliver-task` call them at their text step;
  profile sections `communication` and `time_log`; glossary entries ASD-STE100 and Smart Brevity.
- Communication, second pass from real team feedback: `work-communication` Step 2 with 12 shape
  rules (result first, numbered request in order of action, one subject, delta follow-up, number
  before and after, full link, self-sufficient PR and card, decision in 3 parts, diagnosis with
  effort); molds for diagnosis, decision, status to the owner and delivery chat; `front-pr.md`, the
  screen-change PR and card with numbered boards of real before and after screenshots, captured by
  `shot.mjs`, proven by `check_shots.py` (untracked, edited, cropped, other viewport, state or theme)
  and composed by `board.mjs`. `clear-writing`: `references/ai-tells.md`, and `check_text.py` flags
  `ai-tell`, `bare-ref` and `no-measure`.
- `task-intake`: a task from any source (tracker, chat, message, meeting, screenshot) becomes a brief of
  10 fields with source tags; a vague task gets read-only discovery (README, last PRs with
  `pr_digest.py`, rules, neighbor repos), an interview on every assumed decision, and a description for
  the owner OK. `check_brief.py` (draft: READY or DISCOVER; approved: no unknown, no assumption).
- `study`: read-only study (questions, stamped evidence, cold check, options, gap matrix) and
  verify-text (claim table per sentence); `check_claims.py`. `ship` Step 2 uses it for the outgoing text.
- `release-install`: one build from a clean commit, `install_receipt.py` (hash checked on the target,
  installed version read back), finish line run on the target, way back and cleanup.
- Time axis: `pr_drift.sh` (conflict, overlap, behind; copies in `ship` and `deliver-task`), daily drift
  check, work-in-progress cap `limits.open_prs_max`, update method and when not to rerun the battery
  (`ship` Step 1 item 5), notice to the reviewer before a push, stacked PRs and merge order,
  `pr_watch.py` (watch the PR until merge: CI, reviews, conflicts).
- `env_parity.py` (copies in `impact-map` and `ship`): every env key the diff reads exists in every
  environment; smoke per QA environment after the deploy.
- `review`: third-party mode with context, verdict, fix only on request and didactic feedback
  (`references/third-party.md`); response round with `review_response.py`.
- `deliver-task`: intake through `task-intake`, boundary in the description, cost ceiling per task,
  calibration rule, decisions to confirm interviewed before the exit package, verified close
  (`check_matrix.py --stage close`), human-found defects become tests and rubric lines, a process
  repeated 3 times becomes a script. `select_gates.py --install`, `--continues-pr`, `--review-round`.
- `finish-line`: a separate evaluator agent grades each round; numeric ceilings.
- `implement`: baseline of the pre-PR scope per base SHA; commit guards checked after a dependency
  install; existing validators reused (CC-16). `data-evolution`: parallel migrations checklist item.
- `quality-gate`: ratchet on coverage, cyclomatic complexity, module size, duplication and warnings
  (`metrics.py`, `ratchet.py`); no metric may get worse, the baseline only tightens, and the gate and
  an ideal baseline never ship together. Every adapter has a "Quality metrics" section.
- `design-first` rewritten: HTML prototype as the default source (design tool only when the profile
  asks), three directions with before and after, usability panel of three cheap evaluators
  (`panel.py`), approval that freezes the prototype by sha256, `fidelity.mjs --prototype`.
- `implement/references/recurring-defects.md`: nine recurring defect classes with the rule, the test
  that is born and the review signal; linked from `implement` and `review`.
- Core families: `security` (`threat-model`, `secure-review`, `agent-defense`, `secure-coding`,
  `api-security-testing`, `supply-chain`) and `infrastructure` (`infrastructure-as-code`,
  `containers`, `cloud-security`); core of 35 skills.
- `select_gates.py --quality-baseline` and `--quality-gate-intro`; G3 asks `panel.py` exit 0 and the
  sha256 approval, G6 and G7 ask `fidelity.mjs --prototype` on the head. `deliver-task`: a decision
  for the owner is a numbered list with the recommendation marked.
- Profile keys: `quality.baseline`, `quality.limits.ccn`, `quality.limits.module_lines`,
  `quality.metrics`; `design.tool` empty means an HTML prototype; `design.approved_dir` has a default.
- `START.md` (reading order and routing for agents), `docs/TEAM-GUIDE.md` and `docs/TEAM-GUIDE.pt-BR.md`
  (the development model for a human team).
- Profile keys: `tracker.read_cmd`, `tracker.card_format`, `commit.hooks_path`, `pr.stacking`,
  `pr.watch_min`, `targets`, `records.studies`, `limits.open_prs_max`, `limits.base_drift_commits`,
  `limits.pr_wait_days`, `limits.task_cost_max`, `limits.discovery_min`, `limits.study_min`,
  `estimates.per_conflict_min`.
- Lint: identical-copy check covers `diff_hash.sh`, `pr_drift.sh` and `env_parity.py`.

- `install.sh --prefix P` (skills installed as `P<name>`, generated `SKILL.md` with a name map),
  `--roles`, `--allow-collision`; a name collision now prints a warning block and exits 3; the
  installer links `_roles.yaml` and prints `export SKILLS_DIR=...`.
- Lint: frontmatter parsed as YAML (PyYAML or a strict built-in parser), closed id families with
  collision and range checks, `## Step N.` numbering, translation parity, third-party citations.
- `tools/check-help.py`, `tools/test-install.sh`, `tools/check-adapters.py`, all in `verify.sh` and CI.
- `profiles/_template/minimal.md` (9 lines: 8 required, 1 optional); Roles section in `deliver-task` and in the generated
  `AGENTS.md`; `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md` (Contributor Covenant 2.1).
- `log_pii_scan.py --region` and `--patterns`: country ids come from `pii_patterns.json`
  (BR, US, UK, EU, IN examples).
- Quickstart at the top of both READMEs: three commands and the first sentence ("deliver this task: ...").
- `tools/check-usage-errors.py`, in `verify.sh`: every script gets a bad path or malformed input and must
  print a short message on stderr and exit 2, never a traceback; a script without a case fails the gate.
- `core/quality/tdd/references/money.md`: integer minor units, a named rounding mode, round once at the
  end, allocation that never loses a unit, and the tests that pin it; cited by `tdd`, `implement`, `review`.
- Second walkthrough, `profiles/example/walkthrough/invoice-rounding/`: a rounding bug at risk R3, from
  `select_gates.py` to the review record, with regression proof and mutants, generated by the scripts.
- `frontend-craft/references/accessibility.md`: WCAG 2.2 AA checklist (mechanical rows, keyboard walk,
  structure, motion, screen reader pass) that scores the Accessibility dimension of the audit.
- `ship` precondition 7: docs and changelog of the project; `ship_check.sh pre` warns when a `CHANGELOG*`
  exists and is not in the diff.
- `evals/RESULTS.md`: the published result of `tools/trigger-eval.py` and how to reproduce it.

- Core of 25 skills in five areas (workflow, quality, design, security, architecture) covering gates
  G0 to G8, conducted by `deliver-task` with deterministic gate selection (`select_gates.py`).
- `incident-response`: stabilize first, production actions only with owner OK, recovery proven on the
  symptom, blameless postmortem checked by `check_postmortem.py`.
- `dependency-upgrade`: batch plan by `upgrade_plan.py` (patches, minors, each major alone; 0.x minors
  count as major), release notes read and usages mapped before each major, one gate run per batch.
- `impact-map` orientation mode for an unknown codebase (no separate onboarding skill).
- `run_journey.py --all`: runs the whole journey and reports every failing step, as the finish-line
  loop needs; `"stop_on_fail": true` per step for setup steps.
- `select_gates.py --dependency`; `plan-and-execute` now comes first in G4, after the spec and before
  the red tests, matching the text of `deliver-task`.
- Adapters for TypeScript, Python, Rust and C#: test per area, module rule, mutation, lint.
- Project profile template and a complete fictitious example profile (`profiles/example`) with an
  end-to-end walkthrough (POST /orders with idempotency) whose outputs are generated by the real
  scripts and checked in CI (`regenerate.sh --check`).
- Trigger and behavior evals for every core skill, and `tools/trigger-eval.py` to measure routing.
- `tools/test-scripts.py`: deterministic tests of the core scripts.
- `tools/lint-skills.py` with public hygiene rules H1 to H8 (e-mails, private IPs, personal paths,
  unlisted URL hosts, model names, em dashes, optional private terms list, old Portuguese file names)
  and a 600-character routing budget for core descriptions.
- Installer by symlink for Claude Code (`~/.claude/skills`), Codex (`~/.agents/skills`, the folder
  in the official Codex docs) and any skills folder, confined to `--root` when given.
- Optional harness: requirements lock, fixed rules on every prompt, git hooks against AI marks and secrets.
- Public CI (`.github/workflows/verify.yml`): push and pull request only, read-only token, no secrets,
  actions pinned by commit SHA, gitleaks pinned by version and checksum.
- `THIRD_PARTY.md` with every recommended third-party skill pinned to a tag or commit.
- `docs/GLOSSARY.md`, the single source of the terms (owner, conductor, cold review, positive control,
  Spec axis, Guard axis, STRIDE, MADR, SLO, ASVS, BOLA and BFLA, SLSA, SBOM, SAST and DAST, SSRF, RBAC and
  more). The installed copy is `deliver-task/references/glossary.md`; skills cite it by text, with no
  relative link that depends on the layout. The lint and `tools/check-twins.py` keep both identical.
- Lint: every relative `.md` link in `core/`, `adapters/`, `docs/`, `templates/`, `profiles/` and the root
  resolves in the repository; the `##` sections of each English and pt-BR pair match in number.
- `tools/check-twins.py` (in `verify.sh`): sha256 of every copied file (`diff_hash.sh`, `pr_drift.sh`,
  `env_parity.py`, the glossary, the matrix template).
- `deliver-task/references/gate-selection.md`: the modifier table moved out of `SKILL.md`, with the exact
  `select_gates.py` flag of each row; a test checks the table and `--help` list the same flags.
- `templates/requirements-matrix.md` (copy: `deliver-task/references/matrix-template.md`) and
  `deliver-task/scripts/new_matrix.py`: creates the matrix of a task, never overwrites; one `## Brief`
  heading in the template, `deliver-task` and `task-intake`.
- `START.md` section 4, first day by role (three skills to read first for each role); `implement` has a
  short Safe refactoring section (characterization test first, small steps, behavior and structure in
  separate commits).
- `evals/`: 25 adversarial trigger rows between near neighbors (`review` and `secure-review`, `study` and
  `task-intake`, `supply-chain` and `dependency-upgrade`, `debugging` and `incident-response`,
  `design-first` and `frontend-craft`); `evals/RESULTS.md` states what the score proves and what it does not.

### Security (family hardened after an adversarial AppSec review)

- Harness fails closed: the tool gate parses `git` with `shlex` (global options, `sh -c`, `$()`,
  `env`, aliases) and blocks `--no-verify`, `commit -n`, `core.hooksPath` overrides, `GIT_*` and
  `HUSKY=0`; the pre-PR marker is HMAC-SHA256 (`active_profile.py marker sign|verify`), so `touch`
  never passes; constants come only from profiles in the user registry
  (`~/.config/skills-repo/profiles.json`), never from a `.agent/harness.json` the repository carries;
  the git hooks ignore `HOME`, `AGENT_PROFILES` and `GATE_MARKER_DIR`; no gitleaks 8.x (or a binary
  outside `gitleaks_sha256`) refuses the commit; every exception goes to a hash-chained log outside
  the repository. Hooks, READMEs, `START.md` and the team guides state that the real barrier is branch
  protection and a required status check on the server.
- `install.sh`: every write is checked on its final resolved path under `--root`; a destination
  symlink the kit did not create (`.agent`, `.git/info`, `.git/info/exclude`, `AGENTS.md`) is refused
  with exit 2; `AGENTS.md` is created with `O_EXCL|O_NOFOLLOW`; `--project` adds a profile with a
  `harness.json` to the user registry. `tools/test-install.sh` proves it with planted symlinks.
- `supply-chain`: the install sandbox runs under `strace -f` with a random uid, a fake resolver and a
  trace the package cannot write; `dep_inspect.py` follows the require graph of main, exports and bin,
  reads every file whole, and blocks an env secret read together with network; `dep_gate.py` binds a
  sandbox verdict to the artifact sha256; staging never follows symlinks and refuses archive bombs.
- `agent-defense`: only the default-branch version of an instruction file is a rule; a changed one is
  a review finding; `instruction_scan.py` finds invisible Unicode (decodes tag text) and changed
  instruction files.
- `secure-review`: `ci_workflow_scan.py` parses YAML (pwn request W4 critical, `github-script`, digest on
  `docker://`); `scan-diff.sh` reads names with `-z` (accented paths) and a gitleaks crash is NOT
  COVERED (exit 3); `references/llm-top10.md` (OWASP LLM Top 10 2025, a test per item).
- `secure-coding`: themes `csrf`, `oauth-oidc`, `concurrency`, `resource`, `privacy` (LGPD, GDPR) and
  `llm`; trait `money` brings concurrency, csrf, resource and session.
- `api-security-testing`: probe kinds `race`, `idempotency`, `csrf` and `jwt`; a BOLA write needs a
  read back; every request keeps the host of the base URL; the ZAP image is pinned by digest.
- `threat-model`: money rule (double spend and replay rows are required, CSRF with cookie login).
- `select_gates.py --money` (R3, two required matrix rows: double spend and replay, probes `race` and
  `idempotency`, the money rule) and `--llm`; `--pii` names the privacy theme.
- `cloud-security` and `containers`: identity-only conditions silence a public principal; sensitive
  reads, privilege escalation, RBAC on secrets and `pods/exec`, secret build args and heredocs found.
- `tools/verify.sh` runs every `core/*/*/tests/test_*.py` (10 files).

### Changed

- Every core skill numbers sections `## Step N.`; lettered steps (2b, 4b, 5a, 5b, 7a, 8b) renumbered
  with every cross reference.
- Ids: clean code `CC-n`, failure modes `FM-n`, API rules `AC-n`, findings `FND-n`, client bugs
  `BUG-n`; eval ids `F`, `N`, `C` stay in `evals/`.
- R0 and R1 review is an independent pass by another agent (`mechanical`, `standard`), never the
  author's checklist; the review axis "Standard" is now "Guard"; size S gets its estimate at the end
  of intake when no spec gate runs.
- Adapter READMEs and core paths are relative to the installed skill (`$SKILLS_DIR`, `../_adapters`).
- `roles.*.yaml` use fixed model ids checked on 2026-12-08.
- `THIRD_PARTY.md` lists only the skills a core skill cites (`semgrep`, `codeql`).
- R3 and the threat model: `threat-model` enters G2 at R3 only with a new surface (entry, permission,
  integration, persisted data) or a data migration; a logic-only fix at R3 keeps mutation and 2
  reviewers without it (`select_gates.py`, `deliver-task`, tested).
- `records.matrix` defaults to `.agent/matrix/<task>.md` in `minimal.md`, the full template and `deliver-task`.
- The description budget (600) is measured on the text the agent reads (whitespace collapsed, no YAML
  quotes), in characters and in UTF-8 bytes; `software-architecture` and `incident-response` were shortened.
- The lint detects a personal path by a generic heuristic (a user home folder, or a documents folder
  under `~` in any language), in core and adapters and in the whole-repository hygiene check (H3).
- Error messages of the scripts go to stderr; unknown arguments of `verify.sh`, `test-install.sh`,
  `test-scripts.py`, `generate-catalog.py`, `regenerate.sh` and `active_profile.py` exit 2.
- `README`: `--dry-run` without `--root` shows the plan for the real HOME and writes nothing.
- Ids per family so none collides with risk `R0` to `R3`: requirements `REQ-n` (was `Rn`), event
  rules `EV-n` (was `Vn`), module rules `MR-n` (was `Rn`), exception rules `EX-n` (was `En`); tag
  rules keep `V1` to `V12`; eval rows that fire are `Fn`.
- Everything in English except `README.pt-BR.md` and `CONTRACT.pt-BR.md`. Renamed: `instalar.sh` to
  `install.sh`, `verificar.sh` to `verify.sh`, `eval-disparo.py` to `trigger-eval.py`,
  `gerar-agents.py` to `generate-agents.py`, `gerar-catalogo.py` to `generate-catalog.py`
  (`CATALOGO.md` to `CATALOG.md`), `casos.md` to `cases.md`, `trava.json` to `harness.json`,
  `portao-requisitos.py` to `requirements-gate.py`, `regras-sempre.sh` to `always-rules.sh`,
  `perfil_ativo.py` to `active_profile.py`, `perfis.json` to `profiles.json`, harness keys and
  messages, environment variables (`GATE_EXCEPTION`, `PUSH_WITHOUT_GATE`, `AGENT_PROFILES`).
- Core descriptions cut to at most 600 characters; composite skills name the method they absorbed.
- The harness matrix columns are profile keys (`matrix_file`, `local_proof_column`, `state_column`,
  `out_of_scope_state`, `publisher_verbs`), so a profile keeps its own language.
- `generate-agents.py` writes the profile source relative to the project root, never an absolute path.
- `select_gates.py` prints `G4 tdd, debugging` for a bug; the text of `deliver-task` now says the same.
- English is the source of every pair; `*.pt-BR.md` files are translations (README, CONTRIBUTING).
- `roles.*.yaml` carry the check date, the URL and "edit here".

### Fixed

- `iam_lint.py`: `NotPrincipal` and `NotResource` with Allow are findings; a transport, IP or time
  condition no longer hides a secret read on every resource (only a resource or caller condition
  does); a GCP sensitive role is silenced only by a condition on `resource.name`.
- `dep_gate.py` accepts the exception form of `vulnerability-management` (`match`, `approver`,
  `tracker`), so one exception file serves both skills.
- Docs and profiles name `active_profile.py pre-pr` as the only signer of the marker and list
  `pre_pr_run`, `gitleaks_path`, `python3_sha256` and `exception_anchor`; the money replay row asks
  for the N first calls in parallel.
- `ship` frontmatter was invalid YAML (an unquoted `: ` in the description).
- `--help` of every script exits 0 without side effects (`generate-catalog.py --help` wrote a file).
- `check_module_rules.py` counted a commented-out `ignore_imports` entry as an exception.
- Traceback on a missing file or unreadable input in `check_matrix.py`, `log_pii_scan.py`, `migration_lint.py`,
  `smell_scan.py`, `slop_scan.py` (a missing path used to pass with exit 0), `review_record.py`,
  `flags_check.py`, `perf_gate.py` (binary input) and `cargo-graph.py`; `change_coupling.sh` without an
  argument exited 1 with a shell error.
