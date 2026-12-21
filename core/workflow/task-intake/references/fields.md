# The 10 fields of the brief

Detail moved from `SKILL.md`; the step that cites this file says when to read it.

| Field | What it holds | Test of a good value |
|---|---|---|
| Objective | the result in one sentence | names a user or system and a state change |
| Why | the problem or value behind it | a fact (incident, request, metric), not "improve" |
| Today | current behavior or repro | steps or file:line that show it |
| Expected | behavior after the change | an observable value, screen or response |
| Scope | what changes | list of items, each testable |
| Out of scope | what explicitly does not change | at least one item, or "nothing excluded: <reason>" |
| Consumers | who reads or calls what changes | screens, jobs, repos, partners, with file:line when known |
| Contract and data | routes, payloads, schemas, stored data, env per environment | names, not "the API" |
| Proof | how the owner will see it working | an environment and a check (the seed of `finish-line`) |
| Rollout and rollback | order of deploy, flag, way back | a step list, or "revert only: <why that is safe>" |

## Reporter claims and reproduction class

When the task starts from a report (customer, support, scanner, issue), keep six things apart in the
Today field: observed, expected, environment, steps, the reporter's diagnosis and the reporter's
proposed fix. The diagnosis and the proposal are claims, never requirements: they enter Scope only
after the owner confirms them against evidence. Tag the whole report with one class:

| Class | Meaning |
|---|---|
| Confirmed | reproduced here, steps and output recorded |
| Confirmed by inspection | the code proves it, nothing was run |
| Plausible | fits the code, not shown |
| Not reproduced | tried in the reported state, did not happen |
| Insufficient information | cannot be tried yet; the missing data becomes a question in Step 4 |

Only the first two may fill Expected with a changed behavior without asking the owner.

## Discovery (only when Step 2 printed DISCOVER)

Read-only. Role `mechanical` collects, the conductor concludes. Time box: `limits.discovery_min`
(default 45 min); at the box, stop and ask the owner with what you have.

1. Repository orientation: README, `AGENTS.md` or `CLAUDE.md`, docs of the module the sources name,
   the rules index lines for the theme (`records.rules_index`). Each fact fills a field with
   `[repo path:line]`.
2. Recent history: save the recent PRs of the repository; the digest keeps those of the area:

   `gh pr list --state all --limit 100 --json number,title,state,createdAt,mergedAt,mergeable,files,comments,reviews > prs.json`,
   then `"$SKILLS_DIR/task-intake/scripts/pr_digest.py" prs.json --paths <dir-or-file>` (another host: export the same fields). Fewer than 5 PRs in
   the area: say so in the brief, a thin digest shows no house rule. Use the digest to fill three
   things: house rules the reviewers repeat (they become scope or proof items), files that conflict
   often (they go to the estimate), and the previous PR on the same theme (its description is a model).
3. How the repo talks to others: run `impact-map` Step 2 on the names the sources mention (routes,
   events, tables, env keys). Each consumer outside the repo fills Consumers with file:line.
4. Business rule: where the rule lives today (code, test, doc) and which test guards it. No source and
   no code states it: it becomes a question in Step 4, never a guess.

Rerun `check_brief.py --stage draft` until it prints `READY`, or until only questions remain.
