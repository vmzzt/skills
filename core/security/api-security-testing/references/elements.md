# Required elements of each check

Read at `api-security-testing` Step 7.

| Check | Required elements (each one an assertion or a spec field) |
|---|---|
| `bola` | positive control (owner succeeds on the same request); denied status; read back as owner shows no change; denied status equals the status of a missing id (`expect(denied.status).toBe(missing.status)`); the owner's marker value absent from the denied body |
| `mass_assignment` | write with each protected field; read back (admin `read.actor` in the spec) shows each field unchanged |
| `race` | N parallel copies; `expect_success` 1; `verify` read of the balance with the expected delta |
| `idempotency` | first N calls in parallel under ONE new key; `conflict_body`; `verify` on the balance |
| `csrf` | token from its environment variable; missing token refused; each look-alike Origin listed by name and refused: prefix, suffix, other scheme, subdomain, `null`; balance unchanged |
| `jwt` | `signing_key_env` (or `expired_token_env`, `foreign_token_env`, `no_exp_token_env`); exp, nbf, aud, iss lines, each claim removed; `public_key_env` for an RS, PS or ES token; jwk, jku, x5u and kid lines with the canary on |
| `auth` | `actor` (positive control on the same request); no credential and garbage credential denied |


## Element check before sending

Each check is proven only when ALL its elements are there as an executable assertion in the test or
a field in the spec. An element written as a comment, a TODO, a "could also" or prose next to the
code counts as missing. Before sending, walk this table for every check in the answer:

Required elements per check (`bola`, `mass_assignment`, `race`, `idempotency`, `csrf`, `jwt`, `auth`):
`references/elements.md`.

The answer ends with one line per check: `<check>: <element> ok | <element> ok | ...`, naming every
element of its row. An element that cannot be written yet (value missing in the input) is named as
`<element> to confirm: <what is missing>`, never left out.
