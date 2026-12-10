#!/usr/bin/env python3
"""Validate PPTX inheritance, planned content, exports and result contract.

Structural checks are independent of scientific judgment. For create/adapt mode,
slide layout names must exist in the target template and layout/master XML must
match that template. The validator also checks planned text, notes, evidence,
out-of-bounds shapes, PDF page count and declared artifact existence.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

from inspect_pptx import inspect

PATH_SUFFIXES = {".pptx", ".pdf", ".png", ".json", ".md", ".txt", ".csv"}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def contract_keys(case: dict) -> list[str]:
    contract = case.get("output_contract", case.get("outputContract"))
    if isinstance(contract, dict):
        return [str(key) for key in contract]
    if isinstance(contract, list):
        return [str(item if isinstance(item, str) else item.get("name", item.get("key", ""))) for item in contract]
    return []


def pdf_pages(path: Path) -> int | None:
    pdfinfo = shutil.which("pdfinfo")
    if not pdfinfo:
        return None
    result = subprocess.run([pdfinfo, str(path)], text=True, capture_output=True)
    if result.returncode:
        return None
    for line in result.stdout.splitlines():
        if line.startswith("Pages:"):
            return int(line.split(":", 1)[1].strip())
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deck", required=True, type=Path)
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--case", required=True, type=Path)
    parser.add_argument("--result", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--pdf", type=Path)
    parser.add_argument("--slides-dir", type=Path)
    args = parser.parse_args()
    errors: list[str] = []
    warnings: list[str] = []
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    case = json.loads(args.case.read_text(encoding="utf-8"))
    result = json.loads(args.result.read_text(encoding="utf-8"))
    report = inspect(args.deck)
    errors.extend(f"PPTX: {message}" for message in report["errors"])
    slides = report.get("slides", [])
    slide_by_number = {slide["number"]: slide for slide in slides}
    planned = plan.get("slides", [])
    mode = plan.get("mode", "create")

    expected_count = len(planned)
    if mode == "edit" and plan.get("source_deck"):
        source_path = Path(plan["source_deck"])
        if not source_path.is_absolute():
            source_path = args.plan.parent / source_path
        source_report = inspect(source_path)
        expected_count = source_report["slide_count"]
    if report.get("slide_count") != expected_count:
        errors.append(f"Slide count {report.get('slide_count')} != expected {expected_count}")

    # Content and notes are checked against the actual plan, not guessed from labels.
    for index, slide_spec in enumerate(planned, 1):
        number = int(slide_spec.get("source_slide", index)) if mode == "edit" else index
        slide = slide_by_number.get(number)
        if not slide:
            errors.append(f"Planned slide {number} is missing")
            continue
        if slide_spec.get("title") and slide_spec["title"] not in slide["text"]:
            errors.append(f"Slide {number}: planned title is absent from actual PPTX text")
        body = slide_spec.get("body", [])
        lines = body if isinstance(body, list) else str(body).split("\n")
        for line in lines:
            if line and line not in slide["text"]:
                errors.append(f"Slide {number}: planned body line missing: {str(line)[:100]!r}")
        if slide_spec.get("notes") and not slide.get("notes_part"):
            errors.append(f"Slide {number}: planned speaker notes are missing")
        if not slide_spec.get("evidence"):
            warnings.append(f"Slide {number}: no evidence entries in plan")
        if slide.get("picture_count", 0) < len(slide_spec.get("figures", [])):
            errors.append(f"Slide {number}: fewer pictures than planned figures")

    # Prove that create/adapt slides use the target template's real layouts/masters.
    template_path = Path(plan["template"]) if plan.get("template") else None
    if template_path and not template_path.is_absolute():
        template_path = args.plan.parent / template_path
    inheritance = []
    if mode in {"create", "adapt"} and template_path:
        template = inspect(template_path)
        template_layouts = {layout["name"]: layout for layout in template["layouts"]}
        with zipfile.ZipFile(args.deck) as output_zip, zipfile.ZipFile(template_path) as template_zip:
            output_names, template_names = set(output_zip.namelist()), set(template_zip.namelist())
            for slide in slides:
                layout_name = slide.get("layout_name")
                target_layout = template_layouts.get(layout_name)
                record = {"slide": slide["number"], "layout": layout_name,
                          "layout_exists_in_template": bool(target_layout)}
                if not target_layout:
                    errors.append(f"Slide {slide['number']}: layout {layout_name!r} is not in target template")
                else:
                    out_part, template_part = slide["layout_part"], target_layout["part"]
                    same_layout = (out_part in output_names and template_part in template_names and
                                   sha256_bytes(output_zip.read(out_part)) == sha256_bytes(template_zip.read(template_part)))
                    record["layout_xml_matches_template"] = same_layout
                    if not same_layout:
                        errors.append(f"Slide {slide['number']}: layout XML differs from target template")
                    output_layout = next((l for l in report["layouts"] if l["part"] == out_part), None)
                    master_part = output_layout.get("master_part") if output_layout else None
                    same_master = bool(master_part and master_part in output_names and target_layout["master_part"] in template_names and
                                       sha256_bytes(output_zip.read(master_part)) == sha256_bytes(template_zip.read(target_layout["master_part"])))
                    record["master_xml_matches_template"] = same_master
                    if not same_master:
                        errors.append(f"Slide {slide['number']}: master XML differs from target template")
                inheritance.append(record)

    if result.get("case_id") != case.get("case_id", case.get("id")):
        errors.append("result.json case_id does not match case.json")
    for key in contract_keys(case):
        if key not in result:
            errors.append(f"result.json is missing original contract key {key!r}")
    for key, value in result.items():
        if isinstance(value, str) and Path(value).suffix.lower() in PATH_SUFFIXES:
            path = Path(value) if Path(value).is_absolute() else args.output_dir / value
            if not path.is_file():
                errors.append(f"Declared artifact {key}={value!r} does not exist")

    pdf_check = None
    if args.pdf:
        if not args.pdf.is_file() or args.pdf.read_bytes()[:5] != b"%PDF-":
            errors.append("PDF export is absent or invalid")
        else:
            pages = pdf_pages(args.pdf)
            pdf_check = {"path": str(args.pdf), "pages": pages}
            if pages is not None and pages != report.get("slide_count"):
                errors.append(f"PDF page count {pages} != PPTX slide count {report.get('slide_count')}")
            elif pages is None:
                warnings.append("pdfinfo unavailable; PDF page count could not be verified")
            pdftotext = shutil.which("pdftotext")
            if pdftotext:
                text = subprocess.run([pdftotext, str(args.pdf), "-"], text=True,
                                      capture_output=True).stdout.strip()
                pdf_check["text_selectable"] = bool(text)
                if not text:
                    errors.append("PDF has no extractable text")
    else:
        warnings.append("No PDF supplied for final cross-format validation")
    if args.slides_dir:
        pngs = list(args.slides_dir.glob("*.png"))
        if len(pngs) != report.get("slide_count"):
            errors.append(f"Rendered PNG count {len(pngs)} != slide count {report.get('slide_count')}")
    else:
        warnings.append("No per-slide PNG directory supplied; visual coverage is not proven")

    validation = {
        "schema": "academic-ppt-validation/v1", "ok": not errors,
        "deck": str(args.deck.resolve()), "slide_count": report.get("slide_count"),
        "inheritance": inheritance, "pdf": pdf_check,
        "errors": errors, "warnings": warnings,
        "not_checked": ["Scientific accuracy and presentation quality require source review",
                        "Text overflow, clipping, font substitution and image quality require inspection of every slide PNG"],
    }
    report_path = args.output_dir / "validation_report.json"
    report_path.write_text(json.dumps(validation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(validation, ensure_ascii=False, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, KeyError, json.JSONDecodeError, zipfile.BadZipFile) as exc:
        print(f"validate_deck: {exc}", file=sys.stderr)
        raise SystemExit(2)
