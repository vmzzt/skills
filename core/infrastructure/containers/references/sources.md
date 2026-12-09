# Sources: containers

Primary and public sources, read on 2026-12-08. Version is the one published on that date.

| Source | Version | URL | Used for |
|---|---|---|---|
| Kubernetes, Pod Security Standards | Kubernetes docs, read 2026-12-08 | https://kubernetes.io/docs/concepts/security/pod-security-standards/ | `restricted` fields: runAsNonRoot, allowPrivilegeEscalation, capabilities drop ALL, seccomp RuntimeDefault, no host namespaces |
| Kubernetes, Network Policies | Kubernetes docs, read 2026-12-08 | https://kubernetes.io/docs/concepts/services-networking/network-policies/ | default deny for ingress and egress, the CNI must enforce |
| Kubernetes, RBAC good practices | Kubernetes docs, read 2026-12-08 | https://kubernetes.io/docs/concepts/security/rbac-good-practices/ | least privilege, no wildcards, escalate, bind and impersonate verbs, secrets access |
| Kubernetes, Good practices for Secrets | Kubernetes docs, read 2026-12-08 | https://kubernetes.io/docs/concepts/security/secrets-good-practices/ | encryption at rest, least-privilege access, external secret stores |
| NIST SP 800-190, Application Container Security Guide | September 2017 | https://csrc.nist.gov/pubs/sp/800/190/final | image, registry, orchestrator, container and host risks and countermeasures |
| NSA and CISA, Kubernetes Hardening Guidance | version 1.2, August 2022 | https://media.defense.gov/2022/Aug/29/2003066362/-1/-1/0/CTR_KUBERNETES_HARDENING_GUIDANCE_1.2_20220829.PDF | non-root containers, immutable file systems, network separation, RBAC, audit logging, image scanning |
| Docker, building best practices | Docker docs, read 2026-12-08 | https://docs.docker.com/build/building/best-practices/ | multi-stage builds, pin base image by digest, `.dockerignore`, build secrets |
| Trivy documentation | Trivy docs, latest | https://trivy.dev/latest/docs/ | image vulnerability, secret and misconfiguration scans, SBOM |
| Sigstore cosign, signing containers | Sigstore docs, read 2026-12-08 | https://docs.sigstore.dev/cosign/signing/signing_with_containers/ | keyless signing by digest, verification with identity and issuer |
| CIS Benchmarks (public description) | page read 2026-12-08 | https://www.cisecurity.org/cis-benchmarks | consensus baselines for Docker and Kubernetes |

The NSA/CISA PDF refused automated download on 2026-12-08 (HTTP 403); version and date confirmed by
the publisher listing and the Kubernetes project blog.
