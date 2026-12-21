---
name: api-security-testing
description: >-
  Automated security tests per API route from the OWASP API Security Top 10 2023: BOLA by swapping
  the owner, BFLA, mass assignment, JWT forgery, double spend (race), idempotency, CSRF, rate limit,
  SSRF; CORS, headers, cookies; passive DAST (ZAP). Use when a route needs tests that prove it denies
  what it must. Siblings of a confirmed bug are secure-review. Gatilhos: "escreve o teste de IDOR",
  "testa a segurança da API", "BOLA", "roda o ZAP", "prova que transferências em paralelo debitam uma
  vez", "test the API for broken authorization".
---

# api-security-testing

A route is secure when a test proves it refuses what it must, with the actor swapped. This skill turns
each OWASP API Top 10 risk into a repeatable test per route: unit or integration tests in the
project's own suite (born red in `tdd`) plus black-box HTTP tests against the built service, and a
passive DAST baseline. It runs against an environment you own; never production data, never a third
party's system.

Owner of: the API part of G4 (route tests red first) and of G6/G7 (black-box tests and baseline on the
distributed build). `client-sim` runs the black-box tests in its journeys; `secure-review` asks for
its results at R2 and R3.

## Step 0. Inputs

1. Project profile: `environments.local` or `environments.staging` (base URL), `environments.test_accounts_env`
   (NAME of the variable with the test actors). How actors get credentials (seed, token endpoint), rate
   limit, page size and CORS origins: the code and its config; the policy behind them and a ZAP rules
   file: House rules of the profile, else ask once.
2. Route inventory: the OpenAPI document, or the route table printed by the framework itself (its
   route-list command, or a test that walks the router). A route missing from the inventory is a finding.
3. The threat model rows of the change (`threat-model`): each row with a test that is born lands here.

Roles: `mechanical` exports the inventory, seeds actors, runs the black-box tests and ZAP; `standard` writes
the route tests; `strong` triages FAIL and WARN and decides severity.

## Step 1. Actors and fixtures

Create at least: `anon`; two users of the same role in the same tenant (`alice`, `bob`); a user of
another tenant; one elevated role per privilege level; a service credential if machine clients
exist. Each owns at least one object of every resource type. Credentials come from the seed into
environment variables named in the check design (`token_env`, `cookie_env`); never written in a file,
never printed. Destructive routes point at disposable objects created by the seed.

## Step 2. Route tests in the suite (G4, red first)

For every new or changed route, the tests below go into the project suite before the code
(`tdd`). Templates per framework: the adapter `security.md`; full catalog: `references/api-top10.md`.

BOLA, broken authentication, BOPLA, resource consumption, BFLA, sensitive business flows (money: parallel spends, idempotency, CSRF), SSRF, misconfiguration, inventory, unsafe consumption: the test that is born for each in `references/api-top10.md`.

A denial test always has its positive control next to it: the owner or the allowed role succeeds on
the same request. A denial without a positive control proves nothing (the route may be broken for all).

## Step 3. Black-box checks against the built service

The same matrix, run over HTTP against the built service, so it catches what unit tests mock away
(guards not wired, a middleware order, a proxy that strips a header). Write them as integration tests
in the project's framework, one check per route and risk; the design of each check (fields, how
`jwt`, `csrf`, `race`, `idempotency`, `ssrf` must be built to prove anything) is
`references/probe-spec.md`.

1. Coverage first: every operation of the OpenAPI document has `auth` and `bfla`; a path with a
   parameter has `bola`; a secured write has `mass_assignment`. A money operation has `race` and
   `idempotency` (N first calls in parallel under ONE new key, plus `conflict_body`), both with a
   `verify` read of the balance (without it they prove nothing), `csrf` when a cookie authenticates
   (look-alike origins refused by name), and the two REQUIRED rows double spend and replay of the
   requirements matrix of `deliver-task`. Before any run, name both rows with the check each one needs; a
   row missing in the matrix is added, not asked about. Run alone, with no matrix: name the two rows in
   the report and write no file.
2. Every denial has its positive control in the same run: the valid credential succeeds first, the
   normal read answers 2xx, the benign URL is accepted. A failed positive control means the run
   proved nothing: fix the environment.
3. Put `race`, `idempotency`, rate limit and resource checks last: they spend balances and limits.
   Every request keeps the host of the base URL; a non-local target needs written authorization.

## Step 4. Communication

TLS 1.2 or 1.3 only with HSTS (`testssl.sh` or `openssl s_client`); CORS refuses a foreign origin and
`null` and never `*` with credentials; headers `nosniff`, content type, CSP on HTML, `no-store` on
authenticated responses, no version banner; session cookies `Secure`, `HttpOnly`, `SameSite`,
`__Host-`; TLS verified on every outbound client. Commands: `references/communication.md`.

## Step 5. DAST baseline (OWASP ZAP)

ZAP baseline scan and, with an OpenAPI document, the ZAP API scan in safe mode (`-S`; without it the
API scan is active), image pinned by digest (commands and exit codes: `references/tools.md`). `-S` sends no
attack but still calls every operation of the document, writes included: on a shared environment the API
scan gets a GET-only copy of the document. A scan that
crashes, or that ran with no credential on routes that answer 401, is NOT COVERED, never PASS. Each WARN or FAIL gets a fix or a line in the rules file (`IGNORE`
with the reason and the date); the rules file lives in the repository and is reviewed like code. An
active scan sends attack payloads that write data: a separate decision of the owner, in writing, on
a disposable environment.

## Step 6. Report

```
Route | Risk | Test in suite (file:line) | Black-box result | ZAP alerts | Status
```

Every FAIL is a finding for `secure-review` (scenario: actor, request, response, impact). Every ERROR
names what broke in the environment. Tools that did not run are written "not covered: <tool>,
<reason>", never clean. Close with coverage numbers: operations with every required check over total.

## Step 7. Element check before sending

Each element of a check's row in `references/elements.md` is `declared` (spec field only),
`asserted` (a test assertion not yet run on this build) or `passed` (ran green on the evaluated build,
run id as `references/elements.md` defines it); a comment, TODO or prose is missing. A check is proven only when every element is `passed`.
The answer ends with one line per check: `<check>: <element> <state> | ...`, and an element that
cannot be written yet is named as `<element> to confirm: <what is missing>`.

## Never

- Probe or scan a system you do not own or lack written authorization for; never production.
- Put a token or password in the spec, a fixture or the report.
- Call a denial a pass without the positive control.
- Ignore a ZAP alert without a written reason in the rules file.

## Go

Every new or changed route has the tests of `references/api-top10.md` for its risks, red first; every operation has
its required checks; the black-box tests pass on the distributed build; ZAP baseline with a credential clean or every alert triaged; communication table
filled with evidence.
