# Sources: cloud-security

Primary and public sources, read on 2026-12-08. Version is the one published on that date.

| Source | Version | URL | Used for |
|---|---|---|---|
| AWS Well-Architected Framework, Security Pillar | current edition, read 2026-12-08 | https://docs.aws.amazon.com/wellarchitected/latest/security-pillar/welcome.html | identity, detection, infrastructure protection, data protection, incident response |
| AWS Well-Architected Framework, Reliability Pillar | current edition, read 2026-12-08 | https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/welcome.html | backup, tested restore, recovery objectives |
| AWS IAM, security best practices | read 2026-12-08 | https://docs.aws.amazon.com/IAM/latest/UserGuide/best-practices.html | federation for humans, temporary credentials for workloads, least privilege, conditions, analyzer, guardrails |
| Google Cloud Well-Architected Framework, security pillar | read 2026-12-08 | https://cloud.google.com/architecture/framework/security | least privilege, perimeter, encryption, logging |
| Google Cloud Well-Architected Framework, reliability pillar | read 2026-12-08 | https://cloud.google.com/architecture/framework/reliability | backup and restore tests |
| Google Cloud, Workload Identity Federation | read 2026-12-08 | https://cloud.google.com/iam/docs/workload-identity-federation | keyless access from outside the cloud, attribute conditions |
| Azure Well-Architected Framework, security pillar | read 2026-12-08 | https://learn.microsoft.com/en-us/azure/well-architected/security/ | identity, network segmentation, encryption, monitoring |
| Azure Well-Architected Framework, reliability pillar | read 2026-12-08 | https://learn.microsoft.com/en-us/azure/well-architected/reliability/ | backup, recovery tests |
| Microsoft Entra Workload ID, workload identity federation | read 2026-12-08 | https://learn.microsoft.com/en-us/entra/workload-id/workload-identity-federation | federated credentials with issuer, subject and audience |
| GitHub Docs, OpenID Connect | read 2026-12-08 | https://docs.github.com/en/actions/concepts/security/openid-connect | no cloud secret stored in CI, short-lived token per run, subject claims |
| CIS Benchmarks (public description) | page read 2026-12-08 | https://www.cisecurity.org/cis-benchmarks | consensus hardening baselines per provider; the adapters point to the provider checks that map to them |

Field lessons, kept as principles: identity before network; a key that never expires is a key that
leaks; a restore never tested fails the day it is needed; never close your own way back in the same
change that opens the new path.
