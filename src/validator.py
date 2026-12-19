"""Validation module for PolicyFlow Silver layer.

Validates standardized policy records against configurable JSON rules,
segregates valid and invalid records, detects duplicates and mapping conflicts,
and returns batch processing statistics.
"""

from datetime import datetime
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path

# Default location of metadata/rules.json relative to the repository root.
DEFAULT_RULES_PATH = Path(__file__).resolve().parent.parent / "metadata" / "rules.json"

# Exact output schema for valid Silver layer records.
VALID_OUTPUT_FIELDS = (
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
)

TEXT_FIELDS = ("policy_id", "customer_id", "customer_name", "policy_type", "city")


def load_rules(rules_path=DEFAULT_RULES_PATH):
    """Load validation rules from a JSON configuration file."""
    with open(rules_path, "r", encoding="utf-8") as file:
        return json.load(file)


def _add_error(errors, error_code, error_description):
    """Append a structured error entry to a record's error list."""
    errors.append(
        {
            "error_code": error_code,
            "error_description": error_description,
        }
    )


def _validate_premium(value, premium_rules, errors):
    """Validate that premium_amount is numeric, finite, and greater than zero."""
    must_be_numeric = premium_rules.get("must_be_numeric", True)
    must_be_finite = premium_rules.get("must_be_finite", True)
    must_be_greater_than_zero = premium_rules.get("must_be_greater_than_zero", True)
    min_value = Decimal(str(premium_rules.get("min_value", 0)))

    if isinstance(value, bool):
        _add_error(
            errors,
            "INVALID_DATA_TYPE",
            f"Invalid premium_amount type 'bool': '{value}' is not a numeric value.",
        )
        return

    if must_be_numeric and not isinstance(value, (Decimal, int, float)):
        _add_error(
            errors,
            "INVALID_PREMIUM",
            f"Invalid premium_amount '{value}': must be a numeric amount.",
        )
        return

    try:
        amount = value if isinstance(value, Decimal) else Decimal(str(value))
    except InvalidOperation:
        _add_error(
            errors,
            "INVALID_PREMIUM",
            f"Invalid premium_amount '{value}': could not convert to Decimal.",
        )
        return

    if must_be_finite and not amount.is_finite():
        _add_error(
            errors,
            "INVALID_PREMIUM",
            f"Invalid premium_amount '{value}': value must be finite.",
        )
        return

    if must_be_greater_than_zero and amount <= min_value:
        _add_error(
            errors,
            "PREMIUM_NOT_POSITIVE",
            f"Invalid premium_amount '{amount}': must be greater than {min_value}.",
        )
    elif not must_be_greater_than_zero and amount < min_value:
        _add_error(
            errors,
            "PREMIUM_BELOW_MINIMUM",
            f"Invalid premium_amount '{amount}': must be at least {min_value}.",
        )


def _validate_date(value, standard_date_format, errors):
    """Validate that policy_start_date is a real date in the standard format."""
    if not isinstance(value, str):
        _add_error(
            errors,
            "INVALID_DATA_TYPE",
            f"Invalid policy_start_date type '{type(value).__name__}': expected a date string.",
        )
        return

    try:
        parsed_date = datetime.strptime(value, standard_date_format)
    except ValueError:
        _add_error(
            errors,
            "INVALID_DATE",
            f"Invalid policy_start_date '{value}': must be a valid date in YYYY-MM-DD format.",
        )
        return

    # Ensure strict zero-padded format (for example reject '2026-1-5').
    if parsed_date.strftime(standard_date_format) != value:
        _add_error(
            errors,
            "INVALID_DATE",
            f"Invalid policy_start_date '{value}': must match standard format YYYY-MM-DD.",
        )


def _build_valid_record(record):
    """Create a clean valid record containing only agreed output fields."""
    return {field: record.get(field) for field in VALID_OUTPUT_FIELDS}


def _build_invalid_record(record, original_record, errors):
    """Create a quarantine-ready invalid record with all rejection reasons."""
    error_codes = [error["error_code"] for error in errors]
    error_descriptions = [error["error_description"] for error in errors]

    return {
        "original_record": original_record,
        "policy_id": record.get("policy_id"),
        "region": record.get("region"),
        "batch_id": record.get("batch_id"),
        "source_file": record.get("source_file"),
        "source_row_number": record.get("source_row_number"),
        "error_code": ", ".join(error_codes),
        "error_description": "; ".join(error_descriptions),
        "errors": errors,
    }


def _extract_batch_metadata(standardized_records, source_metadata):
    """Get batch metadata from the first record, falling back to source_metadata."""
    fallback = source_metadata or {}
    first_record = standardized_records[0] if standardized_records else {}

    return {
        "batch_id": first_record.get("batch_id")
        if first_record.get("batch_id") is not None
        else fallback.get("batch_id"),
        "region": first_record.get("region")
        if first_record.get("region") is not None
        else fallback.get("region"),
        "source_file": first_record.get("source_file")
        if first_record.get("source_file") is not None
        else fallback.get("source_file"),
    }


def validate(standardized_records, rules, source_metadata=None):
    """Validate standardized policy records and segregate valid from invalid.

    Args:
        standardized_records: List of record dicts produced by standardize().
        rules: Dict of validation rules loaded from metadata/rules.json.
        source_metadata: Optional dict with 'batch_id', 'region', 'source_file'
            used to preserve batch metadata in the summary for empty batches.

    Returns:
        Tuple of (valid_records, invalid_records, summary).
    """
    mandatory_fields = rules.get("mandatory_fields", [])
    optional_fields = rules.get("optional_fields", [])
    allowed_policy_types = rules.get("allowed_policy_types", [])
    standard_date_format = rules.get("standard_date_format", "%Y-%m-%d")
    premium_rules = rules.get("premium_rules", {})
    check_duplicates = rules.get("check_duplicate_policy_ids", True)
    check_mapping_conflicts = rules.get("check_mapping_conflicts", True)

    valid_records = []
    invalid_records = []
    seen_policy_ids = {}

    for record in standardized_records:
        errors = []
        fields_with_parse_errors = set()

        # Preserve exact raw values if provided by standardizer.py.
        if "_original_record" in record:
            original_record = dict(record["_original_record"])
        else:
            original_record = {
                key: value for key, value in record.items() if not key.startswith("_")
            }

        # 1. Record any conflicting mapped attributes detected during standardization.
        if check_mapping_conflicts:
            for conflict in record.get("_mapping_conflicts", []):
                _add_error(
                    errors,
                    conflict.get("error_code", "MAPPING_CONFLICT"),
                    conflict.get("error_description", "Conflicting mapped attribute detected."),
                )

        # 2. Carry forward parsing/type errors detected during standardization.
        for std_error in record.get("_standardization_errors", []):
            field_name = std_error.get("field")
            if field_name:
                fields_with_parse_errors.add(field_name)
            _add_error(
                errors,
                std_error.get("error_code", "STANDARDIZATION_ERROR"),
                std_error.get("error_description", "Failed to standardize field value."),
            )

        # 3. Mandatory field checks (skip fields that already failed parsing).
        for field in mandatory_fields:
            if field in fields_with_parse_errors:
                continue
            value = record.get(field)
            if value is None or (isinstance(value, str) and value.strip() == ""):
                _add_error(
                    errors,
                    "MISSING_MANDATORY_FIELD",
                    f"Missing mandatory field '{field}'.",
                )

        # 4. Data type checks for text fields (mandatory and optional).
        checked_text_fields = list(dict.fromkeys((*TEXT_FIELDS, *optional_fields)))
        for field in checked_text_fields:
            if field in ("premium_amount", "policy_start_date") or field in fields_with_parse_errors:
                continue
            value = record.get(field)
            if value is not None and not isinstance(value, str):
                _add_error(
                    errors,
                    "INVALID_DATA_TYPE",
                    f"Invalid {field} type '{type(value).__name__}': expected text string.",
                )

        # 5. Business rule: premium must be numeric, finite, and greater than zero.
        if "premium_amount" not in fields_with_parse_errors:
            premium_value = record.get("premium_amount")
            if premium_value is not None:
                _validate_premium(premium_value, premium_rules, errors)

        # 6. Business rule: policy start date must be a valid YYYY-MM-DD date.
        if "policy_start_date" not in fields_with_parse_errors:
            date_value = record.get("policy_start_date")
            if date_value is not None:
                _validate_date(date_value, standard_date_format, errors)

        # 7. Business rule: policy type must belong to approved categories.
        policy_type = record.get("policy_type")
        if (
            policy_type is not None
            and isinstance(policy_type, str)
            and allowed_policy_types
            and policy_type not in allowed_policy_types
        ):
            allowed_list = ", ".join(allowed_policy_types)
            _add_error(
                errors,
                "INVALID_POLICY_TYPE",
                f"Invalid policy_type '{policy_type}': must be one of [{allowed_list}].",
            )

        # 8. Duplicate policy ID check within the current batch (first occurrence kept).
        policy_id = record.get("policy_id")
        if check_duplicates and isinstance(policy_id, str) and policy_id.strip() != "":
            normalized_id = policy_id.strip().upper()
            row_number = record.get("source_row_number")
            if normalized_id in seen_policy_ids:
                first_row = seen_policy_ids[normalized_id]
                _add_error(
                    errors,
                    "DUPLICATE_POLICY_ID",
                    f"Duplicate policy_id '{policy_id}' found in batch (first seen at row {first_row}).",
                )
            else:
                seen_policy_ids[normalized_id] = row_number

        # Segregate every record into either valid or invalid (never drop records).
        if errors:
            invalid_records.append(_build_invalid_record(record, original_record, errors))
        else:
            valid_records.append(_build_valid_record(record))

    batch_metadata = _extract_batch_metadata(standardized_records, source_metadata)
    summary = {
        "batch_id": batch_metadata["batch_id"],
        "region": batch_metadata["region"],
        "source_file": batch_metadata["source_file"],
        "total_records": len(standardized_records),
        "valid_records": len(valid_records),
        "invalid_records": len(invalid_records),
    }

    return valid_records, invalid_records, summary
