# Code maturity scorecard

Use when the owner asks how mature a codebase is, before an audit, or before taking over a project.
Each category gets a score with evidence (file:line, command output, document path). A score
without evidence is not reported.

## Scale

| Score | Meaning |
|---|---|
| 0 Missing | not present |
| 1 Weak | present with significant gaps; any single "weak" criterion caps the category here |
| 2 Moderate | adequate; some criteria of the next level unmet |
| 3 Satisfactory | all moderate criteria met and most satisfactory ones |
| 4 Strong | satisfactory plus practices that would be cited as an example |

## Categories

| # | Category | Look for |
|---|---|---|
| 1 | Arithmetic and data precision | money in minor units, rounding rule written and tested (`../../../quality/tdd/references/money.md`), overflow and bounds handled, units explicit |
| 2 | Auditing and observability | audit events for privileged actions, structured logs without personal data, alerts tied to SLOs, incident runbook (`observability`) |
| 3 | Authentication and access control | permission checked on the server per route, tenant scope, role separation, tests that prove denial, key and secret rotation path |
| 4 | Complexity management | module rule enforced (`software-architecture` step 6), function size, duplication, cyclic dependencies, dead code |
| 5 | Dependencies and supply chain | lockfile, audit in the gate, pinned actions and images, whole-tree audit (`secure-review/references/dependencies.md`) |
| 6 | Documentation and decisions | README that runs, decision records, glossary, contracts documented next to code |
| 7 | Change safety | branch protection, review rule, CI gate, flags, rollback written, tags per release (`delivery-pipeline`) |
| 8 | Data handling | migrations reversible or expand and contract, backups restored in a test, retention rule (`data-evolution`) |
| 9 | Testing and verification | pyramid by layer, regression tests per bug, flaky rate, property and mutation where they pay (`tdd` steps 8 and 9) |

Add a category only when the product needs it (for example, offline sync or update channel), and
say why.

## Report

```
Executive summary: overall picture in 3 lines, the 2 strongest and 2 weakest categories.
| # | Category | Score | Evidence | Main gap |
Improvement roadmap: tasks ordered by score gain per agent hour (`plan-and-execute`), each with
the evidence that will show the new score.
```

Interview the owner only for what the code cannot show (incident history, who can deploy); mark
those rows "owner said" and date them.
