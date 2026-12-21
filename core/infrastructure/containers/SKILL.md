---
name: containers
description: >-
  Hardens container images and Kubernetes workloads: Dockerfile with a minimal base pinned by
  digest, multi-stage, non-root, no secret, healthcheck; image scan (Trivy) and signature (cosign);
  Pod Security restricted, default-deny NetworkPolicy, minimal RBAC, resource limits, probes, secrets
  outside manifests; hadolint, Trivy config and Checkov check Dockerfiles and manifests. Use when writing or
  reviewing them. Gatilhos "Dockerfile", "imagem docker", "manifesto k8s", "helm", "pod", "Kubernetes".
---

# containers

A container is a process with a smaller blast radius only when it is built and run to be one. The
defaults below follow the Kubernetes Pod Security Standards (`restricted`), NIST SP 800-190 and the
NSA/CISA Kubernetes Hardening Guide; hadolint, Trivy config and Checkov check them before a human
reads (commands: `references/tools.md`).

Roles: `mechanical` runs hadolint, Trivy, Checkov and cosign verify; `standard` writes the
Dockerfile and manifests under review; `strong` decides exceptions (a privileged need, a hostPath,
a wide RBAC rule) and reads every one. Cloud identity and network outside the cluster are
`cloud-security`; the pipeline that builds, signs and deploys is `delivery-pipeline`.

## Step 0. Inputs

1. Project profile: `cloud.secret_store`, `human_ok` (exceptions, production deploys). Cluster
   version and admission controls: the cluster (read only). Allowed registry and base image policy:
   House rules of the profile, else ask once.
2. The current Dockerfile, manifests or chart values, and what is running now (`kubectl get -o
   yaml` of the live object; the repository may differ from the cluster).

## Step 1. Classify

| Change | Risk |
|---|---|
| Base image bump within the same distribution, probe tuning, resource numbers | R1 |
| New image, new workload, new Service or Ingress inside the cluster | R2 |
| RBAC, ServiceAccount permissions, NetworkPolicy, Ingress exposed outside, a security context exception, secrets wiring, a stateful set with data | R3: owner OK, way back proven |

In `deliver-task`, mark the container row of `deliver-task/references/gate-selection.md`, and the
perimeter or identity row when RBAC, NetworkPolicy or exposure change.

## Step 2. Dockerfile

Minimal base pinned by digest (`FROM image:tag@sha256:<digest>`); multi-stage with only the artifact
and runtime dependencies in the final stage; numeric non-root `USER`, port above 1024; no secret in
`ENV`, `ARG` or `COPY` (build secrets by `RUN --mount=type=secret`, `.dockerignore` for `.git`,
`.env*`, keys); lockfile installs and checksummed downloads, never `curl | sh`; `HEALTHCHECK` outside
Kubernetes; OCI labels for source, commit and date. Detail and a full example:
`references/dockerfile.md`.

## Step 3. Scan

1. `trivy image --exit-code 1 --severity HIGH,CRITICAL <image@digest>` in the pipeline, on the
   exact digest that will ship; never `--ignore-unfixed` in the gate (it hides a finding with no fix
   before a human sees it). A finding is fixed first (base bump, dependency upgrade, another base,
   or the package removed from the image) or
   accepted in `.trivyignore` with the identifier, a reason, an owner and an expiry date; a finding
   with no fix yet takes the same accepted-risk line, signed by a human.
2. hadolint on each Dockerfile; `trivy config` and Checkov on the Dockerfile and manifests (Pod
   Security Standards controls; read RBAC bound to `system:anonymous`, `system:unauthenticated` or
   `system:authenticated` by hand). Both run in CI with the same flags as locally.
   Both are heuristic, not exhaustive: zero findings is not a pass, and every changed Dockerfile and
   manifest is also read by hand.
3. Generate an SBOM for the shipped digest (`trivy image --format cyclonedx`) and keep it with the
   release.
4. Rescan running images on a schedule agreed with the owner: a clean image today is vulnerable
   tomorrow.

## Step 4. Sign and verify

- Sign the digest in the pipeline with cosign keyless (OIDC identity of the CI run, transparency
  log), never a tag: `cosign sign <registry>/<image>@sha256:<digest>`.
- Attach the SBOM and the build provenance as attestations (`delivery-pipeline` step 7).
- Verify before deploy with the expected identity and issuer:
  `cosign verify --certificate-identity=<workflow ref> --certificate-oidc-issuer=<issuer> <image@digest>`.
  On the cluster, an admission policy rejects unsigned images or images signed by another identity.
- Deploy by digest, not by tag.

## Step 5. Kubernetes workload

Every pod template meets the `restricted` Pod Security Standard. Full manifest and RBAC patterns:
`references/kubernetes.md`.

Rules per area (namespace label, security context, host access, resources, probes, identity, images, availability): table in `references/kubernetes.md`.

## Step 6. Network policy, RBAC and secrets

Each item is proven on the cluster (full rules: `references/kubernetes.md`):

- Default deny for ingress and egress per namespace, then allow only the flows each workload needs
  (ingress controller, database port, cluster DNS); prove that a pod without an allow rule times out,
  on a CNI that enforces policies.
- RBAC in the namespace, verbs and resources by name, no `*`, `escalate`, `bind`, `impersonate` or
  `cluster-admin`; `secrets` read only by `resourceNames`; check with `kubectl auth can-i --list`.
- No `Secret` values in the repository (external secrets operator, CSI driver or encrypted manifests);
  mount as files; encryption at rest of cluster secrets on.

## Step 7. Rollout and way back

Rolling update with `maxUnavailable: 0` for served workloads; readiness gates the traffic. The way
back is the previous digest (`kubectl rollout undo` or the previous release of the chart), written in
the PR and rehearsed in staging. A change of RBAC or NetworkPolicy keeps the old rule until the new
one is proven, like any perimeter change.

## Step 8. Output

Fill the template of `references/output.md`, every line.

Sources: `references/sources.md`.
