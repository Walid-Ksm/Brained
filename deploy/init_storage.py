import os
import time

import boto3
from botocore.exceptions import ClientError, EndpointConnectionError

client = boto3.client(
    "s3", endpoint_url=os.environ["S3_ENDPOINT"], region_name="us-east-1",
    aws_access_key_id=os.environ["S3_ACCESS_KEY"], aws_secret_access_key=os.environ["S3_SECRET_KEY"],
)
bucket = os.environ["S3_BUCKET"]
for attempt in range(30):
    try:
        client.head_bucket(Bucket=bucket)
        break
    except EndpointConnectionError:
        time.sleep(2)
    except ClientError as error:
        if error.response["ResponseMetadata"]["HTTPStatusCode"] != 404:
            raise
        client.create_bucket(Bucket=bucket)
        break
else:
    raise RuntimeError("Object storage did not become ready.")
