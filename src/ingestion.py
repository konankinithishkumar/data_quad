import json
import hashlib
from urllib.parse import unquote_plus


def extract_s3_records(event):
    files = []

    for message in event["Records"]:
        body = json.loads(message["body"])

        if body.get("Event") == "s3:TestEvent":
            continue

        for record in body["Records"]:
            bucket = record["s3"]["bucket"]["name"]
            key = unquote_plus(record["s3"]["object"]["key"])
            sequencer = record["s3"]["object"]["sequencer"]

            if key.startswith("bronze/") and key.lower().endswith(".csv"):

                batch_id = hashlib.sha256(
                    f"{bucket}/{key}/{sequencer}".encode()
                ).hexdigest()

                files.append({
                    "bucket": bucket,
                    "key": key,
                    "batch_id": batch_id
                })

    return files