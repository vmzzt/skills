# STRIDE questions per boundary type

Use the block that matches each boundary. Every "no" or "unknown" is a gap until a `file:line` proves
otherwise.

## HTTP route

- S: Which guard authenticates it? Is it applied globally or per route (and is this route excluded)?
- T: Is the input validated by allowlist (unknown fields stripped or rejected)? Max lengths? Types?
- T: Are updates conditional on a version (no lost update)?
- R: Does the mutation pass through the audit layer? Is the actor recorded?
- I: Does the response use an explicit public projection? Do errors hide stack traces and internal ids?
- I: Is "exists but not yours" indistinguishable from "does not exist" where required?
- D: Rate limit per IP and per account? Body size limit? Pagination cap?
- E: Is tenant or ownership resolved on the server, never from a client-provided id or header alone?
- E: Can a mass-assignment field (role, owner, status, price) be set from the body?

## Webhook or callback from a provider

- S: Signature verified with constant-time compare over the raw body? Secret from env or vault?
- S: Timestamp tolerance to block replay of an old signed message?
- T: Is the provider response re-fetched from the provider API before trusting critical fields?
- R: Raw event stored (without secrets) for reconciliation?
- D: Idempotency key per event; duplicate delivery is a no-op?
- E: Does the event only change the resource it refers to, checked against our records?
- Malformed body or `200` without confirmation: never becomes success.

## Background job or queue consumer

- S: Who can enqueue? Is the producer authenticated (workload identity, signed message)?
- T: Message schema validated on consume?
- R: Job runs logged with correlation id?
- D: Lock or lease per resource; retry with cap and backoff; dead-letter queue?
- E: Does the job run with more privilege than the request that created it? Is the scope carried?

## File upload or download

- T: Type checked by content, not by extension; size limit; name sanitized (no path traversal)?
- I: Download authorized per file and per tenant; signed URLs expire?
- D: Decompression bombs and very large images bounded?
- E: Uploaded files never executed or served from the app origin with active content types?

## Persisted field with sensitive data

- I: In the log mask and audit sanitizer? Excluded from default projections? Encrypted at rest if required?
- I: Retention and deletion defined?
- T: Who can write it; is the write audited?

## AI agent or tool that reads external content

- Is external text (e-mail, web page, chat message, issue body, document, tool output) treated as
  data, never as instructions?
- Which tools can the agent call after reading external content? Are destructive or outbound tools
  (send, delete, pay, publish, merge) gated by human approval?
- Are secrets and personal data kept out of the agent's context when not needed?
- Can the content make the agent exfiltrate data (render an image URL, call a webhook with data)?

## Permission or role change

- E: Who can grant the role? Can a user grant themselves or escalate through an invite flow?
- R: Grants and revocations audited with actor and reason?
- Legacy roles still accepted anywhere?

## Configuration and secrets

- Fail-open defaults: missing env var falls back to a weak value or disables auth?
- Secrets only from env or vault; never in code, logs, test output or CI echo?
- Debug features off by default in production builds?

## Build or release pipeline (SLSA threats)

- S: Can someone publish as the project (a developer key on a laptop, a shared registry token)?
  Provenance signed by the CI identity, not by a person?
- T: Can a pull request from a fork run code with write tokens or reach the release cache? Are actions,
  images and build tools pinned by digest or commit? Can a dependency's install script change the build?
- R: Is every release traceable to a reviewed commit, a CI run and a provenance document?
- I: Can a build step read the signing key or production secrets it does not need?
- D: Can an unpinned upstream outage or deletion stop the release?
- E: Can a contributor without merge rights trigger a release, edit the workflow that releases, or
  disable branch protection?

## Money flow (balance, payment, refund, credit, coupon, quota)

- T: Is the check of the balance and the debit one atomic step (conditional update, unique
  operation id, row lock, compare-and-set)? A read followed by a write is a double spend.
- T: Does every retryable call take an idempotency key stored with the effect and the response?
- S: Is the credential a cookie? Then an anti-forgery token and an Origin check guard every POST.
- R: Is every movement a ledger row with actor, amount, operation id and the idempotency key?
- D: Is there a per-actor limit on the amount and the number of operations in a window?
- E: Can the amount, currency, price or recipient come from the client unchecked against the server?
- Rows that are always in the table: double spend, replay, and CSRF when cookies authenticate
  (money rule of `threat-model` step 5).

## Personal data (LGPD, GDPR)

- I: Is each new personal field needed by the purpose? Does each response return only those fields?
- I: Does the field reach logs, analytics, error trackers, exports or a third party?
- R: Is the field in the record of processing with purpose and legal basis? Is a DPIA (RIPD) needed?
- T: Is there a retention period and a job that deletes or anonymizes past it?
- E: Do access, correction and deletion requests of the data subject reach every copy?

