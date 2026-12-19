import csv
import json
import re

from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path


FUZZY_THRESHOLD = 0.85
AMBIGUITY_MARGIN = 0.08


# 1. Load metadata files

def load_metadata(metadata_dir=None):

    root = (
        Path(metadata_dir)
        if metadata_dir
        else Path(__file__).resolve().parents[1] / "metadata"
    )

    with (root / "schema.json").open(encoding="utf-8") as f:
        schema = json.load(f)

    with (root / "aliases.json").open(encoding="utf-8") as f:
        aliases = json.load(f)

    return {
        "schema": schema,
        "aliases": aliases
    }


# 2. Detect CSV headers

def detect_headers(csv_path):

    with open(csv_path, encoding="utf-8-sig", newline="") as f:
        headers = next(csv.reader(f), [])

    if not headers:
        raise ValueError("CSV is empty or has no header")

    return headers


# 3. Normalize column names

def normalize_header(name):

    return re.sub(r"[^a-z0-9]", "", name.casefold())


# 4. Intelligent schema mapping

def map_schema(headers, metadata):

    fields = metadata["schema"]["fields"]
    aliases = metadata["aliases"]

    source_fields = {
        name: spec
        for name, spec in fields.items()
        if not spec.get("derived", False)
    }

    if set(aliases) - set(source_fields):
        raise ValueError("Unknown or derived field in alias registry")

    alias_index = defaultdict(set)

    for field in source_fields:

        for alias in [field, *aliases.get(field, [])]:

            key = normalize_header(alias)

            if not key:
                raise ValueError("Empty normalized alias")

            alias_index[key].add(field)

    for key, targets in alias_index.items():

        if len(targets) > 1:

            raise ValueError(
                f"Ambiguous metadata alias: {key} -> {sorted(targets)}"
            )

    mapping = {}
    confidence = {}
    conflicts = []
    candidates = defaultdict(list)

    counts = Counter(headers)

    for header in dict.fromkeys(headers):

        normalized = normalize_header(header)

        # Detect duplicate headers

        if counts[header] > 1:

            conflicts.append({
                "type": "duplicate_header",
                "headers": [header]
            })

            continue

        # Detect blank headers

        if not normalized:

            conflicts.append({
                "type": "blank_header",
                "headers": [header]
            })

            continue

        # 5. Exact alias matching

        if normalized in alias_index:

            target = next(iter(alias_index[normalized]))

            candidates[target].append(
                (header, "exact", 1.0)
            )

            continue

        # 6. Fuzzy matching

        if len(normalized) < 5:
            continue

        scores = {}

        for alias, targets in alias_index.items():

            target = next(iter(targets))

            score = SequenceMatcher(
                None,
                normalized,
                alias
            ).ratio()

            scores[target] = max(
                scores.get(target, 0.0),
                score
            )

        ranked = sorted(
            scores.items(),
            key=lambda item: (-item[1], item[0])
        )

        if not ranked or ranked[0][1] < FUZZY_THRESHOLD:
            continue

        target, score = ranked[0]

        # Detect ambiguous fuzzy matches

        if (
            len(ranked) > 1
            and score - ranked[1][1] < AMBIGUITY_MARGIN
        ):

            conflicts.append({
                "type": "ambiguous_fuzzy_match",
                "headers": [header],
                "candidates": [
                    target,
                    ranked[1][0]
                ]
            })

            continue

        candidates[target].append(
            (header, "fuzzy", score)
        )

    # 7. Resolve mapping conflicts

    for target, matches in candidates.items():

        exact = [
            match
            for match in matches
            if match[1] == "exact"
        ]

        if len(matches) == 1:

            chosen = matches[0]

        elif len(exact) == 1:

            chosen = exact[0]

            conflicts.append({
                "type": "target_collision",
                "target": target,
                "headers": [
                    match[0] for match in matches
                ],
                "selected": chosen[0]
            })

        else:

            conflicts.append({
                "type": "target_collision",
                "target": target,
                "headers": [
                    match[0] for match in matches
                ]
            })

            continue

        header, method, score = chosen

        mapping[header] = target

        # 8. Generate mapping confidence

        confidence[header] = {
            "canonical_field": target,
            "method": method,
            "score": round(score, 3)
        }

    # 9. Detect missing fields

    mapped_fields = set(mapping.values())

    missing_required = [
        name
        for name, spec in source_fields.items()
        if spec["required"]
        and name not in mapped_fields
    ]

    missing_optional = [
        name
        for name, spec in source_fields.items()
        if not spec["required"]
        and name not in mapped_fields
    ]

    # 10. Return mapping results

    return {
        "mapping": mapping,

        "unmapped_columns": [
            header
            for header in dict.fromkeys(headers)
            if header not in mapping
        ],

        "conflicts": conflicts,

        "missing_required_fields": missing_required,

        "missing_optional_fields": missing_optional,

        "confidence": confidence
    }


# 11. Independent local execution

if __name__ == "__main__":

    import argparse

    parser = argparse.ArgumentParser(
        description="PolicyFlow Schema Mapping Engine"
    )

    parser.add_argument("csv_path")

    args = parser.parse_args()

    headers = detect_headers(args.csv_path)

    metadata = load_metadata()

    result = map_schema(headers, metadata)

    print(json.dumps(result, indent=2))