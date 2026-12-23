# Subagent brief: three fixed lines

Every brief that hands a task to a subagent (plan, wave ticket, fast-lane or slow-lane task) opens
with these three lines, before the task text. A brief without them is not sent. The wording does not
depend on one tool: Claude Code has a Skill tool, other executors (Codex and others) load a skill by
reading its `SKILL.md`.

```text
1. First action, before any read of the code or any edit: invoke the entry skill: <entry skill>. Use the
   skill mechanism of your tool, or read its SKILL.md first when the tool has none. Then follow it; the
   lane skills it names (tdd, debugging, review, finish-line) are loaded at their step, not remembered.
2. For a bug or a defect: the root cause only with evidence from the real environment: the reproduction,
   the log line, the command output, the query result (skill `debugging`). Never infer it from reading
   the code. A cause with no evidence is written "hypothesis: <text>, not proven" and the fix waits for
   the proof. (A task that is not a bug or defect drops this line's rule.)
3. The final report ends with "Skills used: <names>" (and "none" is a finding the conductor reads).
```

Entry skill by task: `fast-lane` for a small task with no trigger, `deliver-task` for anything else,
the skill the ticket names when the plan says so.

Below them goes the ready card, six lines (Reader, Format, Size, In, Out, Done), from a card that `ready.py check`
of `task-intake` passes. The subagent cannot ask the owner: a line in doubt comes back as a question, never as a guess.

The conductor reads line 3 first. A report without it, or that lists none of the entry skill, goes back
unread: the work ran outside the method, so its gates are not evidence.
Environment of the run (shared box, parallel builds, worktree): `test-strategy/references/shared-environment.md`.

## Economy never reaches proof

A brief may tell the agent to save tokens (short output, no re-reads) only for exploring and
drafting. Add the fixed line: "Token saving does not apply to review, audit or proof: run the real
command and read the whole output." A polish finding the agent meets on the way is handed back as a
task to delegate, never dropped.

## Cold prompt

A subagent that needs no tracker, browser or other MCP server runs without them (for example with a
strict MCP config): the tool list alone can cost many thousand tokens of cold prompt. Note the cold
prompt size once in the profile or plan, so the conductor can see the cost of each extra subagent.
