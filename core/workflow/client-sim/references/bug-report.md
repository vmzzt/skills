# Bug report (template)

File: `bugs/B<n>-<slug>.md`

```markdown
B<n> [blocker | major | minor | intermittent] <what the user sees, one line>

Build: <id>   Environment: <url | device | OS>   Role: <role>   Journey: <file or "exploratory: pass name">

Steps:
  1. <action, with the exact value typed or clicked>
  2. ...

Expected: <what the design, journey or common sense says>
Actual: <what happened, exact text on screen>
Evidence: <screenshot paths>, <console or response excerpt, max 10 lines, secrets masked>
Reproduced: <k> of <n> runs
Design reference: <design file and region, when it is a fidelity bug>
```

Severity:

| Severity | Meaning |
|---|---|
| blocker | journey cannot finish, data lost or wrong, security or privacy exposure, crash |
| major | journey finishes with a workaround the user would not find, wrong state shown, design clearly broken |
| minor | cosmetic, copy, small layout drift with no effect on the task |
| intermittent | reproduced in fewer than all runs; always attach every run |

Conductor fields, added after triage:

```markdown
Root cause: <one line, from debugging>
Test: <path>::<name> (fails without fix: yes, message "<...>")
Fixed in: <commit>   Verified on build: <id>   by journey rerun: <evidence path>
```
