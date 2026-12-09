# Ratchet rows and the move that fixes each

Detail moved from `SKILL.md`; the step that cites this file says when to read it.

| Row | Meaning |
|---|---|
| `FAIL: worse` | a codebase metric moved in the wrong direction (coverage down; anything else up) |
| `FAIL: metric no longer measured` | a report that existed in the baseline is missing now |
| `FAIL: over the limit and grew` | a file or function already above the limit got bigger |
| `FAIL: crosses the limit` | a new file or one under the limit went above it |
| `FAIL: baseline loosened in this change` | the change edited `baseline.json` toward worse |

| Row | Move |
|---|---|
| coverage down | a test per uncovered rule of the changed lines (`tdd`); never a test with no assertion |
| complexity | Extract Function, Replace Conditional with Polymorphism, guard clauses; area tests after each move |
| module size | Move Function or split by responsibility; module rule still green (`software-architecture` step 6) |
| duplication | extract the shared rule (clean code rule CC-16); search for an existing helper first |
| warnings | fix the warning; a suppression comment counts as a warning in review |
