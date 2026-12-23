# Ratchet rows and the move that fixes each

Detail moved from `SKILL.md`; the step that cites this file says when to read it.

| Row | Meaning |
|---|---|
| `FAIL: worse` | a codebase metric moved in the wrong direction (coverage down; anything else up); `max_ccn` and `max_module_lines` only above their limit |
| `FAIL: metric no longer measured` | a report that existed in the baseline is missing now |
| `FAIL: over the limit and grew` | a file or function already above the limit got bigger |
| `FAIL: crosses the limit` | a new file or one under the limit went above it |
| `FAIL: module no longer measured` | the file is still in the tree but left the measurement |
| `FAIL: measurement scope changed` | root, extensions or excludes differ from the baseline |
| `FAIL: measured with a looser or no limit` | measure again with the limits of the baseline |
| `FAIL: baseline loosened in this change` | the change edited `baseline.json` toward worse (metric, limit, module or scope), or the branch is behind a target that tightened (`SKILL.md` step 3 item 4) |
| `FAIL: added to the baseline looser than the measurement` | a new entry was written by hand, or the code improved after the `tighten`; run `ratchet.py tighten` again |

| Row | Move |
|---|---|
| coverage down | a test per uncovered rule of the changed lines (`tdd`); never a test with no assertion |
| coverage down only because covered code was deleted | show that the count of uncovered lines did not rise, then test an old uncovered rule in the same change; else the loosening path of step 4 |
| complexity, or a row of `function_delta.py` | Extract Function, Replace Conditional with Polymorphism, guard clauses; area tests after each move |
| module size | Move Function or split by responsibility; module rule still green (`software-architecture` step 6) |
| crosses the limit on a renamed file that was already over it | keep the old name in this change, or split the file in it; else the loosening path of step 4 |
| duplication | extract the shared rule (clean code rule CC-16); search for an existing helper first |
| warnings | fix the warning; a suppression comment counts as a warning in review |

## Sudden growth signal

A ratchet only sees the metrics it measures. A change that makes a module or the whole code base
several times bigger in one step (for example 4k to 26k lines) is a symptom the metrics miss: the
agent probably reinvented infrastructure that a library, the framework or an existing module already
has. Report it as a **warning** (not a FAIL, and never a reason to skip the other rows):

1. Compute lines added against lines before for each module the change touches, and for the whole
   tree; the profile may set the threshold (default: a module that grows past 3x, or a change that
   adds more than 1000 non-blank lines to one module).
2. For each module over the threshold, list the subsystems it now holds that are not its purpose
   (HTTP, parsing, queue, cache, retries, auth) and name the existing library or module that covers
   each one. Reuse comes before reimplementation.
3. Crypto, CSRF protection, rate limits and input escaping are never written by hand: a hand-made
   version in the diff is a Critical finding in `review`, whatever the size.
4. A real reason for the growth (generated code, a vendored file, a ported feature) goes in the
   report in one line.
