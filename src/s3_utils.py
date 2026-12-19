import boto3

def read_from_s3(bucket, key):
    s3 = boto3.client("s3")

    response = s3.get_object(
        Bucket=bucket,
        Key=key
    )

    return response["Body"].read()


def write_to_s3(bucket, key, data, content_type="application/octet-stream"):
    s3 = boto3.client("s3")

    s3.put_object(
        Bucket=bucket,
        Key=key,
        Body=data,
        ContentType=content_type
    )

    print(f"Successfully uploaded: s3://{bucket}/{key}")