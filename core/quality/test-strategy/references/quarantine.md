# Quarantine

Detail moved from `SKILL.md`; read it at the step that cites this file.

## Suite quarantine with an expiry (`scripts/flaky_report.py`)

A test that fails and passes on the same code blocks everyone. Quarantine keeps the signal and
removes the block, for a limited time.

1. Detect on the suite: rerun the same commit N times (N at least 5, the profile may raise it) with
   JUnit XML output, one report per rerun, listed in `runs.json` with the run id of the executor and
   the commit (a run listed twice or of another commit is refused):
   `{"commit": "<sha>", "runs": [{"id": "<run id>", "commit": "<sha>", "report": "run-1.xml"}]}`. Then `"$SKILLS_DIR/test-strategy/scripts/flaky_report.py" analyze --runs runs.json`. Exit 1 lists each test that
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
6. A test that fails every time is a defect, not a quarantine case. One exception: a red test with no
   source for its expected value, waiting for an owner answer (`tdd` step 3 item 5). Its cause is
   `question: <what was asked>`; the expiry rule is the same, and the answer turns it into a bug or a
   corrected test.
7. The owner of the suite approves each entry in the pull request that adds it. An agent proposes the
   entry; it never merges on its own entry to make a gate pass.
8. File format, in the repository and reviewed like code, dates `YYYY-MM-DD`:
   `{"entries": [{"test", "owner", "tracker", "cause", "added", "expires"}]}`. Test id =
   `classname::name` of the JUnit XML (`file::name` when classname is empty).
9. More than 2% of the suite in quarantine goes to the team status.
