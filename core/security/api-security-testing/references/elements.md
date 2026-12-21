# Required elements of each check

Read at `api-security-testing` Step 7.

| Check | Required elements (each one proven only when `passed`; see the states below) |
|---|---|
| `bola` | positive control (owner succeeds on the same request); denied status; read back as owner shows no change; when the house rule is "not found" semantics: denied status equals the status of a missing id (`expect(denied.status).toBe(missing.status)`), else write `missing-id: not required (403 semantics, <where the rule is>)`, or with no written rule `missing-id to confirm: house rule`; the owner's marker value absent from the denied body |
| `mass_assignment` | write with each protected field; read back (admin `read.actor` in the spec) shows each field unchanged |
| `race` | N parallel copies; `expect_success` 1; `verify` read of the balance with the expected delta |
| `idempotency` | first N calls in parallel under ONE new key; `conflict_body`; `verify` on the balance |
| `csrf` | token from its environment variable; missing token refused; each look-alike Origin listed by name and refused: prefix, suffix, other scheme, subdomain, `null`; balance unchanged |
| `jwt` | `signing_key_env` (or `expired_token_env`, `foreign_token_env`, `no_exp_token_env`); exp, nbf, aud, iss lines, each claim removed; `public_key_env` for an RS, PS or ES token; jwk, jku, x5u and kid lines with the canary on |
| `auth` | `actor` (positive control on the same request); no credential and garbage credential denied |


## Element check before sending

Each element has one of three states, never merged:

| State | Meaning |
|---|---|
| `declared` | a field of the design spec (`verify`, `conflict_body`) with no test behind it yet |
| `asserted` | an executable assertion in a test of the repository (`path::name`) that has not run on this build |
| `passed` | that assertion ran green against the evaluated build, with the run id: the CI run number, or locally the commit SHA plus the test command and its summary line |

A check is proven only when ALL its elements are `passed`. A spec field alone is `declared`; an
element written as a comment, a TODO, a "could also" or prose next to the code is missing. Before
sending, walk the first table of this file for every check in the answer.

The answer ends with one line per check: `<check>: <element> <state> | <element> <state> | ...`,
naming every element of its row with `declared`, `asserted` or `passed (run <id>)`. An element that
cannot be written yet (value missing in the input) is named as `<element> to confirm: <what is
missing>`, never left out.
