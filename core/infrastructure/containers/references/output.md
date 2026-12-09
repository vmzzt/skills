# Output template

Read at the Output step of `SKILL.md`. Fill every line; a line that does not apply says why.

## Output of containers

```
hadolint and trivy config and checkov exit <codes> | trivy image <digest>: 0 HIGH/CRITICAL (<accepted with expiry>)
cosign verify <digest>: OK (identity <ref>) | SBOM attached | PSS restricted: enforced on <ns>
Default deny proven: <test pod -> timeout> | Risk: R<n> | way back: previous digest <sha>
```
