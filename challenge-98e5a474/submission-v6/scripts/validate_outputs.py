#!/usr/bin/env python3
"""Validate final figure deliverables before submission.

Checks JSON/contract completeness (including null placeholders), case identity,
required provenance/edit-preservation reports, declared artifact existence, SVG
editability and IDs, image/PDF signatures, PDF text selectability when pdftotext
is available, and optional manifest provenance. Writes an honest
validation_report.json; it does not judge scientific correctness.

Usage:
  python3 validate_outputs.py --case /input/case.json --result /app/output/result.json \
    --output-dir /app/output --manifest /app/output/entity_relationship_manifest.json \
    --provenance /app/output/provenance_report.json
"""
from __future__ import annotations

import argparse
import json
import hashlib
import re
import shutil
import subprocess
import sys
sys.dont_write_bytecode=True
from contracts import contract, keys, scaffold, check
import xml.etree.ElementTree as ET
from pathlib import Path

PATH_SUFFIXES = {".svg", ".png", ".pdf", ".eps", ".tif", ".tiff", ".json", ".csv", ".tsv", ".txt", ".md"}


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def contract_keys(case):
    return keys(contract(case))


def resolve_artifact(value: str, output_dir: Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else output_dir / path


def local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def artifact_strings(value, key_path=()):
    """Yield path-like values, excluding evidence prose and source citations."""
    if isinstance(value, dict):
        for key, child in value.items():
            if str(key).lower() in {"sources", "source", "quote", "reason", "uncertainty",
                                    "description", "title", "status", "notes", "change_log",
                                    "change_records"}:
                continue
            yield from artifact_strings(child, key_path + (str(key),))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from artifact_strings(child, key_path + (str(index),))
    elif isinstance(value, str) and Path(value).suffix.lower() in PATH_SUFFIXES:
        # Citations commonly end in a source filename (for example "paper.pdf,
        # Table 2"); those fields are excluded above, while artifact paths here
        # must be a filename/path token rather than trailing prose.
        yield ".".join(key_path), value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True, type=Path)
    parser.add_argument("--result", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--provenance", required=True, type=Path,
                        help="verify_provenance.py report; must have ok=true")
    parser.add_argument("--edit-preservation", type=Path,
                        help="Required for SVG edit tasks; verify_edit.py report")
    parser.add_argument("--semantic-report", type=Path)
    parser.add_argument("--export-report", type=Path)
    args = parser.parse_args()
    errors: list[str] = []
    warnings: list[str] = []
    checked: dict = {"svg": [], "png": [], "pdf": [], "eps": [], "tiff": [], "artifacts": []}

    case, result = load(args.case), load(args.result)
    if not isinstance(case, dict) or not isinstance(result, dict):
        raise ValueError("case.json and result.json must contain objects")
    expected_case = case.get("case_id", case.get("caseId", case.get("id")))
    if expected_case is not None and result.get("case_id") != expected_case:
        errors.append(f"case_id mismatch: expected {expected_case!r}, got {result.get('case_id')!r}")
    if isinstance(contract(case),dict) and "properties" in contract(case): check(result,contract(case),errors)
    for key in contract_keys(case):
        if key not in result:
            errors.append(f"Missing original output_contract field {key!r} in result.json")
        elif result[key] is None or result[key] == "":
            errors.append(f"Contract field {key!r} is still an unfulfilled null/empty placeholder")
    for label, path in (("provenance", args.provenance), ("edit_preservation", args.edit_preservation)):
        if path is None:
            continue
        if not path.is_file():
            errors.append(f"Required {label} report does not exist: {path}")
        else:
            verification = load(path)
            if verification.get("ok") is not True:
                errors.append(f"{label} report has ok != true")
    if args.semantic_report:
        if load(args.semantic_report).get("ok") is not True:errors.append("manifest/drawing semantics report failed")
    if args.export_report:
        ex=load(args.export_report)
        if ex.get("status")!="success":errors.append("actual final SVG export incomplete")
        svg=Path(ex.get("input",""))
        if not svg.is_file() or hashlib.sha256(svg.read_bytes()).hexdigest()!=ex.get("input_sha256"):errors.append("export is from a different/missing SVG version")
        for fmt,record in ex.get("outputs",{}).items():
            f=Path(record["path"])
            if not f.is_file() or hashlib.sha256(f.read_bytes()).hexdigest()!=record.get("sha256"):errors.append("export output version mismatch: "+fmt)
    if not result.get("status"):
        errors.append("result.json has no status")
    for key in ("sources", "uncertainty"):
        if key not in result:
            errors.append(f"result.json has no required {key!r} field")
        elif not isinstance(result[key], list):
            errors.append(f"result.json {key!r} must be an array")
    change_key = "change_log" if "change_log" in result else "change_records"
    if change_key not in result:
        errors.append("result.json has no required change_log/change_records field")
    elif not isinstance(result[change_key], list):
        errors.append(f"result.json {change_key!r} must be an array")

    # Validate file references, including nested artifact maps, while avoiding
    # false positives from source quotes and human-readable descriptions.
    for key, value in artifact_strings(result):
        path = resolve_artifact(value, args.output_dir).resolve()
        if args.output_dir.resolve() not in path.parents:
            errors.append(f"Artifact escapes output directory: {value}")
        record = {"field": key, "value": value, "exists": path.is_file()}
        checked["artifacts"].append(record)
        if not path.is_file():
            errors.append(f"Declared artifact {key}={value!r} does not exist at {path}")

    referenced_formats={Path(v).suffix.lower() for _,v in artifact_strings(result)}
    for fmt in (".svg", ".png", ".pdf"):
        if fmt not in referenced_formats:errors.append("required figure artifact not referenced: "+fmt)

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
    pdffonts = shutil.which("pdffonts")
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
        font_check = None
        if valid and pdffonts:
            completed = subprocess.run([pdffonts, str(path)], capture_output=True, text=True)
            if completed.returncode:
                warnings.append(f"{path.name}: pdffonts could not inspect embedded fonts")
            else:
                rows = [line.split() for line in completed.stdout.splitlines()
                        if line.strip() and not line.lstrip().startswith(("name", "-"))]
                embedded = [row[-5].lower() == "yes" for row in rows if len(row) >= 6]
                font_check = {"font_count": len(embedded), "all_embedded": all(embedded)}
                if embedded and not all(embedded):
                    warnings.append(f"{path.name}: one or more PDF fonts are not embedded")
        checked["pdf"].append({"file": path.name, "valid_signature": valid,
                               "text_selectable": None if text is None else bool(text),
                               "fonts": font_check})
    if not pdftotext and list(args.output_dir.rglob("*.pdf")):
        warnings.append("pdftotext unavailable; PDF text selectability and font behavior remain unverified")
    if not pdffonts and list(args.output_dir.rglob("*.pdf")):
        warnings.append("pdffonts unavailable; PDF font embedding remains unverified")

    for path in sorted(args.output_dir.rglob("*.eps")):
        valid = path.read_bytes()[:4] == b"%!PS"
        if not valid:
            errors.append(f"{path.name}: not a recognizable EPS/PostScript file")
        checked["eps"].append({"file": path.name, "valid_signature": valid,
                               "bytes": path.stat().st_size})

    for path in sorted(list(args.output_dir.rglob("*.tif")) + list(args.output_dir.rglob("*.tiff"))):
        header = path.read_bytes()[:4]
        valid = header in (b"II*\x00", b"MM\x00*")
        if not valid:
            errors.append(f"{path.name}: not a valid TIFF")
        checked["tiff"].append({"file": path.name, "valid_signature": valid,
                                "bytes": path.stat().st_size})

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
