import logging
from ingestion import extract_s3_records
from s3_utils import read_from_s3
from idempotency import (
    claim_batch,
    get_batch_status,
    update_batch_status
)

logger = logging.getLogger()
logger.setLevel(logging.INFO)


def lambda_handler(event, context):
    files = extract_s3_records(event)
    processed_count = 0

    for file in files:
        bucket = file["bucket"]
        key = file["key"]
        batch_id = file["batch_id"]

        if not claim_batch(batch_id):
            if get_batch_status(batch_id) == "COMPLETED":
                logger.info(f"Duplicate batch skipped: {batch_id}")
                continue

            raise RuntimeError("Batch is already being processed")

        try:
            logger.info(f"Processing file: s3://{bucket}/{key}")

            raw_data = read_from_s3(bucket, key)
            logger.info(f"File size: {len(raw_data)} bytes")

            region = key.split("/")[1]
            logger.info(f"Region: {region}")

            # Schema mapping module
            # Standardization module
            # Validation module
            # Gold and quarantine output generation

            update_batch_status(batch_id, "COMPLETED")

            processed_count += 1
            logger.info(f"Ingestion completed: {key}")

        except Exception:
            update_batch_status(batch_id, "FAILED")
            logger.exception(f"Batch failed: {batch_id}")
            raise

    return {
        "status": "success",
        "files_processed": processed_count
    }