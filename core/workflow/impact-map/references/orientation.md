# Orientation mode

Detail moved from `SKILL.md`; the step that cites this file says when to read it.

## Orientation mode (unknown codebase, no change defined yet)

"Explain this repository before I touch it" is the same map without the "after". Output, each line
with file:line or the command that was run:

1. How to build, test and run it: the commands, each one **executed** once with its exit code; a
   command that fails is a finding, not a footnote.
2. Entry points (HTTP routes, CLI, jobs, queue consumers, webhooks, UI routes) and where each lives.
3. Module map: one line per top-level module with its responsibility, in the vocabulary of the code.
4. Data: stores, schemas or migrations folder, external systems called and calling in.
5. Where rules live: docs, the test that guards each rule found, decision records.
6. Risky areas (auth, money, permission, tenant, destructive operations) and how they are tested.

No proposal and no refactoring idea in this mode. When a change is defined, continue at Step 1.
