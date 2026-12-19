"""Unit tests for PolicyFlow Silver layer standardization and validation."""

import csv
from decimal import Decimal
from pathlib import Path
import unittest

from src.standardizer import standardize
from src.validator import load_rules, validate

# Mock mappings simulating Member 2's output for all three regions.
ENGLAND_MAPPING = {
    "mapping": {
        "PolicyID": "policy_id",
        "CustomerID": "customer_id",
        "CustomerName": "customer_name",
        "PolicyType": "policy_type",
        "Premium": "premium_amount",
        "StartDate": "policy_start_date",
    }
}

SCOTLAND_MAPPING = {
    "mapping": {
        "Customer_Name": "customer_name",
        "Policy_Number": "policy_id",
        "Premium_Amount": "premium_amount",
        "Insurance_Type": "policy_type",
        "Effective_Date": "policy_start_date",
        "City": "city",
    }
}

WALES_MAPPING = {
    "mapping": {
        "PolicyNo": "policy_id",
        "InsuredName": "customer_name",
        "PolicyCategory": "policy_type",
        "AnnualPremium": "premium_amount",
        "CommencementDate": "policy_start_date",
    }
}

ENGLAND_METADATA = {
    "batch_id": "batch_001",
    "region": "England",
    "source_file": "england.csv",
}

SCOTLAND_METADATA = {
    "batch_id": "batch_002",
    "region": "Scotland",
    "source_file": "scotland.csv",
}

WALES_METADATA = {
    "batch_id": "batch_003",
    "region": "Wales",
    "source_file": "wales.csv",
}

EXPECTED_VALID_KEYS = {
    "policy_id",
    "customer_id",
    "customer_name",
    "policy_type",
    "premium_amount",
    "policy_start_date",
    "city",
    "region",
    "batch_id",
    "source_file",
    "source_row_number",
}


class TestPolicyFlowValidation(unittest.TestCase):
    """Test standardization and validation behavior using unittest."""

    def setUp(self):
        self.rules = load_rules()

    def test_valid_record_standardization_and_output_schema(self):
        raw_records = [
            {
                "PolicyID": "  P1001  ",
                "CustomerID": " C101 ",
                "CustomerName": "  John   Smith ",
                "PolicyType": "  property ",
                "Premium": "£1,500.5",
                "StartDate": "2026-01-01",
            }
        ]

        standardized = standardize(raw_records, ENGLAND_MAPPING["mapping"], ENGLAND_METADATA)
        valid, invalid, summary = validate(standardized, self.rules)

        self.assertEqual(len(valid), 1)
        self.assertEqual(len(invalid), 0)
        self.assertEqual(set(valid[0].keys()), EXPECTED_VALID_KEYS)
        self.assertEqual(
            valid[0],
            {
                "policy_id": "P1001",
                "customer_id": "C101",
                "customer_name": "John Smith",
                "policy_type": "Property",
                "premium_amount": Decimal("1500.50"),
                "policy_start_date": "2026-01-01",
                "city": None,
                "region": "England",
                "batch_id": "batch_001",
                "source_file": "england.csv",
                "source_row_number": 2,
            },
        )
        self.assertIsInstance(valid[0]["premium_amount"], Decimal)
        self.assertEqual(
            summary,
            {
                "batch_id": "batch_001",
                "region": "England",
                "source_file": "england.csv",
                "total_records": 1,
                "valid_records": 1,
                "invalid_records": 0,
            },
        )

    def test_missing_optional_fields_allowed(self):
        raw_records = [
            {
                "PolicyNo": "W1001",
                "InsuredName": "Alice Evans",
                "PolicyCategory": "MOTOR",
                "AnnualPremium": "GBP 2,250.00",
                "CommencementDate": "15-03-2026",
            }
        ]

        standardized = standardize(raw_records, WALES_MAPPING["mapping"], WALES_METADATA)
        valid, invalid, _ = validate(standardized, self.rules)

        self.assertEqual(len(valid), 1)
        self.assertEqual(len(invalid), 0)
        self.assertIsNone(valid[0]["customer_id"])
        self.assertIsNone(valid[0]["city"])
        self.assertEqual(valid[0]["policy_type"], "Motor")
        self.assertEqual(valid[0]["premium_amount"], Decimal("2250.00"))
        self.assertEqual(valid[0]["policy_start_date"], "2026-03-15")
        self.assertEqual(valid[0]["region"], "Wales")

    def test_missing_mandatory_fields_rejected(self):
        raw_records = [
            {
                "PolicyID": "",
                "CustomerID": "C101",
                "CustomerName": "   ",
                "PolicyType": None,
                "Premium": "",
                "StartDate": "  ",
            }
        ]

        standardized = standardize(raw_records, ENGLAND_MAPPING["mapping"], ENGLAND_METADATA)
        valid, invalid, _ = validate(standardized, self.rules)

        self.assertEqual(len(valid), 0)
        self.assertEqual(len(invalid), 1)
        self.assertEqual(len(invalid[0]["errors"]), 5)
        self.assertTrue(
            all(e["error_code"] == "MISSING_MANDATORY_FIELD" for e in invalid[0]["errors"])
        )
        self.assertEqual(invalid[0]["original_record"], raw_records[0])

    def test_non_numeric_and_non_finite_premiums_rejected(self):
        raw_records = [
            {
                "PolicyID": "P1",
                "CustomerID": "C1",
                "CustomerName": "User One",
                "PolicyType": "Property",
                "Premium": "abc",
                "StartDate": "2026-01-01",
            },
            {
                "PolicyID": "P2",
                "CustomerID": "C2",
                "CustomerName": "User Two",
                "PolicyType": "Property",
                "Premium": "£",
                "StartDate": "2026-01-01",
            },
            {
                "PolicyID": "P3",
                "CustomerID": "C3",
                "CustomerName": "User Three",
                "PolicyType": "Property",
                "Premium": "NaN",
                "StartDate": "2026-01-01",
            },
            {
                "PolicyID": "P4",
                "CustomerID": "C4",
                "CustomerName": "User Four",
                "PolicyType": "Property",
                "Premium": "Infinity",
                "StartDate": "2026-01-01",
            },
            {
                "PolicyID": "P5",
                "CustomerID": "C5",
                "CustomerName": "User Five",
                "PolicyType": "Property",
                "Premium": True,
                "StartDate": "2026-01-01",
            },
            {
                "PolicyID": "P6",
                "CustomerID": "C6",
                "CustomerName": "User Six",
                "PolicyType": "Property",
                "Premium": "1_000",
                "StartDate": "2026-01-01",
            },
        ]

        standardized = standardize(raw_records, ENGLAND_MAPPING["mapping"], ENGLAND_METADATA)
        valid, invalid, summary = validate(standardized, self.rules)

        self.assertEqual(len(valid), 0)
        self.assertEqual(len(invalid), 6)
        self.assertEqual(summary["total_records"], 6)
        for record in invalid:
            self.assertEqual(len(record["errors"]), 1)
            self.assertIn(record["error_code"], ("INVALID_PREMIUM", "INVALID_DATA_TYPE"))

    def test_malformed_comma_separators_rejected_and_valid_accepted(self):
        raw_records = [
            {
                "PolicyID": "PC1",
                "CustomerID": "CC1",
                "CustomerName": "Valid Comma",
                "PolicyType": "Property",
                "Premium": "1,500.00",
                "StartDate": "2026-01-01",
            },
            {
                "PolicyID": "PC2",
                "CustomerID": "CC2",
                "CustomerName": "Valid GBP Comma",
                "PolicyType": "Motor",
                "Premium": "£12,345.67",
                "StartDate": "2026-01-01",
            },
            {
                "PolicyID": "PC3",
                "CustomerID": "CC3",
                "CustomerName": "Valid Millions",
                "PolicyType": "Property",
                "Premium": "GBP 1,000,000",
                "StartDate": "2026-01-01",
            },
            {
                "PolicyID": "PC4",
                "CustomerID": "CC4",
                "CustomerName": "Bad Group",
                "PolicyType": "Property",
                "Premium": "1,23.00",
                "StartDate": "2026-01-01",
            },
            {
                "PolicyID": "PC5",
                "CustomerID": "CC5",
                "CustomerName": "Bad GBP Group",
                "PolicyType": "Property",
                "Premium": "£1,23.00",
                "StartDate": "2026-01-01",
            },
            {
                "PolicyID": "PC6",
                "CustomerID": "CC6",
                "CustomerName": "Four Before Comma",
                "PolicyType": "Motor",
                "Premium": "1234,567.00",
                "StartDate": "2026-01-01",
            },
            {
                "PolicyID": "PC7",
                "CustomerID": "CC7",
                "CustomerName": "Double Comma",
                "PolicyType": "Motor",
                "Premium": "1,,500.00",
                "StartDate": "2026-01-01",
            },
            {
                "PolicyID": "PC8",
                "CustomerID": "CC8",
                "CustomerName": "Leading Comma",
                "PolicyType": "Property",
                "Premium": ",500.00",
                "StartDate": "2026-01-01",
            },
            {
                "PolicyID": "PC9",
                "CustomerID": "CC9",
                "CustomerName": "Trailing Comma",
                "PolicyType": "Property",
                "Premium": "1,500,",
                "StartDate": "2026-01-01",
            },
        ]

        standardized = standardize(raw_records, ENGLAND_MAPPING["mapping"], ENGLAND_METADATA)
        valid, invalid, summary = validate(standardized, self.rules)

        self.assertEqual(len(valid), 3)
        self.assertEqual(len(invalid), 6)
        self.assertEqual(summary["total_records"], 9)
        self.assertEqual(
            [rec["premium_amount"] for rec in valid],
            [Decimal("1500.00"), Decimal("12345.67"), Decimal("1000000.00")],
        )
        self.assertTrue(all(rec["error_code"] == "INVALID_PREMIUM" for rec in invalid))

    def test_negative_and_zero_premiums_rejected(self):
        raw_records = [
            {
                "PolicyID": "P10",
                "CustomerID": "C10",
                "CustomerName": "Zero User",
                "PolicyType": "Property",
                "Premium": "0.00",
                "StartDate": "2026-01-01",
            },
            {
                "PolicyID": "P11",
                "CustomerID": "C11",
                "CustomerName": "Negative User",
                "PolicyType": "Motor",
                "Premium": "-£500.00",
                "StartDate": "2026-01-01",
            },
        ]

        standardized = standardize(raw_records, ENGLAND_MAPPING["mapping"], ENGLAND_METADATA)
        valid, invalid, _ = validate(standardized, self.rules)

        self.assertEqual(len(valid), 0)
        self.assertEqual(len(invalid), 2)
        self.assertTrue(all(rec["error_code"] == "PREMIUM_NOT_POSITIVE" for rec in invalid))

    def test_decimal_precision_not_rounded_away(self):
        raw_records = [
            {
                "PolicyID": "P20",
                "CustomerID": "C20",
                "CustomerName": "Small Premium",
                "PolicyType": "Motor",
                "Premium": "0.005",
                "StartDate": "2026-01-01",
            }
        ]

        standardized = standardize(raw_records, ENGLAND_MAPPING["mapping"], ENGLAND_METADATA)
        valid, invalid, _ = validate(standardized, self.rules)

        self.assertEqual(len(valid), 1)
        self.assertEqual(len(invalid), 0)
        self.assertEqual(valid[0]["premium_amount"], Decimal("0.005"))

    def test_invalid_dates_rejected(self):
        raw_records = [
            {
                "PolicyID": "P30",
                "CustomerID": "C30",
                "CustomerName": "Bad Calendar",
                "PolicyType": "Property",
                "Premium": "1000",
                "StartDate": "2026-02-30",
            },
            {
                "PolicyID": "P31",
                "CustomerID": "C31",
                "CustomerName": "US Format",
                "PolicyType": "Property",
                "Premium": "1000",
                "StartDate": "01/13/2026",
            },
            {
                "PolicyID": "P32",
                "CustomerID": "C32",
                "CustomerName": "Bad Text",
                "PolicyType": "Property",
                "Premium": "1000",
                "StartDate": "not-a-date",
            },
        ]

        standardized = standardize(raw_records, ENGLAND_MAPPING["mapping"], ENGLAND_METADATA)
        valid, invalid, _ = validate(standardized, self.rules)

        self.assertEqual(len(valid), 0)
        self.assertEqual(len(invalid), 3)
        self.assertTrue(all(rec["error_code"] == "INVALID_DATE" for rec in invalid))

    def test_regional_date_formats_standardized(self):
        england = standardize(
            [
                {
                    "PolicyID": "E1",
                    "CustomerID": "EC1",
                    "CustomerName": "Eng User",
                    "PolicyType": "Property",
                    "Premium": "1200",
                    "StartDate": "2026-04-09",
                }
            ],
            ENGLAND_MAPPING["mapping"],
            ENGLAND_METADATA,
        )
        scotland = standardize(
            [
                {
                    "Customer_Name": "Sco User",
                    "Policy_Number": "S1",
                    "Premium_Amount": "£1,200.00",
                    "Insurance_Type": "motor",
                    "Effective_Date": "09/04/2026",
                    "City": "Edinburgh",
                }
            ],
            SCOTLAND_MAPPING["mapping"],
            SCOTLAND_METADATA,
        )
        wales = standardize(
            [
                {
                    "PolicyNo": "W1",
                    "InsuredName": "Wal User",
                    "PolicyCategory": "PROPERTY",
                    "AnnualPremium": "1,200.00 GBP",
                    "CommencementDate": "09-04-2026",
                }
            ],
            WALES_MAPPING["mapping"],
            WALES_METADATA,
        )

        for dataset, expected_region, expected_city in (
            (england, "England", None),
            (scotland, "Scotland", "Edinburgh"),
            (wales, "Wales", None),
        ):
            valid, invalid, _ = validate(dataset, self.rules)
            self.assertEqual(len(valid), 1)
            self.assertEqual(len(invalid), 0)
            self.assertEqual(valid[0]["policy_start_date"], "2026-04-09")
            self.assertEqual(valid[0]["region"], expected_region)
            self.assertEqual(valid[0]["city"], expected_city)

    def test_invalid_policy_type_rejected(self):
        raw_records = [
            {
                "PolicyID": "P40",
                "CustomerID": "C40",
                "CustomerName": "Travel User",
                "PolicyType": "travel",
                "Premium": "500",
                "StartDate": "2026-01-01",
            }
        ]

        standardized = standardize(raw_records, ENGLAND_MAPPING["mapping"], ENGLAND_METADATA)
        valid, invalid, _ = validate(standardized, self.rules)

        self.assertEqual(len(valid), 0)
        self.assertEqual(len(invalid), 1)
        self.assertEqual(invalid[0]["error_code"], "INVALID_POLICY_TYPE")
        self.assertIn("Travel", invalid[0]["error_description"])

    def test_duplicate_policy_ids_detected(self):
        raw_records = [
            {
                "PolicyID": "P50",
                "CustomerID": "C50",
                "CustomerName": "First Holder",
                "PolicyType": "Property",
                "Premium": "1000",
                "StartDate": "2026-01-01",
            },
            {
                "PolicyID": "p50",
                "CustomerID": "C51",
                "CustomerName": "Duplicate Holder",
                "PolicyType": "Motor",
                "Premium": "1200",
                "StartDate": "2026-01-02",
            },
            {
                "PolicyID": "P52",
                "CustomerID": "C52",
                "CustomerName": "Unique Holder",
                "PolicyType": "Motor",
                "Premium": "900",
                "StartDate": "2026-01-03",
            },
        ]

        standardized = standardize(raw_records, ENGLAND_MAPPING["mapping"], ENGLAND_METADATA)
        valid, invalid, summary = validate(standardized, self.rules)

        self.assertEqual(len(valid), 2)
        self.assertEqual(len(invalid), 1)
        self.assertEqual(invalid[0]["policy_id"], "p50")
        self.assertEqual(invalid[0]["source_row_number"], 3)
        self.assertEqual(invalid[0]["error_code"], "DUPLICATE_POLICY_ID")
        self.assertIn("row 2", invalid[0]["error_description"])
        self.assertEqual(
            summary["total_records"], summary["valid_records"] + summary["invalid_records"]
        )

    def test_mapping_conflict_detected(self):
        conflicting_mapping = {
            "PolicyID": "policy_id",
            "PolicyNo": "policy_id",
            "CustomerName": "customer_name",
            "PolicyType": "policy_type",
            "Premium": "premium_amount",
            "StartDate": "policy_start_date",
        }
        raw_records = [
            {
                "PolicyID": "P60",
                "PolicyNo": "P61",
                "CustomerName": "Conflict User",
                "PolicyType": "Property",
                "Premium": "1000",
                "StartDate": "2026-01-01",
            },
            {
                "PolicyID": "P62",
                "PolicyNo": "P62",
                "CustomerName": "Consistent User",
                "PolicyType": "Property",
                "Premium": "1000",
                "StartDate": "2026-01-01",
            },
            {
                "PolicyID": "P63",
                "PolicyNo": "",
                "CustomerName": "Single Source User",
                "PolicyType": "Motor",
                "Premium": "800",
                "StartDate": "2026-01-01",
            },
        ]

        standardized = standardize(raw_records, conflicting_mapping, ENGLAND_METADATA)
        valid, invalid, _ = validate(standardized, self.rules)

        self.assertEqual(len(valid), 2)
        self.assertEqual(len(invalid), 1)
        self.assertEqual(invalid[0]["error_code"], "MAPPING_CONFLICT")
        self.assertEqual(invalid[0]["policy_id"], "P60")
        self.assertEqual(invalid[0]["original_record"]["PolicyNo"], "P61")

    def test_multiple_validation_errors_preserved(self):
        raw_records = [
            {
                "PolicyID": "P70",
                "CustomerID": "C70",
                "CustomerName": "",
                "PolicyType": "Life",
                "Premium": "-100",
                "StartDate": "31/31/2026",
            }
        ]

        standardized = standardize(raw_records, ENGLAND_MAPPING["mapping"], ENGLAND_METADATA)
        valid, invalid, _ = validate(standardized, self.rules)

        self.assertEqual(len(valid), 0)
        self.assertEqual(len(invalid), 1)
        error_codes = [e["error_code"] for e in invalid[0]["errors"]]
        self.assertIn("MISSING_MANDATORY_FIELD", error_codes)
        self.assertIn("INVALID_POLICY_TYPE", error_codes)
        self.assertIn("PREMIUM_NOT_POSITIVE", error_codes)
        self.assertIn("INVALID_DATE", error_codes)
        self.assertEqual(len(error_codes), 4)

    def test_empty_batch_preserves_metadata(self):
        standardized = standardize([], ENGLAND_MAPPING["mapping"], ENGLAND_METADATA)
        valid, invalid, summary = validate(
            standardized, self.rules, source_metadata=ENGLAND_METADATA
        )

        self.assertEqual(valid, [])
        self.assertEqual(invalid, [])
        self.assertEqual(
            summary,
            {
                "batch_id": "batch_001",
                "region": "England",
                "source_file": "england.csv",
                "total_records": 0,
                "valid_records": 0,
                "invalid_records": 0,
            },
        )

    def test_direct_validator_text_and_date_type_checks(self):
        bad_records = [
            {
                "policy_id": 12345,
                "customer_id": None,
                "customer_name": "Valid Name",
                "policy_type": "Property",
                "premium_amount": Decimal("100.00"),
                "policy_start_date": "2026-1-5",
                "city": None,
                "region": "England",
                "batch_id": "batch_001",
                "source_file": "england.csv",
                "source_row_number": 2,
            }
        ]

        valid, invalid, _ = validate(bad_records, self.rules)
        self.assertEqual(len(valid), 0)
        self.assertEqual(len(invalid), 1)
        codes = [e["error_code"] for e in invalid[0]["errors"]]
        self.assertEqual(codes, ["INVALID_DATA_TYPE", "INVALID_DATE"])

    def test_reconciliation_on_mixed_batch(self):
        raw_records = [
            {
                "PolicyID": "P80",
                "CustomerID": "C80",
                "CustomerName": "Valid One",
                "PolicyType": "Property",
                "Premium": "1500.00",
                "StartDate": "2026-01-01",
            },
            {
                "PolicyID": "P81",
                "CustomerID": "C81",
                "CustomerName": "Invalid One",
                "PolicyType": "Motor",
                "Premium": "0",
                "StartDate": "2026-01-01",
            },
            {
                "PolicyID": "P80",
                "CustomerID": "C82",
                "CustomerName": "Duplicate One",
                "PolicyType": "Motor",
                "Premium": "750",
                "StartDate": "2026-01-01",
            },
        ]

        standardized = standardize(raw_records, ENGLAND_MAPPING["mapping"], ENGLAND_METADATA)
        valid, invalid, summary = validate(standardized, self.rules)

        self.assertEqual(summary["total_records"], len(raw_records))
        self.assertEqual(summary["valid_records"], len(valid))
        self.assertEqual(summary["invalid_records"], len(invalid))
        self.assertEqual(
            summary["total_records"], summary["valid_records"] + summary["invalid_records"]
        )

    def test_local_regional_datasets_if_available(self):
        repo_root = Path(__file__).resolve().parent.parent
        dataset_specs = [
            (
                repo_root / "data" / "bronze" / "england" / "england.csv",
                ENGLAND_MAPPING["mapping"],
                ENGLAND_METADATA,
            ),
            (
                repo_root / "data" / "bronze" / "scotland" / "scotland.csv",
                SCOTLAND_MAPPING["mapping"],
                SCOTLAND_METADATA,
            ),
            (
                repo_root / "data" / "bronze" / "wales" / "wales.csv",
                WALES_MAPPING["mapping"],
                WALES_METADATA,
            ),
        ]

        missing_files = [str(path.relative_to(repo_root)) for path, _, _ in dataset_specs if not path.exists()]
        if missing_files:
            self.skipTest(
                f"Regional CSV datasets not found: {', '.join(missing_files)}"
            )

        for file_path, mapping, metadata in dataset_specs:
            with open(file_path, "r", encoding="utf-8-sig", newline="") as file:
                raw_records = list(csv.DictReader(file))
            standardized = standardize(raw_records, mapping, metadata)
            valid, invalid, summary = validate(
                standardized, self.rules, source_metadata=metadata
            )
            self.assertEqual(summary["total_records"], len(raw_records))
            self.assertEqual(summary["valid_records"], len(valid))
            self.assertEqual(summary["invalid_records"], len(invalid))
            self.assertEqual(
                summary["total_records"], summary["valid_records"] + summary["invalid_records"]
            )


if __name__ == "__main__":
    unittest.main()
