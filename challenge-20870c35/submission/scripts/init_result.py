#!/usr/bin/env python3
"""Create a non-overwriting academic-deck result.json from the case contract."""

from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
import sys
from typing import Any


def contract_fields(case: dict[str, Any]) -> tuple[list[str], dict[str, Any]]:
    contract = case.get("output_contract", {})
    fields: list[str] = []
    schemas: dict[str, Any] = {}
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
        required = contract.get("required")
        if isinstance(required, list):
            fields.extend(item for item in required if isinstance(item, str))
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
            schemas.update({key: contract[key] for key in candidates})
    return list(dict.fromkeys(fields)), schemas


def initial_value(schema: Any) -> Any:
    if not isinstance(schema, dict):
        return None
    if "default" in schema:
        return copy.deepcopy(schema["default"])
    for key in ("anyOf", "oneOf"):
        options = schema.get(key)
        if isinstance(options, list) and options:
            nullable = next((option for option in options if isinstance(option, dict) and option.get("type") == "null"), None)
            return initial_value(nullable if nullable is not None else options[0])
    if "enum" in schema and isinstance(schema["enum"], list) and schema["enum"]:
        return copy.deepcopy(schema["enum"][0])
    kind = schema.get("type")
    if isinstance(kind, list):
        if "null" in kind:
            return None
        kind = kind[0] if kind else None
    return {"object": {}, "array": [], "string": "", "number": 0, "integer": 0,
            "boolean": False, "null": None}.get(kind)


def initial_status(case: dict[str, Any]) -> str:
    _, schemas = contract_fields(case)
    schema = schemas.get("status", {})
    allowed = schema.get("enum", []) if isinstance(schema, dict) else []
    if isinstance(allowed, list) and allowed:
        status = next((value for value in ("in_progress", "partial", "blocked", "failed", "failure") if value in allowed), None)
        if status is None:
            raise ValueError("case status enum has no honest initialization state")
        return status
    return "in_progress"


def root_matches_schema(value: Any, schema: Any) -> bool:
    if not isinstance(schema, dict):
        return True
    if "enum" in schema and value not in schema.get("enum", []):
        return False
    for key in ("anyOf", "oneOf"):
        if isinstance(schema.get(key), list):
            return any(root_matches_schema(value, option) for option in schema[key])
    kind = schema.get("type")
    kinds = kind if isinstance(kind, list) else [kind]
    checks = {
        "object": isinstance(value, dict), "array": isinstance(value, list), "string": isinstance(value, str),
        "number": isinstance(value, (int, float)) and not isinstance(value, bool),
        "integer": isinstance(value, int) and not isinstance(value, bool),
        "boolean": isinstance(value, bool), "null": value is None,
    }
    return kind is None or any(checks[item] for item in kinds if item in checks)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    output = Path(args.output).expanduser().resolve(strict=False)
    try:
        case_path = Path(args.case).expanduser().resolve(strict=True)
        if output == case_path:
            raise ValueError("result output must not overwrite the case file")
        case = json.loads(case_path.read_text(encoding="utf-8"))
        if not isinstance(case, dict):
            raise ValueError("case JSON must be an object")
        case_id = case.get("case_id", case.get("id"))
        if not isinstance(case_id, str) or not case_id.strip():
            raise ValueError("case JSON lacks a nonempty case_id or id")
        if output.exists():
            raise ValueError(f"refusing to overwrite existing result: {output}")
        result: dict[str, Any] = {
            "case_id": case_id,
            "status": initial_status(case),
            "summary": "Initialized; source review, slide authoring, and rendering have not completed.",
            "artifacts": {},
            "sources": [],
            "evidence": [],
            "slides": [],
            "presentation": {"status": "pending"},
            "qa": {"status": "pending"},
            "template": {"status": "pending"},
            "speaker_notes": {"status": "pending"},
            "render": {"status": "pending"},
            "change_records": [],
            "checks": {
                "plan": {"status": "pending"},
                "scientific": {"status": "pending"},
                "visual": {"status": "pending"},
                "structural": {"status": "pending"},
            },
            "reviews": {"scientific": {"status": "pending"}, "visual": {"status": "pending"}},
            "uncertainty": [],
        }
        fields, schemas = contract_fields(case)
        added_fields = [field for field in fields if field not in result]
        for field in added_fields:
            result[field] = initial_value(schemas.get(field))
        for field in fields:
            if not root_matches_schema(result.get(field), schemas.get(field)):
                result[field] = initial_value(schemas.get(field))
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf-8") as handle:
            json.dump(result, handle, ensure_ascii=False, indent=2, allow_nan=False)
            handle.write("\n")
        print(json.dumps({
            "status": "initialized",
            "output": str(output),
            "contract_fields_added": added_fields,
        }, ensure_ascii=False))
        return 0
    except (OSError, ValueError, json.JSONDecodeError, UnicodeError) as exc:
        print(json.dumps({
            "status": "failed",
            "errors": [{"code": "initialization_failed", "message": str(exc)}],
        }, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
