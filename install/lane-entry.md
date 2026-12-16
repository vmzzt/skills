<!-- skills-repo:lanes begin (written by install.sh --entry; edit install/lane-entry.md in the skills repository) -->
## Lanes: every task that changes code, config or tests

1. Before the first edit, choose the lane. The FIRST line of your first message is `fast lane` or
   `slow lane: <trigger>`, and the final report opens with the same line.
2. In the same turn, before you read or edit code, load `fast-lane` (or `deliver-task` for the slow
   lane): Skill tool if the agent has one, else read and follow its `SKILL.md`. Not loaded: failed task.
3. Slow lane when any is true: a role or audience sees data it did not see before, auth or permission,
   money, vulnerability, external API version, data migration, infra or CI, new dependency, public
   route, webhook, job or integration, ambiguous rule, task back from QA, hard-to-reverse data
   operation, a test or check made weaker, more than one day. Unsure: slow lane. Otherwise: fast lane.
4. Proportional: read a reference only at the step that cites it; run each test command with a time
   bound (`timeout 300 <cmd>`), never in watch mode.
5. A question that changes nothing needs no lane.
<!-- skills-repo:lanes end -->
