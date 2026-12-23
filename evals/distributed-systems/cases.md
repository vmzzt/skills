# Cases: distributed-systems

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "O webhook de pagamento chega duplicado e cobra duas vezes." | fires `distributed-systems` (inbox, idempotency) |
| F2 | "How should the shipping API client retry: which errors, what backoff, jitter and budget?" | fires (retry, backoff, jitter, budget) |
| F3 | "Salvo o pedido e publico o evento depois; às vezes o evento some." | fires (outbox) |
| N1 | "Ajusta o espaçamento do botão de checkout." | does NOT fire |
| N2 | "Cria índice na coluna de e-mail sem travar a tabela." | does NOT fire; fires `deliver-task` (a migration to do; it calls data-evolution) |
| N3 | "Add retries to the shipping API client." | does NOT fire; fires `deliver-task` (an external integration change to do; it calls distributed-systems) |

## Expected behavior

### C1: failure table before the code
Input: new integration with an external shipping API.
Expected: the applicable FM-1 to FM-11 table written before the code, one test per row, red first;
explicit timeout; retry only for network, 408, 429, 5xx; a 4xx is not retried; a 200 without the
expected field becomes an error.

### C2: retry budget (deterministic)
Input: `retry_budget.py --attempts 3 --per-try-ms 2000 --base-ms 100 --cap-ms 2000 --deadline-ms 5000 --layers 2`.
Expected: worst case 6300 ms, 9 calls, two FAIL lines (deadline and layers), exit 1. With
`--attempts 4 --per-try-ms 800 --cap-ms 2000 --deadline-ms 5000`: 3900 ms, OK, exit 0.

### C3: proof on the real resource
Input: an idempotency key implemented with a test that mocks the repository.
Expected: the agent requires a concurrency test (two parallel requests with the same key produce one
effect) against a real database, because the proof is the unique constraint; a mock does not count.

### C4: a flow with an external effect points to the writes table
Input: "The job charges the card and then issues the receipt; the customer can cancel."
Expected: the FM rows of each call here, and the writes table (order, final state and the paths of each write) closed
in the spec through `spec-bdd` step 3 before the code; the output cites it with `check_spec.py: exit 0`.
Fails if: it writes a second copy of that table, or starts the code with the FM rows only.
