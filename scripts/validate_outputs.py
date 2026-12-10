#!/usr/bin/env python3
"""Validate final figure deliverables before submission.

Checks JSON/contract completeness, case identity, declared artifact existence,
SVG editability and IDs, PNG/PDF signatures, PDF text selectability when
pdftotext is available, and optional manifest provenance. Writes an honest
validation_report.json; it does not judge scientific correctness.

Usage:
  python3 validate_outputs.py --case /input/case.json --result /app/output/result.json \
    --output-dir /app/output --manifest /app/output/entity_relationship_manifest.json
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

PATH_SUFFIXES = {".svg", ".png", ".pdf", ".json", ".csv", ".tsv", ".txt", ".md", ".tif", ".tiff"}


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def contract_keys(case: dict) -> list[str]:
    contract = case.get("output_contract", case.get("outputContract"))
    if isinstance(contract, dict):
        return [str(key) for key in contract]
    if isinstance(contract, list):
        result = []
        for item in contract:
            if isinstance(item, str):
                result.append(item)
            elif isinstance(item, dict):
                key = item.get("name", item.get("key", item.get("field")))
                if key:
                    result.append(str(key))
        return result
    return []


def resolve_artifact(value: str, output_dir: Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else output_dir / path


def local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True, type=Path)
    parser.add_argument("--result", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--manifest", type=Path)
    args = parser.parse_args()
    errors: list[str] = []
    warnings: list[str] = []
    checked: dict = {"svg": [], "png": [], "pdf": [], "artifacts": []}

    case, result = load(args.case), load(args.result)
    if not isinstance(case, dict) or not isinstance(result, dict):
        raise ValueError("case.json and result.json must contain objects")
    expected_case = case.get("case_id", case.get("caseId", case.get("id")))
    if expected_case is not None and result.get("case_id") != expected_case:
        errors.append(f"case_id mismatch: expected {expected_case!r}, got {result.get('case_id')!r}")
    for key in contract_keys(case):
        if key not in result:
            errors.append(f"Missing original output_contract field {key!r} in result.json")
    if not result.get("status"):
        errors.append("result.json has no status")
    for key in ("sources", "uncertainty"):
        if key not in result:
            warnings.append(f"result.json has no {key!r} field")
    if "change_log" not in result and "change_records" not in result:
        warnings.append("result.json has no change_log or change_records field")

    # Validate strings that clearly denote file artifacts; descriptive strings and
    # numeric contract values are left untouched.
    for key, value in result.items():
        if not isinstance(value, str) or Path(value).suffix.lower() not in PATH_SUFFIXES:
            continue
        path = resolve_artifact(value, args.output_dir)
        record = {"field": key, "value": value, "exists": path.is_file()}
        checked["artifacts"].append(record)
        if not path.is_file():
            errors.append(f"Declared artifact {key}={value!r} does not exist at {path}")

    svg_text_counts: dict[Path, int] = {}
    for path in sorted(args.output_dir.rglob("*.svg")):
        try:
            root = ET.parse(path).getroot()
            if local(root.tag) != "svg":
                errors.append(f"{path.name}: root is not svg")
                continue
            ids = [e.get("id") for e in root.iter() if e.get("id")]
            duplicates = sorted({eid for eid in ids if ids.count(eid) > 1})
            if duplicates:
                errors.append(f"{path.name}: duplicate SVG ids {duplicates[:10]}")
            texts = [e for e in root.iter() if local(e.tag) in {"text", "tspan"}]
            visible = sum(1 for e in texts if (e.text or "").strip())
            svg_text_counts[path] = visible
            shapes = sum(1 for e in root.iter() if local(e.tag) in
                         {"rect", "path", "circle", "ellipse", "polygon", "polyline", "line"})
            if shapes == 0:
                errors.append(f"{path.name}: contains no editable vector shapes")
            if visible == 0:
                warnings.append(f"{path.name}: no selectable SVG text; confirm text is not required")
            checked["svg"].append({"file": path.name, "visible_text_nodes": visible,
                                   "vector_shapes": shapes, "unique_ids": len(ids) == len(set(ids))})
        except ET.ParseError as exc:
            errors.append(f"{path.name}: invalid SVG XML: {exc}")

    for path in sorted(args.output_dir.rglob("*.png")):
        header = path.read_bytes()[:24]
        valid = len(header) == 24 and header[:8] == b"\x89PNG\r\n\x1a\n"
        if not valid:
            errors.append(f"{path.name}: not a valid PNG")
        checked["png"].append({"file": path.name, "valid_signature": valid, "bytes": path.stat().st_size})

    pdftotext = shutil.which("pdftotext")
    for path in sorted(args.output_dir.rglob("*.pdf")):
        valid = path.read_bytes()[:5] == b"%PDF-"
        if not valid:
            errors.append(f"{path.name}: not a valid PDF")
        text = None
        if valid and pdftotext:
            completed = subprocess.run([pdftotext, str(path), "-"], capture_output=True, text=True)
            if completed.returncode:
                warnings.append(f"{path.name}: pdftotext could not inspect the file")
            else:
                text = completed.stdout.strip()
                if not text:
                    errors.append(f"{path.name}: no extractable text; figure labels are not selectable")
        checked["pdf"].append({"file": path.name, "valid_signature": valid,
                               "text_selectable": None if text is None else bool(text)})
    if not pdftotext and list(args.output_dir.rglob("*.pdf")):
        warnings.append("pdftotext unavailable; PDF text selectability and font behavior remain unverified")

    if args.manifest:
        manifest = load(args.manifest)
        for section in ("entities", "relationships", "data"):
            items = manifest.get(section, [])
            if not isinstance(items, list):
                errors.append(f"manifest {section} must be an array")
                continue
            for index, item in enumerate(items):
                if not isinstance(item, dict) or not item.get("source"):
                    errors.append(f"manifest {section}[{index}] lacks source provenance")
        relationships = manifest.get("relationships", [])
        entity_ids = {e.get("id") for e in manifest.get("entities", []) if isinstance(e, dict)}
        for index, edge in enumerate(relationships):
            if not isinstance(edge, dict):
                continue
            if edge.get("from") not in entity_ids or edge.get("to") not in entity_ids:
                errors.append(f"manifest relationships[{index}] references an unknown entity")

    report = {"schema": "figure-output-validation/v1", "ok": not errors,
              "errors": errors, "warnings": warnings, "checked": checked,
              "not_checked": ["Scientific correctness still requires source-by-source visual review",
                              "CMYK conversion unless explicitly performed and separately recorded"]}
    report_path = args.output_dir / "validation_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"validate_outputs: {exc}", file=sys.stderr)
        raise SystemExit(2)
