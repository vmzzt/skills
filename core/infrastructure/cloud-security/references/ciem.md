# Entitlement review (CIEM) per provider

Read on demand from `cloud-security` step 7. The review reads one normalized inventory per
provider; this file says where each field comes from.
Exports are read-only calls; run them with a read-only audit identity, never with an admin session.
Never put a key secret, a token or a password in the inventory: key ids and dates only.

## Field mapping

| Field | AWS | Google Cloud | Azure and Entra ID |
|---|---|---|---|
| identities (human) | IAM Identity Center users and groups; IAM users | Cloud Identity or Workspace users and groups bound in IAM | Entra users and groups with role assignments |
| identities (machine) | IAM roles, IAM users used by software | service accounts | service principals, managed identities, app registrations |
| `last_activity` | IAM credential report (`password_last_used`, key `last_used_date`), role `RoleLastUsed` | Activity Analyzer (service account last authentication) | sign-in logs (interactive and non-interactive, service principal sign-ins) |
| `grants[].last_used` | last accessed information per service and action (`generate-service-last-accessed-details`), IAM Access Analyzer unused access findings | IAM Recommender role recommendations (permissions not used in 90 days) | Entra permissions and access reviews; activity logs per resource provider |
| `keys` | credential report: access key age and last use | service account keys: `valid_after_time`, key usage from Activity Analyzer | app registration secrets and certificates with expiry; storage account keys |
| `trusted_principals` | role trust policies with a principal from another account; IAM Access Analyzer external access findings | IAM bindings with members from another organization or project; workload identity pool providers | guest users, cross-tenant access settings, multi-tenant apps with consent |
| `mfa`, `federated` | Identity Center with MFA; IAM users with MFA device | Cloud Identity 2-step verification enforced | Conditional Access requiring MFA, federated or cloud-only |
| `just_in_time` | elevation through a break-glass role or a temporary elevation tool | Privileged Access Manager grants | Privileged Identity Management eligible assignments |
| `last_reviewed` | record of the access review of the owner (tracker or review tool) | same | Entra access reviews history |

## Export commands (read-only, one per field)

Policy reads of the adapter row `identity` (`../_adapters/cloud/<provider>.md`) do not list every
identity nor its last use: an identity with no direct assignment never shows there. Export each field
from its own source:

| Field | AWS | Google Cloud | Azure and Entra ID |
|---|---|---|---|
| human and machine identities | `aws iam get-account-authorization-details > auth.json` (users, groups, roles, trust policies); `aws identitystore list-users --identity-store-id <id>` | `gcloud iam service-accounts list --format=json`; users and groups from the Directory API `users.list` (Workspace or Cloud Identity admin, read-only scope); `gcloud projects get-iam-policy <project> --format=json` | `az ad user list -o json` (count), then `az rest --url "https://graph.microsoft.com/v1.0/users?\$select=id,userPrincipalName,userType,accountEnabled"` (`userType`: member or guest; not in the default fields); `az ad sp list --all -o json`; `az identity list -o json`; `az role assignment list --all -o json` |
| `last_activity`, `mfa`, `keys` | `aws iam generate-credential-report` then `aws iam get-credential-report --query Content --output text \| base64 -d > creds.csv` (`password_last_used`, `mfa_active`, key age and last use); `RoleLastUsed` in `auth.json` | `gcloud policy-intelligence query-activity --activity-type=serviceAccountLastAuthentication --project=<project>`; `gcloud iam service-accounts keys list --iam-account=<sa> --format=json`; `isEnrolledIn2Sv` from `users.list` | `az rest --url "https://graph.microsoft.com/v1.0/users?\$select=userPrincipalName,signInActivity"` (needs `AuditLog.Read.All` and a licence that keeps sign-in activity); service principals and managed identities: `az rest --url "https://graph.microsoft.com/beta/reports/servicePrincipalSignInActivities"` (last sign-in per app id, delegated and app-only; same permission); `az rest --url "https://graph.microsoft.com/v1.0/reports/authenticationMethods/userRegistrationDetails"`; `az ad app list --all --query "[].{app:appId,secrets:passwordCredentials,certs:keyCredentials}"` |
| `grants[].last_used` | `aws iam generate-service-last-accessed-details --arn <arn>` then `get-service-last-accessed-details --job-id <id>`; `aws accessanalyzer list-findings-v2 --analyzer-arn <unused-access-analyzer>` | `gcloud recommender recommendations list --project=<project> --location=global --recommender=google.iam.policy.Recommender` | Activity Log per resource provider (`az monitor activity-log list --caller <id> --offset 90d --max-events <n above the count returned>`; the default is 50) |
| `trusted_principals` | trust policies of every role in `auth.json` (`AssumeRolePolicyDocument`, principals of another account); `aws accessanalyzer list-findings-v2 --analyzer-arn <external-access-analyzer>` | members of other domains or projects in `gcloud organizations get-iam-policy <org> --format=json` and each project policy; `gcloud iam workload-identity-pools list --location=global --project=<project> --format=json` then `gcloud iam workload-identity-pools providers list --workload-identity-pool=<pool> --location=global --project=<project> --format=json` | guests: `az ad user list --filter "userType eq 'Guest'" -o json`; cross-tenant access: `az rest --url "https://graph.microsoft.com/v1.0/policies/crossTenantAccessPolicy/partners"`; multi-tenant apps: `az ad app list --all --query "[?signInAudience!='AzureADMyOrg']"`; consent given: `az rest --url "https://graph.microsoft.com/v1.0/oauth2PermissionGrants"` and `az rest --url "https://graph.microsoft.com/v1.0/servicePrincipals/<id>/appRoleAssignments"`; who may consent: `az rest --url "https://graph.microsoft.com/v1.0/policies/authorizationPolicy"` (`permissionGrantPolicyIdsAssignedToDefaultUserRole`) (needs `Policy.Read.All`, `Directory.Read.All`) |
| `federated` | `aws iam list-saml-providers`; `aws iam list-open-id-connect-providers`; Identity Center identity source: `aws sso-admin list-instances` | workforce identity: `gcloud iam workforce-pools list --location=global --organization=<org> --format=json`; Workspace SSO profile in the admin console export | `az rest --url "https://graph.microsoft.com/v1.0/domains"` (`authenticationType` Federated or Managed); Conditional Access: `az rest --url "https://graph.microsoft.com/v1.0/identity/conditionalAccess/policies"` |
| `just_in_time`, `last_reviewed` | the elevation tool's export; the review record | `gcloud pam grants list --entitlement=<e> --location=global --project=<project>`; the review record | `az rest --url "https://graph.microsoft.com/v1.0/roleManagement/directory/roleEligibilitySchedules"`; access review history |

A list is complete only when it has no next page. For every `az rest` list, request `@odata.nextLink` until it is
absent and join the pages; a result whose size equals a page (100 users) or the `--max-events` limit is
truncated. Compare the count with the directory total and write both; a list you could not finish is
`not covered: <field>, truncated at <n>`.

A field whose export fails or returns nothing for lack of permission, licence or log retention is
`not covered: <field>, <reason>` in the inventory and in the review, never an empty value read as "no
login" or "no key". The review states which findings it could not judge because of it.

## Window and evidence

- The usage window must cover the longest business cycle of the identity (monthly close, quarterly
  report, yearly renewal job). A permission used once a year shows as unused in 90 days: keep it
  with a written reason or move the yearly job to its own identity.
- Activity data has gaps (some services or data events are not tracked by the analyzer): before
  removing a permission the analyzer cannot see, check the audit log of that service.
- Record the export date as `as_of`; the review is valid for that date only.

## Remediation order

1. Identities without owner: find the owner or disable.
2. Human keys and standing human admin: remove, move to federation and just-in-time elevation.
3. Cross-account trust without condition: add the condition or remove the trust.
4. Unused identities: disable, wait one cycle with an alert on denied calls, delete.
5. Unused permissions: trim the policy from the analyzer proposal, one identity per change.
6. Old machine keys: move to workload identity or federation; rotate with a date until then.

## Proof

```
<analyzer or Prowler> on inventory-<date> with allowed accounts <list> -> <findings>
Before: <n> identities, <u> unused grants, <k> keys older than limit
After:  <n'> identities, <u'> unused grants, <k'> keys | denied-call alerts during the wait: <count>
Review record: <owner, date, decisions>
```

## Full steps of `SKILL.md` Step 7

1. **Inventory every identity, human and machine**: users, groups, roles, service accounts, managed
   identities, CI federations, keys, and the accounts that trust them. Export from the provider and
   normalize the fields per provider (mapping and export commands above).
2. **Run the review** with the provider analyzer and Prowler (`references/tools.md`); defaults 90 days
   for unused access, key age and review cadence. Handle `no-owner`, `unused-identity`, `unused-permission`, `admin-standing`, `machine-admin`,
   `human-no-mfa`, `human-key`, `old-key`, `unused-key`, `cross-account`, `cross-any-account`,
   `cross-unconditioned`, `review-overdue`. An export older than 7 days is exported again; every age is
   counted from its `as_of`.
3. **Least privilege by real use**: the provider analyzer (unused access and policy generation from
   activity, the role recommender, sign-in and activity logs) proposes the trimmed policy; the
   change goes through the policy scan and `infrastructure-as-code`, one identity at a time, with the
   way back of step 1. An activity window shorter than the longest business cycle (month close,
   yearly job) is not evidence of "unused": write the window in the PR.
4. **Remove in two moves**: disable or detach first, wait one cycle with an alert on denied calls,
   then delete. Never delete an identity and its trust in one change.
5. **Keys**: a machine key older than the limit moves to federation (step 3) or rotates with an
   owner and a date; a human key is removed; an unused key is deactivated the same day.
6. **Cross-account trust**: every trusted account is in the allowed list of the profile, and every
   external trust has a condition (external id, organization, source identity). Third-party access
   has an owner, a purpose and an end date.
7. **Periodic access review**: each owner confirms or removes the access of their identities every
   quarter (monthly for admin and production data); the confirmation is recorded with date and
   reviewer. An identity without an owner is disabled after one warning.

