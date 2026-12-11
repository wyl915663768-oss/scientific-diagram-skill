#!/usr/bin/env python3
"""Verify that manifest evidence quotes occur in the actual source files.

For PDFs, uses the real pdftotext output; text/CSV files are read directly.
Declared source SHA-256 values and CSV row values are checked when supplied.
Matches are textual provenance evidence, not proof that a scientific inference
or diagram is correct. Unresolved items remain explicitly unverified.
"""
from __future__ import annotations

import argparse
import csv
import re
import hashlib
import json
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path


def normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text or "").split())


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def source_text(path: Path) -> tuple[str | None, str | None]:
    if path.suffix.lower() == ".pdf":
        executable = shutil.which("pdftotext")
        if not executable:
            return None, "pdftotext unavailable; use the runtime PDF text tool and record the extraction separately"
        result = subprocess.run([executable, str(path), "-"], text=True, capture_output=True)
        if result.returncode:
            return None, f"pdftotext failed: {result.stderr.strip()[-300:]}"
        return result.stdout, "pdftotext"
    try:
        return path.read_text(encoding="utf-8"), "UTF-8 text"
    except UnicodeDecodeError:
        return None, "binary or non-UTF-8 source requires a documented extraction/OCR step"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--source-root", type=Path, help="Base for source refs; default: manifest directory")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    root = args.source_root or args.manifest.parent
    source_records = manifest.get("sources", [])
    declared = {str(item.get("ref")): item for item in source_records if isinstance(item, dict)}
    refs = set(declared)
    for section in ("entities", "relationships", "data"):
        for item in manifest.get(section, []):
            source = item.get("source") or {}
            if source.get("ref"):
                refs.add(str(source["ref"]))

    cache: dict[str, tuple[str | None, str | None]] = {}
    source_results = []
    errors: list[str] = []
    warnings: list[str] = []
    for ref in sorted(refs):
        record = declared.get(ref, {})
        path = Path(record.get("path", ref))
        if not path.is_absolute():
            path = root / path
        if not path.is_file():
            cache[ref] = (None, "source file not found")
            source_results.append({"ref": ref, "path": str(path), "status": "missing"})
            continue
        actual_hash = sha256(path)
        if record.get("sha256") and record["sha256"] != actual_hash:
            errors.append(f"Source hash mismatch for {ref}")
        text, method = source_text(path)
        cache[ref] = (text, method)
        source_results.append({"ref": ref, "path": str(path), "sha256": actual_hash,
                               "extraction": method, "status": "read" if text is not None else "unverified"})

    checks = []
    for section in ("entities", "relationships", "data"):
        for index, item in enumerate(manifest.get(section, [])):
            source = item.get("source") or {}
            ref = str(source.get("ref", ""))
            quote = normalize(source.get("quote", ""))
            text, method = cache.get(ref, (None, "source not registered"))
            if text is not None and source.get("page") is not None and str(ref).lower().endswith(".pdf"):
                page=source["page"];pages=text.split("\f")
                text=pages[page-1] if isinstance(page,int) and 1<=page<=len(pages) else None
            status = "unverified"
            detail = None
            unresolved = item.get("certainty") == "unresolved"
            if not ref:
                detail = "missing source ref"
            elif quote and text is not None:
                if quote in normalize(text):
                    status = "verified"
                else:
                    status = "mismatch"
                    detail = "quoted evidence not found in normalized source text"
            elif not quote:
                detail = "no verbatim quote supplied"
            else:
                detail = method
            if section == "data":
                csv_row=source.get("csv_record",source.get("row"));column=source.get("column")
                if csv_row is not None and column and str(ref).lower().endswith(".csv"):
                    record_source=declared.get(ref,{})
                    csv_path=Path(record_source.get("path",ref));csv_path=csv_path if csv_path.is_absolute() else root/csv_path
                    try:
                        with csv_path.open(encoding="utf-8-sig",newline="") as stream:rows=list(csv.DictReader(stream))
                        if not isinstance(csv_row,int) or not 1<=csv_row<=len(rows):raise ValueError("CSV data record out of range (1-based, header excluded)")
                        actual=rows[csv_row-1][column]
                        if normalize(actual)!=normalize(str(item.get("value",""))):raise ValueError("exact source CSV value mismatch")
                        if source.get("unit_column") and normalize(rows[csv_row-1][source["unit_column"]])!=normalize(item.get("unit","")):raise ValueError("CSV unit mismatch")
                        status,detail="verified",None
                    except (OSError,ValueError,KeyError) as exc:status,detail="mismatch",str(exc)
                elif status == "verified":
                    value=normalize(str(item.get("value","")));unit=normalize(str(item.get("unit","")))
                    if value and not re.search(r"(?<![\w.])"+re.escape(value)+r"(?![\w.])",quote):status,detail="mismatch","data value is not an exact token in evidence"
                    elif unit and unit not in quote:status,detail="mismatch","data unit absent from evidence"
            record = {"section": section, "index": index, "id": item.get("id", item.get("name")),
                      "ref": ref, "status": status, "detail": detail}
            checks.append(record)
            message = f"{section}[{index}] {record['id']}: {status} ({detail or 'no detail'})"
            if status == "mismatch":
                errors.append(message)
            elif status != "verified":
                if unresolved:
                    warnings.append(message + "; explicitly unresolved")
                else:
                    errors.append(message + "; mark unresolved or provide verifiable evidence")

    counts = {state: sum(1 for check in checks if check["status"] == state)
              for state in ("verified", "mismatch", "unverified")}
    report = {"schema": "source-provenance-verification/v1", "ok": not errors,
              "sources": source_results, "checks": checks, "counts": counts,
              "errors": errors, "warnings": warnings,
              "scope": "Textual source matching only; does not prove scientific correctness or visual fidelity"}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"verify_provenance: {exc}", file=sys.stderr)
        raise SystemExit(2)
