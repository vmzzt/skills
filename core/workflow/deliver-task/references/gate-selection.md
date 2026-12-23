# Gate selection: modifiers

The base gates by risk are in `SKILL.md`. A modifier adds gates on top of the base, at any risk. Go
down the table, mark every row that applies, and paste the marked rows with the base gates into the
matrix as the plan of gates. Review sizing: `review.sizing` of the profile (see `SKILL.md`).

| Condition | Adds |
|---|---|
| New or changed screen | G3 `design-first`: passes with `panel.py` exit 0 (or every divergence answered) `canvas.py check --final` exit 0 on the annotated canvas, and approval recorded with its path and sha256, before G4; G6; `frontend-craft` in G5 after the approval; `fidelity.mjs --prototype` OK on the head in G6 and G7 |
| Profile has `quality.baseline` | `quality-gate` in G5 and G7: `ratchet.py check` prints `ratchet: ok` |
| Change only introduces the quality gate and its baseline | `quality-gate` in G5 and G7; the change holds no product code and no `refactor`; `ratchet.py check --introducing` exits 0 |
| New or widened route, persisted data, integration, permission, job or webhook; data migrates | `threat-model` in G2 at any risk; risk at least R2 |
| Bug, CI failure, conflict or review finding | G4: `debugging` finds the root cause, then `tdd` writes the regression test red before the fix |
| Irreversible decision (schema, index, idempotency key, cross-repo contract, state machine, external dependency) | `decision-record` before G5 |
| New module or changed module boundary | `software-architecture` module rule in G4 |
| New module or service, or a boundary moves | `software-architecture` in G1 |
| Task returned from QA | size L; reproduce in the same environment before G1; incident record at close |
| Release or version cut | `delivery-pipeline` in G8 (tag rules V1 to V12) |
| Something that worked before is broken, cause unknown | G4: `debugging` (bisect between tags), then the regression test red first |
| Route, response field or cross-repo contract changes | `api-contract` in G2 and G7; risk at least R2 |
| Schema or stored data changes | `data-evolution` in G2 and again in G7 (Squawk on the migrations of the final diff); risk at least R2; migration of existing data raises to R3 |
| External call, queue, job or retry added or changed | `distributed-systems` in G2 and G4 |
| New failure path | `observability` in G5 and G7 |
| Performance requirement or hot path touched | `observability` (performance) in G2 (budget) and G7 (measurement) |
| CI workflow, feature flag or release mechanics change | `delivery-pipeline` in G8; `secure-review` in G7 (workflow rules) |
| Parser, serializer, normalizer, money or state machine | `tdd` property-based section in G4 |
| Work split across several agents | `plan-and-execute` parallel section in G5 (ownership, worktrees, two-stage review) |
| Third-party content reaches an agent or model | `agent-defense` in G2; `secure-review` step 4 in G7 |
| Fixing a confirmed security finding | `debugging` in G4; `secure-review` with variant hunt in G7 |
| Upgrade of existing dependencies, runtime or framework | a major is risk R3; `dependency-upgrade` in G5 (batches by `upgrade_plan.py`), `supply-chain` and `secure-review` in G7 |
| A new package enters the manifest | risk R3; `supply-chain` verdict in G2, before the package enters; again on the final lockfile in G7 |
| Authentication, session, token or permission model | risk R3; `threat-model` in G2; `secure-coding` in G4 and G5 (`control_plan.py`, ASVS level 3); `secure-review` in G7 |
| Route reachable from outside | risk at least R2; `threat-model` in G2; `api-security-testing` and `secure-coding` in G4 (route tests red); `api-security-testing` (probe, DAST) and `secure-review` in G7 |
| Personal data stored, shown, exported or logged | risk at least R2; `threat-model` in G2; `secure-coding` in G4 (`control_plan.py --traits pii`, theme `privacy`: legal basis, minimization, retention, data subject rights); `secure-review` and `observability` (log scan) in G7 |
| Money or anything spendable moves (balance, payment, refund, credit, coupon) | risk R3; `threat-model` money rule in G2; `secure-coding` (`control_plan.py --traits money`) and `api-security-testing` in G4 and G5; probe `race`, `idempotency` (and `csrf` when a cookie authenticates) and `secure-review` in G7; two REQUIRED matrix rows, double spend and replay, each with its test and probe: G2 does not pass without them |
| A model, agent or RAG answers inside the product | `threat-model` and `agent-defense` in G2; `secure-coding` in G4 (`control_plan.py --traits llm`); `secure-review` with `secure-review/references/llm-top10.md` in G7 |
| Infrastructure as code (Terraform, OpenTofu) | `infrastructure-as-code` in G2, G5 and G7 (saved plan, `plan_summary.py`; any flag raises to R3) |
| Perimeter (firewall, route, load balancer, DNS, endpoint, WAF, NetworkPolicy) or identity (role, access policy, binding, key, trust, RBAC; an alarm or autoscaling policy is not identity) | risk R3; `cloud-security` and `threat-model` in G2, `cloud-security` in G7; owner OK before apply and the way back proven before apply |
| Dockerfile, image or Kubernetes manifest | `containers` in G5 and G7 (hadolint, trivy image and config scan, signature; `containers/references/tools.md`) |
| Deliverable installed on a target (server, VM, device) | `release-install` in G6 before `client-sim`: one build, hash checked on the target, version read back |
| Work continues an open branch or PR | `pr_drift.sh` at intake (estimate); `ship` Step 1 "Update on the base" rules in G8 |
| Fixing the findings of a review round | `review` mode "answering review" in G7; one regression test per finding in G4; review on the delta only |
| Size M or L | `plan-and-execute` first in G4: after the spec (G2) and the design (G3), before the red tests; it reads the matrix when G2 is skipped by risk |
| A billed resource is added or resized, or the task asks how much it costs | `capacity-and-cost` in G2 (cost table, infracost on IaC: monthly cost per environment, unit cost, budget; a price needs source and `as_of`) and in G7 on the final numbers |
| Scanner findings, a CVE or an advisory to triage | `vulnerability-management` in G1 (tier from KEV, EPSS, CVSS and reachability, SLA date) and in G7 (exception file with owner, approver and expiry) |
| README, how-to, runbook or API doc changes | `clear-writing` in G5 and G7 (the text checklist of `clear-writing` on each changed doc; doc-test examples run in CI as written) |
| Any task | clean code rules of `implement` in G5 and G7 (readability); R3 adds the `tdd` mutation check in G7; G2 (R2, R3) holds `test-strategy` (test plan by risk in the spec); G8 holds `work-communication` (PR body, card comment, status) and `clear-writing` (its checklist on each text a human reads) |

## Rules that go with the table

- Two rows that both fit: apply both; the higher risk wins.
- No row fits a fact of the task: pick the closest row, write the fact in the matrix, tell the owner.
- Perimeter and identity rows raise the risk to R3: owner OK and a proven way back before apply.
- Every marked row that names `threat-model` adds it, at any risk (see "The threat model" below).

## Size

| Size | Default (profile `sizes.S`, `sizes.M`, `sizes.L` override) |
|---|---|
| S | 1 repo, up to 2 h, no contract change |
| M | 1 repo, up to 1 day |
| L | more than 1 day, 2 or more repos, or task returned from QA |

## Rules of the base table

- The risk is never lower than the `minimum` of `fast-lane/scripts/risk_scan.py` when the task has a
  diff (at intake there is no diff: `deliver-task` Step 1 item 4 compares the planned files with its globs; first run on the first WIP commit, again
  before G7, with `--base origin/<base>`): a verified T7 change to a CI workflow is R3 even when the
  effect table reads lower. The reviewer receives that minimum and takes the higher level.
- G2 is out of the plan only at R0 or R1 and when no row above adds it. `check_matrix.py
  --g2-skipped` refuses a matrix whose `Risk:` line reads R2 or R3, whose `Gates:` line lists G2, or
  a money change (`--money`).
- G2 by the written request of the owner: `check_matrix.py` accepts it when each item brings rule, value and proof in
  the words of the text, with the link and the hash (`requirements-matrix.md`), and nobody waits for an OK. `spec-bdd`
  writes a file when any of the three holds (R3, money, another system): the `External effect:` line, and `## Writes` closed
  when there is an effect; the script refuses the code without it. None of the three: other skills that ask for
  `--spec <spec>` run without it. What a row of the table adds to G2 (`threat-model`, `api-contract`, `supply-chain` and others) still runs, and `--money` still
  asks its two rows. A request of anyone but the owner, or a text that changed, is not this path.
- The threat model: `threat-model` enters G2, at any risk, when a marked row names it: new surface,
  authentication, outside route, personal data, money that moves, model in the product, perimeter or
  identity. A longer session is the authentication row, even with no new surface. No such row: no
  `threat-model`; a logic-only R3 fix keeps mutation on changed files, the three review seats (Security runs `secure-review`)
  and the owner OK to merge.
- Money: a path that moves money (spend, transfer, refund, credit) is R3 and the matrix holds two
  required rows, double spend and replay, each with its test and black-box check (`../tdd/references/money.md`).
  A calculation fix that moves nothing new is R3 without those two rows and without `threat-model`;
  write `pure logic: <fact>` in the matrix.
- Review sizing (`review.sizing`): `by_risk` (default) uses the G7 column; `by_size` gives S the R1
  review, M the R2 review, L the R3 review. R3 risk always keeps the R3 review and R2 risk never drops below the R2 review.
- Size changes depth: S has no spec cold review and one slice; M has 1 reviewer on matrix and spec and
  estimates per gate in 30 min steps; L has a full cold review and slices of at most 1 day, each
  closed by a review on the slice delta.
- Special paths (investigation only, change without PR, infra only, someone else's PR, answer to
  review, multi-repo): `references/special-paths.md`.

