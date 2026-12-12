# Orders

| Id | Rule | Source | Confirmed | Owner role | Status | Guard |
|---|---|---|---|---|---|---|
| R-orders-1 | Replay the stored order for the same key and body. | TRK-142 request | 2026-12-07 | product owner | pending | tests/orders/idempotency.spec.ts::replays stored answer for same key |
| R-orders-2 | Reject a changed body under the same key with 422. | TRK-142 review comment | 2026-12-07 | tech lead | pending | tests/orders/idempotency.spec.ts::rejects key reused with another body |
