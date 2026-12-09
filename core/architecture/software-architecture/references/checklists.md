# Checklists, tests and signals

Detail moved from `SKILL.md`; read it at the step that cites this file.

## Checklist while building

- [ ] New code placed in the module that owns the capability (not the module that is open in the editor).
- [ ] No module reads another module's tables; data access goes through the owner's `api`.
- [ ] Domain code imports no framework, ORM or transport type.
- [ ] Every external system reached through a port with an adapter and a fake for tests.
- [ ] Cross-context data translated at the boundary; external ids and enums do not leak inward.
- [ ] Structural choice written in a decision record before implementation (G5).

## Checklist while reviewing

- [ ] Module rule output (step 6) read: zero new violations, exceptions not grown.
- [ ] Change coupling: the diff does not touch many modules for one feature (shotgun surgery across
      boundaries is a finding with the boundary to move).
- [ ] New service or new module has a record with forces, options and the fitness check.
- [ ] No distributed transaction smuggled across contexts; cross-context consistency follows
      `distributed-systems` (outbox, saga) with its tests.
- [ ] Use cases testable with fakes: at least one unit test per new use case without infrastructure.

## Signals it does not fit

- Bug fix inside one function, copy change, dependency bump with no API change.
- The decision is already recorded and the task only follows it: cite the record, do not reopen.
- Someone wants a style switch (to microservices, to hexagonal) without a measured force: write the
  question as a record with status `proposed` and stop.

## Tests that are born

| Decision | Test |
|---|---|
| Module boundary | Module rule in gate (step 6) |
| Domain free of framework | Import rule (adapter tool) forbidding framework packages in domain |
| Port and adapter | Use-case unit test with fake; adapter integration test against the real resource (database, broker) |
| Bounded context translation | Unit test of the anticorruption mapper with real external payload samples |
| Contract between contexts or services | Consumer-driven contract test (`api-contract`) |
| Extraction to service | All of the above plus failure isolation test (dependency down, caller degrades as specified) |
