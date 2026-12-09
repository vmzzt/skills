# Output template

Read at the Output step of `SKILL.md`. Fill every line; a line that does not apply says why.

## Output of delivery-pipeline

```
Gate mirror: <command> exit 0 (<duration>) | CI first run: <link> green in <min>
Flags: <name, type, owner, remove-by> | flags_check.py -> OK
Release: <version/tag> after staging proof <link> | Rollback: <how, time>
Pipeline security: OIDC subject <repo:env> | environment <name> reviewers <n> | provenance verified on <digest>
```
