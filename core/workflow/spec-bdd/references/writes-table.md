# Writes table: every write and call, seven paths each

Read at Step 3 when the flow has an external effect: money that moves, a document with legal value, a message
out, a write in a system that is not ours. A path the table does not have comes back as one round of review and
repair each; the whole table costs one sitting before the code.

`scripts/check_spec.py` compares names and forms. It does not read meaning: whether an answer is true is for the
owner and the reviewer.

## How to fill it

1. `External effect:` under the title names each effect, with commas: `charge card, issue receipt`. The undo is an
   effect too (`refund card`). Each name has its row in the table. No effect: `none`.
2. `Final states:` is the closed list of states where the flow may stop, each with what is true outside. A state it
   only passes through (`paying`) is not final.
3. `Opposite flow:` says where the cancel or refund has its rows: `table N` of this section, `task <id>` or `none`.
4. One row per write or call, in the order they happen; the writes of one transaction are one row. The second column
   has two forms: `write <field> = <value>, <field>` and `call <effect> with key <field>`. A write that is itself
   the effect (a transfer between two balances of ours) is `write <effect>: <field>, <field>`.
5. A cell is `<final state>: <how it gets there>; <path::name of the test>`. Each cell has its own test.
6. The other form of a cell is `impossible: <constraint | lock | transaction | idempotency key> (<file:line>)`, a
   name in the code (`payment_job`), never a plain word, before the file when it has one. A screen or a habit of the
   user guarantees nothing. A crash is always possible, and so is the late answer of a call.
7. The fields table has one row per field of the write rows. Readers come from `impact-map` step 2 with their file,
   or `none: <reason>`. Meaning is `new`, `same` or `changed: decision N`; row N of the decisions names the field, says
   what its readers will show and why not a new field.

| Path | The question its cell answers |
|---|---|
| Crash before | the process dies before this row: who finds the work and finishes it? |
| Crash after | the effect happened and nobody wrote it down: what stops a second one? |
| Late answer | we gave up waiting and the effect happens later: who finds out? |
| Same request again | double click, retry, redelivery: which key or index keeps it one effect? |
| Opposite request midway | the cancel arrives while this row runs: who wins, and who undoes what is born after it? |
| Opposite request twice | two cancels: what stops the second refund? |
| Read midway | a screen, a report or a job reads the state now: what does it show or do? |

## Example to copy: pay an order and issue its receipt, and the cancel that undoes both

```markdown
External effect: charge card, issue receipt, void receipt, refund card

## Writes

Final states: open (no charge, no receipt); done (one charge, one receipt); cancelled (charge refunded or never made, receipt void or never issued)
Opposite flow: table 2

| # | Write or call | Crash before | Crash after | Late answer | Same request again | Opposite request midway | Opposite request twice | Read midway |
|---|---|---|---|---|---|---|---|---|
| 1 | write `payments.status` = paying, `payments.key`, `payments.started_at` | open: nothing was saved, the customer pays again; tests/pay.spec.ts::crash before the first write | done: the resume job reads `paying` and goes on to row 2; tests/pay.spec.ts::resumes a saved payment | impossible: transaction (src/pay.ts:20) | done: index `payments_order_id` gives back the first payment; tests/pay.spec.ts::double click | cancelled: the job reads `cancelling` before row 2, does not call and goes to table 2; tests/pay.spec.ts::cancel before the charge | cancelled: the second cancel finds `cancelling` and changes nothing; tests/pay.spec.ts::two cancels before the charge | done: the order list shows "processing" and no pay button; tests/list.spec.ts::payment in progress |
| 2 | call charge card with key `payments.key` | done: the resume job makes the call; tests/pay.spec.ts::resumes before the charge | done: the call repeats with the same key and gives back the same charge; tests/pay.spec.ts::crash after the charge | done: a timeout is unknown, not refused, so the job asks by the key before any new call; tests/pay.spec.ts::charge confirmed late | done: same key, one charge; tests/pay.spec.ts::charge repeated with the key | cancelled: the job reads `cancelling` after the answer and goes to table 2; tests/pay.spec.ts::cancel during the charge | cancelled: one job per payment, so table 2 runs once; tests/pay.spec.ts::two cancels during the charge | done: the revenue report counts only `done`; tests/revenue.spec.ts::skips a payment in progress |
| 3 | call issue receipt with key `payments.key` | done: the resume job repeats row 2, gets the same charge and issues; tests/pay.spec.ts::crash before the receipt | done: the registry gives back the same receipt for the key; tests/pay.spec.ts::crash after the receipt | done: the job reads the receipt by the key until it is issued or refused; tests/pay.spec.ts::receipt issued late | done: same key, one receipt; tests/pay.spec.ts::receipt repeated with the key | cancelled: the job waits for the answer, reads `cancelling` and table 2 voids the receipt born after the cancel; tests/pay.spec.ts::cancel while the receipt is issued | cancelled: the second cancel finds `cancelling`, one void and one refund; tests/pay.spec.ts::two cancels while the receipt is issued | done: the customer page shows "receipt on its way"; tests/page.spec.ts::no receipt number yet |
| 4 | write `payments.status` = done, `payments.receipt_number` | done: the job gets the same receipt by the key and writes; tests/pay.spec.ts::crash before the last write | done: the resume job skips `done`; tests/pay.spec.ts::resume skips a finished payment | impossible: transaction (src/pay.ts:64) | done: the update asks for `status = paying`, the second one changes no row; tests/pay.spec.ts::finishes once | cancelled: with `cancelling` the update changes no row and the job goes to table 2; tests/pay.spec.ts::cancel before the last write | cancelled: after `cancelled` a cancel changes nothing; tests/pay.spec.ts::cancel of a cancelled payment | impossible: transaction (src/pay.ts:64) |

| # | Write or call | Crash before | Crash after | Late answer | Same request again | Opposite request midway | Opposite request twice | Read midway |
|---|---|---|---|---|---|---|---|---|
| 1 | write `payments.status` = cancelling, `payments.refund_key` | done: nothing was saved, the payment goes on and the customer cancels again; tests/cancel.spec.ts::crash before the cancel is saved | cancelled: the resume job reads `cancelling` too, asks for charge and receipt by the key and goes on to row 2; tests/cancel.spec.ts::resumes a saved cancel | impossible: transaction (src/cancel.ts:18) | cancelled: the second cancel changes no row; tests/cancel.spec.ts::double cancel | cancelled: a new pay finds `cancelling` and is refused; tests/cancel.spec.ts::pay after the cancel is saved | cancelled: both pays are refused; tests/cancel.spec.ts::two pays after the cancel is saved | cancelled: the order list shows "cancelling"; tests/list.spec.ts::cancel in progress |
| 2 | call void receipt with key `payments.key` | cancelled: the resume job makes the call; tests/cancel.spec.ts::resumes before the void | cancelled: the void repeats with the same key, a void receipt stays void; tests/cancel.spec.ts::crash after the void | cancelled: the job reads the receipt by the key until it is void; tests/cancel.spec.ts::void confirmed late | cancelled: same key, one void; tests/cancel.spec.ts::void repeated with the key | cancelled: the pay is refused, no new receipt; tests/cancel.spec.ts::pay during the void | cancelled: both pays are refused; tests/cancel.spec.ts::two pays during the void | cancelled: the customer page shows no receipt; tests/page.spec.ts::receipt being voided |
| 3 | call refund card with key `payments.refund_key` | cancelled: the resume job repeats row 2, finds the receipt void and refunds; tests/cancel.spec.ts::crash between the void and the refund | cancelled: same key, the provider gives back the same refund; tests/cancel.spec.ts::crash after the refund | cancelled: a timeout is unknown, the job asks by the key; tests/cancel.spec.ts::refund confirmed late | cancelled: same key, one refund; tests/cancel.spec.ts::refund repeated with the key | cancelled: the pay is refused, no new charge; tests/cancel.spec.ts::pay during the refund | cancelled: both pays are refused; tests/cancel.spec.ts::two pays during the refund | cancelled: the revenue report counts only `done`; tests/revenue.spec.ts::skips a cancel in progress |
| 4 | write `payments.status` = cancelled | cancelled: the job gets the same refund by the key and writes; tests/cancel.spec.ts::crash before the last write | cancelled: the resume job skips `cancelled`; tests/cancel.spec.ts::resume skips a finished cancel | impossible: transaction (src/cancel.ts:52) | cancelled: the update asks for `status = cancelling`, the second one changes no row; tests/cancel.spec.ts::finishes the cancel once | cancelled: a pay after it is a new payment with a new key; tests/cancel.spec.ts::pay after the cancel ends | cancelled: the unique index of the order lets one new payment in; tests/cancel.spec.ts::two pays after the cancel ends | impossible: transaction (src/cancel.ts:52) |

| Field | Who else reads it | Meaning |
|---|---|---|
| `payments.status` | order list (src/orders/list.ts:14), revenue report (jobs/revenue.ts:30) | changed: decision 1 |
| `payments.key` | none: new field | new |
| `payments.started_at` | none: new field | new |
| `payments.refund_key` | none: new field | new |
| `payments.receipt_number` | customer page (src/orders/page.ts:52) | same |

## Decisions to confirm

| # | Context | Options | Recommendation |
|---|---|---|---|
| 1 | `payments.status` gains `cancelling`; the order list and the revenue report read it | a) the new value; b) a new field `cancel_requested` | a): with a new field, `done` and "cancel requested" could both be true; the list shows "cancelling" and the report skips it |
| 2 | the resume job needs the time the payment started; `payments.paid_at` is printed on the customer page | a) reuse `payments.paid_at`; b) a new field `payments.started_at` | b): the reuse prints a wrong date on the page |
```
