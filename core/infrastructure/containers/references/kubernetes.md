# Kubernetes: restricted workload, default deny, minimal RBAC

## Namespace

```yaml
apiVersion: v1
kind: Namespace
metadata:
  name: shop
  labels:
    pod-security.kubernetes.io/enforce: restricted
    pod-security.kubernetes.io/audit: restricted
    pod-security.kubernetes.io/warn: restricted
```

## Workload

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
  namespace: shop
  annotations: {checkov.io/skip1: "CKV_K8S_11=no CPU limit on purpose, it throttles; owner platform"}
spec:
  replicas: 2
  strategy: {rollingUpdate: {maxUnavailable: 0, maxSurge: 1}}
  selector: {matchLabels: {app: web}}
  template:
    metadata: {labels: {app: web}}
    spec:
      serviceAccountName: web
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        runAsUser: 65532
        fsGroup: 65532                # reads the mounted secret (mode 0440)
        seccompProfile: {type: RuntimeDefault}
      containers:
        - name: web
          image: registry.example.com/web:1.4.2@sha256:<digest>
          ports: [{containerPort: 8080}]
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            capabilities: {drop: [ALL]}
          resources:
            requests: {cpu: 100m, memory: 128Mi}
            limits: {memory: 256Mi}
          readinessProbe: {httpGet: {path: /ready, port: 8080}, periodSeconds: 5}
          livenessProbe: {httpGet: {path: /live, port: 8080}, periodSeconds: 10}
          volumeMounts:
            - {name: tmp, mountPath: /tmp}
            - {name: db, mountPath: /run/secrets/db, readOnly: true}
      volumes:
        - {name: tmp, emptyDir: {}}
        - {name: db, secret: {secretName: web-db, defaultMode: 0440}}
```

The liveness probe checks only the process; a dependency that is down fails readiness, never
liveness (a restart does not fix the database).

## Network policy

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata: {name: default-deny, namespace: shop}
spec:
  podSelector: {}
  policyTypes: [Ingress, Egress]
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata: {name: web-allow, namespace: shop}
spec:
  podSelector: {matchLabels: {app: web}}
  policyTypes: [Ingress, Egress]
  ingress:
    - from: [{namespaceSelector: {matchLabels: {kubernetes.io/metadata.name: ingress}}}]
      ports: [{port: 8080}]
  egress:
    - to: [{podSelector: {matchLabels: {app: db}}}]
      ports: [{port: 5432}]
    - to: [{namespaceSelector: {matchLabels: {kubernetes.io/metadata.name: kube-system}},
            podSelector: {matchLabels: {k8s-app: kube-dns}}}]
      ports: [{port: 53, protocol: UDP}, {port: 53, protocol: TCP}]
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata: {name: db-allow, namespace: shop}
spec:
  podSelector: {matchLabels: {app: db}}
  policyTypes: [Ingress]
  ingress:
    - from: [{podSelector: {matchLabels: {app: web}}}]
      ports: [{port: 5432}]
```

A flow inside the namespace needs both sides: egress of the caller and ingress of the target.

Proof of the deny, with a positive control. The probe pod itself meets `restricted`, and it uses the IP
because a pod with no allow rule has no DNS either:

```bash
DB_IP=$(kubectl -n shop get pod -l app=db -o jsonpath='{.items[0].status.podIP}')
probe() {  # probe <name> <label>
  kubectl -n shop run "$1" --rm -i --restart=Never --image='<allowed busybox digest>' --labels="$2" \
    --override-type=strategic --overrides='{"spec":{"automountServiceAccountToken":false,
    "securityContext":{"runAsNonRoot":true,"runAsUser":65532,"seccompProfile":{"type":"RuntimeDefault"}},
    "containers":[{"name":"'"$1"'","securityContext":{"allowPrivilegeEscalation":false,
    "capabilities":{"drop":["ALL"]}}}]}}' -- nc -zv -w 3 "$DB_IP" 5432
}
probe deny-probe role=probe    # must time out
probe allow-probe app=web      # must connect; without it the timeout proves nothing
```

A refusal by admission or a name that does not resolve proves nothing; never lower the namespace level to
run the probe. The `app=web` probe matches the Service selector for some seconds: run it in staging.

## RBAC

```yaml
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata: {name: web-config-reader, namespace: shop}
rules:
  - apiGroups: [""]
    resources: [configmaps]
    resourceNames: [web-config]
    verbs: [get, watch]
```

Check: `kubectl auth can-i --list -n shop --as=system:serviceaccount:shop:web` lists these plus the
defaults of every authenticated identity (`selfsubject*` reviews and discovery URLs such as `/api`, `/healthz`,
`/version`). Any other line is a finding; never edit the default bindings.

Findings of the review (Checkov, Trivy config or a hand read), besides `*` and escalate, bind, impersonate,
every grant that reaches a token or a node: get, list or watch
on `secrets`; create on `pods/exec`, `pods/attach`, `pods/portforward`, `serviceaccounts/token`;
get or create on `nodes/proxy`; create, update or patch on pods and workload kinds; certificate
signing requests; webhook configurations. A CRD with a pod template (a rollout controller's object) is not
known to be covered by the scanners: read its pod template by hand and write `not covered: <kind>`.

## Exceptions

A workload that cannot meet `restricted` (a node agent, a CNI) lives in its own namespace at the
lowest level it needs, with the reason, the owner and the review date in the namespace annotations,
approved by the owner. Never lower the level of an application namespace to fit one pod.

| Area | Rule |
|---|---|
| Namespace | label `pod-security.kubernetes.io/enforce: restricted` (and `audit`, `warn` at the same level) |
| Security context | `runAsNonRoot: true`, `allowPrivilegeEscalation: false`, `capabilities.drop: [ALL]`, `seccompProfile.type: RuntimeDefault`, `readOnlyRootFilesystem: true` (write to an `emptyDir`) |
| Host | no `hostNetwork`, `hostPID`, `hostIPC`, `hostPath`, `privileged` |
| Resources | `requests.cpu`, `requests.memory`, `limits.memory` on every container; a `LimitRange` and a `ResourceQuota` per namespace |
| Probes | `readinessProbe` (traffic), `livenessProbe` (restart, not on a dependency), `startupProbe` for slow starts |
| Identity | one ServiceAccount per workload; `automountServiceAccountToken: false` unless the app calls the API; cloud access by workload identity (`cloud-security` step 3) |
| Images | by digest, from the allowed registry, signature verified at admission |
| Availability | at least 2 replicas for a served workload, a `PodDisruptionBudget`, spread across zones |

## Network policy

1. Each namespace starts with a default deny for ingress and egress (empty `podSelector`, both
   `policyTypes`, no rules).
2. Then allow, per workload, only the flows it needs: from the ingress controller to the web pods,
   from the web pods to the database port, and DNS egress to the cluster DNS.
3. Prove it: a pod without a matching allow rule cannot reach the database (a test pod, a timed out
   connection, output pasted) while an allowed one connects. A NetworkPolicy without a CNI that enforces it is decoration: check
   the cluster's network plugin first.

## RBAC

- Role and RoleBinding in the namespace; ClusterRole only for cluster-wide needs, with the owner OK.
- Verbs and resources by name; no `*`; no `escalate`, `bind`, `impersonate`; no binding to
  `cluster-admin`; `secrets` read only for the workload that owns them, by `resourceNames`.
- Check effective rights: `kubectl auth can-i --list --as=system:serviceaccount:<ns>:<sa>`.

## Secrets

- No `Secret` with values in the repository. Values come from the secret store through an external
  secrets operator, a CSI driver or encrypted manifests whose key is not in the repository.
- Mount as files with tight permissions when the app can read files; environment variables leak
  into crash dumps and child processes.
- Encryption at rest of the cluster secrets is on (managed by the provider or a KMS provider).
