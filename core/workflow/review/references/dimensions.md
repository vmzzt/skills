# Review dimensions

Give each reviewer only the dimensions it owns. The Spec reviewer owns the Spec axis; the Guard
reviewer owns the Guard axis. At the R2 level, and in the compact form of R3, one reviewer owns both (compact: plus
the `secure-review` pass, in its own part of the report). (R0 to R3 always mean risk levels, never reviewer names.)

## Spec axis (Spec reviewer)

1. **Conformance**: built what the request asked, nothing more, nothing less. Quote the sentence.
2. **Behavior and regression**: callers of every changed signature (grep old and new names); tests
   weakened to pass (looser assert, skip, only, lowered count, new baseline) are Critical.
3. **Vacuous test**: remove the fix mentally or for real; does the test still pass? Ask for the table
   `part reverted | how the test fails`. Failure must be the behavior, not an import or type error.
4. **Error-state table**: complete, one test per row. Transient only network, 408, 429, 5xx. Definitive
   errors win over cached data. Success without confirmation never becomes success. Accepted action
   re-enables only after a re-read that started after the acceptance.
5. **UI transitions**: switching item, branch or mode on the same mounted component, not only each
   state mounted fresh. Attributes fixed by the browser at navigation start keep stale values when a
   framework reuses the element; prove with a re-render between branches.
6. **Contract**: front and back field by field; producer and every consumer from the impact map.
7. **Consumers outside CI**: README command, scripts, container, deploy manifest, other OS, other
   repo. Each executed in its environment or `not covered: reason`. Never "ok" from reading.
8. **Concurrency and order**: two requests at once, replay, out of order, another tab, leave and come
   back, response after leaving.
9. **Docs and decisions**: repo docs, decision records, rules index, env and contract sections of the
   PR match the diff.
9b. **Stale comments and docs**: a comment, docstring, README line or doc that describes the changed
    lines (grep the symbol and the old behavior words) is updated or removed in the same diff. A
    finding needs the file:line of the stale text and the new behavior that contradicts it
    (Important; Optional when only wording drifted). Seed: list comment blocks within a few lines of
    each changed hunk, then read each against the new code. A comment that states a constraint ("do
    not remove", "do not change", "keep in sync with", a workaround explanation) is not polished: the
    finding is `encode or delete` (9c).
9c. **Constraint comments**: a comment in the diff that states a constraint is a finding `encode or
    delete`. Encode it as a type, a test or a lint or CI check whose message names the fix
    (`tdd/references/correction-ladder.md`), then delete the comment. The only comments that stay are
    about something we cannot change (an external vendor, a protocol, a license) and name that source.
    A finding cites the file:line of the comment and the cheapest check that would carry it.
10. **Batch and new kinds**: a batch delete or cleanup reads every affected record first (no hidden
    `LIMIT` or page cap), aborts when that read fails, and cannot race with jobs that recreate
    references; a new type or state value reaches every consumer of the discriminator (filters,
    enrichment, cache keys and invalidation, contracts); an input field accepted and ignored is
    rejected before the queue. Details in `secure-review` step 4.
11. **Property and mutation evidence**: pure transformations, parsers and money code in the diff have
    a property test or a written reason (`tdd` step 9); R3 diffs bring the mutation table of the
    changed files (`tdd` step 8).
12. **Recurring defects**: grep the diff for each "Review signal" of
    `implement/references/recurring-defects.md` (every row of the table). A signal without the row's test is a finding
    (Important; Critical when it moves money, permission or personal data); the row's test is the
    reproduction scenario.

13. **New front door**: a route, adapter, client, harness or CLI the diff creates or extends does not
    inherit the fixes of the older ones. List the cross-cutting invariants the old doors enforce
    (authorization, scope, sanitization, path normalization) and ask for one test per invariant on the
    new door; a door without them is a finding (Important; Critical when it moves money, permission
    or personal data).

## Guard axis (Guard reviewer)

Code, data or a tool in the diff that sends client or third-party material to an external service
without the owner's approval: Critical (`secure-coding`, "Data leaving the boundary").

1. **Security**: authorization per route, tenant isolation, input size limits, rate limit on public
   routes, secrets or personal data in logs, tests, fixtures, commits or CI output, unsafe HTML, SSRF,
   CSP impact of new scripts or origins, signing keys and update manifests.
2. **Removed code and blast radius**: blame what the diff deletes. Removing a fix, a validation or a
   security control is Critical unless the PR explains it. Count callers of each changed
   security-relevant function; a wide blast radius deepens the review. A "just a refactor" touching
   auth, money or validation is reviewed as R3 until shown otherwise.
3. **Supply chain**: new dependency license, maintainer, age, downloads, open CVE; lockfile change
   justified.
4. **Workflows and infra**: scheduled jobs, `continue-on-error`, `|| true`, broad permissions, secrets
   in `pull_request` jobs, duplicated push and PR runs; zizmor and actionlint
   on every changed workflow file (`secure-review/references/tools.md`).
5. **Engineering quality**: readability, separation of responsibilities, module rule, error handling,
   log quality (no print debugging, no swallowed exception), performance, accessibility for UI. When
   the repo has a quality baseline: the `quality-gate` check printed `ratchet: ok`; a new exclusion,
   a raised limit, a lowered threshold or a hand-edited `baseline.json` in the diff is Critical.
6. **Observability**: new failure path has structured log plus metric or alert.
7. **Hygiene**: AI marks per profile, PR format, temporary files, version file untouched, identity.
8. **Visual** (diff touches a screen): new hardcoded colors and sizes counted, render measured by
   computed style against the approved prototype (`design-first` step 7 report, `OK` on the head
   commit), console free of CSP violations, screenshot, every
   language shipped.
9. **Smells** (always Optional): unclear name, duplication in the diff, feature envy, data clumps,
   primitive obsession, repeated switch, shotgun surgery, divergent change, speculative generality,
   message chains, middle man, refused bequest (implementer ignores most of what it inherits). A
   documented repo standard that endorses one of these wins over the smell.

## Round 2: only the delta, and when it holds

The reviewer holds the merge only for a Critical confirmed with its scenario (inside or outside the delta), or when the
delta breaks what worked, loses or exposes data, or does not fix what was asked. Anything else is a follow-up with an owner. Measured on one day of real work (305 agent runs, 93
verdicts): the first round found something serious in 40 of 55, the second in 16 of 24, the third and later in 1 of 14
(5 targets, a small sample). So the second round pays and a third one does not: what is left after it is the
confirmation of the fix by who asked for it.

## Severity mapping

| Ours | Common team scale |
|---|---|
| Critical | P0, P1 |
| Important | P2 |
| Optional | P3 |

## The three axes (moved from SKILL.md Step 1)

- **Spec reviewer** (spec, behavior, tests): matrix against request sentence by sentence; each row has code, test
  and proof; the test fails without the fix (ask for the mutation table); error-state table complete;
  callers of everything that changed signature; consumers outside CI executed or `not covered`;
  state transitions in UI, not only each state mounted from scratch.
- **Guard reviewer** (security, repo and team conventions): authorization, tenant, input limits, secrets and personal data in
  logs, tests, commits or CI output, audit trail, deploy order, rollback, dependency added. On R3, write
  the attack the PR should stop and try to make it work in the code; each finding carries the
  exploitation steps or "not exploitable because <control at file:line>".
- **Rules check** (conductor, all levels): start from changed branches in the diff, including
  deleted rules. Trace each through the rules index, requirement, scenario, AC and named test.
  Compare the assertion to the actual outcome. A missing, skipped, shared or vacuous test for an
  AC is Critical. Cite the scenario or changed line and a concrete input that would slip through.
  In a spec-only review check the test mapping. In a code review inspect the implemented test.
- With a configured book, verify the same rule id, proposed wording, source and card event in
  `REGRAS.md` and `HISTORICO.md`. A pending revision recorded during intake counts before merge.
  A promised edit or a history entry alone fails. For a private book verify the scoped records
  separately and report only safe ids and status. If inaccessible, mark unverified and Block
  until checked. With no configured book, use the sourced matrix and rules index.
- Ask the owner about unstated intent. Keep proven gaps in tests and book updates as findings
  while the decision is open.

