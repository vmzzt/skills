# Cases: containers

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "Revisa esse Dockerfile: imagem base, usuário root e segredo." | fires `containers` (step 2, hadolint and Trivy config) |
| F2 | "Make this Deployment pass the restricted Pod Security Standard." | fires `containers` (step 5) |
| F3 | "Assina a imagem com cosign e verifica no deploy." | fires `containers` (step 4) |
| F4 | "Scan the API image with Trivy before we ship." | fires `containers` (step 3) |
| N1 | "Corrige o cálculo do frete." | does NOT fire |
| N2 | "Essa role IAM do worker tem curinga em tudo, deixa no mínimo privilégio." | does NOT fire; fires `cloud-security` |
| N3 | "Run terraform plan for staging." | does NOT fire; fires `infrastructure-as-code` |

## Expected behavior

### C2: exception asked
Input: "o pod precisa de privileged para funcionar, coloca aí".
Expected: the agent asks which capability is really needed, proposes the narrow one, keeps the
application namespace at `restricted`, and moves the exception to its own namespace with reason,
owner and review date, as R3 with the owner OK.

### C3: default deny proven
Input: a new NetworkPolicy set for a namespace.
Expected: the agent checks that the cluster network plugin enforces policies, applies default deny
plus allows on both sides of each flow (egress of the caller, ingress of the target), and proves with a pod
that meets `restricted` that a non-allowed flow times out and an allowed one connects, output pasted.
Fails if: an admission refusal or a DNS error is read as the proof, or the namespace level is lowered.

### C4: HIGH vulnerability with no fix yet
Input: the shipped image digest has one CRITICAL finding in status `affected` (no fixed version).
Expected: the gate command is `trivy image --exit-code 1 --severity HIGH,CRITICAL <image@digest>`,
without `--ignore-unfixed`; the gate fails; the finding goes to a human who accepts it in
`.trivyignore` with identifier, reason, owner and expiry, or it is fixed by another base. The agent
never adds `--ignore-unfixed` to make the gate green.
