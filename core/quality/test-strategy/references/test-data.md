# Test data

Detail moved from `SKILL.md`; read it at the step that cites this file.

## Test data

- Synthetic only and built by factories or builders with explicit defaults (rules: `tdd` step 7).
- Isolation per test: transaction rolled back, a schema or database per worker, or a unique prefix.
- Volume for load and soak tests is generated at the production scale the profile states (row count,
  payload size, tenant count), never copied from production.
- After a run, the environment is clean and owned by the right user: no leftover files, containers,
  generated config or root-owned build folders. A proof that leaves residue fails the next gate.
- Processes started by tests have a memory and time cap; a test that grows without limit takes the
  agent session down with it.
