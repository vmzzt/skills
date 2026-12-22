# Writes table: every write and call, seven paths each

Read at Step 3 when the flow moves money, issues a document with legal value, sends a message out or
writes in a system that is not ours. A path the table does not have comes back as one round of review
and repair each; the whole table costs one sitting before the code.

`scripts/check_spec.py` refuses a gap. The declaration comes from the spec or from the matrix (a double
spend row, the money row in `Gates:`). Nobody declared and the behavior lines show an effect: it asks.

## How to fill it

1. Under the title: `External effect: <kind>, <kind>: <what leaves>`. Kinds: money, legal document,
   outbound message, third-party write. The checker asked and there is none: `none: <reason>`.
2. `Final states:` is the closed list of states where the flow may stop, each with what is true
   outside. A state it only passes through (`paying`) is not final.
3. One row per write or call, in the order they happen; the writes of one transaction are one row. The
   second column opens with `write` and names each `table.field`, or with `call` and names the target
   and its key. The opposite flow (cancel, refund) has a table of its own when this task writes it.
4. A cell is `<final state>: <how it gets there>; <path::name of the test>`. Two paths of one row never
   share a test. `impossible: <reason>` needs a reason someone can open: a file, `row N`, an index in
   backticks, a link. A disabled button is no reason: another tab, a retry or the API gets past it. A crash
   is always possible, and so is the late answer of a call.
5. The fields table has one row per `table.field` of the write rows. Readers come from `impact-map`
   step 2 with their file, or `none: <reason>`. Meaning is `new`, `same` or `changed: decision N`; row N
   of the decisions names the field, says what its readers will show and why not a new field.

| Path | The question its cell answers |
|---|---|
| Crash before | the process dies before this row: who finds the work and finishes it? |
| Crash after | the effect happened and nobody wrote it down: what stops a second one? |
| Late answer | we gave up waiting and the effect happens later: who finds out? |
| Same request again | double click, retry, redelivery: which key or index keeps it one effect? |
| Opposite request midway | the cancel arrives while this row runs: who wins, and who undoes what is born after it? |
| Opposite request twice | two cancels: what stops the second refund? |
| Read midway | a screen, a report or a job reads the state now: what does it show or do? |

## Example to copy: pay an order and issue its receipt

```markdown
External effect: money, legal document: the card is charged at the payment provider and the receipt is issued at the tax registry

## Writes

Final states: open (no charge, no receipt); done (one charge, one receipt); cancelled (charge refunded or never made, receipt void or never issued)

| # | Write or call | Crash before | Crash after | Late answer | Same request again | Opposite request midway | Opposite request twice | Read midway |
|---|---|---|---|---|---|---|---|---|
| 1 | write `payments.status` = paying, `payments.key`, `payments.started_at` | open: nothing was saved, the customer pays again; tests/pay.spec.ts::crash before the first write | done: the resume job reads `paying` and goes on to row 2; tests/pay.spec.ts::resumes a saved payment | impossible: local transaction, no remote answer (src/pay.ts:20) | done: index `payments_order_id` gives back the first payment; tests/pay.spec.ts::double click | cancelled: the cancel writes `cancelling`, row 2 reads it and does not call; tests/pay.spec.ts::cancel before the charge | cancelled: the second cancel finds `cancelling` and changes nothing; tests/pay.spec.ts::two cancels before the charge | done: the order list shows "processing" and no pay button; tests/list.spec.ts::payment in progress |
| 2 | call the payment provider: charge, with `payments.key` | done: the resume job makes the call; tests/pay.spec.ts::resumes a saved payment | done: the call repeats with the same key and gives back the same charge; tests/pay.spec.ts::crash after the charge | done: a timeout is unknown, not refused, so the job asks by the key before any new call; tests/pay.spec.ts::charge confirmed late | done: same key, one charge; tests/pay.spec.ts::charge repeated with the key | cancelled: the job reads `cancelling` after the answer and refunds; tests/pay.spec.ts::cancel during the charge | cancelled: the refund has its own key, so there is one; tests/pay.spec.ts::two cancels during the charge | done: the revenue report counts only `done`; tests/revenue.spec.ts::skips a payment in progress |
| 3 | call the tax registry: issue the receipt, with `payments.key` | done: the resume job repeats row 2 and goes on; tests/pay.spec.ts::crash after the charge | done: the registry gives back the same receipt for the key; tests/pay.spec.ts::crash after the receipt | done: the job reads the receipt by the key until it is issued or refused; tests/pay.spec.ts::receipt issued late | done: same key, one receipt; tests/pay.spec.ts::receipt repeated with the key | cancelled: the receipt born after the cancel is voided, then the charge is refunded; tests/pay.spec.ts::cancel while the receipt is issued | cancelled: one void and one refund, each by its key; tests/pay.spec.ts::two cancels while the receipt is issued | done: the customer page shows "receipt on its way"; tests/page.spec.ts::no receipt number yet |
| 4 | write `payments.status` = done, `payments.receipt_number` | done: the registry gives back the same receipt; tests/pay.spec.ts::crash after the receipt | done: the resume job skips `done`; tests/pay.spec.ts::resume skips a finished payment | impossible: local transaction, as row 1 | done: the update asks for `status = paying`, the second one changes no row; tests/pay.spec.ts::finishes once | cancelled: with `cancelling` the update changes no row, the job voids and refunds; tests/pay.spec.ts::cancel before the last write | cancelled: after `cancelled` a cancel changes nothing; tests/pay.spec.ts::cancel of a cancelled payment | impossible: both fields in one transaction (src/pay.ts:64) |

| Field | Who else reads it | Meaning |
|---|---|---|
| `payments.status` | order list (src/orders/list.ts:14), revenue report (jobs/revenue.ts:30) | changed: decision 1 |
| `payments.key` | none: new field | new |
| `payments.started_at` | none: new field | new |
| `payments.receipt_number` | customer page (src/orders/page.ts:52) | same |

## Decisions to confirm

| # | Context | Options | Recommendation |
|---|---|---|---|
| 1 | `payments.status` gains `cancelling`; the order list and the revenue report read it | a) the new value; b) a new field `cancel_requested` | a): with a new field, `done` and "cancel requested" could both be true; the list shows "processing" and the report skips it |
| 2 | the resume job needs the time the payment started; `payments.paid_at` is printed on the customer page | a) reuse `payments.paid_at`; b) a new field `payments.started_at` | b): the reuse prints a wrong date on the page |
```
