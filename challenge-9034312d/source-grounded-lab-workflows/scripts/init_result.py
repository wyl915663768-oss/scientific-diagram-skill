#!/usr/bin/env python3
"""Initialize a non-overwriting result.json from common case output contracts."""

import argparse
import copy
import json
from pathlib import Path
import sys


def contract_fields(case):
    contract = case.get("output_contract", {})
    fields = []
    schemas = {}
    if isinstance(contract, list):
        for item in contract:
            if isinstance(item, str):
                fields.append(item)
            elif isinstance(item, dict) and isinstance(item.get("name"), str):
                fields.append(item["name"])
                schemas[item["name"]] = item
    elif isinstance(contract, dict):
        properties = contract.get("properties")
        if isinstance(properties, dict):
            fields.extend(properties)
            schemas.update(properties)
        if isinstance(contract.get("required"), list):
            fields.extend(item for item in contract["required"] if isinstance(item, str))
        raw_fields = contract.get("fields")
        if isinstance(raw_fields, dict):
            fields.extend(raw_fields)
            schemas.update(raw_fields)
        elif isinstance(raw_fields, list):
            for item in raw_fields:
                if isinstance(item, str):
                    fields.append(item)
                elif isinstance(item, dict) and isinstance(item.get("name"), str):
                    fields.append(item["name"])
                    schemas[item["name"]] = item
        if not properties and raw_fields is None:
            reserved = {"title", "description", "type", "required", "additionalProperties", "$schema"}
            candidates = [key for key in contract if key not in reserved]
            fields.extend(candidates)
            schemas.update({key: value for key, value in contract.items() if key in candidates})
    return list(dict.fromkeys(fields)), schemas


def initial_value(schema):
    if not isinstance(schema, dict):
        return None
    if "default" in schema:
        return copy.deepcopy(schema["default"])
    schema_type = schema.get("type")
    types = schema_type if isinstance(schema_type, list) else [schema_type]
    if "object" in types or isinstance(schema.get("properties"), dict):
        value = {}
        for key, child in schema.get("properties", {}).items():
            value[key] = initial_value(child)
        for key in schema.get("required", []):
            if isinstance(key, str) and key not in value:
                value[key] = None
        return value
    if "array" in types:
        return []
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    try:
        case = json.loads(Path(args.case).read_text(encoding="utf-8"))
        if not isinstance(case, dict):
            raise ValueError("case JSON must be an object")
        case_id = case.get("case_id", case.get("id"))
        if not isinstance(case_id, str) or not case_id:
            raise ValueError("case JSON lacks a nonempty case_id or id")
        output = Path(args.output)
        if output.exists():
            raise ValueError(f"refusing to overwrite existing result: {output}")
        result = {
            "case_id": case_id,
            "status": "in_progress",
            "summary": "Initialized; source review and figure generation have not yet completed.",
            "artifacts": {},
            "sources": [],
            "evidence": [],
            "data_mappings": [],
            "change_records": [],
            "checks": {"scientific": {"status": "pending"}, "visual": {"status": "pending"}, "structural": {"status": "pending"}},
            "uncertainty": []
        }
        fields, schemas = contract_fields(case)
        if "own16rubric" in case and "own16rubric" not in result:
            result["own16rubric"] = copy.deepcopy(case["own16rubric"])
        common_fields = set(result)
        added_fields = [field for field in fields if field not in common_fields]
        for field in added_fields:
            result[field] = initial_value(schemas.get(field))
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf-8") as handle:
            json.dump(result, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        print(json.dumps({"status": "initialized", "output": str(output), "contract_fields_added": added_fields}))
        return 0
    except (OSError, ValueError, json.JSONDecodeError, UnicodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
