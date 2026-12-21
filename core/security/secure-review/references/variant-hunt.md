# Variant hunt

Method loaded on demand by `secure-review` (step 7).

A bug found once is a pattern the codebase allowed. Fixing the instance and not the pattern leaves
the siblings in production. Called by `debugging` and `tdd` step 6 (guard the class), `review` and
`secure-review` (a confirmed finding), and by `threat-model` when a control is missing by design.

## 0. Inputs

1. One confirmed instance: file:line, the scenario that reproduces it, the fix if it exists.
   Not confirmed yet: verify it first with `references/finding-gates.md`.
2. Project profile: `stack.adapter`, `records.reviews`, `records.incidents` (past findings). Semgrep rules,
   CodeQL setup and baseline SARIF: the repository; none there: `not covered: <tool>, no config`.
3. The whole repository at the merge base and at HEAD (variants live outside the module of the bug).

Roles: `strong` states the root cause and judges matches; `mechanical` runs the tools and collects
matches; `standard` writes the tests for confirmed variants.

## 1. Root cause, not symptom

Write 3 lines: what makes it wrong (missing check, wrong order, trusted input, inverted condition),
which conditions must hold (data flow from where, state, role), what makes it reachable. Then list
every **manifestation** of that root cause before searching: related functions and attributes
(`isOwner`, `isAdmin`, `isActive`), the null or empty case (`null == null` grants access), the
inverted branch, the documentation that promises the opposite, the other entry points (HTTP, queue,
job, CLI, webhook).

## 2. Exact match first

Write a pattern that matches only the known instance and confirm it returns exactly one hit (the
original). A pattern that does not find the known bug finds nothing useful.

## 3. Generalize one element at a time

| Element | Keep literal when | Abstract when |
|---|---|---|
| Function or method name | the bug is specific to it | a family shares the flaw (`find*ById`) |
| Variable names | never | always (metavariables) |
| Literal values | the value causes the bug | any value triggers it |
| Arguments | position matters | use wildcards |
| Receiver or module | the flaw is in one class | the flaw is a usage pattern |

After each change: run over the whole repository, read every new match, mark true or false
positive, record the count. Stop generalizing when the false positive rate passes about half; revert
the last step and try a different abstraction. Keep the pattern that reached the best ratio.

## 4. Pick the tool by the question

| Question | Tool |
|---|---|
| Is this exact text elsewhere? | `rg -n` over the repository root |
| Same syntactic shape, any names | semgrep pattern (works on code that does not build) |
| Does untrusted data reach this sink across functions? | semgrep taint mode or CodeQL data flow |
| Interprocedural, many files, compiled language | CodeQL with a database that really extracted the code |

Tool rules (details in `references/static-analysis.md`):

- semgrep always with `--metrics=off`; rules from the repo or pinned files, never `--config auto`.
- CodeQL: check the database quality (files extracted vs files in the repo, extractor errors) before
  trusting results. Zero findings on a bad database is "not covered", not "clean".
- Any third-party ruleset or tool is pinned by version and hash, run in a throwaway environment.
- Show the scan plan (rules, targets, mode) before a long or broad scan when the profile asks.

## 5. Only new findings count

When a baseline exists (SARIF from the base branch or the last release):

```
semgrep scan --config <rules> --baseline-commit <merge base> --sarif   # only results the branch adds
```

It normalizes paths, matches results by fingerprint when present and by rule, file and code snippet
otherwise, and lists `new`, `fixed` and `unchanged`. Only `new` enters the triage of this change;
`unchanged` goes to the follow-up list.

## 6. Verify every match

Each candidate goes through the finding gates (`references/finding-gates.md`):
reachable by an attacker or a real user, controllable input, real impact, a reproduction (test,
request sequence), no upstream guard that already prevents it. Record per match:

```
| # | file:line | confidence | reachable from | verdict | test that is born |
```

## 7. Close the class

1. Each confirmed variant: `debugging` cause, `tdd` failing test, fix at the source. Variants in code
   this change does not own go to the tracker of the profile with the reproduction.
2. Guard the class: keep the final pattern as a rule in the repo (semgrep rule file or CodeQL query
   in the profile path) wired into the pre-PR check, with the known instance as its test case.
3. Report:

```
Root cause: <3 lines> | Manifestations searched: <list>
Pattern: <final pattern path> | iterations: <n> | true/false positives: <a>/<b>
Confirmed variants: <n> (fixed here: <k>, tracker: <m>) | Not covered: <languages, paths, tool limits>
Rule wired in gate: <path> | test case: <path>
```

## Never

- Search only the module where the first bug was.
- Report a match as a vulnerability without the gates; or a clean result from a tool that did not
  run well.
- Send code or telemetry to an outside service without the owner's OK.

## Steps (moved from SKILL.md)

After one confirmed bug or vulnerability, find its siblings in the whole repository.

1. Root cause in 3 lines (what makes it wrong, which conditions, what makes it reachable), then list
   every manifestation: related functions, the null or empty case, the inverted branch, other entry
   points (HTTP, queue, job, CLI, webhook).
2. Exact match first: a pattern that returns only the known instance. Then generalize one element at
   a time (names, literals, arguments, receiver); after each step read every new match and record
   true and false positives. Stop when false positives pass about half; keep the best pattern.
3. Tool by question: `rg` for exact text; semgrep pattern for shape (`--metrics=off`, pinned rules,
   never `--config auto`); semgrep taint or CodeQL for data flow. CodeQL counts only on a database
   whose extraction was checked; zero findings on a bad database is "not covered".
   Optional helpers (installed apart, see `THIRD_PARTY.md` of the repository): the third-party skills
   `semgrep` (ruleset catalog) and `codeql` (database build per platform, query templates).
4. Baseline: semgrep `--baseline-commit <merge base>`; only new results
   enters this change.
5. Each match passes `references/finding-gates.md`; confirmed variants get `debugging`, a red test
   and a fix, or a tracker item with the reproduction when the code is not owned by this change.
6. Close the class: keep the final pattern as a rule in the repo, wired into the pre-PR check, with
   the known instance as its test case.

