# Tools: containers

Dockerfiles, images and Kubernetes manifests are checked by mature scanners. No in-house linter.

| Job | Tool | Version checked 2026-12-09 |
|---|---|---|
| Dockerfile rules (pinned base, no root, no `ADD` from URL, shell form) | hadolint | v2.16.1 |
| Misconfiguration in Dockerfile, Kubernetes, Helm | Trivy `config` | v0.77.0 |
| Pod and Dockerfile misconfiguration, with no severity filter | Checkov | 3.4.14 |
| Signature of the shipped digest | cosign | the release the project pins |
| Vulnerabilities in the built image | Trivy `image` or Grype | v0.77.0 / v0.122.1 |

## Install

```bash
brew install hadolint trivy cosign   # or the release binary, checked by sha256
pipx install checkov==3.4.14
```

Trivy had a supply chain incident in March 2026 (compromised action tags and the v0.69.4 release,
advisory GHSA-69fq-xp46-6x23). Install a pinned release with its checksum; do not use a moving tag.

## Fast lane (local)

```bash
hadolint Dockerfile
trivy config --severity HIGH,CRITICAL --exit-code 1 .
checkov -d . --quiet --compact
kubectl apply --dry-run=server -f <manifests>   # admission of the labelled namespace decides `restricted`
```

Trivy alone does not check `restricted`: its checks of `runAsNonRoot` and
`allowPrivilegeEscalation` are MEDIUM, so a
pod with uid 0 can exit 0 at HIGH. Checkov fails it (CKV_K8S_20, CKV_K8S_23). Lowering Trivy to MEDIUM also
fails every private registry (untrusted registry check). The dry run warns, and does not refuse, for a Deployment: read it.

## Slow lane (CI gate)

The `docker` job (hadolint) and the `iac` job (Trivy config, Checkov) of `templates/ci/security.yml`
run when a Dockerfile or manifest changes. After the image is built:

```bash
trivy image --severity HIGH,CRITICAL --exit-code 1 <image@digest>
```

No `--ignore-unfixed` in the gate: a HIGH or CRITICAL with no fixed version still fails it until a
human accepts it in `.trivyignore` (identifier, reason, owner, expiry). `--ignore-unfixed` only in a
report run that is not the gate, labeled as such.

## Reading the result

- hadolint prints `file:line rule-id severity: message`; `DL` rules are Dockerfile, `SC` rules come
  from ShellCheck. Ignore a rule only inline (`# hadolint ignore=DL3008`) with a reason.
- Trivy config prints each misconfiguration with its id (`AVD-...` or `DS...`/`KSV...`), severity and
  the fix. `--exit-code 1` makes any finding at the chosen severity fail.

## Only a human decides

- Running as root, a privileged container or a host mount: needs a written reason.
- Accepting an unfixed image vulnerability until a new base image exists.

## Sources (checked 2026-12-09)

- https://github.com/hadolint/hadolint
- https://trivy.dev/docs/latest/scanner/misconfiguration/
- https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23
