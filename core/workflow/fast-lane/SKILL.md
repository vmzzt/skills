---
name: fast-lane
description: >-
  Fast lane for small everyday work (a modal, a form field, a button, a sort order, a loading state,
  a query param or logged-in endpoint like its neighbor, a tweak of up to one day): short impact
  map, minimal change, red test for a bug, CI commands, checklist, small PR. NOT for a public route,
  personal data a role did not see (CPF to another role, export), tenant or permission filter,
  login, money, a vulnerability, a webhook or a migration: deliver-task, even when called "ajuste
  rápido". Gatilhos "ajusta o modal", "adiciona campo no formulário", "endpoint igual ao vizinho",
  "ajuste rápido".
---

# fast-lane

Small work done right in few tokens. One trigger of Step 2 is enough to leave; never argue a trigger away.

Lane line: the first line of your first message after loading this skill, before any edit, is
`fast lane` or `slow lane: <trigger>`; the final report opens with the same line. A run with no
lane line in its text failed this skill, whatever the code does.

## Step 1. Read the task and the profile

1. Read `.agent/profile.md` (or `## Profile` in the root `CLAUDE.md` or `AGENTS.md`): CI commands,
   tracker of the profile, PR pattern. No profile: read the CI workflow file of the repository
   (`.github/workflows/*`, `.gitlab-ci.yml` or equivalent) for the commands.
2. Write the task in 2 lines: what changes, how it is proven. Cannot write it in 2 lines: slow lane.

## Step 2. Triggers for the slow lane

Any line true sends the task to `deliver-task`. Check each against the task text and the files it
touches.

| # | Trigger | How to check |
|---|---|---|
| 1 | Fix of a security vulnerability or advisory | the task cites a CVE, a scanner finding or a report |
| 2 | Version change of an external API or SDK (v1 to v2) | a base URL, API version or client major changes |
| 3 | Schema change or migration of stored data | a migration file or a model or table definition changes |
| 4 | Authentication, session, token, permission or tenant | the diff touches auth middleware, guards, roles or policies |
| 5 | Money: payment, balance, refund, credit, coupon, price | the area holds a money amount or a payment client |
| 6 | Personal data reaches a new audience or sink | a role, user or system that did not see it before gets it (another role, export, report, log, analytics, third party), or a government id, health, financial or precise location field enters. A contact field the person edits on their own record, behind the existing guard, is not this trigger (Step 6 lines 2 and 4 still apply) |
| 7 | Infrastructure, CI workflow, container, network or identity | a change under IaC, `Dockerfile`, manifests, pipeline files or cloud roles |
| 8 | New runtime dependency, or a major upgrade | the manifest gains a package or a package changes its major version |
| 9 | Ambiguous requirement | two readings of the task give different behavior, or a business value no source states |
| 10 | Large change | more than 1 day, more than 1 repository, a public contract change, or about 300 changed lines |
| 11 | Public route, webhook, job or external integration | a new handler reachable without login (also when it copies a public neighbor) or without the guard of its neighbors, a consumer, or a call to an outside service |
| 12 | Task returned from QA or a production incident | the card says so, or users are harmed now (`incident-response`) |
| 13 | Hard to reverse | a backfill or transformation of stored data, `DROP`, `TRUNCATE`, a mass `DELETE`, a change to retention or purge, a mass send to the outside |
| 14 | A test or check gets weaker | a test file removed; a new skip, `xfail`, `.only`, `.todo` or `@Disabled`; a new `noqa`, `type: ignore`, `ts-ignore` or `eslint-disable`; a lower coverage threshold |

When there is a diff, run `"$SKILLS_DIR/fast-lane/scripts/risk_scan.py" --base origin/<base>` first,
on a local WIP commit of the task branch. The WIP commit is local only (never pushed), needs no owner OK,
passes the hooks (never skipped) and uses the profile author; it is amended or squashed into the exit
package before the push the owner approves.
Its verified signals cannot be argued away: each one is a trigger above, by its row number. A hint is
confirmed by reading the change, or it stays a trigger. A `pii_paths` file is
such a hint for row 6: read who sees it and where it goes. Exit 2 (scan failed) means treat the task as
slow lane; exit 3 (tracked or untracked non-doc work not committed) means commit only the task's own files as a WIP and scan again; remove or gitignore stray files (build output, scratch, logs) and never commit files the task did not create. Still exit 3 because of someone else's edit that must stay: never commit, revert or stash it; open a fresh worktree at the task's WIP commit with a detached HEAD (`git worktree add --detach <path> <WIP sha>`; git refuses a second worktree of a branch in use) and scan there with `--repo <path>`; remove it after. The task and the foreign edit share a file: stop and ask the owner. It routes work to a lane, never a security verdict: zero
signals means no known signal, and every row above is still read. The `.agent/risk-paths.json` format
and the default paths are in `references/risk-paths.md`.

None true: `fast lane`. A new logged-in endpoint that copies a neighbor (same auth guard, same pattern,
no trigger above) stays in the fast lane; Step 6 line 2 checks its authorization. A trigger found later, mid-work: stop, say `slow lane: <trigger>`, hand the
diff and notes to `deliver-task`.

Hand-off on a trigger: write 3 lines for `deliver-task` (the request as given, the trigger with its
evidence, what is still to measure or decide) and change no code. A safer path the slow lane should
weigh (an index instead of removing a filter) is named, never applied.

## Step 3. Short impact map

At most 10 minutes. Write 3 lines in the PR notes.

1. Who uses what changes: `grep -rn "<symbol or route>"` over the repository (and sibling repos of
   the profile when the symbol is a contract). List each caller.
2. Tests that touch it: grep the test folders for the symbol, the route or the component.
3. Business rule: read the README, `docs/` and the comments near the code for a rule on this area.
   A rule found that the change could break: cite it and keep it, or go to the slow lane (trigger 9).

## Step 4. Minimal change and the test

1. Change only what the task needs. No refactor on the side, no rename, no formatting of other lines.
2. Run every test command with a time bound (`timeout 300 <cmd>`) and never in watch mode. A test
   frees what it opened (server, connection) in `afterEach` or `finally`, never after an assertion,
   so a red run ends instead of hanging. A run that hangs is read once, then fixed, never waited on again.
3. Bug: write the test that reproduces it first, run it, see it fail for the reported reason, then
   fix, then see it pass. Paste both runs (red and green) in the PR.
4. New behavior: one test per behavior the task states, at the lowest layer that proves it.
5. Follow the conventions of the neighbor files (names, error handling, folder) and keep the
   existing structure of what the user sees: a new field or mode reuses the component and markup
   already there. The language adapter
   `../_adapters/<language>/README.md` gives the commands.

## Step 5. Run the CI commands on the area

Run the SAME commands the CI runs (lint, typecheck, tests), scoped to the changed area when the tool
allows it (path, project or test filter). Never a different linter or a looser flag than CI. Every
command exits 0 before the PR. A red command unrelated to the change: say so with the output, do not
fix it here. The mature scanners (secrets, dependencies, static analysis) run in pre-commit and CI;
never skip a hook (`--no-verify` is forbidden).

## Step 6. Essential checklist

Answer each line with `ok`, `n/a` or the fix made. One `no` that the task cannot fix: slow lane.

1. Every input from outside (body, query, path, header, form) is validated by type, size and format.
2. Every changed route checks the authorization of the caller on the object (not only login).
3. No secret, token or key in code, test, fixture, log or commit.
4. No personal data in a log, an error message or an analytics event.
5. Errors to the client carry no stack, SQL, internal path or version.
6. Queries use parameters or the ORM binding; no string concatenation with input.
7. No new dependency (trigger 8).
8. Front: label on every field, keyboard reach, visible focus, contrast of new colors (WCAG 2.2 AA).
9. No break of an API contract: no removed or renamed field, no new required input, same status codes.
10. Business rule of Step 3 still holds, proven by a test or cited.
11. Each scan hint (row 6 from `pii_paths` included) is answered in the PR body: confirmed or ruled out with the reason.

## Step 7. Small PR

1. One PR, one purpose, title in the pattern of the profile.
2. Body: what changed and why (2 lines), before and after (screenshot for a screen, request and
   response or test output for a back change), the Step 3 lines, the Step 6 checklist, the commands
   of Step 5 with exit 0.
3. Before the PR, one independent pass on the diff by another agent (`review` at R0 or R1), recorded
   with `review_record.py` against the diff hash of this code state (`ship` section "Fast-lane PR" item 1). The author's checklist never replaces it.
4. Text follows `clear-writing`. No AI mark. Push and the tracker of the profile only at the OK
   points of the profile (`ship` owns the PR mechanics; its section "Fast-lane PR" says which
   preconditions apply here and what replaces the matrix).

## Never

- Start in the fast lane a task that matches a trigger of Step 2.
- Skip the red run of a bug test, or report "tested" without the command and where it ran.
- Run a command different from the CI to get a green result.
