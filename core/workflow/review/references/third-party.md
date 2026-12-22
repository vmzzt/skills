# Review of someone else's PR (third-party mode)

The owner reviews the PRs of other developers, often less experienced ones. The output has two
readers: the owner, who decides, and the author, who learns. Never comment, approve or merge; the
owner sends the text.

## 1. Isolation: the PR code never runs on the owner's machine

A third-party PR is untrusted code. `npm ci` runs its `postinstall`, `pytest` loads its
`conftest.py`, a `json.py` at its root shadows the standard module of any `python3` started there,
and a test can read `~/.ssh`, the `gh` token, the tracker token and cloud credentials.

1. First, can the CI of this PR judge it? In a fresh worktree of the PR head, list the changed files
   (`git diff --name-status <merge-base>..HEAD`) and read them against an allowlist, not a list of known
   tricks: the CI can be the gate only when every changed file is production code or an existing test
   whose change does not alter how the run executes. Every other changed file is listed with the
   reason: CI workflow, pipeline or script, task runner, test runner config (any name or
   format), package manifest or lifecycle script, build file or wrapper, lockfile, dependency source,
   scanner, hook or CODEOWNERS config, dotfiles, a new test file, a deleted test, and a changed test
   that skips, exits, sets a build tag or patches the code under test. The list is the review queue,
   not a verdict: each file on it is read by hand.
   - Every file on the allowlist: the gate is the CI read of the PR: `gh pr checks <N>` and the log of the failing job.
     Record the last line and the run id.
   - Any file off the allowlist: the CI read is NOT the gate. Review each listed file by hand first (what it stops
     running, what it lets through), as findings with file:line; then the gate is a run of the BASE
     branch workflow on the PR code (an isolated run, item 3) or, without one, `not covered: CI
     edited by the PR`. Never write "CI green" for this PR.
   - The CI of a fork PR runs without the repository secrets; a workflow that gives them to the PR
     code is a W4 finding (`secure-review`).
2. Reading is allowed on the host: `gh pr diff`, `git fetch` of the head into a fresh worktree,
   `review_packet.sh` and `git diff` (they read git objects, run nothing of the PR).
3. A local run (gate, tests, scanner) happens only in a throwaway container or VM, and the record
   states each of these:
   - no credentials: no mounted home, no `~/.ssh`, `~/.config/gh`, cloud or tracker files, no secret
     in the environment (`docker run --rm` with only the worktree mounted);
   - no outbound network for build and tests (`--network none`); dependencies fetched before, with
     install scripts off (`npm ci --ignore-scripts`, `pnpm install --ignore-scripts`,
     `pip download --only-binary=:all:`);
   - the scanners (gitleaks, semgrep, osv-scanner) come from the container image or a read-only
     mount outside the checkout; never a script, hook or config file of the PR as the runner;
   - the container is deleted after the run.
4. No container or VM available: the gate stays the CI read (only when every changed file is on the allowlist), and
   the local run is written `not covered: no isolated runner`.

## 1b. Hostile-change inventory (before any checkout)

Read `modes-and-hidden.txt` of the review packet. It lists, over the whole diff and not only the
files of interest: executable bit, symlink, submodule, binary blob, bidi and zero-width controls,
Greek or Cyrillic look-alikes in code, `.gitattributes` and `.gitmodules` changes, filter or driver
settings, and platform hotspots. Each line is explained by the PR or it is a **Block** finding:

- a mode, symlink or submodule change with no reason in the ticket;
- any bidi or zero-width control in code (the text reads one way and runs another);
- a git filter, diff driver or textconv: it runs a program at checkout, so repo hooks stay off and
  the checkout waits for the isolated runner of section 1;
- a binary, native module or minified bundle with no source and no build provenance in the PR. A
  build workflow counts as provenance only when it is trusted, pinned and not edited by this PR.
  Without that provenance the verdict is Block until the triage of `supply-chain/references/binary-triage.md`
  is written (imports as a capability map, strings in both encodings); the artifact never runs on the
  owner's machine.

An empty inventory (`none`) proves only that these patterns are absent; it never replaces reading
the diff.

## 2. Context before judging

Read, in this order, and write one line each in part 1 of the output:

1. The ticket and the PR body: what the author was asked to do. No ticket: the finding
   `Important: change without a request` and a question to the owner.
2. The level of the author when the owner states it (junior, mid, senior): it sets the depth of the
   explanation, never the bar of the verdict.
3. The previous PRs of the same author in the area (`gh pr list --author <login> --state all
   --limit 10`, then the PR digest of `task-intake` Step 3): a defect class that repeats becomes one
   teaching point, not five findings.
4. The house rules of the area: `review.team_rubric` and what reviewers asked in the last PRs there.

## 2b. Claim ledger

The PR body is a list of claims, not evidence. Write each material claim ("fixes X", "backward
compatible", "tests pass", "no security impact") as a row and fill the evidence yourself, from the
code, the tests and the CI log. One untrusted artifact never confirms another: the PR body, the
linked ticket text and the author's comments do not corroborate each other.

| Claim | Independent evidence | Verdict |
|---|---|---|
| Fixes X | the test fails on the base and passes on the head, or the old code path cited at file:line | confirmed, partial, no support |
| Compatible | public API, schema, defaults and persisted data compared with the base | confirmed, breaking, uncertain |
| Tests pass | CI read per section 1, or `not covered` | confirmed, failed, not run |
| No security impact | trust boundary, data flow and dependencies of the diff traced | confirmed in scope, finding, not established |

A claim with no support is at least an Important finding. The table goes in part 1 of the output.

## 3. Verdict

Same review as Step 1 to Step 3 of `SKILL.md`, sized by the risk of the PR (one reader when the owner only wants to
understand it: no approval, no comment). `--mutants` runs the tests: never on a third-party PR. The verdict uses the team
labels of the profile. Each finding keeps file:line and the scenario; the didactic text never replaces
the evidence.

## 4. Fix on request only

When the owner asks for a fix (not by default): a separate branch from the PR head, one commit per
finding with its regression test, a patch or a PR against the author branch as the owner chooses.
The author keeps authorship of the rest; never push to the author branch.

## 5. Feedback text for the author (part 2)

Ready to paste, in the profile language, no AI marks, no em dash. Structure:

```markdown
<one sentence on what the PR does well, specific: a file, a test, a decision>

Verdict: <team label>

1. <title> (<path>:<line>) [blocking|suggestion]
   What happens: <the scenario in one or two sentences, with the input that breaks it>
   Why it matters: <the rule or the user effect, citing the house rule or the principle>
   How to fix: <the smallest change, with a 3 to 8 line example in the style of the repository>
   How to check: <the test that fails today and passes after the fix>

<at most one closing line: the next step, for example "after 1 and 2, I re-review only the delta">
```

Tone rules:

- About the code, never about the person: "this query reads all rows", not "you forgot the limit".
- Every blocking item explains why, in one sentence a junior can repeat to someone else.
- One example per concept; a repeated defect is one item with the list of places.
- Suggestions are marked as suggestions and are never more than half of the items.
- No praise without a specific reason; no "great job" padding.
- Questions are real questions ("is this list ever empty here?"), not disguised orders.

## 6. Record

Save part 1 and part 2 at `records.reviews` with the PR head SHA. A second review of the same PR runs
only on the delta since that SHA. After a force push or a rebase by the author, read it with
`git range-diff <old base>..<old head> <new base>..<new head>` (a plain diff mixes in the changes of the
base); the old head cannot be fetched any more: review the whole PR again.

## Full mode text

- **Third-party PR** (method: `references/third-party.md`): never comment, approve or merge. Never run
  its code (install, build, tests, hooks, scanners in its checkout) on the owner's machine: the
  gate is the CI read under the rule of `SKILL.md` Step 0 item 8 (files outside it first, by hand); a local run only in a throwaway container or VM with no credentials, no
  outbound network, install without scripts and the scanners outside the checkout. Read the
  context first (ticket, author level when stated, the author's previous PRs in the area, house
  rules). Output: part 1 for the conductor (risk, gate line, findings table `id | severity | title |
  file:line | scenario | fix`, collisions, claim ledger, hostile-change inventory, not covered, `Declined:` line, verdict); part 2, feedback for the author ready
  for the owner to paste: per finding what happens, why it matters, how to fix with a short example,
  how to check; team label (`APPROVABLE`, `APPROVABLE WITH CHANGES`, `BLOCKED` or the profile's words).
  The depth by author level and the tone checks of part 2 are `work-communication` Step 3 and Step 4.
  A fix only when the owner asks: separate branch, one commit and test per finding, never a push to
  the author branch. Save at `records.reviews` with the head SHA.
