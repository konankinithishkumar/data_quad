import unittest

from pathlib import Path
from tempfile import TemporaryDirectory

from src.schema_mapper import (
    detect_headers,
    load_metadata,
    map_schema,
    normalize_header
)


class MappingTests(unittest.TestCase):

    def setUp(self):

        self.metadata = load_metadata()

        self.england = [
            "PolicyID", "CustomerID", "CustomerName",
            "PolicyType", "Premium", "StartDate"
        ]

        self.scotland = [
            "Customer_Name", "Policy_Number",
            "Premium_Amount", "Insurance_Type",
            "Effective_Date", "City"
        ]

        self.wales = [
            "PolicyNo", "InsuredName", "PolicyCategory",
            "AnnualPremium", "CommencementDate"
        ]


    def test_regional_schemas(self):

        datasets = [
            (self.england, ["city"]),
            (self.scotland, ["customer_id"]),
            (self.wales, ["customer_id", "city"])
        ]

        for headers, optional_missing in datasets:

            with self.subTest(headers=headers):

                result = map_schema(headers, self.metadata)

                self.assertEqual(
                    len(result["mapping"]), len(headers)
                )

                self.assertEqual(
                    result["missing_required_fields"], []
                )

                self.assertEqual(
                    result["missing_optional_fields"],
                    optional_missing
                )

                self.assertEqual(
                    result["unmapped_columns"], []
                )

                self.assertEqual(
                    result["conflicts"], []
                )

                self.assertTrue(
                    all(
                        c["score"] == 1
                        for c in result["confidence"].values()
                    )
                )


    def test_normalization(self):

        self.assertEqual(
            normalize_header(" Policy_Number "),
            "policynumber"
        )


    def test_reordered(self):

        original = map_schema(
            self.england, self.metadata
        )

        reordered = map_schema(
            self.england[::-1], self.metadata
        )

        self.assertEqual(
            original["mapping"],
            reordered["mapping"]
        )


    def test_typo(self):

        result = map_schema(
            ["Premum_Amount"], self.metadata
        )

        self.assertEqual(
            result["mapping"],
            {"Premum_Amount": "premium_amount"}
        )

        self.assertEqual(
            result["confidence"]["Premum_Amount"]["method"],
            "fuzzy"
        )


    def test_unknown(self):

        result = map_schema(
            ["AgentCommission"], self.metadata
        )

        self.assertEqual(
            result["unmapped_columns"],
            ["AgentCommission"]
        )


    def test_missing(self):

        result = map_schema(
            ["PolicyID"], self.metadata
        )

        self.assertIn(
            "premium_amount",
            result["missing_required_fields"]
        )

        self.assertNotIn(
            "region",
            result["missing_required_fields"]
        )


    def test_exact_collision(self):

        result = map_schema(
            ["PolicyID", "PolicyNo"],
            self.metadata
        )

        self.assertEqual(result["mapping"], {})

        self.assertEqual(
            result["conflicts"][0]["type"],
            "target_collision"
        )


    def test_exact_beats_fuzzy(self):

        result = map_schema(
            ["Premum_Amount", "Premium"],
            self.metadata
        )

        self.assertEqual(
            result["mapping"],
            {"Premium": "premium_amount"}
        )

        self.assertEqual(
            len(result["conflicts"]), 1
        )


    def test_repeated_header(self):

        result = map_schema(
            ["PolicyID", "PolicyID"],
            self.metadata
        )

        self.assertEqual(result["mapping"], {})

        self.assertEqual(
            result["conflicts"][0]["type"],
            "duplicate_header"
        )


    def test_header_detection(self):

        with TemporaryDirectory() as folder:

            path = Path(folder) / "policy.csv"

            path.write_text(
                "PolicyID,Premium\nP1,100\n",
                encoding="utf-8-sig"
            )

            self.assertEqual(
                detect_headers(path),
                ["PolicyID", "Premium"]
            )


    def test_metadata_extension(self):

        self.metadata["aliases"]["policy_id"].append(
            "PolicyReference"
        )

        result = map_schema(
            ["PolicyReference"], self.metadata
        )

        self.assertEqual(
            result["mapping"],
            {"PolicyReference": "policy_id"}
        )


    def test_ambiguous_metadata(self):

        self.metadata["aliases"]["customer_id"].append(
            "PolicyID"
        )

        with self.assertRaises(ValueError):

            map_schema(
                ["PolicyID"], self.metadata
            )


if __name__ == "__main__":

    unittest.main()