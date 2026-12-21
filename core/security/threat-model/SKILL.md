---
name: threat-model
description: >-
  Lightweight threat modeling (STRIDE per trust boundary plus abuse cases) before a new attack
  surface: threat, control with file:line, gap, severity, tests to write; a critical gap without a
  test blocks. deliver-task runs it first when a task creates a public route, webhook, upload, data
  export, integration, job or permission; alone when the ask is the model itself, before coding.
  Only a logged-in endpoint with its neighbor's guard is fast-lane. Gatilhos: "modelagem de
  ameaças", "threat model", "STRIDE", "o que pode dar errado", "what could go wrong". Scanners:
  secure-review.
---

# threat-model

Commands here run as `"$SKILLS_DIR/<skill>/scripts/<file>"`. If `$SKILLS_DIR` is unset (a subagent, a fresh shell), run first `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`: the folder that holds this skill and its siblings, taken from the path as loaded (never `..`, `cd` or `realpath`: the skill folder is a symlink into its group).

Security enters at the design, not at the review. In minutes, this produces what a reviewer would
check later: where the trust boundaries are (checked with STRIDE), who can abuse them, which control already exists in the
repo and which is missing. No theory: every row points to `file:line` of a control or says "does not
exist". Owner of the security half of gate G2 (NIST SSDF PW.1.1: risk modeling before the design).
Its table feeds `spec-bdd` (security scenarios), `secure-coding` (the controls to write),
`api-security-testing` (black-box route checks), `tdd` (tests that are born), `secure-review` (what to verify)
and the change description.

## Step 0. When it is required

Required when the change creates or alters any of: route or endpoint, input object or schema,
persisted field (especially personal data, secrets, money, identity), external integration or webhook,
background job or queue consumer, permission, role or tenant scoping, file upload or download,
agent tool that acts on external data, build or release pipeline (who can change what ships).
Optional for internal refactors with no new surface. The one fast-lane case (`fast-lane` step 2):
an endpoint behind the same authentication guard as its neighbor, with no public access, new data
class, integration or permission; a public route that copies a public neighbor is still a new
surface and is modeled here. A new dependency alone goes to `supply-chain`,
not here.

## Step 1. Inputs

1. Project profile: `stack.adapter`, `review.team_rubric`, `records.threat_models` (default
   `docs/threat-models/`), `records.incidents` and `records.reviews` (known past findings).
2. The scenarios of the change (`spec-bdd`) and the impact map (`impact-map`).
3. The code: route definitions, guards, validation, data access, logging and audit, config.

Roles: `strong` writes the model and judges severity; `mechanical` collects controls (grep for guards,
validators, rate limiters, masking lists) and past findings.

## Step 2. Draw the target in 6 lines

1. **Assets:** what data enters, leaves and stays (personal data, secrets, money, identity, files).
2. **Actors:** anonymous, authenticated user, elevated user, API key or service key, internal service
   (service token, workload identity), external provider (webhook, integration), operator, AI agent
   acting on behalf of a user.
3. **Trust boundaries:** where the actor changes (public to authenticated, client to server, service
   to service, ours to third party, user data to agent instructions). Each boundary is a table row group.
4. **Flow:** input, validation, authorization, rule, persistence, event or side effect, response.
5. **State:** the state machine involved (statuses, out-of-order events, replay, concurrency).
6. **Already exploited here:** past findings in the same repo or module (grep `records.incidents` and `records.reviews`).
   What was exploited before is checked first.

## Step 3. STRIDE per boundary

For each boundary, ask the six questions and look for the control in the code:

Spoofing, Tampering, Repudiation, Information disclosure, Denial of service, Elevation of privilege: question and typical control of each in `references/tables.md`; cite file:line of the control found.

Checklist of questions, one block per boundary type (read its headings): `references/stride-checklist.md`. For a build or release boundary, also walk the SLSA threats
(source, build, dependency, distribution) of `secure-review/references/ssdf-slsa.md`.

## Step 4. Abuse cases

Write 3 to 6 stories: "As <actor>, I want <abuse> to <gain>". Always consider: replay of the same
event, out-of-order event, two concurrent writes on the same resource, id of another user or tenant,
empty or malformed body that still advances state, webhook from a fake origin, unbounded retry,
identifier with special characters colliding with an internal suffix, external text that contains
instructions for an agent. Each story points to the table row that covers it or becomes a gap.

## Step 5. Severity

- **Critical:** authentication missing or spoofable (a route with no guard that is not public on purpose,
  a webhook with no verified signature), authorization, tenant isolation, secret exposure, money, audit
  trail removed, injection reachable from input, remote code or command execution, agent executing
  instructions from external data.
- **Important:** input limits, masking, rate limit, logging of sensitive data, missing alert. A personal
  field missing from the log mask is a gap; its legal basis and record of processing are requirements.
- **Optional:** hardening with no direct exploit path.

A Critical gap without a test that is born does not pass: it becomes a plan item and a scenario. An
Important gap is fixed in this change, or gets a tracker item with owner and date, or is a risk the owner
accepts with an expiry; never silence.

**Money rule.** When an asset of step 2 is money or anything spendable (balance, payment, refund,
credit, coupon, quota, stock with a price), the table always holds these rows, severity Critical,
even when a control exists. Each one also becomes a requirement line of the task matrix
(`deliver-task`) with its test and its black-box check:

| Row | Test that is born (integration, real database) | Black-box check (`api-security-testing`) |
|---|---|---|
| Double spend (concurrency) | N (at least 10) parallel spends of one balance: one success, N-1 refusals, balance read back = start minus one amount | `race` with `verify` on the balance |
| Replay (idempotency) | same idempotency key repeated: one effect and the same response; same key with another body: 409 or 422 | `idempotency` with `verify` and `conflict_body` |
| Forged request (CSRF), when the credential is a cookie | POST with the cookie and no anti-forgery token, or a foreign Origin: 403 and no change | `csrf` |

The controls come from `"$SKILLS_DIR/secure-coding/scripts/control_plan.py" --risk R3 --traits money`
(themes concurrency, csrf,
resource, session besides input, authz and errors-logs). A money change without both the
concurrency and the idempotency row, each with its test, does not pass G2.

## Step 6. The table

Fill the template of `references/tables.md` (rows per boundary, new sensitive data, new route, already exploited, OWASP Top 10:2025 mapping, controls to write, money rows).

## Step 7. Tests that are born

Each gap and each Critical control gets a test, written red first (`tdd`):

Test shape per threat type (auth, tenant, webhook, replay, concurrency, CSRF, personal data, LLM, input limits, disclosure, repudiation, prompt injection): `references/tables.md`.

Route rows (BOLA, BFLA, mass assignment, rate limit, SSRF, race, idempotency, CSRF) also become black-box checks of
`api-security-testing`, so the same threat is proven in the suite and on the built service.

## Step 8. Output and storage

The table, the abuse cases and the list of tests go to: the plan of the change, the security section
of the change description, and `records.threat_models` (dated file
`<date>-<repo>-<slug>.md`) when the change creates a route, sensitive data or an integration.

When the repo keeps a living inventory of its security boundaries, update it in the same change from
`references/security-boundaries.md`: one row per guard with the code that enforces it, the adversarial
test that fails without the guard (with a legitimate control that passes), and the coverage (strong,
partial, future). Touching the code of a row means extending its test and its row in the same PR;
`secure-review` Step 3 flags the diff that does not.

No exploit code, no real attack payload, no production data: this is design, not penetration testing.
