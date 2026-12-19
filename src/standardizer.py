"""Standardization module for PolicyFlow Silver layer.

Transforms raw regional policy records into one consistent schema using
column mappings supplied by Member 2 and batch source metadata.
"""

from datetime import datetime
from decimal import Decimal, InvalidOperation
import re

# Supported input date formats for England, Scotland, and Wales datasets.
DEFAULT_DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y")
STANDARD_DATE_FORMAT = "%Y-%m-%d"

# Matches valid thousands-separator grouping such as 1,500 or -12,345.67.
VALID_COMMA_NUMBER_PATTERN = re.compile(r"^[+-]?\d{1,3}(,\d{3})+(\.\d+)?$")

# Optional business fields default to None when missing.
OPTIONAL_FIELDS = ("customer_id", "city")


def clean_whitespace(value):
    """Trim leading/trailing spaces and collapse repeated internal spaces.

    Returns None for None or blank strings. Non-string values are returned
    unchanged so the validator can detect unexpected data types.
    """
    if value is None:
        return None
    if not isinstance(value, str):
        return value
    cleaned = " ".join(value.split())
    return cleaned if cleaned else None


def normalize_policy_type(value):
    """Normalize policy type capitalization (for example 'motor' -> 'Motor')."""
    cleaned = clean_whitespace(value)
    if cleaned is None or not isinstance(cleaned, str):
        return cleaned
    return cleaned.title()


def parse_date(value, supported_formats=DEFAULT_DATE_FORMATS):
    """Convert supported date strings into YYYY-MM-DD format.

    Returns a tuple of (standardized_date, error_dict_or_none).
    """
    cleaned = clean_whitespace(value)
    if cleaned is None:
        return None, None

    if not isinstance(cleaned, str):
        return None, {
            "field": "policy_start_date",
            "error_code": "INVALID_DATA_TYPE",
            "error_description": (
                f"Invalid policy_start_date type '{type(value).__name__}': expected a date string."
            ),
        }

    for date_format in supported_formats:
        try:
            parsed_date = datetime.strptime(cleaned, date_format)
            return parsed_date.strftime(STANDARD_DATE_FORMAT), None
        except ValueError:
            continue

    return None, {
        "field": "policy_start_date",
        "error_code": "INVALID_DATE",
        "error_description": (
            f"Invalid policy_start_date '{cleaned}': must be a valid date in "
            "YYYY-MM-DD, DD/MM/YYYY, or DD-MM-YYYY format."
        ),
    }


def parse_premium(value):
    """Convert a raw premium value into a Decimal for monetary precision.

    Handles GBP currency symbols ('£', 'GBP') and thousands separators (',').
    Returns a tuple of (decimal_amount, error_dict_or_none).
    """
    if value is None:
        return None, None

    # bool is a subclass of int in Python, so reject it explicitly.
    if isinstance(value, bool):
        return None, {
            "field": "premium_amount",
            "error_code": "INVALID_DATA_TYPE",
            "error_description": (
                f"Invalid premium_amount type 'bool': '{value}' is not a numeric value."
            ),
        }

    if isinstance(value, (int, float, Decimal)):
        try:
            amount = value if isinstance(value, Decimal) else Decimal(str(value))
        except InvalidOperation:
            return None, {
                "field": "premium_amount",
                "error_code": "INVALID_PREMIUM",
                "error_description": f"Invalid premium_amount '{value}': could not convert to Decimal.",
            }
    elif isinstance(value, str):
        raw_text = value.strip()
        if raw_text == "":
            return None, None

        # Strip GBP currency symbols while checking thousands-separator grouping.
        cleaned = raw_text.replace("£", "").strip()
        if cleaned.upper().startswith("GBP"):
            cleaned = cleaned[3:].strip()
        elif cleaned.upper().endswith("GBP"):
            cleaned = cleaned[:-3].strip()

        if "," in cleaned:
            if not VALID_COMMA_NUMBER_PATTERN.match(cleaned):
                return None, {
                    "field": "premium_amount",
                    "error_code": "INVALID_PREMIUM",
                    "error_description": (
                        f"Invalid premium_amount '{raw_text}': malformed thousands separator."
                    ),
                }
            cleaned = cleaned.replace(",", "")

        if cleaned == "" or "_" in cleaned:
            return None, {
                "field": "premium_amount",
                "error_code": "INVALID_PREMIUM",
                "error_description": (
                    f"Invalid premium_amount '{raw_text}': must be a numeric amount."
                ),
            }

        try:
            amount = Decimal(cleaned)
        except InvalidOperation:
            return None, {
                "field": "premium_amount",
                "error_code": "INVALID_PREMIUM",
                "error_description": (
                    f"Invalid premium_amount '{raw_text}': must be a numeric amount."
                ),
            }
    else:
        return None, {
            "field": "premium_amount",
            "error_code": "INVALID_DATA_TYPE",
            "error_description": (
                f"Invalid premium_amount type '{type(value).__name__}': must be a numeric value."
            ),
        }

    if not amount.is_finite():
        return None, {
            "field": "premium_amount",
            "error_code": "INVALID_PREMIUM",
            "error_description": f"Invalid premium_amount '{value}': value must be finite.",
        }

    # Format whole amounts and 1-decimal amounts to 2 decimal places without
    # silently rounding values that already carry finer precision (e.g. 0.005).
    exponent = amount.as_tuple().exponent
    if isinstance(exponent, int) and exponent > -2:
        amount = amount.quantize(Decimal("0.01"))

    return amount, None


def _group_source_columns(column_mapping):
    """Group source column names by their mapped canonical target field."""
    target_to_sources = {}
    for source_col, target_field in column_mapping.items():
        if target_field not in target_to_sources:
            target_to_sources[target_field] = []
        target_to_sources[target_field].append(source_col)
    return target_to_sources


def _extract_mapped_values(raw_record, target_to_sources):
    """Extract canonical values from one raw record and detect mapping conflicts.

    A mapping conflict is recorded when two or more source columns map to the
    same canonical field and carry different non-empty values in the record.
    """
    mapped = {}
    conflicts = []

    for target_field, source_cols in target_to_sources.items():
        present_values = {}
        for source_col in source_cols:
            if source_col in raw_record:
                raw_value = raw_record[source_col]
                if raw_value is not None and not (
                    isinstance(raw_value, str) and raw_value.strip() == ""
                ):
                    present_values[source_col] = raw_value

        if not present_values:
            mapped[target_field] = None
            continue

        # Compare non-empty values after whitespace normalization.
        distinct_values = []
        for raw_value in present_values.values():
            comparable = clean_whitespace(raw_value)
            if comparable not in distinct_values:
                distinct_values.append(comparable)

        if len(distinct_values) > 1:
            conflicts.append(
                {
                    "field": target_field,
                    "error_code": "MAPPING_CONFLICT",
                    "error_description": (
                        f"Conflicting mapped values for '{target_field}': {present_values}."
                    ),
                }
            )

        # Keep the first non-empty value for traceability (e.g. policy_id on invalid records).
        first_value = next(iter(present_values.values()))
        mapped[target_field] = first_value

    return mapped, conflicts


def standardize(raw_records, column_mapping, source_metadata):
    """Standardize raw regional policy records into the canonical Silver schema.

    Args:
        raw_records: Iterable of raw record dictionaries (e.g. from csv.DictReader).
        column_mapping: Dict mapping source column names to canonical field names.
        source_metadata: Dict containing 'batch_id', 'region', and 'source_file'.

    Returns:
        List of standardized record dictionaries. Each record preserves its
        original raw values, mapping conflicts, and parsing errors in
        underscore-prefixed helper keys for validator.py.
    """
    metadata = source_metadata or {}
    batch_id = clean_whitespace(metadata.get("batch_id"))
    region = clean_whitespace(metadata.get("region"))
    source_file = clean_whitespace(metadata.get("source_file"))

    target_to_sources = _group_source_columns(column_mapping or {})
    standardized_records = []

    # Start at row 2 because row 1 in a CSV file is the header row.
    for row_number, raw_record in enumerate(raw_records, start=2):
        original_record = dict(raw_record)
        mapped, mapping_conflicts = _extract_mapped_values(raw_record, target_to_sources)
        standardization_errors = []

        # Standardize text fields.
        policy_id = clean_whitespace(mapped.get("policy_id"))
        customer_id = clean_whitespace(mapped.get("customer_id"))
        customer_name = clean_whitespace(mapped.get("customer_name"))
        policy_type = normalize_policy_type(mapped.get("policy_type"))
        city = clean_whitespace(mapped.get("city"))

        # Standardize premium amount using Decimal for monetary precision.
        premium_amount, premium_error = parse_premium(mapped.get("premium_amount"))
        if premium_error is not None:
            standardization_errors.append(premium_error)

        # Standardize start date into YYYY-MM-DD.
        policy_start_date, date_error = parse_date(mapped.get("policy_start_date"))
        if date_error is not None:
            standardization_errors.append(date_error)

        standardized_record = {
            "policy_id": policy_id,
            "customer_id": customer_id,
            "customer_name": customer_name,
            "policy_type": policy_type,
            "premium_amount": premium_amount,
            "policy_start_date": policy_start_date,
            "city": city,
            "region": region,
            "batch_id": batch_id,
            "source_file": source_file,
            "source_row_number": row_number,
            # Internal helper keys consumed by validator.py and removed from valid records.
            "_original_record": original_record,
            "_mapping_conflicts": mapping_conflicts,
            "_standardization_errors": standardization_errors,
        }

        # Ensure optional fields explicitly exist with None when absent.
        for field in OPTIONAL_FIELDS:
            if standardized_record.get(field) is None:
                standardized_record[field] = None

        standardized_records.append(standardized_record)

    return standardized_records
