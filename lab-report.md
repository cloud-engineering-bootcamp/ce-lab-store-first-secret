# Lab M8.05 Report — EC2 App with Secrets Manager

## Architecture Summary

A secret named `lab/m8-05/db-credentials` was created in AWS Secrets Manager, storing fictional database credentials (username, password, host, port, database name) as a JSON string. An IAM policy was created granting only `GetSecretValue` and `DescribeSecret` on that specific secret ARN — no broader access to other secrets or AWS services. This policy was attached to an IAM role (`lab-m8-05-ec2-role`) with a trust policy allowing EC2 to assume it; the role was then wrapped in an instance profile and attached to the EC2 instance at launch. When the Python application runs on EC2, boto3 automatically retrieves temporary credentials from the EC2 Instance Metadata Service (IMDS), which are generated from the attached IAM role — no access keys are ever stored on disk. The application calls `secretsmanager:GetSecretValue` at runtime to fetch the latest version of the secret, so any rotation is picked up immediately on the next run without redeployment.

## IAM Role: Least Privilege Analysis

| Permission | Granted? | Why |
|---|---|---|
| `secretsmanager:GetSecretValue` on this secret | ✅ Yes | Needed to read the secret value |
| `secretsmanager:DescribeSecret` on this secret | ✅ Yes | Needed to inspect secret metadata |
| `secretsmanager:GetSecretValue` on all secrets | ❌ No | Only this specific secret is in scope |
| `secretsmanager:DeleteSecret` | ❌ No | App has no need to delete secrets |
| `secretsmanager:PutSecretValue` | ❌ No | App only reads, never writes credentials |
| `iam:*` | ❌ No | App has no IAM management permissions |
| `ec2:*` | ❌ No | App has no EC2 control plane permissions |

## Rotation Evidence

**Before rotation:**
- Password visible characters: `In***************1!`
- First two chars: `In` → matches `InitialPassword-v1!`

**After rotation:**
- Password visible characters: `Ro***************2!`
- First two chars: `Ro` → matches `RotatedPassword-v2!`

No application restart or redeployment was needed — the app fetches the secret fresh on every run.

## Reflection Questions

**1. Why is an IAM role safer than putting `AWS_ACCESS_KEY_ID` in a `.env` file on the EC2 instance?**

A `.env` file with static access keys is a persistent secret that can be accidentally committed to version control, leaked in AMI snapshots, read by any process on the instance, and remains valid indefinitely if not manually rotated. An IAM instance role, by contrast, issues short-lived temporary credentials (valid ~6 hours) automatically rotated by AWS STS via the IMDS. There are no long-lived secrets to leak, no manual rotation needed, and access can be revoked instantly by detaching the role — without touching the instance.

**2. What would happen if the application cached the secret at startup and the secret was rotated?**

The application would continue using the old (now invalid) password until it was restarted, causing authentication failures against the real database. This is a common operational hazard. The solution is to either fetch the secret fresh on each use (as this app does), implement a short TTL cache with automatic refresh, or use Secrets Manager's built-in rotation with a Lambda function that updates the database password atomically so both old and new versions are accepted during a brief overlap window.

**3. How would this pattern change if you needed to call Secrets Manager from a Lambda function instead of EC2?**

The core pattern is nearly identical: instead of an EC2 instance profile, you attach an IAM execution role to the Lambda function with the same `secretsmanager:GetSecretValue` permission scoped to the specific secret ARN. Lambda automatically injects temporary credentials from its execution role via environment variables, so boto3 picks them up with no configuration. The key difference is caching: Lambda execution environments are reused across invocations, so you should cache the secret in a module-level variable with a TTL (e.g., refresh every 5 minutes) to avoid a Secrets Manager API call on every Lambda invocation and to stay within API rate limits.
