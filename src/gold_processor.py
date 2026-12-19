import boto3
import pyarrow as pa
import pyarrow.parquet as pq

from decimal import Decimal
from datetime import date
from io import BytesIO
from collections import Counter

POLICY_SCHEMA = pa.schema([
    ("policy_id", pa.string()),
    ("customer_id", pa.string()),
    ("customer_name", pa.string()),
    ("policy_type", pa.string()),
    ("premium_amount", pa.decimal128(18, 2)),
    ("policy_start_date", pa.date32()),
    ("city", pa.string()),
    ("region", pa.string()),
    ("batch_id", pa.string()),
    ("source_file", pa.string())
])
def create_policy_table(valid_records, summary):
    records = []

    for record in valid_records:
        row = {
            "policy_id": record["policy_id"],
            "customer_id": record.get("customer_id"),
            "customer_name": record["customer_name"],
            "policy_type": record["policy_type"],
            "premium_amount": Decimal(
                str(record["premium_amount"])
            ).quantize(Decimal("0.01")),
            "policy_start_date": date.fromisoformat(
                str(record["policy_start_date"])
            ),
            "city": record.get("city"),
            "region": record["region"],
            "batch_id": summary["batch_id"],
            "source_file": summary["source_file"]
        }

        records.append(row)

    return pa.Table.from_pylist(
        records,
        schema=POLICY_SCHEMA
    )


def convert_to_parquet(table):
    buffer = BytesIO()

    pq.write_table(
        table,
        buffer,
        compression="snappy"
    )

    return buffer.getvalue()
def upload_to_s3(parquet_data, bucket_name, object_key):
    s3 = boto3.client("s3")

    s3.put_object(
        Bucket=bucket_name,
        Key=object_key,
        Body=parquet_data,
        ContentType="application/octet-stream"
    )

    return f"s3://{bucket_name}/{object_key}"
def publish_policies(valid_records, summary, bucket_name):

    batch_id = summary["batch_id"]

    table = create_policy_table(
        valid_records, summary
    )

    parquet_data = convert_to_parquet(table)

    object_key = f"gold/policies/{batch_id}.parquet"

    s3_path = upload_to_s3(
        parquet_data,
        bucket_name,
        object_key
    )

    return {
        "batch_id": batch_id,
        "records_published": table.num_rows,
        "s3_path": s3_path
    }
BATCH_SUMMARY_SCHEMA = pa.schema([
    ("batch_id", pa.string()),
    ("source_file", pa.string()),
    ("region", pa.string()),
    ("total_records", pa.int64()),
    ("valid_records", pa.int64()),
    ("invalid_records", pa.int64()),
    ("success_rate", pa.float64()),
    ("total_premium", pa.decimal128(18, 2))
])
def create_batch_summary_table(valid_records, summary):

    total = summary["total_records"]
    valid = summary["valid_records"]
    invalid = summary["invalid_records"]

    if total != valid + invalid:
        raise ValueError("Inconsistent batch record counts")

    if valid != len(valid_records):
        raise ValueError("Valid record count mismatch")

    success_rate = (
        round((valid / total) * 100, 2)
        if total > 0 else 0.0
    )

    total_premium = sum(
        (
            Decimal(str(record["premium_amount"]))
            .quantize(Decimal("0.01"))
            for record in valid_records
        ),
        Decimal("0.00")
    )

    row = {
        "batch_id": summary["batch_id"],
        "source_file": summary["source_file"],
        "region": summary["region"],
        "total_records": total,
        "valid_records": valid,
        "invalid_records": invalid,
        "success_rate": success_rate,
        "total_premium": total_premium
    }

    return pa.Table.from_pylist(
        [row],
        schema=BATCH_SUMMARY_SCHEMA
    )
ERROR_SUMMARY_SCHEMA = pa.schema([
    ("batch_id", pa.string()),
    ("source_file", pa.string()),
    ("region", pa.string()),
    ("error_type", pa.string()),
    ("error_count", pa.int64())
])
def create_error_summary_table(invalid_records, summary):

    error_counts = Counter()

    for record in invalid_records:

        errors = record["errors"]

        if isinstance(errors, str):
            errors = [errors]

        for error in set(errors):
            error_counts[error] += 1

    rows = []

    for error_type, count in sorted(error_counts.items()):

        rows.append({
            "batch_id": summary["batch_id"],
            "source_file": summary["source_file"],
            "region": summary["region"],
            "error_type": error_type,
            "error_count": count
        })

    return pa.Table.from_pylist(
        rows,
        schema=ERROR_SUMMARY_SCHEMA
    )
def publish_error_summary(
    invalid_records, summary, bucket_name
):

    table = create_error_summary_table(
        invalid_records, summary
    )

    parquet_data = convert_to_parquet(table)

    batch_id = summary["batch_id"]

    object_key = (
        f"gold/error_summaries/{batch_id}.parquet"
    )

    return upload_to_s3(
        parquet_data,
        bucket_name,
        object_key
    )
def publish_gold(
    valid_records,
    summary,
    invalid_records,
    bucket_name
):

    if len(invalid_records) != summary["invalid_records"]:
        raise ValueError("Invalid record count mismatch")

    # Prepare all tables before uploading
    policy_table = create_policy_table(
        valid_records, summary
    )

    batch_table = create_batch_summary_table(
        valid_records, summary
    )

    error_table = create_error_summary_table(
        invalid_records, summary
    )

    batch_id = summary["batch_id"]

    datasets = {
        "policies": policy_table,
        "batch_summaries": batch_table,
        "error_summaries": error_table
    }

    paths = {}

    for name, table in datasets.items():

        parquet_data = convert_to_parquet(table)

        object_key = f"gold/{name}/{batch_id}.parquet"

        paths[name] = upload_to_s3(
            parquet_data,
            bucket_name,
            object_key
        )

    return {
        "status": "SUCCESS",
        "batch_id": batch_id,
        "records_published": policy_table.num_rows,
        "paths": paths
    }