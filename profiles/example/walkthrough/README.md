# Walkthrough: POST /orders with idempotency (Acme Ledger, fictitious)

One task taken through the cycle with the real scripts of the core. Every file in `outputs/` is
written by `regenerate.sh`, never by hand; CI runs `regenerate.sh --check` and fails when a script
change makes this example stale.

The task (TRK-142): "Partners must be able to create an order with POST /orders, and a retry after a
timeout must never create a second order."

| Step | Gate | Skill | File | Checked by |
|---|---|---|---|---|
| Requirements REQ-1 to REQ-5, discovery D1 to D11, spec approval line | intake, G2 | `deliver-task` | `requirements.md` | `check_matrix.py`, `outputs/check_matrix.txt` |
| Finish line written before the code | G0 | `finish-line` | `finish-line.md`, `journey.json` | `run_journey.py --all` |
| Scenarios S1 to S5 mapped to REQ ids, error-state table | G2 | `spec-bdd` | `spec.md` | `check_spec.py`, `outputs/check_spec.txt` |
| Plan after the spec, before the red tests | G4 | `plan-and-execute` | `plan.md` | `check_plan.py`, `outputs/check_plan.txt` |
| Round 1 on build b1 (no idempotency): 4 failures seen in one run | G0 loop | `finish-line`, `client-sim` | `outputs/round-1.txt` | `run_journey.py --all` |
| Round 2 on build b2: pass; the ledger says PASS | G0 loop, G6 | `finish-line`, `client-sim` | `outputs/round-2.txt`, `outputs/ledger-status.txt`, `ledger.json` | `loop_ledger.py` |

What to notice:

- The [orders book](../docs/rulebook/group/portal/orders/REGRAS.md) and its
  [history](../docs/rulebook/group/portal/orders/HISTORICO.md) are the parent records for
  `group/portal/orders/create`. Follow R-orders-1 and R-orders-2 through the Requirement
  cells of REQ-2 and REQ-3 to the AC and named test in S2 and S3.
- Requirement ids are `REQ-n`; risk is `R2`. They never share a name.
- Round 1 runs with `--all`: one run shows that replay, reuse, missing key and count all fail, so the
  fix covers them together instead of four rounds of one failure each.
- REQ-5 (concurrency) has no finish-line step: it cannot be forced from outside, so the spec names an
  integration test on a real database instead, and the matrix says so.
- `demo_server.py` stands in for the staging build. It binds to 127.0.0.1, keeps orders in memory and
  is not production code.

A second case, a rounding bug in an invoice at risk R3 (no threat model, mutation and the three
review seats stay), is in [`invoice-rounding/`](invoice-rounding/README.md); the same `regenerate.sh` writes it.

Run it yourself from the repository root:

```bash
bash profiles/example/walkthrough/regenerate.sh          # rewrite outputs/
bash profiles/example/walkthrough/regenerate.sh --check  # what CI runs
```
