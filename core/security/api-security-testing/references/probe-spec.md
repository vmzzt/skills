# Black-box checks: design of each check

The black-box checks are HTTP tests against the built service, written in the project's own test
framework (adapter) and kept in the repository. The JSON below is a design format: one entry per
check, the fields each test must implement. It holds no secret: credentials are names of environment
variables the seed fills. No runner ships with this repository: a request exists only when your test
sends it, and "Default" is what your test does when the field is absent.

```json
{
  "base_url": "http://localhost:3000",
  "auth_header": "Authorization",
  "auth_scheme": "Bearer",
  "actors": {
    "alice": {"token_env": "PROBE_TOKEN_ALICE"},
    "bob":   {"token_env": "PROBE_TOKEN_BOB"},
    "admin": {"token_env": "PROBE_TOKEN_ADMIN"},
    "web":   {"cookie_env": "PROBE_COOKIE_WEB"},
    "jwtuser": {"token_env": "PROBE_JWT_ALICE"}
  },
  "checks": [
    {"kind": "auth", "method": "GET", "path": "/me", "actor": "alice"},
    {"kind": "bola", "method": "GET", "path": "/invoices/{id}", "id": "inv-1", "owner": "alice",
     "others": ["bob"], "missing_id": "inv-does-not-exist", "marker": "alice@example.com"},
    {"kind": "bola", "method": "PATCH", "path": "/invoices/{id}", "id": "inv-1", "owner": "alice",
     "others": ["bob"], "body": {"note": "probe"}, "verify": {"method": "GET", "path": "/invoices/{id}",
     "actor": "alice", "ignore": ["updatedAt"]}},
    {"kind": "jwt", "method": "GET", "path": "/me", "actor": "jwtuser", "public_key_env": "PROBE_JWT_PUBLIC_PEM",
     "expired_token_env": "PROBE_JWT_EXPIRED", "foreign_token_env": "PROBE_JWT_OTHER_AUDIENCE",
     "no_exp_token_env": "PROBE_JWT_NO_EXP"},
    {"kind": "bfla", "method": "DELETE", "path": "/admin/users/{id}", "id": "disposable-user",
     "allowed": ["admin"], "denied": ["alice", "anon"]},
    {"kind": "mass_assignment", "method": "PATCH", "path": "/me", "actor": "alice",
     "body": {"name": "Alice"}, "fields": {"role": "admin", "tenantId": "other"},
     "read": {"method": "GET", "path": "/admin/profiles/alice", "actor": "admin"}},
    {"kind": "ssrf", "method": "POST", "path": "/webhooks", "actor": "alice", "field": "url",
     "benign_url": "https://hooks.example.com/ok"},
    {"kind": "csrf", "method": "POST", "path": "/transfers", "actor": "web", "body": {"amount": 1},
     "token": {"header": "X-CSRF-Token", "env": "PROBE_CSRF_WEB"},
     "verify": {"method": "GET", "path": "/accounts/me", "actor": "web", "ignore": ["updatedAt"]}},
    {"kind": "idempotency", "method": "POST", "path": "/transfers", "actor": "alice",
     "body": {"to": "acc-2", "amount": 10}, "repeat": 3, "conflict_body": {"to": "acc-2", "amount": 20},
     "verify": {"method": "GET", "path": "/accounts/me", "actor": "alice", "field": "balance",
     "expect_delta": -10}},
    {"kind": "race", "method": "POST", "path": "/transfers", "actor": "alice",
     "body": {"to": "acc-2", "amount": 100}, "parallel": 10, "expect_success": 1,
     "headers": {"Idempotency-Key": "race-{uuid}"},
     "verify": {"method": "GET", "path": "/accounts/me", "actor": "alice", "field": "balance",
     "expect_delta": -100}},
    {"kind": "headers", "path": "/me", "actor": "alice"},
    {"kind": "cors", "path": "/me", "actor": "alice", "own_origin": "https://app.example.com",
     "origin": "https://attacker.example"},
    {"kind": "cookies", "method": "POST", "path": "/login", "body": {"user": "alice"}},
    {"kind": "inventory"},
    {"kind": "resource", "method": "GET", "path": "/items?limit=100000", "actor": "alice",
     "max_items": 100, "items_key": "items"},
    {"kind": "resource", "method": "POST", "path": "/items", "actor": "alice", "send_bytes": 2000000},
    {"kind": "rate_limit", "method": "POST", "path": "/login", "actor": "anon",
     "body": {"user": "x", "password": "y"}, "burst": 30}
  ]
}
```

| Field | Meaning | Default |
|---|---|---|
| `actor` (auth) | positive control: this actor's valid credential must get 2xx (or a status in `allow_status`) on the same request before the two denials count; it fails with ERROR when the route answers 401 or 404 to it (missing route, wrong prefix, a global 401). Missing: the denials are NOT COVERED. On a write, point it at a disposable object | none (NOT COVERED) |
| `deny_status` | statuses that count as a denial (a service that answers 400 to a malformed token: add 400 to the `jwt` check, after reading that the 400 comes from the token check) | `[401, 403, 404]` (auth: `[401, 403]`; ssrf: `[400, 403, 422]`; resource body: `[400, 413, 422]`) |
| `missing_id` | id that does not exist; the denial must look the same | none (no comparison) |
| `marker` | a value only the owner's object holds; must not appear in a denied response | none |
| `path` (every path, also in `read`, `verify`, `paths`) | starts with a single `/`; the final URL must keep the host and port of the base URL, or the test stops before sending (credentials never go to another host) | required |
| `verify` | a read `{method, path, actor, field, ignore, expect_delta}`: `bola` on a write compares the object before and after each denied call (required for POST, PUT, PATCH, DELETE); `race` and `idempotency` read the number at `field` (dotted path) before and after; `csrf` checks nothing changed | none (required where said) |
| `read.actor` (mass_assignment) | who reads back; an admin sees fields the writer's projection hides | the writer, with a WARN |
| `owner_write` (bola write) | run the owner's own write last as the positive control; set false when it would destroy the fixture | true |
| `benign_url` (ssrf) | positive control: a URL the server may fetch, sent in the same field before the payloads; it must get 2xx (or a status in `allow_status`), else ERROR. Missing: the refusals are NOT COVERED; an accepted internal URL or a canary hit stays a FAIL | none (NOT COVERED) |
| `allow_status` | statuses the positive control may answer besides 2xx (auth, bfla, cors, rate_limit, resource, ssrf). It may never meet `deny_status` or the default denial of the kind, and `deny_status` may never hold a 2xx: both are design errors, since the control would accept a refusal | `[]` |
| resource control | the read must answer 2xx (or `allow_status`) before its size counts, else ERROR; with `send_bytes`, the same route must accept a small body (`body`, or `{"a":"x"}`) before the refusal of the big one counts | on |
| `canary` | start a local listener (also serving a redirect to the metadata address) and add its URLs as payloads; any hit is a proven SSRF, even when the server answered 4xx | true |
| `canary_bind` | listener address; `0.0.0.0` only when a container must reach the runner | `127.0.0.1` |
| `canary_host` | how the service reaches the runner (`host.docker.internal` when the service runs in a container) | `127.0.0.1` |
| `payloads` | SSRF payloads | loopback, metadata (AWS, GCP, Azure, ECS, other clouds), decimal, hex and octal IP, IPv4-mapped IPv6, short form, private ranges, `file:`, `gopher:`, `dict:` |
| `parallel`, `expect_success`, `headers` (race) | copies released together by a barrier; most that may succeed; extra headers where `{n}` and `{uuid}` are replaced per copy | 10, 1, none |
| `key_header`, `parallel_first`, `in_progress_status`, `repeat`, `concurrent`, `conflict_body`, `conflict_status` (idempotency) | header of the key (a fresh random key per run); FIRST calls with that new key released together (one effect allowed, the 2xx bodies identical, the others may answer "in progress"); replays after the first answer; replays at once; another body with the same key (missing = NOT COVERED); statuses that count as refused. `verify` is required | `Idempotency-Key`, 5, `[409, 425, 429]`, 3, true, none, `[409, 422]` |
| `token`, `origin`, `foreign_origin`, `trusted_origins` (csrf) | `{header, env}` of the anti-forgery token (from the environment, never inline); own and attacker origins; origins the app trusts on purpose (removed from the look-alike list). The test also sends `<own>.attacker.example` (prefix match), `<scheme>://attacker-<host>` (suffix match), the own host on the other scheme, `evil.<host>` (subdomain) and `null`: only an exact comparison of scheme, host and port refuses them all | none, origin of the base URL, `https://attacker.example`, none |
| `signing_key_env` (jwt) | the HMAC key of a test environment (HMAC with SHA-256, SHA-384 or SHA-512): the test re-signs the payload with exp in the past, nbf in the future, another aud and another iss; then without exp, without aud, iss and sub (when the token has them), with an aud that only contains the expected one (`api-other`, `other-api`, `["api-other"]`) and an iss that only starts like it; a positive control re-signs the original payload and must succeed | none |
| `optional_claims`, `required_claims` (jwt) | claims the server may go without (a service token with no `sub`): their "removed" line is not sent; `nbf` is removed only when `required_claims` lists it (RFC 7519 makes it optional) | none, none |
| `own_origin` (cors) | the origin of the front end that calls the API, required: without it the check is NOT COVERED. The positive control needs it echoed in `Access-Control-Allow-Origin` (or `*`), else NOT COVERED: a server that answers no CORS for it refuses every foreign origin too, and the battery would prove nothing | none |
| `public_key_env` (jwt) | the issuer public key (PEM) of the test environment: the test sends HMAC SHA-256 tokens signed with that text as the HMAC secret (algorithm confusion), with and without the final newline. An RS, PS, ES or EdDSA token without it leaves that line NOT COVERED | none |
| key injection (every `jwt` check) | the test also sends: `alg` none in all 16 case spellings; a key embedded in the header (`jwk`, HMAC and a throwaway RSA 2048 key); `jku` pointing to a key set the canary serves, and `x5u` pointing to the canary (any request the canary receives is a FAIL, even when the token was denied); `kid` with path traversal to `/dev/null` signed with an empty key; `kid` with a SQL injection that selects a known key. The `canary`, `canary_bind` and `canary_host` fields work as in `ssrf`; `canary: false` leaves the jku and x5u lines NOT COVERED. Not probed: a certificate chain embedded in the header (`x5c`); check that the library ignores it, by config read | on |
| `expired_token_env`, `foreign_token_env`, `no_exp_token_env` (jwt) | for RS/ES tokens: an expired token, a token of another audience and a token without exp, all minted by your own issuer. Without `signing_key_env`, each one missing leaves its line NOT COVERED: an edited payload is refused by the signature and proves nothing about the claims | none |
| `paths` (inventory) | paths that must not answer 2xx | `.git/config`, `.env`, swagger and docs, actuator, debug, metrics, server-status |
| `allowed` (inventory) | paths that may answer (public docs on purpose) | none |
| `public_cookies` | cookies exempt from the attribute check (consent banner) | none |

Order matters: checks run top to bottom. Put destructive `bfla` on disposable objects, and
`race`, `idempotency`, `resource` and `rate_limit` at the end (they spend balances and limits).
`race` and `idempotency` need a seeded balance that one call can spend completely, and both need
`verify`. A money operation carries `x-money: true` in the OpenAPI document (or is named in the
requirements matrix of `deliver-task`, when one exists). Its coverage is a table in the report, one row per money operation, each cell a test
`path::name` that ran in this build: `race`, `idempotency` with `conflict_body`, `csrf` when a cookie
authenticates, and the two REQ rows of the matrix (double spend, replay). An empty cell is `NOT
COVERED` and blocks Go. Build the table from the OpenAPI document and the matrix (`grep -n x-money`,
the test report of the run), not from memory. In CI, seed, export the tokens, check that every route
has its checks, then run the tests.

## Wiring in the suite and in client-sim

- The suite tests of step 2 are the primary proof (fast, in the gate). The black-box tests prove the wiring on
  the built artifact.
- `client-sim` adds a journey step that runs the black-box tests against the distributed build; a
  FAIL there is a bug report with the failing test as the reproduction.
