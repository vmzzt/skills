# Adapter: Google Cloud

Controls of `cloud-security`, the service that fulfills each one, and a read-only command that verifies
it. Run with a viewer role on the target project. `<>` comes from the profile.

| Control | Service | Verify |
|---|---|---|
| `identity` | IAM (predefined and custom roles), IAM recommender, organization policies | `gcloud projects get-iam-policy <project> --format=json > policy.json`, read for `roles/owner`, `roles/editor` and `allUsers`; `gcloud recommender recommendations list --project=<project> --location=global --recommender=google.iam.policy.Recommender`; `gcloud org-policies list --project=<project>` |
| `workload-credentials` | attached service accounts, GKE Workload Identity, Workload Identity Federation for CI | `gcloud iam service-accounts keys list --iam-account=<sa> --managed-by=user` (must be empty); `gcloud iam workload-identity-pools providers describe <provider> --workload-identity-pool=<pool> --location=global --format='value(attributeCondition)'` (must pin the repository) |
| `network` | VPC, firewall rules, Private Service Connect, Private Google Access, IAP for admin | `gcloud compute firewall-rules list --filter="direction=INGRESS AND (sourceRanges:0.0.0.0/0 OR sourceRanges:'::/0')" --format="table(name,network,allowed)"`; `gcloud sql instances describe <instance> --format='value(settings.ipConfiguration.ipv4Enabled)'` (false) |
| `egress` | egress firewall rules, Cloud NAT, VPC Service Controls, Cloud Armor | `gcloud compute firewall-rules list --filter="direction=EGRESS" --format="table(name,destinationRanges,denied,allowed,priority)"`; `gcloud access-context-manager perimeters list --policy=<policy>`; `gcloud compute backend-services describe <backend> --global --format='value(securityPolicy)'` |
| `secrets` | Secret Manager | `gcloud secrets describe <secret> --format='value(rotation.nextRotationTime)'`; `gcloud secrets get-iam-policy <secret> --format=json > s.json`, read for `allUsers` and broad members |
| `encryption` | encryption at rest by default, Cloud KMS for customer-managed keys, SSL policies | `gcloud kms keys describe <key> --keyring=<ring> --location=<loc> --format='value(rotationPeriod)'`; `gcloud storage buckets describe gs://<bucket> --format='value(default_kms_key)'`; `gcloud compute ssl-policies list` |
| `audit-log` | Cloud Audit Logs (Admin Activity always on, Data Access opt in), log sinks, locked log buckets | `gcloud projects get-iam-policy <project> --format='json(auditConfigs)'`; `gcloud logging sinks list --project=<project>` |
| `backup` | Cloud SQL backups, Backup and DR, bucket retention lock | `gcloud sql backups list --instance=<instance> --limit=5`; restore test into a copy: `gcloud sql backups restore <backup-id> --restore-instance=<non-production-copy> --backup-instance=<instance>` |
| `cost` | Cloud Billing budgets, labels enforced by policy | `gcloud billing budgets list --billing-account=<account>` |

CI federation: the provider `attributeCondition` pins `assertion.repository` (and the branch or
environment through `assertion.ref` or `assertion.environment`); the service account grants
`roles/iam.workloadIdentityUser` only to the principal set of that repository.
