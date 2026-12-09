# Context map template

One row per pair of bounded contexts that exchange anything (call, event, shared table, file).

| Upstream | Downstream | Relation | Integration | Translation lives in | Contract test |
|---|---|---|---|---|---|
| <context A> | <context B> | customer/supplier | HTTP API v1 | B, `acl/` | consumer pact in B, verified in A |

Relations (Evans, *Domain-Driven Design*, part IV):

| Relation | Meaning | Use when | Risk |
|---|---|---|---|
| Shared kernel | Small shared model, changed only by agreement of both | Two contexts owned by the same team, model really identical | Grows into a shared monolith model |
| Customer/supplier | Downstream needs drive upstream plan | Both teams cooperate | Upstream forgets the downstream: contract tests prevent it |
| Conformist | Downstream adopts upstream model as is | Upstream will not change, model good enough | Upstream model leaks everywhere |
| Anticorruption layer | Downstream translates upstream into its own model | External, legacy or poor upstream model | Mapper drifts: test it with real payloads |
| Open host service + published language | Upstream offers a documented protocol for many consumers | Many consumers | Versioning discipline needed (`api-contract`) |
| Separate ways | No integration; duplicate if needed | Integration costs more than duplication | Divergence accepted by design |

## Checks per row

- Who owns the contract (one name: team or role).
- Where it is described (OpenAPI, AsyncAPI, schema file).
- The test that breaks when either side changes it.
- What happens downstream when upstream is down (timeout, fallback, queue).
