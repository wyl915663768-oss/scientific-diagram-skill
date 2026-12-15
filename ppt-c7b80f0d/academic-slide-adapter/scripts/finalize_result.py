#!/usr/bin/env python3
"""Finalize result.json from actual reports and validate the original output contract."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import sys
import tempfile
from typing import Any

from init_result import contract_fields, status_value


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def matches_type(value: Any, expected: str) -> bool:
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    if expected == "null":
        return value is None
    return True


def validate_schema(value: Any, schema: Any, path: str = "$") -> list[str]:
    """Validate a deliberately documented JSON-Schema subset without dependencies."""
    if not isinstance(schema, dict) or not schema:
        return []
    for combinator in ("anyOf", "oneOf"):
        if combinator in schema and isinstance(schema[combinator], list):
            attempts = [validate_schema(value, option, path) for option in schema[combinator]]
            if any(not errors for errors in attempts):
                return []
            return [f"{path}: value does not satisfy {combinator}"]
    errors: list[str] = []
    expected_type = schema.get("type")
    if isinstance(expected_type, str) and not matches_type(value, expected_type):
        return [f"{path}: expected {expected_type}, got {type(value).__name__}"]
    if isinstance(expected_type, list) and not any(matches_type(value, item) for item in expected_type if isinstance(item, str)):
        return [f"{path}: expected one of {expected_type}, got {type(value).__name__}"]
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: value is not in the allowed enum")
    if "const" in schema and value != schema["const"]:
        errors.append(f"{path}: value differs from const")
    if isinstance(value, str):
        if isinstance(schema.get("minLength"), int) and len(value) < schema["minLength"]:
            errors.append(f"{path}: string is shorter than minLength")
        if isinstance(schema.get("pattern"), str) and re.search(schema["pattern"], value) is None:
            errors.append(f"{path}: string does not match the required pattern")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if isinstance(schema.get("minimum"), (int, float)) and value < schema["minimum"]:
            errors.append(f"{path}: number is below minimum")
        if isinstance(schema.get("maximum"), (int, float)) and value > schema["maximum"]:
            errors.append(f"{path}: number is above maximum")
    if isinstance(value, list):
        if isinstance(schema.get("minItems"), int) and len(value) < schema["minItems"]:
            errors.append(f"{path}: array has fewer than minItems entries")
        if "items" in schema:
            for index, item in enumerate(value):
                errors.extend(validate_schema(item, schema["items"], f"{path}[{index}]"))
    if isinstance(value, dict):
        required = schema.get("required", [])
        if isinstance(required, list):
            for key in required:
                if key not in value:
                    errors.append(f"{path}: required field {key!r} is absent")
        properties = schema.get("properties", {})
        if isinstance(properties, dict):
            for key, child in properties.items():
                if key in value:
                    errors.extend(validate_schema(value[key], child, f"{path}.{key}"))
            if schema.get("additionalProperties") is False:
                for key in value:
                    if key not in properties:
                        errors.append(f"{path}: additional field {key!r} is forbidden")
    return errors


def contract_errors(case: dict[str, Any], result: dict[str, Any]) -> list[str]:
    contract = case.get("output_contract", {})
    if isinstance(contract, dict) and (isinstance(contract.get("properties"), dict) or contract.get("type") == "object"):
        return validate_schema(result, contract, "$result")
    fields, schemas = contract_fields(case)
    errors: list[str] = []
    for field in fields:
        if field not in result:
            errors.append(f"$result: required contract field {field!r} is absent")
        else:
            errors.extend(validate_schema(result[field], schemas.get(field), f"$result.{field}"))
    return errors


def evidence_map(plan: dict[str, Any]) -> dict[str, Any]:
    return {slide["id"]: slide.get("evidence", []) for slide in plan.get("slides", [])}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True)
    parser.add_argument("--result", required=True)
    parser.add_argument("--plan", required=True)
    parser.add_argument("--build-report", required=True)
    parser.add_argument("--render-report", required=True)
    parser.add_argument("--audit", required=True)
    parser.add_argument("--review-report", required=True)
    args = parser.parse_args()
    result_path = Path(args.result).expanduser().resolve(strict=False)
    try:
        paths = {key: Path(value).expanduser().resolve(strict=True) for key, value in {
            "case": args.case, "result": args.result, "plan": args.plan, "build": args.build_report,
            "render": args.render_report, "audit": args.audit, "review": args.review_report,
        }.items()}
        result_path = paths["result"]
        case = load_json(paths["case"])
        result = load_json(paths["result"])
        plan = load_json(paths["plan"])
        build = load_json(paths["build"])
        render = load_json(paths["render"])
        audit = load_json(paths["audit"])
        review = load_json(paths["review"])
        if not all(isinstance(value, dict) for value in (case, result, plan, build, render, audit, review)):
            raise ValueError("case, result, plan, and all reports must be JSON objects")
        case_id = case.get("case_id", case.get("id"))
        if result.get("case_id") != case_id or plan.get("case_id") != case_id:
            raise ValueError("case_id differs among case, result, and plan")
        if build.get("status") != "complete" or render.get("status") != "complete":
            raise ValueError("build and real render must both be complete before finalization")
        if render.get("deck_sha256") != build.get("output", {}).get("sha256"):
            raise ValueError("render and build reports refer to different deck hashes")
        if audit.get("deck_sha256") != render.get("deck_sha256") or review.get("deck_sha256") != render.get("deck_sha256"):
            raise ValueError("audit/review deck hash differs from the rendered deck")

        deck_path = build.get("output", {}).get("path")
        pdf_path = render.get("pdf", {}).get("path")
        png_paths = [item.get("path") for item in render.get("pngs", [])]
        mapping = evidence_map(plan)
        render_record = {
            "path": str(paths["render"]), "status": render.get("status"),
            "deck_sha256": render.get("deck_sha256"), "pdf": pdf_path,
            "pdf_sha256": render.get("pdf_sha256"), "png_count": render.get("png_count"),
        }
        result.update({
            "case_id": case_id,
            "artifacts": {
                "editable_deck": deck_path, "plan": str(paths["plan"]), "build_report": str(paths["build"]),
                "pdf": pdf_path, "png_previews": png_paths, "render_report": str(paths["render"]),
                "deck_audit": str(paths["audit"]), "review_report": str(paths["review"]),
            },
            "sources": build.get("sources", []),
            "evidence": [dict(entry, slide_id=slide["id"]) for slide in plan.get("slides", []) for entry in slide.get("evidence", [])],
            "slides": [
                {
                    "id": slide.get("id"), "title": slide.get("title"), "claim": slide.get("claim"),
                    "narrative_role": slide.get("narrative_role"), "planned_seconds": slide.get("planned_seconds"),
                    "layout": build.get("slides", [])[index].get("layout") if index < len(build.get("slides", [])) else None,
                    "evidence": slide.get("evidence", []), "uncertainty": slide.get("uncertainty", ""),
                    "review": review.get("slide_reviews", [])[index] if index < len(review.get("slide_reviews", [])) else None,
                }
                for index, slide in enumerate(plan.get("slides", []))
            ],
            "template": {"status": "complete", "input": build.get("input"), "mode": build.get("mode"), "layouts": build.get("layouts", [])},
            "speaker_notes": {"status": "complete" if all(slide.get("speaker_notes", "").strip() for slide in plan.get("slides", [])) else "partial"},
            "render": {**render_record, "tools": render.get("tools", {}), "fonts": render.get("fonts", {}), "warnings": render.get("warnings", [])},
            "checks": {
                "scientific": review.get("review_dimensions", {}).get("scientific", {"status": "fail"}),
                "visual": review.get("review_dimensions", {}).get("visual", {"status": "fail"}),
                "speaker_notes": review.get("review_dimensions", {}).get("speaker_notes", {"status": "fail"}),
                "structural": {"status": audit.get("status", "fail"), "summary": audit.get("summary", {})},
                "contract": {"status": "pending"},
            },
        })
        fields, _ = contract_fields(case)
        aliases = {
            "editable_deck": deck_path,
            "evidence_map": mapping,
            "render_record": render_record,
            "pdf": pdf_path,
            "pdf_path": pdf_path,
            "png_previews": png_paths,
        }
        for field in fields:
            if field in aliases:
                result[field] = aliases[field]

        stages = {
            "build": build.get("status") == "complete",
            "render": render.get("status") == "complete",
            "structural": audit.get("status") in {"pass", "warn"},
            "review": review.get("status") == "pass",
            "speaker_notes": result["speaker_notes"]["status"] == "complete",
        }
        desired = "complete" if all(stages.values()) else "partial"
        result["status"] = status_value(case, desired)
        result["summary"] = (
            "Editable deck, real PDF/PNG exports, structural audit, and complete per-slide reviews are available."
            if desired == "complete" else
            "Partial result; unresolved stages: " + ", ".join(stage for stage, passed in stages.items() if not passed)
        )
        existing_uncertainty = result.get("uncertainty", [])
        if not isinstance(existing_uncertainty, list):
            existing_uncertainty = [str(existing_uncertainty)]
        for item in review.get("slide_reviews", []):
            note = item.get("uncertainty")
            if isinstance(note, str) and note.strip() and note not in existing_uncertainty:
                existing_uncertainty.append(note)
        result["uncertainty"] = existing_uncertainty
        errors = contract_errors(case, result)
        if errors:
            result["status"] = status_value(case, "partial")
            result["summary"] += "; output_contract validation failed"
            result["checks"]["contract"] = {"status": "fail", "errors": errors}
        else:
            result["checks"]["contract"] = {"status": "pass", "errors": []}
        result["change_records"] = result.get("change_records", []) if isinstance(result.get("change_records"), list) else []
        result["change_records"] = [item for item in result["change_records"] if not (
            isinstance(item, dict) and item.get("type") == "finalization" and item.get("deck_sha256") == render.get("deck_sha256")
        )]
        result["change_records"].append({
            "type": "finalization", "at": datetime.now(timezone.utc).isoformat(),
            "deck_sha256": render.get("deck_sha256"), "desired_status": desired,
            "contract_valid": not errors,
        })
    except Exception as exc:
        print(json.dumps({"status": "failed", "errors": [{"code": "finalization_failed", "message": str(exc), "type": type(exc).__name__}]}, ensure_ascii=False), file=sys.stderr)
        return 1

    temporary_name: str | None = None
    try:
        descriptor, temporary_name = tempfile.mkstemp(prefix=f".{result_path.stem}.", suffix=".json", dir=result_path.parent)
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
        os.replace(temporary_name, result_path)
    finally:
        if temporary_name and os.path.exists(temporary_name):
            os.unlink(temporary_name)
    success = result["checks"]["contract"]["status"] == "pass" and result["status"] == status_value(case, "complete")
    print(json.dumps({"status": result["status"], "result": str(result_path), "checks": result["checks"]}, ensure_ascii=False),
          file=sys.stdout if success else sys.stderr)
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
