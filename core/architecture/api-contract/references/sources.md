# Sources: api-contract

- R. Fielding, M. Nottingham, J. Reschke (eds.), RFC 9110 "HTTP Semantics", IETF, 2022.
  https://www.rfc-editor.org/rfc/rfc9110 . Method safety and idempotency, status code meanings,
  conditional requests (ETag, If-Match, 412).
- M. Nottingham, E. Wilde, S. Dalal, RFC 9457 "Problem Details for HTTP APIs", IETF, 2023.
  https://www.rfc-editor.org/rfc/rfc9457 . Error format.
- S. Dalal, E. Wilde, RFC 9745 "The Deprecation HTTP Response Header Field", IETF, March 2025.
  https://www.rfc-editor.org/rfc/rfc9745 . Deprecation header and `deprecation` link relation.
- E. Wilde, RFC 8594 "The Sunset HTTP Header Field", IETF, 2019.
  https://www.rfc-editor.org/rfc/rfc8594 .
- G. Klyne, C. Newman, RFC 3339 "Date and Time on the Internet: Timestamps", IETF, 2002.
- IETF httpapi WG, "The Idempotency-Key HTTP Header Field" (Internet-Draft, in progress).
  https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/ .
- OpenAPI Initiative, OpenAPI Specification 3.1.0, 2021. https://spec.openapis.org/oas/v3.1.0 .
- AsyncAPI Initiative, AsyncAPI Specification 3.0.0, 2023.
  https://www.asyncapi.com/docs/reference/specification/v3.0.0 . Channels, operations, messages,
  request/reply.
- CNCF, CloudEvents Specification 1.0. https://github.com/cloudevents/spec . Event envelope attributes.
- Google API Improvement Proposals: AIP-158 Pagination (https://google.aip.dev/158), AIP-180 Backwards
  compatibility (https://google.aip.dev/180), AIP-185 Versioning (https://google.aip.dev/185),
  AIP-193 Errors (https://google.aip.dev/193). Adding pagination later is breaking; source, wire and
  semantic compatibility.
- Microsoft REST API Guidelines. https://github.com/microsoft/api-guidelines . Versioning, errors,
  long-running operations.
- Ian Robinson, "Consumer-Driven Contracts: A Service Evolution Pattern", martinfowler.com, 2006.
  https://martinfowler.com/articles/consumerDrivenContracts.html .
- Pact documentation. https://docs.pact.io/ and "Can I Deploy" https://docs.pact.io/pact_broker/can_i_deploy .
  Consumer tests publish pacts, provider verification, deployment check per environment.
- Danilo Sato, "ParallelChange", martinfowler.com, 2014. https://martinfowler.com/bliki/ParallelChange.html .
  Expand, migrate, contract for interface changes.

Field lesson, kept as a principle: every consumer of a changed contract is executed in its own
environment before the PR; a premise read in code is not proof.
