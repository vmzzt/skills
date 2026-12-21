---
name: secure-coding
description: >-
  Writes security controls into code while implementing: input, output, injection, authn, authz with
  owner and tenant, session, CSRF, OAuth and OIDC, race and double spend inside a route (lock,
  idempotency key of an endpoint), resource limits, crypto, secrets, privacy, errors and logs,
  upload, SSRF, deserialization, LLM. Per control: do, typical error, test that is born; ASVS 5.0 by
  risk, OWASP Top 10, CWE. Gatilhos: "implementa de forma segura", "como faço isso de forma segura",
  "valida a entrada", "hash de senha", "checa o dono do recurso", "evita gasto duplo", "ASVS".
---

# secure-coding

Commands here run as `"$SKILLS_DIR/<skill>/scripts/<file>"`. If `$SKILLS_DIR` is unset (a subagent, a fresh shell), run first `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`: the folder that holds this skill and its siblings, taken from the path as loaded (never `..`, `cd` or `realpath`: the skill folder is a symlink into its group).

The control is written once, in the right place, with the test that proves it. This skill is the
"how" of security during G4 and G5: `threat-model` says what can go wrong, this skill says what the
code does about it, `api-security-testing` proves routes from the outside, `secure-review` verifies
at the end. It never replaces the framework's own mechanism: use the guard, the ORM parameter, the
template auto-escape, the vetted library; write by hand only the glue.

## Step 0. Inputs

1. Project profile: `stack.adapter` (`../_adapters/<language>/security.md`: the checklist and the idioms
   of the stack) and its House rules: ASVS level when raised (default `references/top10-asvs-map.md`),
   sensitive-data classes, log mask list. A class or mask list not written there: read the code, then ask once.
2. Risk (R0 to R3) and modifiers of the task (`deliver-task`), the threat model rows when one exists.
3. The code around the change: how this repository already does auth, validation, errors, logging.
   Reuse the existing control; a second way to do the same control is a finding.

Roles: `standard` implements controls already listed; `strong` chooses a control the repository does
not have yet, and anything in crypto, auth or tenant isolation.

## Step 1. Plan the controls (`scripts/control_plan.py`)

```bash
"$SKILLS_DIR/secure-coding/scripts/control_plan.py" --risk R2 --traits public-api,pii
"$SKILLS_DIR/secure-coding/scripts/control_plan.py" --risk R3 --themes authz,session --json
"$SKILLS_DIR/secure-coding/scripts/control_plan.py" --list   # the names of the themes and traits
```

The ASVS 5.0 level follows the risk: R0 none, R1 level 1, R2 level 2, R3 level 3 on the themes the
change touches. The script prints, per theme, the ASVS requirement ids at that level, the OWASP Top 10
2025 and 2021 categories, the CWE ids and the test that is born. Paste it in the plan; each test goes
to `tdd` as a red test before the code. Map and level rules: `references/top10-asvs-map.md`.

A trait brings every theme it may reach. A test, or a clause of one, that the change cannot reach stays
in the plan as `not applicable: <why, with file:line>`: never dropped in silence, never an empty test.
The reviewer checks each such line.

## Step 2. Controls by theme

For each theme of the plan, read its row in "Rule per theme", the first section of
`references/controls.md` (do, typical error, test that is born), then the section of the theme there
for the variants and the test shape.

A desktop app that runs on the user's machine also walks `references/desktop-local.md`; a mobile app,
the section "Mobile client" of `references/controls.md`.

## Step 3. Stack checklist

Read `../_adapters/<language>/security.md` for the stack of the change (TypeScript with Nest, Python
with FastAPI, Rust, C# with ASP.NET Core): the idiom for each theme, the unsafe APIs to grep for, and
the test shape. Unsafe API found in the diff without a justification comment and a test: fix it now.

## Step 4. Tests and evidence

- Every test of step 1 not marked `not applicable` is written red first (`tdd`), at the cheapest layer that proves it: unit for a
  validator or a crypto wrapper, integration through the real router and guard for authorization
  (a guard proven only with a mock proves nothing about the wiring).
- Authorization tests always pair a denial with a positive control on the same request.
- Route-level checks (BOLA, BFLA, mass assignment, CORS, headers) also go to the black-box checks of
  `api-security-testing`.
- The plan output, the test names and their red run go to the matrix of the task.

## Never

- Invent crypto, a token format, a password hash or a sanitizer.
- Take identity, role, tenant or owner from the client.
- Add a fallback value for a secret, or a `try/catch` that turns a security failure into success.
- Disable TLS verification, CSRF protection or output encoding "for now".
- Send source code or data of a client or third party to an external service (classifier, outside
  LLM, text paste site, online translator, SaaS scanner) without the explicit approval of its owner
  (`references/controls.md`, "Data leaving the boundary").

## Go

`control_plan.py` output in the plan; each listed test exists, failed before the code and passes
after, or carries its `not applicable: <why>` line; no unsafe API of the adapter list in the diff without a justified, tested exception; the
existing control of the repository reused, not duplicated.
