"""Create the local RustFS bucket and make it publicly readable."""

import json
import os
import time

import boto3
from botocore.exceptions import ClientError, EndpointConnectionError

bucket = os.environ["AWS_STORAGE_BUCKET_NAME"]
s3 = boto3.client(
    "s3",
    endpoint_url=os.environ["RUSTFS_S3_ENDPOINT_URL"],
    aws_access_key_id=os.environ["AWS_ACCESS_KEY_ID"],
    aws_secret_access_key=os.environ["AWS_SECRET_ACCESS_KEY"],
    region_name=os.getenv("AWS_S3_REGION_NAME", "us-east-1"),
)

for _ in range(60):
    try:
        s3.list_buckets()
        break
    except (EndpointConnectionError, ClientError):
        print("...waiting for RustFS...")
        time.sleep(1)
else:
    raise SystemExit("RustFS is not reachable")

try:
    s3.create_bucket(Bucket=bucket)
except ClientError as error:
    if error.response["Error"]["Code"] not in (
        "BucketAlreadyOwnedByYou",
        "BucketAlreadyExists",
    ):
        raise

s3.put_bucket_policy(
    Bucket=bucket,
    Policy=json.dumps(
        {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Effect": "Allow",
                    "Principal": {"AWS": ["*"]},
                    "Action": ["s3:GetObject"],
                    "Resource": [f"arn:aws:s3:::{bucket}/*"],
                }
            ],
        }
    ),
)
print(f"Bucket {bucket!r} ready")
