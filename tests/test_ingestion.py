import sys
import json

sys.path.insert(0, "src")

from ingestion import extract_s3_records

event = {
    "Records": [
        {
            "body": json.dumps({
                "Records": [
                    {
                        "s3": {
                            "bucket": {
                                "name": "dataquad-policyflow-2026"
                            },
                            "object": {
                                "key": "bronze/england/england.csv",
                                "sequencer": "001ABC123"
                            }
                        }
                    }
                ]
            })
        }
    ]
}

files = extract_s3_records(event)

assert len(files) == 1
assert files[0]["bucket"] == "dataquad-policyflow-2026"
assert files[0]["key"] == "bronze/england/england.csv"
assert len(files[0]["batch_id"]) == 64

duplicate = extract_s3_records(event)

assert files[0]["batch_id"] == duplicate[0]["batch_id"]

print("INGESTION TEST PASSED")
print("DUPLICATE BATCH ID TEST PASSED")
print(files)

files = extract_s3_records(event)

print("INGESTION TEST PASSED")

for file in files:
    print("Bucket:", file["bucket"])
    print("File:", file["key"])