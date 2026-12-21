# OWASP API Security Top 10 (2023): test catalog

The official ids are `API` plus the rank and the edition (rank 1 of 2023 is written "API" "1:2023" in
the OWASP document). The table keeps the rank in its own column. ASVS ids are of ASVS 5.0.0.

| Rank | Risk | Root cause | Probe kind | Tests in the suite (each one red first) | ASVS 5.0 |
|---|---|---|---|---|---|
| 1 | Broken Object Level Authorization (BOLA) | the object is loaded by an id from the client without checking that the actor may reach it | `bola` (a write needs `verify`: the object read back before and after each denied call) | actor B reads, updates, deletes and lists-with-filter the object of A: denied, no side effect, no count leak in the list; tenant B with the id of tenant A; nested ids (`/orgs/{org}/items/{id}` with an item of another org) | 8.2.2, 8.3.1, 8.4.1 |
| 2 | Broken Authentication | weak credential flows and token validation | `auth`, `jwt`, `rate_limit` on login | missing, garbage, expired, wrong-audience and wrong-algorithm token: 401; the old token after logout and after a password change: 401; password reset token single use and short lived; login and reset limited per account and per source | 6.3.1, 9.1.1, 9.1.2, 9.2.1, 9.2.3 |
| 3 | Broken Object Property Level Authorization (BOPLA) | the whole model is bound from input or serialized to output | `mass_assignment` (read back by `read.actor`, an admin) | write with privileged fields does not change them; read returns only the projection of the actor's role (no hash, internal flag, other users' data) | 15.3.1, 15.3.3, 8.2.3 |
| 4 | Unrestricted Resource Consumption | no cap on size, count, time or paid side effects | `resource`, `rate_limit` | page size above the cap clamped; body over the limit 413; upload size and count capped; per-actor quota on SMS, e-mail, report generation; timeout on slow queries | 2.4.1, 4.3.1, 5.2.1, 15.2.2 |
| 5 | Broken Function Level Authorization (BFLA) | admin or write functions reachable by lower roles, often by changing the method or the path prefix | `bfla` | each lower role gets 403 on every admin route and on every method of the resource (GET allowed does not mean DELETE allowed); hidden routes from the inventory included | 8.2.1, 8.3.1 |
| 6 | Unrestricted Access to Sensitive Business Flows | a legitimate flow automated at scale (scalping, spam signups, coupon abuse) | `rate_limit` per flow, `race`, `idempotency`, `csrf` | the flow refuses beyond the per-actor or per-device limit; replay of the same request does not repeat the effect; N parallel spends of one balance give one debit (read back); a cookie POST without the anti-forgery token is refused | 2.3.2, 2.4.1, 2.4.2 |
| 7 | Server Side Request Forgery | the server fetches a URL the client controls | `ssrf` (canary on by default) | URL field with loopback, private, link-local, metadata, IPv6 loopback, decimal or octal IP, DNS name resolving to private, redirect to private, non-http scheme: refused; allowlist of hosts when possible | 1.3.6, 15.3.2, 13.2.4 |
| 8 | Security Misconfiguration | defaults left on, verbose errors, permissive CORS, missing headers | `headers`, `cors`, `inventory` | an exception path returns a generic error with a correlation id and no stack; CORS refuses a foreign origin; debug and docs routes absent or protected in production | 13.4.2, 13.4.5, 16.5.1, 3.4.2 |
| 9 | Improper Inventory Management | old versions, debug or shadow routes outside the controls | `coverage`, `inventory` | test that lists the routes of the framework and compares with the OpenAPI document (no undocumented route); old version routes go through the same guards | 13.4.5, 15.2.3 |
| 10 | Unsafe Consumption of APIs | third-party responses trusted more than user input | code read plus tests | the client validates schema, size and content type of the response, follows no redirect blindly, verifies TLS, has a timeout; a malicious response (oversized, wrong type, injection text) is rejected | 12.3.2, 13.2.4, 16.5.2 |

## How to write the denial so it proves something

1. Positive control first: the owner or the allowed role, same request, succeeds.
2. Swap exactly one thing: the actor (BOLA), the role (BFLA), one extra field (BOPLA).
3. Assert status AND side effect: after the denied DELETE, the object still exists; after the denied
   PATCH, a read by the owner shows the old value.
4. Assert what leaks: the denied response holds no field of the object (use a marker value).
5. For "not found" semantics, compare with the response for a random missing id.

## Lists and search

A list endpoint is a BOLA surface too: filters (`?ownerId=`, `?tenant=`), includes and expansions
(`?include=owner.email`), exports and counts. Test that a filter naming another actor returns only
the caller's objects (or an error), and that the total count does not reveal others' records.

## GraphQL and batching

Per field authorization (a resolver is a route), depth and cost limits, introspection off in
production (ASVS 4.3.1, 4.3.2), batched queries counted against the rate limit one by one.

| Risk (API Top 10 2023) | Test that is born |
|---|---|
| BOLA, object level authorization | `bob` reads, updates and deletes the object of `alice`: denied, no side effect; with `not found` semantics the status equals the one for a missing id |
| Broken authentication | the valid credential succeeds first (positive control); then no credential, garbage, expired, wrong-audience, `alg` none in any letter case, foreign-key token, key embedded in the header (`jwk`), key URL in the header (`jku`, `x5u`, never fetched), `kid` with a path or SQL, an HMAC token signed with the public key of an RS or ES issuer: 401; login brute force hits the limit |
| BOPLA, property level | a write with `role`, `ownerId`, `tenantId`, `price`, `isAdmin`, `status` does not change them (read back); a read returns only the public projection |
| Unrestricted resource consumption | page size above the cap is clamped or refused; body over the limit gives 413; expensive operation has a quota |
| BFLA, function level | each role below the required one gets 403 on admin and write routes; the allowed role succeeds (positive control) |
| Sensitive business flows | the flow (checkout, invite, coupon, signup) has a per-actor limit or anti-automation control and a test that exceeds it; money: N parallel spends give one debit (balance read back), the same idempotency key gives one effect, a cookie POST without the anti-forgery token is refused |
| SSRF | URL fields reject internal, loopback, link-local, metadata and non-http schemes, after DNS resolution and on every redirect |
| Security misconfiguration | error responses carry no stack trace; debug routes absent; CORS refuses a foreign origin with credentials |
| Improper inventory | every route in the code is in the OpenAPI document; old versions retired or under the same controls |
| Unsafe consumption of APIs | responses from third parties are validated (schema, size, timeout) before use; TLS verified |
