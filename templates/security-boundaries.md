# Security boundaries of <repository>

Living inventory, one per repository, kept at `docs/security-boundaries.md`. Each row is a guard that,
if it broke, would let an actor cross a line (tenant, role, trust, data). Method and rules:
`core/security/threat-model/references/security-boundaries.md`; `secure-review` step 3 reads it.

| Guard (what it stops) | Code that enforces (file:line) | Adversarial test (fails without the guard) | Legitimate control (still passes) | Coverage |
|---|---|---|---|---|
| <actor A cannot do X to Y> | `<path>:<line>` | `<test file>: "<name>"` | `<test file>: "<name>"` | strong / partial: <what is missing> / future: <owner> |

Rules:

- `strong`: the adversarial test fails when the guard is removed (proved once by reverting it) and the
  control test passes. `partial`: say what is missing. `future`: no test yet, with an owner and a date.
- A PR that changes a file in the "code that enforces" column extends the adversarial test and the row
  in the same PR; the diff of that file with no test change is an Important finding.
- A new guard from a threat model row gets its row here when the change merges.
- A test that only checks "denied" can pass for the wrong reason: it needs the legitimate control too.
- Keep one table per trust line when the repository has several (tenant, role, process, network).
