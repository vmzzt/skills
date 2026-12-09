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
metadata: {name: web, namespace: shop}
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
          env:
            - name: DB_PASSWORD
              valueFrom: {secretKeyRef: {name: web-db, key: password}}
          volumeMounts: [{name: tmp, mountPath: /tmp}]
      volumes: [{name: tmp, emptyDir: {}}]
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
```

Proof of the deny: `kubectl -n shop run probe --rm -it --image=<allowed busybox digest> --restart=Never
-- nc -zv -w 3 db 5432` times out from a pod without the `app: web` label.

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

Check: `kubectl auth can-i --list -n shop --as=system:serviceaccount:shop:web` lists only these.

Findings of the review (Checkov, Trivy config or a hand read), besides `*` (`rbac-wildcard`) and escalate, bind, impersonate
(`rbac-escalation`), every grant that reaches a token or a node (`rbac-sensitive`): get, list or watch
on `secrets`; create on `pods/exec`, `pods/attach`, `pods/portforward`, `serviceaccounts/token`;
get or create on `nodes/proxy`; create, update or patch on pods and workload kinds; certificate
signing requests; webhook configurations. Any kind with a pod template (a CRD such as a rollout
controller's object) is linted like a Deployment; a field of an unexpected type is exit 2.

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
   connection, output pasted). A NetworkPolicy without a CNI that enforces it is decoration: check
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
