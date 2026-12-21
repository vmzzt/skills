# Tools: cloud-security

IAM policies in code are checked by IaC scanners; live accounts by the provider's own analyzer or by
Prowler. No in-house IAM linter or entitlement script.

| Job | Tool | Version checked 2026-12-09 |
|---|---|---|
| IAM and cloud misconfiguration in Terraform, CloudFormation, Bicep, Kubernetes | Checkov and Trivy `config` | 3.4.14 / v0.77.0 |
| Policy grammar and over-broad grants (AWS) | IAM Access Analyzer `validate-policy` | AWS CLI v2 |
| Unused access and external access in live accounts | IAM Access Analyzer (AWS), IAM Recommender (Google Cloud), Entra access reviews (Azure) | provider |
| Live account posture across providers | Prowler | 5.54.0 |

## Install

```bash
pipx install checkov==3.4.14
pipx install prowler
brew install trivy awscli
```

## Fast lane (local)

```bash
checkov -d infra/ --quiet --compact
trivy config --severity HIGH,CRITICAL --exit-code 1 infra/
aws accessanalyzer validate-policy --policy-type IDENTITY_POLICY --policy-document file://policy.json
```

Any new permission, role or trust relationship is slow lane.

## Slow lane (CI gate and periodic review)

- The `iac` job of `templates/ci/security.yml` runs Checkov and Trivy config on every IaC change.
- Periodic entitlement review: `prowler aws` (or `prowler gcp`, `prowler azure`) with read-only
  credentials, plus the provider's unused access findings. Keep the report as evidence.

## Reading the result

- Checkov prints `Check: CKV_... FAILED for resource: <name>` with file:line; exit 1 when any check
  fails. Skip a check only inline (`#checkov:skip=CKV_AWS_xx:reason`).
- `validate-policy` returns findings of type ERROR, SECURITY_WARNING, WARNING, SUGGESTION; ERROR and
  SECURITY_WARNING block. The call exits 0 with findings too: count them in the JSON, never by the exit code.
- Prowler lists each check as PASS or FAIL per resource, with severity.

## Only a human decides

- Every wildcard action or resource that stays, with its reason.
- Removing access that a person or service still claims to need.
- Who owns each machine identity.

## Sources (checked 2026-12-09)

- https://www.checkov.io/2.Basics/CLI%20Command%20Reference.html
- https://trivy.dev/docs/latest/scanner/misconfiguration/
- https://docs.aws.amazon.com/IAM/latest/UserGuide/access-analyzer-policy-validation.html
- https://docs.prowler.com/
- https://cloud.google.com/policy-intelligence/docs/role-recommendations-overview
- https://learn.microsoft.com/en-us/entra/id-governance/access-reviews-overview
