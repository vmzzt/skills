# Contract rules AC-1 to AC-11 and EV-1 to EV-6

Detail moved from `SKILL.md`; the step that cites this file says when to read it.

| # | Rule | Check |
|---|---|---|
| AC-1 | Resources are nouns; methods carry semantics as defined in HTTP (GET safe, PUT and DELETE idempotent, POST neither) | No `POST /getOrders`; no GET that writes |
| AC-2 | Status codes mean what HTTP says: 200/201/202/204, 400 invalid, 401 no identity, 403 no permission, 404 not found or not in scope, 409 conflict, 412 precondition, 422 semantic, 429 rate, 5xx server | Each documented response in the spec has a test |
| AC-3 | One error format for all routes: problem details (`type`, `title`, `status`, `detail`, `instance`) plus a stable machine `code` | No route returns a bare string or a different error shape |
| AC-4 | Errors never leak internals (stack, SQL, internal hostnames) or personal data | Test asserts error body fields |
| AC-5 | Lists are paginated from day one: opaque cursor (`page_token`, `next_page_token`), max page size enforced, stable sort | Adding pagination later is a breaking change |
| AC-6 | Writes that clients may retry accept `Idempotency-Key` (see `distributed-systems`) | Test: same key twice gives one effect |
| AC-7 | Concurrency on updates: `ETag` with `If-Match`, 412 on mismatch, when lost updates matter | Test with stale ETag |
| AC-8 | Field names consistent case; timestamps RFC 3339 in UTC; money as integer minor units plus currency; ids as strings | Spec lint rule |
| AC-9 | Enums documented as open with `x-extensible-enum: true` in the schema (the breaking diff reads it in the base: mark it one release before the new value): clients must accept unknown values | Consumer test with unknown enum value |
| AC-10 | Input validated against the spec at the boundary; unknown fields rejected or ignored by a written rule | Test with extra field and with missing required field |
| AC-11 | Every route states its auth requirement and the scope or role it needs | Spec `security` present on every operation |

| # | Rule |
|---|---|
| EV-1 | Event name in past tense for facts (`order.paid`); command name imperative (`charge.request`) |
| EV-2 | Envelope with `id` (unique, for dedupe), `type`, `source`, `time`, `specversion` (version of CloudEvents), `dataschema` (absolute URI that ends in the schema version of `data`, for example `https://registry.example.com/schemas/refund.completed/v1`), `subject`/key, `data` (CloudEvents attributes when possible) |
| EV-3 | Partition key = the entity whose order matters (see `distributed-systems`, ordering) |
| EV-4 | Payload carries what consumers need to act, or a reference to fetch; decide per event and write it |
| EV-5 | Schema in AsyncAPI (channels, messages, payload schema); schema registry compatibility mode set to full (full transitive when old events are replayed). No mode enforces EV-6: backward lets a producer delete any field and full an optional one, so a removed field is refused on the schema diff |
| EV-6 | Consumers ignore unknown fields; producers never remove or retype a field in place |
