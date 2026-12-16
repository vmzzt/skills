# Quarantine

Detail moved from `SKILL.md`; read it at the step that cites this file.

## Suite quarantine with an expiry (`scripts/flaky_report.py`)

A test that fails and passes on the same code blocks everyone. Quarantine keeps the signal and
removes the block, for a limited time.

1. Detect on the suite: rerun the same commit N times (N at least 5, the profile may raise it) with
   JUnit XML output, one report per rerun, listed in `runs.json` with the run id of the executor and
   the commit (a run listed twice or of another commit is refused), then `"$SKILLS_DIR/test-strategy/scripts/flaky_report.py" analyze --runs runs.json`. Exit 1 lists each test that
   both passed and failed, with its fail rate.
2. Quarantine entry (`flaky_report.py analyze ... --propose --owner <id> --tracker <item>`):
   test id, owner, tracker item, cause hypothesis, added date, expiry at most 14 days later.
3. A quarantined test still runs in a non-blocking job and its result is recorded. It is never
   deleted, skipped or retried inside the gate.
4. The gate runs `"$SKILLS_DIR/test-strategy/scripts/flaky_report.py" check <quarantine.json> --today <date>
   --previous <base.json>` (`git show origin/<target>:<quarantine.json> > base.json`): exit 1 on an
   expired entry, an entry without owner, tracker or expiry, an added date in the future, or an
   entry whose dates moved against the target branch (`renewed`). Expired means two options, both named
   in the answer: 1. fix the cause now; 2. delete the test with the owner OK and a tracker item for
   the lost coverage. Never a new expiry date.
5. The cause is fixed by `tdd` step 6 (catalog in `tdd/references/flaky.md`). An entry leaves
   quarantine after N of N green reruns (`check --reports` lists the candidates).
6. A test that fails every time is a defect, not a quarantine case.
