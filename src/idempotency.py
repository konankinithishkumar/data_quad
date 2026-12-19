import boto3
import time
from botocore.exceptions import ClientError

dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table("policyflow-processed-batches")


def claim_batch(batch_id):
    now = int(time.time())

    try:
        table.update_item(
            Key={"batch_id": batch_id},
            UpdateExpression="SET #s = :processing, lease_until = :lease",
            ConditionExpression=(
                "attribute_not_exists(batch_id) OR "
                "#s = :failed OR "
                "(#s = :processing AND lease_until < :now)"
            ),
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={
                ":processing": "PROCESSING",
                ":failed": "FAILED",
                ":lease": now + 120,
                ":now": now
            }
        )
        return True

    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return False
        raise


def get_batch_status(batch_id):
    response = table.get_item(
        Key={"batch_id": batch_id},
        ConsistentRead=True
    )
    return response.get("Item", {}).get("status")


def update_batch_status(batch_id, status):
    table.update_item(
        Key={"batch_id": batch_id},
        UpdateExpression="SET #s = :status",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={":status": status}
    )