# Output template

Read at the Output step of `SKILL.md`. Fill every line; a line that does not apply says why.

## Output of infrastructure-as-code

```
Plan: <counts> | Drift: <n> | plan_summary.py exit <code>, flags: <list or none>
Policy: checkov exit 0, trivy config exit 0, conftest exit 0 (<skips with reason>)
Risk: R<n> | owner OK: <who, when> | way back: <how, proven where> | post-apply plan empty: yes
```
