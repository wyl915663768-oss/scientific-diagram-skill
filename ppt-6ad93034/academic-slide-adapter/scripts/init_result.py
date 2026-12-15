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
    if isinstance(schema, dict) and "default" in schema:
        return copy.deepcopy(schema["default"])
    expected = schema.get("type") if isinstance(schema, dict) else None
    candidates = expected if isinstance(expected, list) else [expected]
    for candidate in candidates:
        if candidate == "string":
            return ""
        if candidate == "array":
            return []
        if candidate == "object":
            return {}
        if candidate == "null":
            return None
    # Numeric/boolean values and unconstrained fields remain null until real work
    # supplies them; zero/false could otherwise be mistaken for observed results.
    return None


def status_value(case: dict[str, Any], desired: str) -> str:
    """Select an honest status from the contract's actual enum when one exists."""
    _, schemas = contract_fields(case)
    schema = schemas.get("status", {})
    enum = schema.get("enum", []) if isinstance(schema, dict) else []
    if not isinstance(enum, list) or not enum:
        return desired
    candidates = {
        "in_progress": ["in_progress", "running", "pending", "partial", "incomplete", "blocked", "failed"],
        "complete": ["complete", "completed", "success", "succeeded", "pass", "passed"],
        "partial": ["partial", "incomplete", "blocked", "failed", "fail"],
        "failed": ["failed", "fail", "blocked", "partial", "incomplete"],
    }
    for candidate in candidates.get(desired, [desired]):
        if candidate in enum:
            return candidate
    raise ValueError(f"no allowed status enum value can represent {desired!r}: {enum}")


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
            "status": status_value(case, "in_progress"),
            "summary": "Initialized; source review, slide authoring, and rendering have not completed.",
            "artifacts": {},
            "sources": [],
            "evidence": [],
            "slides": [],
            "template": {"status": "pending"},
            "speaker_notes": {"status": "pending"},
            "render": {"status": "pending"},
            "change_records": [],
            "checks": {
                "scientific": {"status": "pending"},
                "visual": {"status": "pending"},
                "structural": {"status": "pending"},
            },
            "uncertainty": [],
        }
        fields, schemas = contract_fields(case)
        added_fields = [field for field in fields if field not in result]
        for field in added_fields:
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
