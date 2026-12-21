# Controls in detail

The table has the rule of each theme. Each section after it: variants that matter, and how the test that is born is shaped. Code idioms per
stack are in the adapter `security.md`.

## Rule per theme

| Theme | Do | Typical error | Test that is born |
|---|---|---|---|
| Input (`input`) | validate at the trusted layer with an allowlist schema: type, length, range, format, and the business rule (state, sequence, limits); reject unknown fields | validating only in the client; a regex without anchors; trusting a hidden field | wrong type, out of range, extra field, step out of order: 400 or 422 and no change |
| Output (`output`) | encode for the context at the sink (HTML, attribute, JS, URL, CSV); let the template engine escape; sanitize rich text with a vetted sanitizer | `innerHTML`, `dangerouslySetInnerHTML`, `\|safe` on user data; a CSV cell starting with `=` | stored markup renders as text; formula cell neutralized |
| Injection (`injection`) | parameterized queries and query builders; no shell (argument arrays); no `eval`; escape regex built from input; no user-controlled templates | string-built SQL in a "safe" admin path; an operator object (`{"$ne": null}`) in a NoSQL filter | quote, operator object, `;`, `$(...)`, `{{7*7}}` reach the sink as data |
| Authentication (`authn`) | a vetted library or provider; KDF for passwords (argon2id, scrypt, bcrypt); limits per account and per source; breached-password check; MFA where the risk asks | custom hashing; different errors for unknown user and wrong password; reset token reusable | limit reached; breached password refused; reset token single use; identical errors |
| Authorization (`authz`) | deny by default; the server resolves actor, tenant and owner from the session, never from the body or a header; check the object owner on every load by id; check the function by role; bind only allowed fields | `findById(id)` without the owner; tenant id taken from the request; admin check only in the UI; `Object.assign(entity, body)` | actor B on the object of A denied (A succeeds); lower role denied; privileged fields do not stick; tenant B blind to tenant A |
| Session and tokens (`session`) | new session id at login; server-side invalidation at logout and at disable; short-lived access token; JWT: allowlisted algorithm, key from config, check `exp`, `aud`, `iss`, type | `alg` from the token header; long-lived bearer in local storage; logout only on the client | old token refused after logout; `none`, foreign key, wrong audience, expired: refused |
| Crypto (`crypto`) | the platform's vetted library; authenticated encryption (AES-GCM, ChaCha20-Poly1305); unique nonce; CSPRNG for tokens; keys from the key store; constant-time compare for secrets | ECB, CBC without MAC, a fixed IV, md5 or sha1 for anything secret, `Math.random` or `random` for tokens | tamper fails; same plaintext gives different ciphertext; tokens from the CSPRNG |
| Secrets (`secrets`) | from the environment or the vault; the app fails at startup when one is missing; never in code, URL, log, error, fixture, image layer | a fallback literal (`get("KEY", "dev")`); a token in a query string; `console.log(config)` | startup fails without the secret; no secret in logs, URLs or errors; gitleaks clean |
| Errors and logs (`errors-logs`) | one handler maps exceptions to a generic body with a correlation id; log security events (login, denial, admin action) with actor and no secret; encode log input | stack trace in the response; logging the request body; `catch {}` that continues as success | forced error: generic body; denial logged once; newline in input does not forge a line |
| Upload (`upload`) | allowlist of extension AND content type AND magic bytes; size and count limits; server-generated name; store outside the web root or in object storage, served with `Content-Disposition: attachment`; owner check on download | trusting the client MIME; keeping the original name as the path; a public bucket | oversize, renamed executable, `../` name, zip bomb refused; other actor cannot download |
| SSRF (`ssrf`) | allowlist of hosts when possible; else resolve DNS, refuse private, loopback, link-local and metadata ranges, check again after every redirect (or do not follow), only http and https, timeout and size cap | checking the hostname string, not the resolved address; following redirects | internal targets refused; canary listener receives nothing |
| Deserialization (`deserialization`) | data formats only (JSON with a schema); no native object deserialization of untrusted data; XML parsers with external entities off; block `__proto__` and `constructor` keys in merges | `pickle.loads`, `BinaryFormatter`, `yaml.load` without the safe loader on input; deep merge of user JSON | XXE not resolved; type outside allowlist refused; prototype pollution payload changes nothing |
| CSRF (`csrf`) | cookie-authenticated state changes need an anti-forgery token or a non-safelisted header the server checks, plus an Origin or `Sec-Fetch-Site` check; `SameSite=Lax` or `Strict` on the session cookie; no state change on GET | relying on `SameSite` alone; CSRF protection off "for the API" while the API takes cookies; a GET that deletes | POST with the cookie and no token, or a foreign Origin: 403 and no change (with token and own Origin: success) |
| OAuth and OIDC (`oauth-oidc`) | authorization code with PKCE; `state` and `nonce` bound to the browser session and checked; exact `redirect_uri` match; no implicit or password grant; validate `iss`, `aud`, `exp` of ID and access tokens; key the user by `iss` plus `sub`; rotate refresh tokens | open redirect through `redirect_uri` prefix match; `state` not checked; user keyed by e-mail claim | foreign `state`, wrong `nonce`, code reuse, non-exact `redirect_uri`, token for another `aud` or `iss`: refused |
| Concurrency and idempotency (`concurrency`) | the check and the write are one atomic step: conditional update (`where balance >= amount`), row lock, unique constraint or compare-and-set; every state-changing call that can be retried takes an idempotency key stored with the result | read balance, then write (TOCTOU); retry of a payment creates a second charge; a lock held across a remote call | N parallel spends of one balance: one debit; same key replayed: one effect and the same response; used key with another body: refused |
| Resource limits (`resource`) | rate limit per actor and per source; caps on body size, page size, batch size, file size, query depth and execution time; timeouts on every outbound call; quotas per tenant | unbounded `limit` parameter; a regex or parser fed unbounded input; no timeout on a remote call | limit plus one: 429 with `Retry-After`; over-cap body or page: 413 or 400 before work; slow upstream: timeout |
| Privacy (`privacy`) | each personal field has a purpose and legal basis in the record of processing; collect and return the minimum; retention with a deletion job; data subject access, correction and deletion reach every copy; a DPIA (RIPD) for high-risk processing | collecting "just in case"; personal data in logs and analytics; deletion that leaves exports and caches | response carries only needed fields; data past retention deleted; deletion request removes every copy |
| LLM features (`llm`) | treat model output as untrusted input at every sink; tools by allowlist with the caller's permissions; per-document authorization in retrieval; token and cost budget per actor; read `secure-review/references/llm-top10.md` | model output rendered as HTML or run as SQL or shell; one shared index for all tenants; system prompt holds a secret | injected instruction cannot call a tool off the allowlist; actor B never retrieves actor A's document; over-budget request cut |

## Input and business limits

- Validate at the boundary of the trusted layer (controller, handler, message consumer), with a
  schema: type, length, range, enumeration, format. Reject unknown properties (whitelist mode).
- Canonicalize once before validation (Unicode normalization, URL decoding); never decode twice.
- Business validation is input validation too: allowed state transitions, ownership of referenced
  ids, quantity limits, sequence of steps, combinations of fields (start before end).
- Messages from queues, webhooks and files are input: same schema, same limits.
- Test shape: a table-driven test with one invalid case per rule, asserting the status AND that no
  write happened (count before and after).

## Output encoding

- Encode at the sink, for the sink's context: HTML body, HTML attribute, JavaScript string, URL
  parameter, CSS, CSV. The template engine's auto-escape is the default; every bypass is a finding.
- Rich text: sanitize with a maintained allowlist sanitizer on output (and optionally on input); SVG
  from users is sanitized or served as an attachment.
- CSV and spreadsheet exports: prefix cells starting with `=`, `+`, `-`, `@`, tab or carriage return.
- Test shape: store a payload with markup and script, render, assert the text appears escaped and
  no element was created.

## Injection

- SQL: parameters or the query builder; identifiers (column, sort field) from an allowlist map.
- NoSQL: cast filter values to the expected scalar type; refuse objects where a scalar is expected.
- OS: no shell; the API that takes an argument array; a fixed executable path; `--` before user
  arguments.
- Templates: never compile a template from user input; data goes in the context only.
- Regex from input: escape it; bound its length; use a non-backtracking engine where available.
- Test shape: each sink with quote, operator object, shell metacharacters and template expression;
  assert the result equals the one for a plain string and no extra query or process ran.

## Authentication

- Prefer the identity provider or the framework's module. Password length: minimum 15 characters when
  the password is the only factor; minimum 8 only when the password is always used with a second
  factor (NIST SP 800-63B-4 section 3.1.1.2; ASVS 5.0 6.2.1 sets 8 and strongly recommends 15). At
  least 64 accepted (ASVS 6.2.9), no composition rules (6.2.5), checked against a breached list
  (6.2.12), paste allowed (6.2.7), never truncated or case-folded (6.2.8), no periodic rotation (6.2.10).
- Password storage (ASVS 5.0 11.4.2), minimums of the OWASP Password Storage Cheat Sheet, checked in
  the code or config by these numbers:
  | Algorithm | Minimum parameters |
  |---|---|
  | argon2id (first choice) | m = 19 MiB (19456 KiB), t = 2, p = 1 |
  | scrypt (no argon2id) | N = 2^17, r = 8, p = 1 |
  | bcrypt (legacy) | cost 10 or more; input at most 72 bytes: refuse longer input or pre-hash it with a documented, tested scheme (HMAC-SHA-256 then base64), never silent truncation |
  | PBKDF2 (when FIPS 140 compliance is required) | PBKDF2-HMAC-SHA256 with 600,000 iterations or more |
- Limits per account and per source; lockout that cannot be used to lock out others at will
  (progressive delay, not permanent lock).
- Reset and verification tokens: CSPRNG, single use, short expiry, stored hashed, bound to the account.
- Identical response and timing for unknown user and wrong password (ASVS 6.3.8 at level 3).
- Test shape: limit reached at N plus 1; breached password refused; token reuse refused; response of
  unknown user equals response of wrong password; a 14-character password refused on a single-factor
  account; the stored hash string shows the minimum parameters (for example `$argon2id$v=19$m=19456,t=2,p=1$`).

## Authorization (the owner of the resource)

- Deny by default: a route without a declared policy fails closed (a global guard plus an explicit
  public marker).
- Identity, role, tenant and owner come from the verified session or token, resolved on the server.
  A tenant id or owner id in the body, the query or a header is input to validate against the
  session, never the source of truth.
- Object level: the data access always includes the owner or tenant in the query
  (`where id = ? and tenant_id = ?`), so a missed check returns nothing instead of another actor's row.
  Prefer a repository method that requires the actor over a check after the load.
- Function level: the role check sits on the route or handler, not in the UI; every method of a
  resource has its own policy.
- Field level: an explicit input DTO per operation (no binding of the entity), and an explicit output
  projection per role.
- Indirect references: lists, exports, counts, search filters, includes and file downloads go through
  the same owner filter.
- Test shape: two actors and two tenants seeded; for each operation, the positive control and the
  denial with no side effect; for each write, privileged fields ignored.

## Session and tokens

- Server sessions: regenerate the id at login and at privilege change; invalidate on the server at
  logout, password change and account disable; idle and absolute timeouts.
- Self-contained tokens (JWT, PASETO): algorithm fixed by the verifier, key from configuration or a
  trusted key set, `exp`, `nbf`, `aud`, `iss` and token type checked; short lifetime; refresh tokens
  rotated and revocable.
- Browser: cookie with `Secure`, `HttpOnly`, `SameSite`, `__Host-`. `SameSite` alone is never the
  CSRF defense: every cookie-based state change follows the section CSRF below.
- Test shape: old token after logout refused; `none` and forged-signature tokens refused; an expired
  token, a not-yet-valid (`nbf`) token, an other-audience token and an other-issuer token, each SIGNED
  WITH THE REAL KEY (the test key of the environment), refused. A token whose payload was edited under
  the old signature is refused by the signature check and proves nothing about `exp` or `aud`.
  Route-level proof: kind `jwt` of `api-security-testing` with `signing_key_env`.

## Cryptography

- Use the platform's vetted library and its high-level API (sealed box, AEAD), never primitives
  assembled by hand. Algorithms: AES-GCM or ChaCha20-Poly1305 for encryption, SHA-256 or better for
  integrity, HMAC for message authentication, Ed25519 or ECDSA on secp256r1 for signatures.
- A nonce is never reused with the same key; keys come from the key store; rotation is planned
  (crypto agility: the algorithm id is stored next to the ciphertext).
- Randomness for anything guessable comes from the CSPRNG of the platform.
- Compare secrets and MACs in constant time.
- Test shape: round trip; tamper detection; two encryptions differ; known-answer test for the
  wrapper when the format is persisted.

## Secrets and sensitive data

- Secrets from the environment or a vault, read at startup; missing secret means the process exits
  with a clear message (fail closed). No default, no fallback literal, no `.example` value in code.
- Never in a URL (logs and proxies keep URLs), a log line, an error body, a test fixture, a container
  layer, a front-end bundle.
- Sensitive personal data: classify it, collect the minimum, mask it in logs (the log mask list of the
  profile), `no-store` on responses, encrypt at rest when the class requires it, retention defined.
- Test shape: startup without the secret fails; log capture of a request with sensitive fields shows
  only masked values (Presidio scan of `observability`).

## Errors and logs

- One error handler: known errors map to stable codes; unknown errors give a generic body and a
  correlation id; the detail goes to the log.
- Fail closed: an exception inside an authorization, validation or crypto step denies; a dependency
  down never turns into "allowed".
- Security events logged with when, who, what, where and the result: login success and failure,
  denials, admin actions, changes of credentials and permissions. No secrets, no full tokens.
- Encode or structure logs (JSON) so input cannot forge lines.
- Test shape: forced exception gives a generic body; denial produces exactly one log event with the
  actor; a payload with a newline stays inside one field.

## Upload and download

- Allowlist by extension, declared type and magic bytes together; maximum size, count and, for
  images, pixel dimensions; archives checked for total uncompressed size, entry count, symlinks and
  `../` paths.
- Server-generated storage name; original name kept only as metadata, encoded when served.
- Storage outside the web root or in object storage, never executable; downloads with
  `Content-Disposition: attachment` and `nosniff`; the owner check on download.
- Test shape: each refused case plus a download by another actor.

## SSRF

- Best: an allowlist of exact hosts (and ports) the feature needs.
- Otherwise: parse the URL, allow only `http` and `https`, resolve the host, refuse loopback,
  private, link-local (including the cloud metadata address), unique local and unspecified ranges,
  connect to the resolved address (no second resolution), do not follow redirects or re-check each
  hop, timeout, response size cap. Run the fetcher with no credentials and, when possible, in a network
  segment without internal reach.
- Test shape: the payload list of `api-security-testing` (`ssrf` with `canary`).

## Deserialization and parsers

- Untrusted input is parsed as data (JSON, protobuf) into explicit types with a schema.
- Native object serializers (`pickle`, Java serialization, `BinaryFormatter`, unsafe YAML loaders)
  never on input; when unavoidable, a type allowlist and a signature check before parsing.
- XML: external entities and DTDs off. Deep merges: refuse `__proto__`, `constructor`, `prototype`.
- Test shape: XXE payload not resolved; a foreign type refused; prototype pollution payload leaves
  `({}).polluted` undefined.

## CSRF

- Applies when the browser sends the credential by itself: a session cookie, HTTP basic or a client
  certificate. A bearer token read from JavaScript and sent in `Authorization` is not sent by a
  forged form, so CSRF does not apply to it (XSS still does).
- Every state change uses POST, PUT, PATCH or DELETE (ASVS 3.5.3); GET and HEAD never change state.
- Defense in depth, all three: the framework's anti-forgery token (synchronizer or signed double
  submit) checked on every unsafe method; the `Origin` header (or `Sec-Fetch-Site: same-origin`)
  compared with the own origin by EXACT equality of scheme, host and port (never `startsWith`,
  `endsWith`, `includes` or a regex without anchors; an allowlist of exact origins when there are
  several); the session cookie with `SameSite=Lax` or `Strict`, `Secure`,
  `HttpOnly` and the `__Host-` prefix.
- CORS is not a CSRF defense unless the request always triggers a preflight (ASVS 3.5.2): a
  `text/plain` or form POST does not.
- WebSocket: check `Origin` at the handshake (ASVS 4.4.2).
- Test shape: the same POST through the real router: with cookie and token and own Origin (2xx,
  positive control); with cookie and no token (403, count unchanged); with cookie, token and a foreign
  Origin (403); with an Origin that starts like the own one (`https://own.example.attacker.example`),
  one that ends like it (`https://attacker-own.example`), the own host on the other scheme and a
  subdomain of it (403 each, count unchanged). Route-level proof: kind `csrf` of
  `api-security-testing`.

## OAuth and OIDC

- Client: authorization code with PKCE (S256); `state` (or PKCE) bound to the browser session and
  checked at the callback; `nonce` checked in the ID token; `iss`, `aud`, `exp`, `iat` checked; the
  user keyed by `iss` plus `sub`, never by the e-mail claim; tokens kept on the server side
  (backend-for-frontend) when the client is a browser app; only the scopes needed.
- Resource server: accept only access tokens whose audience is this service (ASVS 10.3.1); decide
  on `scope` and the delegated claims; sender-constrained tokens (DPoP or mTLS) at level 3.
- Authorization server (only when the team runs one): exact `redirect_uri` match from a per-client
  allowlist; code single use and short lived; no implicit or password grant; refresh token rotation
  or sender constraint for public clients; absolute refresh expiry.
- Test shape: the callback with a missing or foreign `state`, a wrong `nonce`, a reused code; an ID
  token for another client; an access token for another audience or issuer: each refused.

## Concurrency and idempotency

- The check and the effect are one atomic step. Choose one, in this order:
  1. a conditional write that fails when the precondition no longer holds
     (`update account set balance = balance - :x where id = :id and balance >= :x`, then check the
     affected row count);
  2. a unique constraint that the second writer violates (one ledger row per operation id);
  3. a row lock (`select ... for update`) inside a short transaction, never across a remote call;
  4. an optimistic version column (compare-and-set) with a bounded retry.
- Idempotency: every state-changing call that a client, a queue or a retry can repeat takes an
  idempotency key (header `Idempotency-Key` or the message id). The key, a hash of the request and
  the stored response are written in the same transaction as the effect. Same key and same request:
  the stored response, no new effect. Same key and another request: 409 or 422.
- Messages: consumers are idempotent by message id (at-least-once delivery repeats messages).
- Test shape (integration, real database, never a mock): start N (at least 10) concurrent calls
  that each spend the full balance; assert exactly one success, N-1 refusals, and the balance read
  back equals start minus one amount. Idempotency, two cases: (a) N (at least 5) FIRST calls with one
  NEW key released together: one effect (balance read back moved once), every 2xx body identical, the
  others "in progress" (409) at most; a store that checks the key, then acts, then saves passes a
  sequential replay and fails this one; (b) the same key replayed after the first answer: one effect,
  identical body. Route-level proof: kinds `race` and `idempotency` of `api-security-testing`.

## Resource limits

- Rate limits per actor and per source address, stricter on login, reset, signup, search, export and
  any call that costs money (SMS, e-mail, model tokens). Answer 429 with `Retry-After`.
- Caps checked before the work: request body, page size (`limit` with a maximum), batch size, file
  size and uncompressed size, query depth or cost (GraphQL, ASVS 4.3.1), regex input length.
- Every outbound call has a timeout; every pool and queue has a bound; per-tenant quotas so one
  tenant cannot starve the others.
- Test shape: the limit plus one in the window gives 429; an over-cap body or `limit=100000` gives 413
  or 400 and no query ran; a stub upstream that never answers hits the timeout.

## Privacy

Applies to every new or changed field, log, export, integration or retention rule that touches
personal data. Sources: LGPD (Brazil, Law 13.709/2018) and GDPR (EU 2016/679). Which one applies and
who the data protection officer is: `incident.notification_law` and `incident.data_officer`; empty: ask once.

| Duty | LGPD | GDPR | What the change must have |
|---|---|---|---|
| Legal basis and purpose | art. 7 (art. 11 for sensitive data) | art. 6 (art. 9 for special categories) | a row in the record of processing: field, purpose, basis |
| Minimization | art. 6, III (necessity) | art. 5(1)(c) | only fields the purpose needs, in storage and in responses |
| Retention | arts. 15 and 16 | art. 5(1)(e) | a retention period and the job that deletes or anonymizes |
| Data subject rights | art. 18; art. 19 (full statement within 15 days) | arts. 15 to 22; art. 12(3) (one month, extendable by two with notice) | access, correction, portability and deletion reach every copy; each request is logged with the date received, the identity check, the due date and the date answered, and an open request past its due date is an incident of the tracker |
| Record of processing | art. 37 | art. 30 | the record updated in the same change |
| Impact assessment | art. 38 (RIPD) | art. 35 (DPIA) | done before release when the processing is high risk |
| Incident | art. 48; Resolution CD/ANPD 15/2024 (3 working days) | arts. 33 (72 hours) and 34 | the incident runbook names who notifies the authority and the deadline; the response itself (evidence, revocation, the clock from `[aware]`) is `incident-response` step 6 |
| International transfer | arts. 33 to 36; Resolution CD/ANPD 19/2024 | arts. 44 to 49 | each provider outside the country (an LLM or analytics provider included) listed with its country and the transfer mechanism (adequacy, standard clauses, consent); no personal field leaves before that row exists |
| Children and adolescents | art. 14 (best interest; specific parental consent for a child) | art. 8 (parental consent under 16, or the national age down to 13) | the feature knows when the data subject may be a child; parental consent recorded and verifiable; no profiling or ads by default |
| Privacy by design and by default | arts. 46 (§ 2, from the design phase) and 49 | art. 25 | the most protective setting is the default (opt-in, minimal visibility, shortest retention); the threat model and the record cover the data before the code |

- Deletion has exceptions written in the code: a legal or regulatory retention (LGPD art. 16, GDPR
  art. 17(3)) keeps the record blocked for that purpose only, with its own period; everything else goes.
- Personal data never goes to logs, analytics, error trackers or test fixtures in clear; use the
  log mask list of the House rules, else of the code (Presidio scan of `observability`).
- Test shape: the response of each role carries only the fields of its purpose; a record past
  retention is deleted by the job; a deletion request leaves no row, export or cache entry (a record
  under legal retention stays blocked, not readable by the product); a call to a provider abroad with a
  personal field fails when the transfer row is missing (config check); a new account's defaults are
  the most private ones; a sign-up that declares an age under the limit of the law that applies (row above) cannot finish
  without the parental consent record.

## LLM features

Model input that a third party can write (documents, web pages, e-mails, tickets) is untrusted, and
model output is untrusted input to every sink. The ten risks, their controls and the test that is
born per item are in `secure-review/references/llm-top10.md`.

## Data leaving the boundary

Code or data that belongs to a client or a third party (source, documents, personal data, logs,
tickets, screenshots) never goes to an external service without the explicit approval of its owner,
in writing, naming the service and the data. External service means any outside classifier, LLM,
text paste site, online translator or converter, SaaS scanner, or analyzer that uploads the input.
Unapproved: use a local tool, or send a synthetic or redacted sample, and say so. The approval
covers one service and one purpose; a new service asks again. A test that sends no real data
proves the control: the code path to the outside service is off by default and fails closed when
the approval flag is missing.

## Mobile client

A mobile app is a client the attacker owns: every control that matters runs on the server. On the
device, follow OWASP MASVS level L1 (level L2 when money or health data move): no secret in the
package, tokens only in Keychain or Keystore, TLS only, exported components and deep links validated
as input, the store privacy form equal to the record of processing. The release checks are in
`release-install/references/mobile.md`.
