# Domain glossary and when a decision deserves a record

Precise words make agents precise. A term used with two meanings produces two implementations.

## Where it lives

- One context: `GLOSSARY.md` at the repo root, decision records in the folder of `records.decisions`.
- Several contexts (separate domains in one repo): a `GLOSSARY-MAP.md` at the root pointing to one
  `GLOSSARY.md` per context folder; system-wide decisions at the root, context decisions inside it.
- Create files lazily: the glossary when the first term is resolved, the records folder with the
  first record.

## Entry format

```markdown
## Cancellation
A customer ends an Order before it ships. Partial cancellation removes Lines, never the Order.
Not: refund (money back after shipping), void (payment never captured).
Code: `Order.cancel()`, `OrderLine.remove()`; event `order.cancelled`.
```

Rules: one canonical term per concept; "Not:" lists the near words it must not be confused with;
"Code:" names where the term appears. No implementation decisions, no specs, no scratch notes: a
glossary is only a glossary.

## During design and review

- A term that conflicts with the glossary is called out at once: "the glossary says X, you mean Y:
  which one?"
- A vague or overloaded word gets a proposed canonical term ("account": Customer or User?).
- Relationships are stress-tested with concrete edge scenarios that force the boundary.
- A claim about how the system works is checked against the code; a contradiction is surfaced
  with file:line.
- Resolved terms are written to the glossary right away, not batched.
- Vocabulary from a neighboring platform or standard is welcome when it is precise; write the
  mapping in the entry.

## When a decision gets a record

Offer a record only when all three hold:

1. **Hard to reverse**: changing it later costs real work or data migration.
2. **Surprising without context**: a future reader would ask "why like this?"
3. **A real trade-off**: there were genuine alternatives and one was picked for reasons.

Missing any of the three: it goes in the PR description, not in a record. `decision-record` covers
the record format; this file decides whether one is needed.
