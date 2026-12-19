# Subagent brief: three fixed lines

Every brief that hands a task to a subagent (plan, wave ticket, fast-lane or slow-lane task) opens
with these three lines, before the task text. A brief without them is not sent.

```text
1. First action, before any read of the code or any edit: invoke the entry skill with the Skill tool:
   <entry skill>. Then follow it; the lane skills it names (tdd, debugging, review, finish-line) are
   invoked at their step, not remembered.
2. Root cause only with evidence from the real environment: the reproduction, the log line, the
   command output, the query result (skill `debugging`). Never infer it from reading the code. A cause
   with no evidence is written "hypothesis: <text>, not proven" and the fix waits for the proof.
3. The final report ends with "Skills invoked: <names>" (and "none" is a finding the conductor reads).
```

Entry skill by task: `fast-lane` for a small task with no trigger, `deliver-task` for anything else,
the skill the ticket names when the plan says so.

The conductor reads line 3 first. A report without it, or with a task of the lane that lists none of
the entry skill, goes back unread: the work ran outside the method, so its gates are not evidence.
Environment of the run (shared box, parallel builds, worktree): `test-strategy`
`references/shared-environment.md`.
