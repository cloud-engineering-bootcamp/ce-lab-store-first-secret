# app.py
import boto3
import json
import psycopg2
 
def get_secret():
    client = boto3.client('secretsmanager', region_name='us-east-1')
    response = client.get_secret_value(SecretId='prod/db/postgres')
    secret = json.loads(response['SecretString'])
    return secret
 
# Usage
db_creds = get_secret()
print("Retrieved secret:", db_creds)
 
connection = psycopg2.connect(
    host=db_creds['host'],
    user=db_creds['username'],
    password=db_creds['password'],
    database=db_creds['dbname']
)
print("Connected successfully:", connection.status)
connection.close()



