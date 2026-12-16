# Output template

Read at the Output step of `SKILL.md`. Fill every line; a line that does not apply says why.

## Output of infrastructure-as-code

```
Plan: <counts> | Drift: <n> | plan_summary.py --repo --base exit <code>, flags: <list or none>, not covered: <list or none>
Plan id: commit <sha> | run <id> | env <name> | state serial <n> | tf.plan sha256 <hex> | checked at apply: <yes, by which job>
Policy: checkov exit 0, trivy config exit 0, conftest exit 0 (<skips with reason>)
Risk: R<n> | owner OK: <who, when> | way back: <how, proven where; backup or snapshot id, key and restore path the change uses> | post-apply plan empty: yes
```
