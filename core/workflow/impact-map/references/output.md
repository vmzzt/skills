# Impact map: output template

Detail moved from `SKILL.md`; the step that cites this file says when to read it.

```
Theme: <theme> | Repo: <repo> | Context: <module(s)>
| Invariant (one sentence, code vocabulary) | Source (doc file:line) | Guarding test (file:line, name) | Decision (record id) |
Consumers: | kind | file:line or system | how it is exercised | covered / not covered: reason |
Env per environment: | var or config | local | staging | production |
Migrations and indexes: <files>
Deploy order: <what goes before what, who runs it>
Today -> After: <10 lines max>
No guard: <rules with no test>  -> go to tdd as "test to be born"
Depth: <R3: deep context built first, references/deep-context.md | normal>
Decisions to confirm: <rule the change alters that no doc or record covers; options, each with its cost, and Recommendation: <n>, because <reason>>
Not in index: <rules found that have no index line>
```
