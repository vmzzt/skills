# Team guide: AI-assisted development with these skills

For developers, reviewers, QA and leads who work next to coding agents that use this repository.
Portuguese: `TEAM-GUIDE.pt-BR.md`. Agents read `../START.md` instead.

## 1. The idea in five lines

1. The agent writes most of the code; people decide what to build, approve the plan, and accept the
   proof.
2. Every task goes through the same gates (G0 to G8). The size and risk of the task decide which gates
   run, by a script, not by mood.
3. Nothing is "done" without evidence you can open: a script that checks the real environment, a
   screenshot, a test that fails without the fix.
4. Whoever wrote the code never approves it: a separate agent reviews it, another one uses the build
   as a client, and a human gives the final OK.
5. Every bug becomes a test, and every defect a human reviewer finds becomes a line of the review
   rubric, so the same mistake is caught earlier next time.

## 2. The path of a task

Core: 44 skills in 7 families: workflow 17, quality 5, design 2, security 7, architecture 6, infrastructure 4, communication 3. The gates pick them; nobody needs to know all of them on day one.

Two lanes. Small daily work (a modal, a form, a tweak of up to one day) goes through `fast-lane`:
short impact map, minimal change, the CI commands on the area, a 10-item checklist, a small PR. Any
trigger (vulnerability, external API version, data migration, auth, payment, personal data, infra,
new dependency, ambiguous requirement, large change) moves it to the slow lane, `deliver-task`, the
path below. `START.md` has the decision table.

| Step | What happens | Who decides | What you see |
|---|---|---|---|
| Intake | The task, from any source (card, chat, meeting), becomes a brief of 10 fields; a vague task gets discovery in the repository and its recent PRs, and questions | the owner approves the brief | the card description, rewritten |
| Gates chosen | Size S, M or L and risk R0 to R3 pick the gates | the gate table; the owner sees the list | a list of gates in the card |
| Finish line (G0) | The goal written as a script that checks the real environment | the owner | the script and its first red run |
| Impact and spec (G1, G2) | Every consumer of what changes; scenarios in Given/When/Then | the owner approves the spec | the matrix and the scenarios |
| Design (G3) | Screens only: three HTML prototypes, the owner picks; the pick becomes an annotated canvas (every screen and state, notes for the coder), a usability panel of three cheap evaluators reviews it; the approval freezes the canvas | the owner | the approved canvas, its coverage matrix and the panel report |
| Tests and code (G4, G5) | Red tests first, minimal code, clean code under green; the quality ratchet says no metric got worse | the agent | the PR diff and `ratchet: ok` |
| Install and client (G6) | One build is installed on its target and proven there; a separate agent uses it as a user | the evidence | the install receipt and screenshots per step |
| Review (G7) | Independent reviewers sized by risk, security for R3 | the findings | the review record |
| Delivery (G8) | PR, card, CI, PR watch until merge, smoke after merge | the owner at the OK points | the PR and the report |

## 3. What changes for each role

**Developer.** You write less boilerplate and more briefs, scenarios and reviews. Your PRs are
smaller: one task, one PR, born ready for review. When the agent asks a question in the brief, it is
asking about a business rule nobody wrote down: answer it there, not in a chat that gets lost.

**Reviewer.** You receive PRs that already passed an independent review and a client run. Review the
decisions, not the formatting: the PR body lists "Decisions to confirm". A defect you find that the
agent missed becomes a rubric line; tell the owner so it enters. When you review a junior's PR with the
agent's help, the agent drafts the feedback (what happens, why it matters, how to fix, how to check);
you send it.

**QA.** Every card that comes back from you is recorded with its cause and the gate that should have
caught it. The test script the agent leaves on the card is the one it ran; run it in your environment.
The test plan of each R2 and R3 task comes from `test-strategy` (types by risk, quarantine with an
expiry); read it in the spec and ask for the type you miss.

**Lead.** You set the profile: commands, OK points, limits (open PRs per person, cost per task, days a
PR may wait). The limits are numbers; the agent stops at them and asks.
Cost of a new resource comes as a table from `capacity-and-cost` (price with source and date), and
the order and deadline of each vulnerability from `vulnerability-management` (tier and SLA); you
approve the budget and each exception.

**Everyone who writes.** Every text the agent drafts for a person (PR, card update, review comment,
time log, status, e-mail, chat, bad news, request) has a fixed shape (`work-communication`) and short,
active sentences with the point first (`clear-writing`, house rules from ASD-STE100 and Smart
Brevity). Your own text can go through the same check: Vale with the house style. The agent drafts; you send.

## 4. Rules that protect the team

- **Work in progress has a ceiling.** At the profile limit of open PRs, the next action is the oldest
  PR, not a new task. A PR that waits drifts; the drift script measures it daily.
- **Update early, and only what changed.** A branch is updated while the conflict is small; after an
  update, only what the update touched is checked again.
- **A push to a PR in review tells the reviewer first.**
- **Every environment has every config key** the change reads, checked by script before the PR.
- **Merged is not working.** Smoke in each environment QA uses, on the day of the deploy.
- **Quality only goes up.** No metric may get worse in a PR (the ratchet gate).
- **Cost has a ceiling per task.** At 80% the agent warns; at 100% it stops and asks.
- **A process repeated three times becomes a script.** Judgment stays for decisions.
- **The server is the barrier.** Local pre-commit hooks (gitleaks, the profile gate) and mature
  scanners catch mistakes early; branch protection and a required status check on the
  server stop what gets past them. The lead turns both on before the first agent PR.

## 5. What a human always approves

The profile lists the OK points. The default: the spec, the exit package (push, PR, tracker comment,
team messages), the merge of R3 changes, production deploy, tags and versions, and anything
destructive. The agent waits in the state `awaiting owner OK` and takes the next task; it never
proceeds without the OK.

## 6. How to start in a project

1. Copy `profiles/_template/minimal.md` to `.agent/profile.md` and fill the 8 required lines.
2. Install the skills (`README.md`, Quickstart).
3. Give the agent a first small task: "deliver this task: ...". Read its gate list, its matrix and its
   finish line before the first commit. Correct the profile where it guessed.
4. After 3 tasks, compare estimated and real in `records.deliveries` and adjust the limits.

## 7. Glossary

| Term | Meaning |
|---|---|
| Gate | a checkpoint with evidence; no evidence, no next gate |
| Finish line | the goal as a script that observes the real environment |
| Matrix | the per-task file with each requirement, its proof and its evidence |
| Owner | the human who approves at the OK points |
| Conductor | the agent that drives the task and keeps the final judgment |
| Ratchet | a gate that fails when any quality metric gets worse |
| Drift | how far a branch fell behind its base, and which files now conflict |
