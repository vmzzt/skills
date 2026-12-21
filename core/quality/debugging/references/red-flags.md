# Red flags

Detail moved from `SKILL.md`; read it at the step that cites this file.

## Red flags: stop and go back to step 1

- "Quick fix now, investigate later": a fix proposed while the `Root cause: <file:line> <why>` line of the step 10 report is still empty.
- "Let me just try X and see": an edit made before writing one hypothesis and the test or command
  whose result would refute it (step 6). No hypothesis written, no edit.
- Several changes before a test run.
- "It is probably X" without evidence.
- Proposing a fix before tracing the data flow.
- "One more attempt" straight after two failed ones, without a new pass from step 1.
- Declaring "fixed" after measuring something other than what was reported.

## Diagnostic traps

Each one has a test that runs before the fix is chosen.

| Trap | Test |
|---|---|
| A number that moves is treated as fixed | Sample it twice, apart in time or load; use it only when both agree |
| The obvious owner of the fault is blamed | Count the whole suspect population (callers, hosts, versions); the owner is guilty only if the others are clean |
| A start-up failure is retried or patched | Classify first: config, permission, missing dependency or race; a retry that passes proves nothing |
| The same failure hits several jobs or machines | Look at what they share (runner image, clock, quota, network, secret) before any per-case fix |
