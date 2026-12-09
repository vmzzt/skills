# Cloud adapters

How each provider fulfills the controls of `cloud-security` (rows `identity`, `workload-credentials`,
`network`, `egress`, `secrets`, `encryption`, `audit-log`, `backup`, `cost`). Installed at
`$SKILLS_DIR/_adapters/cloud/<provider>.md`.

| File | Provider |
|---|---|
| `aws.md` | Amazon Web Services |
| `gcp.md` | Google Cloud |
| `azure.md` | Microsoft Azure |

Every command is read-only. Placeholders in `<>` come from the project profile. Paste the output of
the command as evidence; a control without a command run is not verified. Policies in IaC are checked
by Checkov and Trivy config; live accounts by the provider analyzer or Prowler
(`cloud-security/references/tools.md`).
