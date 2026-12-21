---
name: cloud-security
description: >-
  Secures a cloud account by control: least-privilege IAM (no wildcard, one role per service, OIDC
  instead of long-lived keys), entitlement review (CIEM: unused access, old keys, cross-account
  trust), perimeter (private subnets, minimal firewall, egress, WAF), vault, encryption, audit log,
  proven restore. Use when designing or reviewing cloud access, network or data protection. Gatilhos
  "permissão IAM", "abre a porta", "chave de acesso", "revisão de acesso", "least privilege", "CIEM",
  "restore testado do banco", "tested restore". Applying is infrastructure-as-code.
---

# cloud-security

A cloud account is breached through identity first, network second, data third. Each control below
has a default (deny, private, encrypted, logged), a test that proves it, and the command per provider
in `../_adapters/cloud/<provider>.md` (aws, gcp, azure). The control names (`identity`,
`workload-credentials`, `network`, `egress`, `secrets`, `encryption`, `audit-log`, `backup`, `cost`)
are the rows of every adapter; `entitlements` uses the `identity` row.

Roles: `mechanical` runs the verification commands and the scanners of `references/tools.md`
(Checkov, Trivy config, the provider access analyzer, Prowler); `strong` designs policies,
network and the way back, and reads every finding. This skill decides what the control must be;
`infrastructure-as-code` carries the change to the provider; `threat-model` models a new surface.

## Step 0. Inputs

1. Project profile: `cloud.provider`, `cloud.accounts`, `cloud.secret_store`, `human_ok` (perimeter,
   identity and data changes are R3 and always need the owner OK). Audit log destination: the code. Trusted external
   accounts, backup retention and recovery times are policy: House rules of the profile, else ask once
   (the code shows what is, never what is allowed).
2. The adapter of the provider: `../_adapters/cloud/<provider>.md`.
3. Current state from the provider (read it; the code may have drifted): the policies, the firewall
   rules, the endpoints in question.

## Step 1. The golden rule

A change that touches the **perimeter** (firewall, route, load balancer, DNS, endpoint, WAF),
**identity** (role, policy, binding, key, trust) or **data** (store, key, backup, retention) is R3:
the owner OKs it before apply, and the way back is proven before apply. Never remove the old access
path before the new one is proven from where the real client stands; never close your own
break-glass path in the same change; keep a session open on it while the old path is removed, with
the revert command written and tested on staging first.

## Step 2. Identity: least privilege

1. **One identity per workload**: each service, job and pipeline has its own role or service account.
   Never share one identity across services; never run a workload as a human user.
2. **No wildcard**: actions listed by name, resources by name or prefix. `Action "*"`,
   `"service:*"`, `NotAction` with Allow, `Resource "*"` on a write, primitive roles (owner,
   editor, contributor) are findings (Checkov, Trivy config, the provider policy validator) and need a
   fix or a written reason. Also findings, read by hand when the scanner misses them: `NotPrincipal`
   or `NotResource` with Allow; secret, key or object reads on every resource (only a condition that
   names the resource or the caller limits it); an action that lets the holder raise its own
   privileges (`iam:CreatePolicyVersion`, `iam:PassRole` with a compute create); `Principal "*"`
   limited only by transport or IP (only an identity condition counts). Detail: `references/controls.md`.
3. **Start from what is used**: generate the policy from access activity or from the calls the code
   makes (adapter, `identity` row), then trim. Unused permissions found by the provider analyzer are
   removed.
4. **Conditions narrow further**: source network, tag, resource prefix, time, MFA for humans.
5. **Humans federate**: single sign-on with MFA, temporary credentials, no personal access keys. Admin
   rights are just in time, through a break-glass role whose use alerts.
6. **Guardrails above the account**: organization policies (deny regions, deny disabling audit
   logs, deny public buckets) so a wrong policy inside one account cannot undo them.

## Step 3. Workload credentials: no long-lived key

Inside the cloud: the attached role or workload identity; CI: OIDC federation per run trusted for one
repository and branch or environment; outside: workload identity federation; never a key file, a
key in an environment variable or a cloud key as CI secret, not even as a provisional fix: a leaked
or old key is revoked and replaced by federation, never by a new key. The OIDC trust pins issuer, audience and
subject (a wildcard is `oidc-unscoped`). Existing keys: list with age, plan removal, rotate, alert on
use of an old key (`references/controls.md`).

## Step 4. Network perimeter

Workloads and stores in private subnets without public IP; firewall rules name source, port and
protocol, inbound `0.0.0.0/0` or `::/0` only on the public entry, administration ports never from the
internet; managed services through private endpoints; every service call authenticated even inside
the network; lab environments only behind an authenticated tunnel (`references/controls.md`).

## Step 5. Egress, secrets, encryption and audit log

Defaults, each proven with the adapter command (full rules: `references/controls.md`):

- Egress denied by default for workloads with sensitive data, allowed to a list; public HTTP behind a
  WAF (new rule in count mode first), rate limits, DDoS protection, TLS at the edge.
- Secrets in the vault, read at runtime by the workload identity, access per secret and logged,
  rotation with an owner and a date; a leaked secret is revoked, rotated, then searched in the logs.
- Encryption at rest everywhere (customer keys when the data class requires), TLS 1.2 or later on
  every listener and internal call; the data reader never administers the key.
- Control plane audit log on in every account and region, sent to a separate log account,
  integrity on; data access logs for personal or secret data; alerts on root login, break-glass,
  policy change, audit log off, public access, a new service key.

## Step 6. Backup and proven restore

1. Every store with data that matters has automatic backups with retention per profile, a copy in
   another region or account, and delete protection (backup vault lock or retention lock).
2. **A backup that was never restored is not a backup.** Restore on a schedule into a non-production
   copy, verify the data (row counts, a known record, the application reads it), and record the time
   to restore against the recovery time objective of the profile.
3. Before any R3 change to a store: a fresh backup or snapshot, its id, key and restore identity
   written in the PR. The way back is proven only by a restore of THAT snapshot into a non-production
   copy before the apply, time measured; a restore of another backup, even of the same job and key,
   proves the procedure, not this way back.

## Step 7. Entitlements: what each identity can do and really uses (CIEM)

Step 2 decides a policy when it is written; this step finds the access that piled up since. Run it
monthly, before an audit, and after an incident or a team change.

1. Inventory every identity, human and machine, with its owner, last use, keys and the accounts that
   trust it (one export command per field and provider: `references/ciem.md`); an export older than 7
   days is exported again; a field no export delivers is `not covered: <field>`, never empty.
2. Run the provider analyzer (unused access, external access) and Prowler; findings to handle: no
   owner, unused identity or permission, standing admin, machine admin, human without MFA, human key,
   old or unused key, cross-account trust outside the allowed list or without a condition, review
   overdue (defaults 90 days; the profile may tighten).
3. Trim by real use, one identity at a time, through `infrastructure-as-code` with the way back of
   Step 1. An activity window shorter than the longest business cycle is not evidence of "unused".
4. Remove in two moves (disable, wait one cycle with an alert on denied calls, then delete); keys,
   cross-account trust and the quarterly access review: `references/ciem.md`.

## Step 8. Cost

- Guardrails here, estimates in `capacity-and-cost`: budgets with alerts per account or project; an
  anomaly alert routed to the owner.
- Every resource tagged with owner, environment and cost center (enforced by policy as code).
- A new resource class or region states its monthly estimate in the PR. Idle resources (unattached
  disks, idle load balancers, old snapshots) are listed monthly and removed with the owner OK.

## Step 9. Review checklist

- [ ] Checkov or Trivy config clean on the policy code, or every finding with a reason and the owner OK.
- [ ] No long-lived key added; CI and workloads use federation; OIDC subject pinned.
- [ ] Entitlement review: analyzer findings handled, each with owner and date; no
  identity without owner; cross-account trusts allowed and conditioned.
- [ ] No inbound from the internet except the public entry; admin ports closed; private endpoints.
- [ ] Egress decided and written; WAF in front of the public HTTP entry.
- [ ] Secrets in the vault; encryption at rest and in transit; audit log untouched or tightened.
- [ ] R3: owner OK recorded; way back proven; backup id written when data is touched.
- [ ] Each claim verified by the adapter command against the provider, output pasted.

## Step 10. Output

Fill the template of `references/output.md`, every line.

Sources: `references/sources.md`. Controls in detail with the test of each: `references/controls.md`.
Entitlement review per provider: `references/ciem.md`.
