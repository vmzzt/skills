# Controls: default, finding, test

Each row is a control name used by `../_adapters/cloud/<provider>.md` (the provider service and the
verification command live there). "Test" is what proves the control on the real account, not in code.

| Control | Default | Finding when | Test |
|---|---|---|---|
| `identity` | one role per workload, actions and resources by name, conditions | wildcard, NotAction, primitive role, shared identity, unused permission | Checkov or Trivy config on the policy code, and the provider policy validator, report no finding; provider analyzer shows no unused permission older than the profile limit |
| `workload-credentials` | attached identity inside the cloud; OIDC federation from CI; federation from outside | user-managed key exists, key older than the limit, OIDC trust without pinned subject | key list empty for service identities; trust policy through the policy scan; a run from another branch is denied |
| `network` | private subnets, no public IP, inbound only on the public entry, private endpoints, admin through session manager or proxy | rule from 0.0.0.0/0 or ::/0 to a port other than the public entry; public IP on a workload; store with public network access | provider query for open rules returns only the public entry; connection from outside to the store fails |
| `egress` | deny by default for sensitive workloads; allowlist through endpoint, proxy or firewall; WAF on public HTTP | unrestricted egress where data is sensitive; public HTTP entry without WAF | request from the workload to a non-listed domain fails; WAF attached to the entry, logs show blocked requests |
| `secrets` | provider vault, read at runtime by the workload identity, rotation on | secret in code, image, manifest, variables, CI log; secret without owner or rotation | secret scanner clean; vault shows rotation date; the workload has no secret in its environment definition |
| `encryption` | at rest on everywhere; managed or customer key per data class; TLS 1.2 or later | store or snapshot unencrypted; listener without TLS; key without rotation | provider query per store; TLS scan of the listener shows no old protocol |
| `audit-log` | control plane log in every region to a separate, write-protected destination; data access logs on sensitive stores; alerts | log disabled, same-account destination writable by workloads, no alert on policy change | provider status shows logging on; a test policy change raises the alert |
| `entitlements` | every identity has an owner, a recent review and only the access it used in the window; no human key; cross-account trust allowed and conditioned | grant unused for 90 days, identity idle, key older than the limit, standing human admin, trust from an unknown account or without condition | provider analyzer and Prowler findings handled on a fresh export; review record per owner with date |
| `backup` | automatic, retention, cross-region or cross-account copy, delete lock | no backup, no copy, no lock, no restore in the last period | restore into a non-production copy, data verified, time recorded against the objective |
| `cost` | budget and anomaly alert, tags enforced | resource without owner tag, no budget | budget exists with an alert route; policy as code rejects an untagged resource |

## Way back for perimeter and identity changes

1. Add the new path (rule, role, endpoint) alongside the old one.
2. Prove the new path from where the real client stands (a call, a login, a query).
3. Remove the old path in a second change, after the proof, with a session still open on a path
   that survives (break-glass role, provider console access with MFA).
4. Write the exact revert command and test it in staging before production.

## Egress and edge

- Egress denied by default from workloads that handle sensitive data; allowed to a list of
  destinations (private endpoints, an egress proxy or firewall with a domain allowlist). Unrestricted
  egress is how stolen data and command channels leave.
- Public HTTP entry behind a WAF with the managed rule set for the stack, rate limits per client,
  and logging of blocked requests. A new rule runs in count mode, is read, then enforced.
- DDoS protection of the provider on the public entry; TLS ends at the edge with a managed
  certificate and an up-to-date policy.

## Secrets

- Secrets live in the provider vault (or the profile vault); the workload reads them at runtime with
  its own identity. Never in code, image, manifest, variables file, CI log or the tracker.
- Access per secret, per identity; reads are logged. Rotation automated where the provider allows it;
  every secret has an owner and a rotation date.
- A leaked secret is revoked first, then rotated, then searched for in the logs of its use.
  Deleting the commit does not unleak it.

## Encryption

- At rest: on for every store, disk, snapshot and backup. Customer-managed keys where the profile or
  the data class requires; key rotation on; key deletion protected and delayed.
- In transit: TLS 1.2 or later on every listener and every internal call; plain HTTP only as a
  redirect. Database connections require TLS.
- Key access is separated: the identity that reads the data is not the identity that administers the
  key.

## Audit log

- Control plane audit log on in every account and region, sent to a separate log account or project
  that workloads cannot write to or delete; retention per profile, integrity validation on.
- Data access logs on for stores with personal or secret data.
- Alerts at least on: root or owner login, use of break-glass, policy changes, audit log disabled,
  public access granted, a key created for a service identity.

## Network perimeter

1. Private by default: workloads and stores in private subnets, no public IP; only the load balancer
   or the edge sits in a public subnet.
2. Firewall rules name source, port and protocol. Inbound from `0.0.0.0/0` or `::/0` is allowed only on the
   public entry (443 on the load balancer or the edge). Administration (SSH, RDP, database ports)
   never from the internet: use the provider's session manager or identity-aware proxy.
3. Managed services (storage, database, queue, secret vault, registry) through private endpoints;
   public network access disabled on the service.
4. Zero trust between services: every call authenticated and authorized (mutual TLS or signed
   identity token), even inside the private network. Network position is not identity.
5. Lab or vulnerable environments are reachable only through an authenticated tunnel; never exposed.

## Workload credentials: no long-lived key

| Caller | Use | Never |
|---|---|---|
| Workload inside the cloud | the attached role or service account (instance profile, workload identity, managed identity) | a key file in the image or an environment variable |
| CI pipeline | OIDC federation: the CI provider issues a token per run, the cloud trusts it for one repository and one branch or environment | a cloud key stored as a CI secret |
| Workload in another cloud or on premises | workload identity federation | an exported service account key |

The OIDC trust is a policy like any other: it pins the issuer, the audience and the **subject**
(repository plus branch, tag or environment). A subject with a wildcard on the repository or the
branch lets any branch or fork assume the role: a finding (`oidc-unscoped`).
On github.com a repository created, renamed or transferred after 2026-07-15 has
immutable ids in the default subject: `repo:<org>@<org-id>/<repo>@<repo-id>:environment:<env>`; an older one
keeps the names until it opts in. Read the format the repository issues before writing the trust; a denied
login is fixed with the exact subject, never with a wildcard.
Existing long-lived keys: list them with their age (adapter command), plan their removal, rotate
until then, and alert on use of any key older than the profile limit.
