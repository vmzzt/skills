---
name: acme-deliver
description: >-
  Drives an Acme Ledger task end to end by calling deliver-task and adding only what the Acme house
  changes: invoice and tax changes are R3, money in integer minor units, migration in staging before
  the deploy, weekly promotion PR, and the Acme PR body. Use when handed an Acme Ledger card, bug or
  spec to drive alone. Gatilhos: "faz o card do ledger", "resolve o bug da fatura", "entrega a
  tarefa da Acme", "deliver this Acme ticket", "take this ledger card end to end".
---

# acme-deliver (thin house skill, fictitious example)

This skill shows the shape of a profile skill: it never repeats the core method. It calls
`deliver-task` and lists what Acme changes. Precedence: house rule, then this skill, then the core.

## 1. Run the core

Run `deliver-task` with the profile `profiles/example/profile.md` (linked as `.agent/profile.md`).
Every gate, owner OK point and status rule comes from there.

## 2. What Acme changes

| Point | Acme rule | Check |
|---|---|---|
| Risk | A change to invoice totals, tax rules or rounding is R3 | slow lane, risk R3 written in the plan |
| Money | Integer minor units end to end; a float amount is Critical | grep of the diff for float amount fields; property test of the split (`tdd` step 9) |
| Data | Migration applied in staging before the deploy that uses it | deploy order written in the spec and in the PR |
| Public route | Rate limit and audit log line in the same PR | test per row in the error table |
| PR | Body sections in the profile order; target `dev` | PR text checked against the diff before the owner OK |
| Promotion | `dev` reaches `main` only through the weekly promotion PR | never a direct merge to `main` |

## 3. Never

- Merge an R3 change without the product owner OK recorded in the matrix.
- Write in the tracker without the owner OK (`human_ok: tracker_write`).
