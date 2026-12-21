# Adapter: Microsoft Azure

Controls of `cloud-security`, the service that fulfills each one, and a read-only command that verifies
it. Run with the Reader role on the target subscription. `<>` comes from the profile.

| Control | Service | Verify |
|---|---|---|
| `identity` | Azure RBAC (built-in and custom roles), Privileged Identity Management, Azure Policy | `az role assignment list --all -o json > assignments.json`, read for Owner or Contributor at subscription scope; `az role definition list --custom-role-only true -o json`; `az policy assignment list -o table` |
| `workload-credentials` | managed identities, Entra Workload ID federated credentials for CI | `az identity federated-credential list --identity-name <identity> --resource-group <rg> --query "[].{issuer:issuer,subject:subject}"` (subject pins repository and environment); `az ad app credential list --id <app-id> --query "[].{type:type,end:endDateTime}"` (no password credential on workload apps) |
| `network` | VNet, private subnets, NSGs, Private Endpoints, Azure Bastion for admin | `az network nsg rule list --nsg-name <nsg> -g <rg> --query "[?direction=='Inbound' && access=='Allow' && (sourceAddressPrefix=='*' \|\| sourceAddressPrefix=='Internet' \|\| sourceAddressPrefix=='0.0.0.0/0' \|\| sourceAddressPrefix=='::/0')].[name,destinationPortRange]" -o table`; `az storage account show -n <account> --query "{public:publicNetworkAccess,blob:allowBlobPublicAccess}"`; `az network private-endpoint list -g <rg> -o table` |
| `egress` | Azure Firewall or NAT gateway with user-defined routes, WAF on Application Gateway or Front Door | `az network route-table route list --route-table-name <rt> -g <rg> -o table` (0.0.0.0/0 to the firewall); `az network application-gateway waf-policy list -g <rg> -o table` |
| `secrets` | Key Vault (RBAC mode, purge protection, private endpoint) | `az keyvault show -n <vault> --query "properties.{rbac:enableRbacAuthorization,purge:enablePurgeProtection,public:publicNetworkAccess}"`; `az keyvault secret list --vault-name <vault> --query "[].{name:name,expires:attributes.expires}"` |
| `encryption` | platform-managed or customer-managed keys, minimum TLS on services | `az storage account show -n <account> --query "{https:enableHttpsTrafficOnly,tls:minimumTlsVersion,keys:encryption.keySource}"`; `az keyvault key rotation-policy show --vault-name <vault> -n <key>` |
| `audit-log` | Activity Log exported by subscription diagnostic settings to a separate workspace, Defender for Cloud | `az monitor diagnostic-settings subscription list -o table`; `az security pricing list -o table` |
| `backup` | Recovery Services or Backup vault with immutability and soft delete | `az backup vault list -o table`; `az backup item list --vault-name <vault> -g <rg> -o table`; restore test into a non-production resource group and record the time |
| `cost` | Cost Management budgets, tag policies | `az consumption budget list -o table` |

CI federation: the federated credential has issuer `https://token.actions.githubusercontent.com`,
audience `api://AzureADTokenExchange` and subject `repo:<org>/<repo>:environment:<env>`; one
credential per repository and environment, never shared.
On github.com a repository created, renamed or transferred after 2026-07-15 has
immutable ids in the default subject: `repo:<org>@<org-id>/<repo>@<repo-id>:environment:<env>`; an older one
keeps the names until it opts in. Read the format the repository issues before writing the trust; a denied
login is fixed with the exact subject, never with a wildcard.
