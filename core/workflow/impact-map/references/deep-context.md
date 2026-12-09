# Deep context before a high-risk change or an audit

The normal impact map lists consumers. For R3 code (auth, money, permission, tenant, signing,
destructive operations) and before a security audit, build context line by line first, with no
findings and no fixes: understanding comes before judgment.

## Phase 1. Orientation

Map the modules, entry points (routes, handlers, jobs, consumers, CLI), actors (roles, services,
external systems), storage (tables, collections, caches, files) and trust boundaries. One table, no
opinions.

## Phase 2. Function by function (only the functions on the risky path)

For each function, write:

1. **Purpose**: one sentence, in domain words.
2. **Inputs and assumptions**: parameters, the state it reads, what it assumes about each (non-null,
   validated, owned by the caller's tenant). Mark each assumption as checked here, checked upstream
   (file:line) or unchecked.
3. **Outputs and effects**: return values, writes, events, calls out, errors raised.
4. **Block by block**: what each block does and why it is in that order; first principles for
   anything non-obvious ("why is the lock taken before the read?").
5. **Cross-function flow**: who calls it with what (each caller), what it calls with what; follow
   values across the boundary, not names.

Completeness check per function: every parameter has an assumption line; every write and call out is
listed; every caller is listed with file:line.

## Phase 3. The system view

- **State and invariants**: which facts must always hold (balance never negative, one active
  subscription per account), and every function that can break each one.
- **Workflows**: the end-to-end sequences (sign up, pay, refund) with the functions in order.
- **Trust boundaries**: where data crosses from less to more trusted, and the check at each crossing.
- **Fragile clusters**: functions with many assumptions, many callers, or invariants guarded in more
  than one place.

## Rules

- No finding, no fix, no severity in this document: it is the map the reviewers use.
- Uncertain? Write "unknown" and the question; never fill the gap with a plausible guess.
- Subagents may take one module each (`plan-and-execute` Step 5), read-only, with this template; the
  conductor merges and checks cross-module flows itself.
- Output next to the impact map: `deep-context.md`. `secure-review`, `threat-model` and the variant hunt of `secure-review`
  read it.
