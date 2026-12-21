# finish-line.md (template)

```markdown
# Finish line: <task id>

Owner channel: <from profile>
Ceilings: max rounds <n>, max cost <n> <min|tokens|money>
Ledger: <path to ledger.json>

## FL1 (covers REQ-1, REQ-2)

- Goal: <observable state outside the code, in the target environment>
- Environment: <local full stack | staging URL | installed build on device X>; build id <id or commit>
- Steps: <n> (the count of the numbered steps below, or of the "steps" of a journey JSON on the
  Script line; `check_spec.py` counts them; a scenario cites `FLn step m`, m from 1 to n)
- Script: `<path>`  (driver: playwright | cdp | cli | api | device)
- Pass criterion: <exact assertion, value the user sees>
- Positive control: <run or fixture where the check must fail, and its last result>
- Evidence: <screenshot per step at path/, video, response body, log excerpt>
- First run (before code): <date, result, failing assertion>
- Final run: <date, build id, result, evidence links>

1. <step 1 of the script, as the user does it>
2. <step 2>

## Proof budget

| Claim | Owner of the proof | Smallest evidence |
|---|---|---|
```

Checklist before G0 passes:

- [ ] Each functional requirement in the matrix maps to at least one FL.
- [ ] Each FL script exits non-zero on failure (no `|| true`, no swallowed errors, no exit code lost
      in a pipe; save output to a file and read the exit code).
- [ ] First run is red for the reason the task exists.
- [ ] Positive control shown.
- [ ] Credentials come only from env var names or the vault; nothing secret in the script or evidence.
- [ ] Evidence path is outside the repo diff (never committed by accident).
