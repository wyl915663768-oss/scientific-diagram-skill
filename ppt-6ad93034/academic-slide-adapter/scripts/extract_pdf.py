#!/usr/bin/env python3
"""Extract page-addressable text and real PNG page renders from an actual PDF."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any

from PIL import Image


OUTPUT_LIMIT = 5000


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_pages(value: str | None) -> list[int] | None:
    if value is None:
        return None
    pages: set[int] = set()
    for part in value.split(","):
        match = re.fullmatch(r"(\d+)(?:-(\d+))?", part.strip())
        if not match:
            raise ValueError("--pages must contain comma-separated pages or ranges such as 1,3-6")
        first = int(match.group(1))
        last = int(match.group(2) or first)
        if first < 1 or last < first:
            raise ValueError("PDF page numbers are one-based and ranges must be ascending")
        pages.update(range(first, last + 1))
    if not pages:
        raise ValueError("--pages selected no pages")
    return sorted(pages)


def resolve_tool(explicit: str | None, default: str, required: bool = True) -> str | None:
    candidate = explicit or default
    expanded = Path(candidate).expanduser()
    if expanded.is_absolute() or expanded.parent != Path("."):
        found = str(expanded.resolve()) if expanded.is_file() and os.access(expanded, os.X_OK) else None
    else:
        found = shutil.which(candidate)
    if found is None and required:
        raise ValueError(f"required executable not found: {candidate}")
    return found


def run_command(argv: list[str], report: dict[str, Any], timeout: int = 180) -> subprocess.CompletedProcess[str]:
    started = utc_now()
    try:
        result = subprocess.run(argv, capture_output=True, text=True, errors="replace", timeout=timeout, check=False)
        record = {
            "argv": argv,
            "started_at": started,
            "returncode": result.returncode,
            "stdout": result.stdout[:OUTPUT_LIMIT],
            "stderr": result.stderr[:OUTPUT_LIMIT],
        }
    except subprocess.TimeoutExpired as exc:
        result = subprocess.CompletedProcess(argv, 124, "", "timeout")
        record = {"argv": argv, "started_at": started, "returncode": 124, "stdout": "", "stderr": str(exc)}
    report["commands"].append(record)
    return result


def write_json(path: Path, value: dict[str, Any]) -> None:
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def execute(args: argparse.Namespace, report: dict[str, Any]) -> None:
    source = Path(args.input).expanduser().resolve(strict=True)
    out = Path(args.out).expanduser().resolve(strict=False)
    if source.suffix.lower() != ".pdf" or not source.is_file():
        raise ValueError("--input must be an actual PDF file")
    with source.open("rb") as stream:
        if stream.read(5) != b"%PDF-":
            raise ValueError("input lacks a PDF signature")
    if out == source or out in source.parents:
        raise ValueError("output directory must not contain or replace the input PDF")
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ValueError("output directory must be absent or empty; choose a fresh run directory")
    out.mkdir(parents=True, exist_ok=True)
    (out / "pages").mkdir()
    (out / "text").mkdir()
    report.update({
        "input": {"path": str(source), "sha256": sha256_file(source), "size_bytes": source.stat().st_size},
        "output_directory": str(out),
        "dpi": args.dpi,
    })

    pdftotext = resolve_tool(args.pdftotext, "pdftotext")
    pdftoppm = resolve_tool(args.pdftoppm, "pdftoppm")
    pdfinfo = resolve_tool(args.pdfinfo, "pdfinfo", required=False)
    report["tools"] = {"pdftotext": pdftotext, "pdftoppm": pdftoppm, "pdfinfo": pdfinfo}
    assert pdftotext is not None and pdftoppm is not None
    for name, executable in (("pdftotext", pdftotext), ("pdftoppm", pdftoppm)):
        probe = run_command([executable, "-v"], report, timeout=30)
        report["tools"][name] = {"path": executable, "version": (probe.stdout + probe.stderr).strip()}

    page_count: int | None = None
    if pdfinfo:
        probe = run_command([pdfinfo, str(source)], report, timeout=60)
        match = re.search(r"^Pages:\s*(\d+)\s*$", probe.stdout, re.MULTILINE)
        if probe.returncode == 0 and match:
            page_count = int(match.group(1))
        encrypted = re.search(r"^Encrypted:\s*(.+)\s*$", probe.stdout, re.MULTILINE)
        report["pdfinfo"] = {"page_count": page_count, "encrypted": encrypted.group(1) if encrypted else None}
    else:
        report["warnings"].append({"code": "pdfinfo_unavailable", "message": "Page count and encryption metadata were not available from pdfinfo."})

    text_path = out / "paper.txt"
    result = run_command([pdftotext, "-layout", str(source), str(text_path)], report)
    if result.returncode != 0 or not text_path.is_file():
        raise ValueError("pdftotext failed; the PDF may be encrypted, damaged, or unsupported")
    text = text_path.read_text(encoding="utf-8", errors="replace")
    text_pages = text.split("\f")
    if text_pages and not text_pages[-1].strip():
        text_pages.pop()
    if page_count is None:
        page_count = len(text_pages) or None
    report["page_count"] = page_count
    for index, page_text in enumerate(text_pages, 1):
        (out / "text" / f"page-{index:03d}.txt").write_text(page_text, encoding="utf-8")

    selected = parse_pages(args.pages)
    if selected is None:
        if page_count is None or page_count < 1:
            raise ValueError("page count is unknown; supply --pages explicitly")
        selected = list(range(1, page_count + 1))
    if page_count is not None and selected[-1] > page_count:
        raise ValueError(f"selected page {selected[-1]} exceeds PDF page count {page_count}")
    report["selected_pages"] = selected
    report["text_extraction"] = {"path": str(text_path), "page_text_count": len(text_pages), "character_count": len(text)}

    image_only_candidates: list[int] = []
    for page in selected:
        page_text = text_pages[page - 1] if page <= len(text_pages) else ""
        if len(re.sub(r"\s+", "", page_text)) < 20:
            image_only_candidates.append(page)
        destination = out / "pages" / f"page-{page:03d}"
        result = run_command([
            pdftoppm, "-f", str(page), "-l", str(page), "-singlefile", "-png", "-r", str(args.dpi), str(source), str(destination)
        ], report)
        png = destination.with_suffix(".png")
        if result.returncode != 0 or not png.is_file() or png.stat().st_size == 0:
            raise ValueError(f"pdftoppm did not produce a valid nonempty page render for page {page}")
        with Image.open(png) as image:
            image.verify()
        with Image.open(png) as image:
            width, height = image.size
        report["pages"].append({
            "page": page,
            "png": str(png),
            "sha256": sha256_file(png),
            "dimensions_px": [width, height],
            "text_path": str(out / "text" / f"page-{page:03d}.txt") if page <= len(text_pages) else None,
            "text_character_count": len(page_text),
        })
    if image_only_candidates:
        report["warnings"].append({
            "code": "possible_image_only_pages",
            "message": "These pages have little extractable text; inspect the renders and use the provided OCR capability when necessary.",
            "pages": image_only_candidates,
        })
    report["status"] = "complete"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--pages", help="One-based pages/ranges, for example 1,3-6; default all detected pages")
    parser.add_argument("--dpi", type=int, default=140)
    parser.add_argument("--pdftotext")
    parser.add_argument("--pdftoppm")
    parser.add_argument("--pdfinfo")
    args = parser.parse_args()
    report: dict[str, Any] = {
        "schema_version": "1.0", "status": "failed", "started_at": utc_now(), "finished_at": None,
        "input": None, "page_count": None, "selected_pages": [], "pages": [], "commands": [], "warnings": [], "errors": [],
        "scope": "PDF text/page extraction only; figure identity and scientific meaning require source inspection.",
    }
    report_path = Path(args.out).expanduser().resolve(strict=False) / "manifest.json"
    if report_path.exists():
        print(json.dumps({"status": "failed", "errors": [{"code": "report_exists", "message": "An existing extraction manifest is never overwritten"}]}), file=sys.stderr)
        return 1
    try:
        if not 36 <= args.dpi <= 600:
            raise ValueError("--dpi must be between 36 and 600")
        execute(args, report)
    except Exception as exc:
        report["errors"].append({"code": "extract_failed", "message": str(exc), "type": type(exc).__name__})
    report["finished_at"] = utc_now()
    try:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        write_json(report_path, report)
    except OSError as exc:
        print(json.dumps({"status": "failed", "errors": [{"code": "report_write_failed", "message": str(exc)}]}), file=sys.stderr)
        return 1
    summary = {"status": report["status"], "manifest": str(report_path), "page_count": report["page_count"],
               "rendered_pages": len(report["pages"]), "errors": report["errors"], "warnings": report["warnings"]}
    print(json.dumps(summary, ensure_ascii=False), file=sys.stdout if report["status"] == "complete" else sys.stderr)
    return 0 if report["status"] == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
