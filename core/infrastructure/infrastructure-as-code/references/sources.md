# Sources: infrastructure-as-code

Primary and public sources, read on 2026-12-08. Version is the one published on that date.

| Source | Version | URL | Used for |
|---|---|---|---|
| Terraform CLI, `terraform plan` | Terraform 1.17 | https://developer.hashicorp.com/terraform/cli/commands/plan | saved plan (`-out`), speculative plan, `-json`, `-lock=false` is dangerous, `-refresh-only`, `-detailed-exitcode` |
| Terraform, JSON output format | Terraform 1.17 | https://developer.hashicorp.com/terraform/internals/json-format | `resource_changes`, `actions`, `after`, `after_sensitive`, `resource_drift` read by `plan_summary.py` |
| Terraform, state locking | Terraform 1.17 | https://developer.hashicorp.com/terraform/language/state/locking | lock on every write operation, `force-unlock` only when the lock is stuck |
| Terraform, module development | Terraform 1.17 | https://developer.hashicorp.com/terraform/language/modules/develop | module structure, inputs and outputs, no provider in reusable modules |
| OpenTofu, state and plan encryption | OpenTofu 1.13 | https://opentofu.org/docs/language/state/encryption/ | client-side encryption of state and plan files |
| Open Policy Agent, Terraform | OPA docs, latest | https://www.openpolicyagent.org/docs/latest/terraform/ | Rego policies over the plan JSON |
| Checkov, what is Checkov | Checkov docs | https://www.checkov.io/1.Welcome/What%20is%20Checkov.html | scan of code and plan, graph checks, inline skips with reason |
| Trivy documentation | Trivy docs, latest | https://trivy.dev/latest/docs/ | `trivy config` misconfiguration scan of Terraform |
| CIS Benchmarks (public description) | page read 2026-12-08 | https://www.cisecurity.org/cis-benchmarks | consensus hardening baselines per cloud provider; Checkov maps checks to them |

Field lessons, kept as principles: a plan nobody read is not a plan; a second plan after apply must
be empty; access is never removed before the replacement path is proven; a state file is a secret.
