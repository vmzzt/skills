# Red flags

Detail moved from `SKILL.md`; read it at the step that cites this file.

## Red flags: stop and go back to step 1

- "Quick fix now, investigate later": a fix proposed while the `Root cause: <file:line> <why>` line of the step 10 report is still empty.
- "Let me just try X and see": an edit made before writing one hypothesis and the test or command
  whose result would refute it (step 6). No hypothesis written, no edit.
- Several changes before a test run.
- "It is probably X" without evidence.
- Proposing a fix before tracing the data flow.
- "One more attempt" after two failed ones.
- Declaring "fixed" after measuring something other than what was reported.
