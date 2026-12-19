from io import BytesIO
from decimal import Decimal
from datetime import date
from unittest.mock import patch
from src.gold_processor import create_batch_summary_table
import pyarrow.parquet as pq

from src.gold_processor import (
    create_policy_table,
    convert_to_parquet,
    publish_policies
)
from src.gold_processor import (
    create_error_summary_table,
    publish_gold
)

def test_gold_conversion():

    valid_records = [
        {
            "policy_id": "P1001",
            "customer_id": "C101",
            "customer_name": "John Smith",
            "policy_type": "Property",
            "premium_amount": 1500,
            "policy_start_date": "2026-01-01",
            "city": None,
            "region": "England"
        },
        {
            "policy_id": "P2001",
            "customer_id": None,
            "customer_name": "James Wilson",
            "policy_type": "Property",
            "premium_amount": 1800,
            "policy_start_date": "2026-01-15",
            "city": "Edinburgh",
            "region": "Scotland"
        }
    ]

    summary = {
        "batch_id": "batch_001",
        "source_file": "test_policies.csv"
    }

    table = create_policy_table(
        valid_records, summary
    )

    parquet_data = convert_to_parquet(table)

    result = pq.read_table(BytesIO(parquet_data))

    assert result.num_rows == 2
    assert result.num_columns == 10

    rows = result.to_pylist()

    assert rows[0]["premium_amount"] == Decimal("1500.00")
    assert rows[0]["policy_start_date"] == date(2026, 1, 1)
    assert rows[1]["customer_id"] is None
    assert rows[0]["batch_id"] == "batch_001"


@patch("src.gold_processor.boto3.client")
def test_publish_policies(mock_boto3):

    valid_records = [
        {
            "policy_id": "P1001",
            "customer_id": "C101",
            "customer_name": "John Smith",
            "policy_type": "Property",
            "premium_amount": 1500,
            "policy_start_date": "2026-01-01",
            "city": None,
            "region": "England"
        }
    ]

    summary = {
        "batch_id": "batch_001",
        "source_file": "england.csv"
    }

    result = publish_policies(
        valid_records,
        summary,
        "test-policyflow-bucket"
    )

    mock_s3 = mock_boto3.return_value

    mock_s3.put_object.assert_called_once()

    arguments = mock_s3.put_object.call_args.kwargs

    assert arguments["Bucket"] == "test-policyflow-bucket"

    assert arguments["Key"] == (
        "gold/policies/batch_001.parquet"
    )

    assert result["records_published"] == 1

    table = pq.read_table(BytesIO(arguments["Body"]))

    assert table.num_rows == 1
    assert table.to_pylist()[0]["policy_id"] == "P1001"
def test_batch_summary():

    valid_records = [
        {"premium_amount": 1500},
        {"premium_amount": 2000}
    ]

    summary = {
        "batch_id": "batch_001",
        "source_file": "england.csv",
        "region": "England",
        "total_records": 3,
        "valid_records": 2,
        "invalid_records": 1
    }

    table = create_batch_summary_table(
        valid_records, summary
    )

    row = table.to_pylist()[0]

    assert row["total_records"] == 3
    assert row["valid_records"] == 2
    assert row["invalid_records"] == 1
    assert row["success_rate"] == 66.67
    assert row["total_premium"] == Decimal("3500.00")
def test_error_summary():

    invalid_records = [
        {
            "errors": [
                "INVALID_PREMIUM",
                "MISSING_CUSTOMER_NAME"
            ]
        },
        {
            "errors": ["INVALID_PREMIUM"]
        }
    ]

    summary = {
        "batch_id": "batch_001",
        "source_file": "england.csv",
        "region": "England"
    }

    table = create_error_summary_table(
        invalid_records, summary
    )

    rows = table.to_pylist()

    counts = {
        row["error_type"]: row["error_count"]
        for row in rows
    }

    assert counts["INVALID_PREMIUM"] == 2
    assert counts["MISSING_CUSTOMER_NAME"] == 1
    assert table.num_rows == 2


@patch("src.gold_processor.boto3.client")
def test_publish_gold(mock_boto3):

    valid_records = [
        {
            "policy_id": "P1001",
            "customer_id": "C101",
            "customer_name": "John Smith",
            "policy_type": "Property",
            "premium_amount": 1500,
            "policy_start_date": "2026-01-01",
            "city": None,
            "region": "England"
        }
    ]

    invalid_records = [
        {"errors": ["INVALID_PREMIUM"]}
    ]

    summary = {
        "batch_id": "batch_001",
        "source_file": "england.csv",
        "region": "England",
        "total_records": 2,
        "valid_records": 1,
        "invalid_records": 1
    }

    result = publish_gold(
        valid_records,
        summary,
        invalid_records,
        "test-policyflow-bucket"
    )

    mock_s3 = mock_boto3.return_value

    assert mock_s3.put_object.call_count == 3

    assert result["status"] == "SUCCESS"
    assert result["records_published"] == 1

    keys = {
        call.kwargs["Key"]
        for call in mock_s3.put_object.call_args_list
    }

    assert keys == {
        "gold/policies/batch_001.parquet",
        "gold/batch_summaries/batch_001.parquet",
        "gold/error_summaries/batch_001.parquet"
    }