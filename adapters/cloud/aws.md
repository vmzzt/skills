# Adapter: Amazon Web Services

Controls of `cloud-security`, the service that fulfills each one, and a read-only command that verifies
it. Run with a read-only role of the target account. `<>` comes from the profile.

| Control | Service | Verify |
|---|---|---|
| `identity` | IAM, IAM Access Analyzer, Organizations SCPs | `aws iam get-policy-version --policy-arn <arn> --version-id <v> --query PolicyVersion.Document > policy.json` then `aws accessanalyzer validate-policy --policy-type IDENTITY_POLICY --policy-document file://policy.json`; `aws accessanalyzer list-findings-v2 --analyzer-arn <unused-access-analyzer-arn>` |
| `workload-credentials` | IAM roles (instance profile, task role, IRSA or Pod Identity), IAM OIDC provider for CI | `aws iam generate-credential-report; aws iam get-credential-report --query Content --output text \| base64 -d` (access key age per user); `aws iam get-role --role-name <ci-role> --query Role.AssumeRolePolicyDocument > trust.json` then `aws accessanalyzer validate-policy --policy-type RESOURCE_POLICY --validate-policy-resource-type AWS::IAM::AssumeRolePolicyDocument --policy-document file://trust.json` |
| `network` | VPC, private subnets, security groups, VPC endpoints, Session Manager | `aws ec2 describe-security-groups --filters Name=ip-permission.cidr,Values=0.0.0.0/0 --query 'SecurityGroups[].[GroupId,GroupName]'`, and again with `Name=ip-permission.ipv6-cidr,Values=::/0`; `aws rds describe-db-instances --query 'DBInstances[?PubliclyAccessible].DBInstanceIdentifier'`; `aws s3control get-public-access-block --account-id <account>`; `aws ec2 describe-vpc-endpoints --query 'VpcEndpoints[].ServiceName'` |
| `egress` | security group egress, NAT, Network Firewall, AWS WAF, Shield | `aws ec2 describe-security-groups --filters Name=egress.ip-permission.cidr,Values=0.0.0.0/0 --query 'SecurityGroups[].GroupId'`, and again with `Name=egress.ip-permission.ipv6-cidr,Values=::/0`; `aws wafv2 get-web-acl-for-resource --resource-arn <load-balancer-arn>` |
| `secrets` | Secrets Manager, Parameter Store SecureString | `aws secretsmanager describe-secret --secret-id <id> --query '{rotation:RotationEnabled,last:LastRotatedDate}'` |
| `encryption` | KMS, default EBS encryption, S3 default encryption, ACM | `aws ec2 get-ebs-encryption-by-default`; `aws s3api get-bucket-encryption --bucket <bucket>`; `aws kms get-key-rotation-status --key-id <key>`; `aws rds describe-db-instances --query 'DBInstances[].[DBInstanceIdentifier,StorageEncrypted]'` |
| `audit-log` | CloudTrail (organization trail to a log archive account), GuardDuty | `aws cloudtrail describe-trails --query 'trailList[].[Name,IsMultiRegionTrail,LogFileValidationEnabled,S3BucketName]'`; `aws cloudtrail get-trail-status --name <trail> --query IsLogging` |
| `backup` | AWS Backup (vault lock, cross-account copy, restore testing) | `aws backup describe-backup-vault --backup-vault-name <vault> --query '[Locked,MinRetentionDays]'`; `aws backup list-restore-testing-plans`; last restore job: `aws backup list-restore-jobs --max-results 5` |
| `cost` | AWS Budgets, Cost Anomaly Detection, tag policies | `aws budgets describe-budgets --account-id <account> --query 'Budgets[].BudgetName'`; `aws ce get-anomaly-monitors --query 'AnomalyMonitors[].MonitorName'` |

CI federation: the trust policy pins `token.actions.githubusercontent.com:aud` to `sts.amazonaws.com`
and `token.actions.githubusercontent.com:sub` to one repository and one branch or environment
(`repo:<org>/<repo>:environment:production`), with `StringEquals`, never a wildcard on the repository.
On github.com a repository created, renamed or transferred after 2026-07-15 has
immutable ids in the default subject: `repo:<org>@<org-id>/<repo>@<repo-id>:environment:<env>`; an older one
keeps the names until it opts in. Read the format the repository issues before writing the trust; a denied
login is fixed with the exact subject, never with a wildcard.
