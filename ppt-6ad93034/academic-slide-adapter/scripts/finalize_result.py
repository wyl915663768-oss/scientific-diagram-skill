#!/usr/bin/env python3
"""Finalize result.json from actual reports and validate the original output contract."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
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


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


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
    return {slide["id"]: slide.get("evidence", []) for slide in plan.get("slides", []) if isinstance(slide, dict) and "id" in slide}


def indexed(items: Any, index: int) -> dict[str, Any]:
    return items[index] if isinstance(items, list) and index < len(items) and isinstance(items[index], dict) else {}


def issue_text(stage: str, item: Any) -> str:
    if isinstance(item, dict):
        code = item.get("code") or item.get("check_id") or "error"
        message = item.get("message") or json.dumps(item, ensure_ascii=False)
        return f"{stage}: {code}: {message}"
    return f"{stage}: {item}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True)
    parser.add_argument("--result", required=True)
    parser.add_argument("--plan")
    parser.add_argument("--workorder-report")
    parser.add_argument("--build-report")
    parser.add_argument("--render-report")
    parser.add_argument("--diff-report")
    parser.add_argument("--audit")
    parser.add_argument("--review-report")
    parser.add_argument("--allow-partial", action="store_true", help="Permit omitted/unreadable stage reports and write an honest partial result")
    args = parser.parse_args()
    result_path = Path(args.result).expanduser().resolve(strict=False)
    report_arguments = {
        "plan": args.plan,
        "workorder": args.workorder_report,
        "build": args.build_report,
        "render": args.render_report,
        "diff": args.diff_report,
        "audit": args.audit,
        "review": args.review_report,
    }
    load_errors: list[str] = []
    integrity_errors: list[str] = []
    paths: dict[str, Path] = {}
    reports: dict[str, dict[str, Any]] = {}
    try:
        if not args.allow_partial:
            missing = [name for name, value in report_arguments.items() if not value]
            if missing:
                raise ValueError("required reports are absent without --allow-partial: " + ", ".join(missing))
        paths["case"] = Path(args.case).expanduser().resolve(strict=True)
        paths["result"] = result_path.resolve(strict=True)
        result_path = paths["result"]
        case = load_json(paths["case"])
        result = load_json(paths["result"])
        if not isinstance(case, dict) or not isinstance(result, dict):
            raise ValueError("case and result must be JSON objects")
        for name, raw_path in report_arguments.items():
            if not raw_path:
                reports[name] = {}
                continue
            try:
                paths[name] = Path(raw_path).expanduser().resolve(strict=True)
                value = load_json(paths[name])
                if not isinstance(value, dict):
                    raise ValueError(f"{name} report root must be an object")
                reports[name] = value
            except Exception as exc:
                if not args.allow_partial:
                    raise
                reports[name] = {}
                load_errors.append(f"{name}: report unavailable or invalid: {exc}")
        plan = reports["plan"] or {"case_id": case.get("case_id", case.get("id")), "slides": []}
        workorder = reports["workorder"]
        build = reports["build"]
        render = reports["render"]
        diff = reports["diff"]
        audit = reports["audit"]
        review = reports["review"]
        case_id = case.get("case_id", case.get("id"))
        if result.get("case_id") != case_id or plan.get("case_id") != case_id:
            raise ValueError("case_id differs among case, result, and plan")
        slides_plan = plan.get("slides", []) if isinstance(plan.get("slides", []), list) else []

        deck_path = build.get("output", {}).get("path") if isinstance(build.get("output"), dict) else None
        deck_hash = build.get("output", {}).get("sha256") if isinstance(build.get("output"), dict) else None
        if deck_path:
            candidate = Path(deck_path).expanduser().resolve(strict=False)
            if not candidate.is_file():
                integrity_errors.append("build: editable deck path is absent or not a regular file")
                deck_path = None
            else:
                deck_path = str(candidate)
                actual_deck_hash = sha256_file(candidate)
                if not isinstance(deck_hash, str) or actual_deck_hash.lower() != deck_hash.lower():
                    integrity_errors.append("build: editable deck SHA-256 differs from the build report")
                    deck_hash = actual_deck_hash
                else:
                    deck_hash = actual_deck_hash
        if render.get("deck_sha256") and deck_hash and str(render["deck_sha256"]).lower() != str(deck_hash).lower():
            integrity_errors.append("render: deck hash differs from the actual editable deck")
        if diff.get("after", {}).get("sha256") and deck_hash and str(diff["after"]["sha256"]).lower() != str(deck_hash).lower():
            integrity_errors.append("diff: after-deck hash differs from the actual editable deck")
        for name, report in (("audit", audit), ("review", review)):
            if report.get("deck_sha256") and deck_hash and str(report["deck_sha256"]).lower() != str(deck_hash).lower():
                integrity_errors.append(f"{name}: deck hash differs from the actual editable deck")

        pdf_path = render.get("pdf", {}).get("path") if isinstance(render.get("pdf"), dict) else None
        if pdf_path:
            candidate = Path(pdf_path).expanduser().resolve(strict=False)
            if not candidate.is_file():
                integrity_errors.append("render: PDF path is absent or not a regular file")
                pdf_path = None
            else:
                pdf_path = str(candidate)
                actual_pdf_hash = sha256_file(candidate)
                if render.get("pdf_sha256") and str(render["pdf_sha256"]).lower() != actual_pdf_hash.lower():
                    integrity_errors.append("render: PDF SHA-256 differs from the actual file")
        png_paths: list[str] = []
        for item in render.get("pngs", []) if isinstance(render.get("pngs"), list) else []:
            if isinstance(item, dict) and isinstance(item.get("path"), str) and Path(item["path"]).is_file():
                png_paths.append(str(Path(item["path"]).resolve()))
        mapping = evidence_map(plan)
        render_record = {
            "path": str(paths["render"]) if "render" in paths else None,
            "status": render.get("status", "not_run"),
            "deck_sha256": render.get("deck_sha256"),
            "pdf": pdf_path,
            "pdf_sha256": render.get("pdf_sha256"),
            "png_count": render.get("png_count", 0),
            "verified_existing_png_count": len(png_paths),
        }
        build_ok = build.get("status") == "complete" and bool(deck_path and deck_hash)
        render_ok = (
            render.get("status") == "complete" and bool(deck_hash and pdf_path)
            and str(render.get("deck_sha256", "")).lower() == str(deck_hash).lower()
            and len(png_paths) == len(slides_plan) and bool(slides_plan)
            and not any("render:" in item for item in integrity_errors)
        )
        workorder_ok = workorder.get("status") == "complete" and not workorder.get("errors")
        structural_ok = audit.get("status") in {"pass", "warn"} and bool(deck_hash) and str(audit.get("deck_sha256", "")).lower() == str(deck_hash).lower()
        review_ok = review.get("status") == "pass" and bool(deck_hash) and str(review.get("deck_sha256", "")).lower() == str(deck_hash).lower()
        diff_ok = diff.get("status") == "complete" and bool(deck_hash) and str(diff.get("after", {}).get("sha256", "")).lower() == str(deck_hash).lower()
        notes_ok = bool(slides_plan) and all(isinstance(slide, dict) and slide.get("speaker_notes", "").strip() for slide in slides_plan)
        stages = {
            "workorder": workorder_ok,
            "build": build_ok,
            "render": render_ok,
            "structural": structural_ok,
            "review": review_ok,
            "speaker_notes": notes_ok,
            "version_diff": diff_ok,
        }

        slide_records = []
        for index, slide in enumerate(slides_plan):
            if not isinstance(slide, dict):
                continue
            built = indexed(build.get("slides"), index)
            reviewed = indexed(review.get("slide_reviews"), index)
            slide_records.append({
                "id": slide.get("id"), "title": slide.get("title"), "claim": slide.get("claim"),
                "narrative_role": slide.get("narrative_role"), "planned_seconds": slide.get("planned_seconds"),
                "speaker_notes": slide.get("speaker_notes"), "layout": built.get("layout"),
                "evidence": slide.get("evidence", []), "uncertainty": slide.get("uncertainty", ""),
                "review": reviewed or None,
            })
        artifacts = {
            "editable_deck": deck_path, "plan": str(paths["plan"]) if "plan" in paths else None,
            "workorder_inventory": str(paths["workorder"]) if "workorder" in paths else None,
            "build_report": str(paths["build"]) if "build" in paths else None,
            "pdf": pdf_path, "png_previews": png_paths,
            "render_report": str(paths["render"]) if "render" in paths else None,
            "version_diff": str(paths["diff"]) if "diff" in paths else None,
            "deck_audit": str(paths["audit"]) if "audit" in paths else None,
            "review_report": str(paths["review"]) if "review" in paths else None,
        }
        artifacts = {key: value for key, value in artifacts.items() if value not in (None, [])}
        result.update({
            "case_id": case_id,
            "artifacts": artifacts,
            "sources": build.get("sources", []) if isinstance(build.get("sources", []), list) else [],
            "evidence": [dict(entry, slide_id=slide["id"]) for slide in slides_plan if isinstance(slide, dict) and "id" in slide for entry in slide.get("evidence", []) if isinstance(entry, dict)],
            "slides": slide_records,
            "template": {
                "status": "complete" if build_ok else "failed" if build.get("status") == "failed" else "pending",
                "input": build.get("input"), "mode": build.get("mode"), "layouts": build.get("layouts", []),
            },
            "speaker_notes": {"status": "complete" if notes_ok else "partial"},
            "render": {**render_record, "tools": render.get("tools", {}), "fonts": render.get("fonts", {}), "warnings": render.get("warnings", [])},
            "version": {
                "status": "complete" if diff_ok else "partial",
                "report": str(paths["diff"]) if "diff" in paths else None,
                "before": diff.get("before"), "after": diff.get("after"), "summary": diff.get("summary", {}),
            },
            "checks": {
                "workorder": {"status": "pass" if workorder_ok else "fail", "scope": "Explicit input inventory; original wording remains authoritative."},
                "scientific": review.get("review_dimensions", {}).get("scientific", {"status": "pending"}),
                "visual": review.get("review_dimensions", {}).get("visual", {"status": "pending"}),
                "speaker_notes": review.get("review_dimensions", {}).get("speaker_notes", {"status": "pending"}),
                "structural": {"status": audit.get("status", "pending"), "summary": audit.get("summary", {})},
                "version_diff": {"status": "pass" if diff_ok else "fail", "summary": diff.get("summary", {})},
                "contract": {"status": "pending"},
            },
        })
        desired = "complete" if all(stages.values()) and not load_errors and not integrity_errors else "partial"
        result["status"] = status_value(case, desired)
        result["summary"] = (
            "Editable deck, real PDF/PNG exports, structural audit, version diff, and complete per-slide reviews are available."
            if desired == "complete" else
            "Partial result; unresolved stages: " + ", ".join(stage for stage, passed in stages.items() if not passed)
        )
        existing_uncertainty = result.get("uncertainty", [])
        if not isinstance(existing_uncertainty, list):
            existing_uncertainty = [str(existing_uncertainty)]
        for item in review.get("slide_reviews", []) if isinstance(review.get("slide_reviews"), list) else []:
            note = item.get("uncertainty") if isinstance(item, dict) else None
            if isinstance(note, str) and note.strip() and note not in existing_uncertainty:
                existing_uncertainty.append(note)
        result["uncertainty"] = existing_uncertainty

        fields, _ = contract_fields(case)
        prior_exceptions = result.get("exceptions", []) if isinstance(result.get("exceptions"), list) else []
        aliases = {
            "editable_deck": deck_path or "",
            "editable_source": deck_path or "",
            "evidence_map": mapping,
            "render_record": render_record,
            "pdf": pdf_path or "",
            "pdf_path": pdf_path or "",
            "export_artifact": pdf_path or "",
            "png_previews": png_paths,
            "content_map": slide_records,
            "compliance_checks": result["checks"],
            "exceptions": [],
        }
        for field in fields:
            if field in aliases:
                result[field] = aliases[field]
        errors = contract_errors(case, result)
        if errors:
            result["status"] = status_value(case, "partial")
            result["summary"] += "; output_contract validation failed"
            result["checks"]["contract"] = {"status": "fail", "errors": errors}
        else:
            result["checks"]["contract"] = {"status": "pass", "errors": []}

        exceptions = list(prior_exceptions)
        exceptions.extend(load_errors)
        exceptions.extend(integrity_errors)
        exceptions.extend(f"unresolved stage: {stage}" for stage, passed in stages.items() if not passed)
        for stage, report in (("workorder", workorder), ("build", build), ("render", render), ("diff", diff), ("audit", audit), ("review", review)):
            for item in report.get("errors", []) if isinstance(report.get("errors"), list) else []:
                exceptions.append(issue_text(stage, item))
        exceptions.extend(f"contract: {item}" for item in errors)
        result["exceptions"] = list(dict.fromkeys(str(item) for item in exceptions))
        if "exceptions" in fields:
            result["exceptions"] = list(dict.fromkeys(str(item) for item in exceptions))
        result["change_records"] = result.get("change_records", []) if isinstance(result.get("change_records"), list) else []
        result["change_records"] = [item for item in result["change_records"] if not (
            isinstance(item, dict) and item.get("type") == "finalization" and item.get("deck_sha256") == deck_hash
        )]
        result["change_records"].append({
            "type": "finalization", "at": datetime.now(timezone.utc).isoformat(),
            "deck_sha256": deck_hash, "desired_status": desired,
            "diff_report": str(paths["diff"]) if "diff" in paths else None,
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
    print(json.dumps({"status": result["status"], "result": str(result_path), "checks": result["checks"], "exceptions": result.get("exceptions", [])}, ensure_ascii=False),
          file=sys.stdout if success else sys.stderr)
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
