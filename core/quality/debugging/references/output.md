# Output template

Read at the Output step of `SKILL.md`. Fill every line; a line that does not apply says why.

## Output of debugging

```
Bug: <one sentence, as reported>
Reproduced: <command or steps> -> <observed output> | class: <Confirmed | Confirmed by inspection | Plausible | Not reproduced | Insufficient information>
Regression of: <commit and why it came back> | none found: <grep used>
Root cause: <file:line> <why>
Evidence: <log lines, boundary that broke, bisect result>
Fix: <file:line> <what changed>
Siblings checked: <call sites of the same helper or guard, each with its test> | none found: <grep used> | second occurrence: <contract test at the shared point>
Test: <test name> | red without fix: <failure message> | green with fix: <summary line>
Proven on: <environment / real resource> | Not covered: <what could not be run>
```
