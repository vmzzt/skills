# Output template

Read at the Output step of `SKILL.md`. Fill every line; a line that does not apply says why.

## Output of data-evolution

```
Phases: 1 expand (PR a) / 2-4 dual write, backfill, switch (PR b) / 5 stop old writes: old column accepts absence (PR c), then code (PR d) / 6 contract (PR e, after <date>)
Deploy order: <schema then code | code then schema>; rollback per phase: <...>
Lint: squawk on <SQL file or ORM SQL> -> OK (or flags with justification) | Migration test on N-1 data: <name> -> pass
Sensitive fields: <field: class, protection>
```
