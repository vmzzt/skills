# Checklists, tests and signals

Detail moved from `SKILL.md`; read it at the step that cites this file.

## Checklist while building

- [ ] Spec changed first (design-first), reviewed before handlers are written.
- [ ] Every new operation: responses documented (success and each error), auth, examples.
- [ ] Error format AC-3 used; error codes stable and listed.
- [ ] List endpoints paginated with cursor and max size.
- [ ] Retryable writes accept an idempotency key.
- [ ] Contract tests added or updated on the consumer side; provider verification green.
- [ ] Breaking diff run: zero breaking, or record plus deprecation plan.

## Checklist while reviewing

- [ ] Spec diff read next to code diff: code and spec say the same thing (field names, required, status).
- [ ] `openapi_diff.py` output attached; any breaking item has a record and sunset date.
- [ ] Every consumer from `impact-map` checked: pact verified or run in its environment.
- [ ] Errors: no internal detail or personal data in bodies; tests assert it.
- [ ] Enum additions: consumers tolerate unknown values (test exists).
- [ ] Events: envelope with id for dedupe, partition key stated, schema compatibility mode respected.

## Signals it does not fit

- Internal function signature inside one module (that is `implement`, clean code rules).
- Private endpoint used only by the same deploy unit's own frontend shipped atomically with it: still
  keep the spec, but expand and contract can be skipped when both deploy together and no cached old
  client exists (say so in the PR; mobile or desktop clients always count as old clients).

## Tests that are born

| Change | Test |
|---|---|
| New route | API test per documented status; schema validation of response against spec |
| New error | Test that triggers it and asserts problem details and code |
| Pagination | Test: first page, next token, last page, page size above max clamped or rejected |
| Idempotent write | Same key twice, one effect; same key different body, rejected |
| Consumer of a route or event | Consumer contract test published; provider verification in provider CI |
| Deprecation | Test asserts `Deprecation` and `Sunset` headers on the old route |
| Event schema change | Compatibility check against the previous schema version |
