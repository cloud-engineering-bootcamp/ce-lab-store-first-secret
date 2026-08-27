# Lab M8.05 - Store First Secret in Secure System (AWS Secrets Manager)

## Overview

This lab demonstrates how to remove hardcoded PostgreSQL credentials from application source code and store them securely in **AWS Secrets Manager**. The application retrieves the credentials at runtime using **Boto3**, connects to an **Amazon RDS for PostgreSQL** database using **psycopg2**, and uses an AWS-provided Lambda rotation function to configure automatic credential rotation.

### Learning objectives completed

- Store database credentials in AWS Secrets Manager
- Retrieve secrets dynamically from a Python application
- Connect to PostgreSQL using retrieved credentials
- Configure Secrets Manager automatic rotation
- Verify that database credentials are not hardcoded in application code

---

## Architecture

The completed lab uses the following flow:

```text
Local Python Application
        |
        | boto3 - GetSecretValue
        v
AWS Secrets Manager
        |
        | returns PostgreSQL credentials
        v
Python Application
        |
        | psycopg2 / TCP 5432
        v
Amazon RDS PostgreSQL
```

For rotation:

```text
AWS Secrets Manager
        |
        | invokes rotation
        v
Rotation Lambda
        |
        | connects through VPC
        v
Amazon RDS PostgreSQL
```

A Secrets Manager **VPC interface endpoint** was used so the VPC-attached rotation Lambda could reach the Secrets Manager API without requiring a NAT Gateway.

---

# Step 0 - Build the Environment

The first step was to create the AWS infrastructure required for the lab.

The environment included:

- VPC: `10.40.0.0/16`
- Two subnets in separate Availability Zones
- Internet Gateway
- Route table with internet access
- Database security group
- Lambda security group
- Secrets Manager VPC endpoint security group
- Secrets Manager interface VPC endpoint
- RDS DB subnet group
- Amazon RDS PostgreSQL database
- Randomly generated master password

The database security group allowed PostgreSQL traffic on TCP port `5432` from:

1. My current public IP address, for direct application testing.
2. The Lambda security group, for Secrets Manager rotation.

The RDS instance was created with the following main configuration:

```text
DB identifier: lab5-db
Engine: PostgreSQL
Instance class: db.t3.micro
Database name: myapp
Master username: dbadmin
Region: us-east-1
```

Environment variables were retained for later steps, including the VPC, subnets, security groups, database endpoint, and generated database password.

### Evidence

![Step 0 - Build the environment](screenshots/00-build-the-environment.png)

---

# Step 1 - Create the Secret

The PostgreSQL connection information was stored as a JSON secret in AWS Secrets Manager.

The secret was created with:

```bash
aws secretsmanager create-secret \
  --name prod/db/postgres \
  --description "Production PostgreSQL credentials" \
  --secret-string "{\"engine\":\"postgres\",\"username\":\"dbadmin\",\"password\":\"$DB_PASSWORD\",\"host\":\"$DB_ENDPOINT\",\"port\":5432,\"dbname\":\"myapp\"}"
```

The JSON structure contains the fields expected by the PostgreSQL rotation function:

```json
{
  "engine": "postgres",
  "username": "dbadmin",
  "password": "<stored-in-secrets-manager>",
  "host": "<rds-endpoint>",
  "port": 5432,
  "dbname": "myapp"
}
```

The command successfully returned the ARN, name, and version ID for:

```text
prod/db/postgres
```

This confirmed that the database credentials were successfully stored in Secrets Manager instead of being kept directly in application source code.

### Evidence

![Step 1 - Create secret](screenshots/01-create-secret.png)

---

# Step 2 - Retrieve the Secret in the Python Application

The application was modified to retrieve database credentials at runtime from Secrets Manager.

The application uses:

- `boto3` to communicate with AWS Secrets Manager
- `json` to parse the JSON secret
- `psycopg2` to connect to PostgreSQL

## Final `app.py`

```python
import boto3
import json
import psycopg2


def get_secret():
    client = boto3.client(
        "secretsmanager",
        region_name="us-east-1"
    )

    response = client.get_secret_value(
        SecretId="prod/db/postgres"
    )

    return json.loads(response["SecretString"])


db_creds = get_secret()

print("Secret retrieved successfully")

connection = psycopg2.connect(
    host=db_creds["host"],
    user=db_creds["username"],
    password=db_creds["password"],
    database=db_creds["dbname"],
    port=db_creds["port"]
)

print("Connected successfully:", connection.status)

connection.close()
```

The important security improvement is that the source code does **not** contain the actual database password. Instead, the application requests the latest value from Secrets Manager whenever it runs.

The secret name:

```python
SecretId="prod/db/postgres"
```

is not itself a credential. It identifies which secret the application needs to retrieve.

### Evidence

![Step 2 - Retrieve secret in Python application](screenshots/02-retieve-secret-in-python-application.png)

> **Security note:** The test screenshot shows the retrieved secret being printed to the terminal. That was useful for initial lab verification, but secret values should not be logged in normal application code. The final application should print only a success message, as shown in the final `app.py` above.

---

# Step 3 - Configure Automatic Secret Rotation

AWS Secrets Manager rotation was configured using AWS's PostgreSQL single-user rotation application from the **AWS Serverless Application Repository (SAR)**.

The AWS-provided application used was:

```bash
export APP_ARN=arn:aws:serverlessrepo:us-east-1:297356227824:applications/SecretsManagerRDSPostgreSQLRotationSingleUser
```

A CloudFormation template was generated from the application and deployed with parameters for:

- Rotation Lambda function name
- Lambda security group
- VPC subnets
- Secrets Manager regional endpoint

The rotation parameters were configured as:

```json
[
  {
    "ParameterKey": "functionName",
    "ParameterValue": "lab5-rotation-fn"
  },
  {
    "ParameterKey": "vpcSecurityGroupIds",
    "ParameterValue": "<lambda-security-group>"
  },
  {
    "ParameterKey": "vpcSubnetIds",
    "ParameterValue": "<subnet-a>,<subnet-b>"
  },
  {
    "ParameterKey": "endpoint",
    "ParameterValue": "https://secretsmanager.us-east-1.amazonaws.com"
  }
]
```

The CloudFormation stack was created with:

```bash
aws cloudformation create-stack \
  --stack-name lab5-rotation \
  --template-url "$TEMPLATE_URL" \
  --capabilities CAPABILITY_IAM CAPABILITY_AUTO_EXPAND \
  --parameters file://rotation-params.json
```

After the stack completed, the rotation Lambda ARN was obtained from the CloudFormation stack output.

Automatic rotation was then enabled using:

```bash
aws secretsmanager rotate-secret \
  --secret-id prod/db/postgres \
  --rotation-lambda-arn "$ROTATION_LAMBDA_ARN" \
  --rotation-rules AutomaticallyAfterDays=30
```

The returned secret metadata confirmed that the rotation request was successfully accepted.

### Rotation configuration

```text
Secret: prod/db/postgres
Rotation method: AWS Lambda
Rotation interval: 30 days
Database engine: PostgreSQL
Rotation strategy: Single-user
```

### Evidence

![Step 3 - Configure rotation](screenshots/03-configure-rotation.png)

---

# Step 4 - Test Secret Retrieval and Database Connectivity

The application was executed to verify the complete end-to-end workflow:

```bash
python app.py
```

The application successfully:

1. Connected to AWS Secrets Manager.
2. Retrieved the `prod/db/postgres` secret.
3. Parsed the database credentials.
4. Used the retrieved values to connect to the PostgreSQL RDS instance.
5. Returned a successful PostgreSQL connection status.

The successful result was:

```text
Connected successfully: 1
```

This verifies that the application can use credentials from Secrets Manager rather than relying on a hardcoded password.

### Application test evidence

![Step 4 - Application retrieval test](screenshots/04-test-retrieval.png)

The RDS console also confirmed that the `lab5-db` PostgreSQL instance was in the **Available** state.

### RDS evidence

![Step 4 - RDS database console](screenshots/04-test-retrieval-rds-database-console.png)

### Observation

The terminal displayed a Python 2.7/Boto3 deprecation warning. This warning did not prevent the lab test from succeeding, but Python 2.7 is obsolete and should not be used for current development. The application should be run with a supported Python 3 release in a production environment.

---

# Step 5 - Verify Removal of Hardcoded Credentials

The repository was searched for the example plaintext password.

The following command was used:

```bash
grep -rn "SuperSecretPassword123" . --exclude=README.md
```

No result was returned, confirming that the example password does not exist in the application files outside the lab documentation.

The application was then checked specifically for password references:

```bash
grep -n "password" app.py
```

The only relevant line was:

```python
password=db_creds['password'],
```

This is **not a hardcoded credential**. It is a dictionary lookup that obtains the password dynamically from the secret retrieved from AWS Secrets Manager.

Therefore, the application source code contains no plaintext PostgreSQL password.

### Evidence

![Step 5 - Remove hardcoded credentials](screenshots/05-remove-hardcoded-credentials.png)

---

# Verification Checklist

| Requirement                                       | Status      | Evidence |
| ------------------------------------------------- | ----------- | -------- |
| Secret stored in AWS Secrets Manager              | ✅ Complete | Step 1   |
| PostgreSQL credentials stored as JSON             | ✅ Complete | Step 1   |
| Application retrieves the secret using Boto3      | ✅ Complete | Step 2   |
| Application connects successfully to RDS          | ✅ Complete | Step 4   |
| Automatic secret rotation configured              | ✅ Complete | Step 3   |
| Rotation interval configured for 30 days          | ✅ Complete | Step 3   |
| Hardcoded password removed from`app.py`         | ✅ Complete | Step 5   |
| Repository checked for example plaintext password | ✅ Complete | Step 5   |

---

# Security Improvements Achieved

## Before

A traditional hardcoded configuration could expose credentials directly in source code:

```python
connection = psycopg2.connect(
    host="database-endpoint",
    user="dbadmin",
    password="plaintext-password",
    database="myapp"
)
```

This creates several risks:

- Anyone with source-code access can read the password.
- Credentials may accidentally be committed to Git.
- Password rotation requires source-code modification or redeployment.
- Credentials may remain in Git history even after deletion.

## After

The application now retrieves the password dynamically:

```python
db_creds = get_secret()

connection = psycopg2.connect(
    host=db_creds["host"],
    user=db_creds["username"],
    password=db_creds["password"],
    database=db_creds["dbname"],
    port=db_creds["port"]
)
```

The actual secret is maintained by AWS Secrets Manager and protected by AWS IAM permissions.

This provides:

- Centralized secret storage
- Encryption at rest
- IAM-based access control
- Runtime credential retrieval
- Automatic password rotation
- Reduced risk of credential exposure in source code

---

# Important Security Note Before Committing the Repository

Some lab screenshots contain sensitive values displayed in terminal output, including a database password or secret contents.

**These screenshots should not be committed to a public GitHub repository in their current form.**

Before publishing the repository:

1. Redact any visible database password or complete `SecretString` values from screenshots.
2. Avoid commands such as:

   ```bash
   echo $DB_PASSWORD
   ```

   when preparing public evidence.
3. Change application logging from:

   ```python
   print("Retrieved secret:", db_creds)
   ```

   to:

   ```python
   print("Secret retrieved successfully")
   ```
4. If a real password has already been exposed publicly, rotate it immediately rather than relying only on screenshot redaction.

This does not affect completion of the lab, but it is important for correct real-world secret-management practice.

---

# Cleanup

After the lab has been reviewed or graded, the AWS resources should be deleted to avoid continuing charges.

Delete the secret:

```bash
aws secretsmanager delete-secret \
  --secret-id prod/db/postgres \
  --force-delete-without-recovery
```

Delete the rotation stack:

```bash
aws cloudformation delete-stack \
  --stack-name lab5-rotation

aws cloudformation wait stack-delete-complete \
  --stack-name lab5-rotation
```

Delete the RDS database:

```bash
aws rds delete-db-instance \
  --db-instance-identifier lab5-db \
  --skip-final-snapshot

aws rds wait db-instance-deleted \
  --db-instance-identifier lab5-db
```

The remaining VPC endpoint, security groups, route table, Internet Gateway, subnets, and VPC should then be removed in dependency order.

---

# Conclusion

The lab was completed successfully.

The PostgreSQL credentials were migrated from application code into AWS Secrets Manager, retrieved dynamically through Boto3, and successfully used by the Python application to connect to Amazon RDS. Automatic rotation was configured using an AWS-provided PostgreSQL rotation Lambda with a 30-day schedule. Finally, the application source was checked to confirm that no plaintext database password remained hardcoded.

The final implementation demonstrates the core principle of secrets management: **applications should know how to retrieve credentials, but the credentials themselves should not be stored in the source code.**
