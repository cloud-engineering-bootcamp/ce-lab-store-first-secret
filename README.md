# Lab M8-05: EC2 App with AWS Secrets Manager

This lab demonstrates how an EC2 application can securely retrieve database credentials from AWS Secrets Manager using an IAM Instance Profile — no hardcoded secrets required.

## Components

| Resource | Name |
|---|---|
| Secret | `lab/m8-05/db-credentials` |
| IAM Policy | `lab-m8-05-secret-access` |
| IAM Role | `lab-m8-05-ec2-role` |
| Instance Profile | `lab-m8-05-instance-profile` |
| EC2 Instance | `lab-m8-05-app` (t3.micro, Amazon Linux 2) |

## How It Works

1. The EC2 instance launches with `lab-m8-05-instance-profile` attached
2. boto3 retrieves temporary credentials automatically via the EC2 IMDS (Instance Metadata Service)
3. The Python app calls `secretsmanager:GetSecretValue` at runtime
4. No access keys are stored anywhere on the instance

## Files

- `app.py` — Python application that retrieves and displays credentials
- `secret-access-policy.json` — Least-privilege IAM policy (GetSecretValue + DescribeSecret on one secret)
- `ec2-trust-policy.json` — IAM trust policy allowing EC2 to assume the role
- `lab-report.md` — Architecture summary, analysis, and reflection

## Running the App

```bash
python3 ~/app.py
```

## Secret Rotation

To simulate rotation (from local machine):
```bash
aws secretsmanager put-secret-value \
  --secret-id lab/m8-05/db-credentials \
  --secret-string '{"username":"app_user","password":"RotatedPassword-v2!",...}'
```

Re-run `app.py` — it picks up the new password immediately, no restart needed.
