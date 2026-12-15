#!/usr/bin/env python3
"""Crop a source image without resampling and retain its provenance and geometry."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

from PIL import Image


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_box(value: str) -> tuple[int, int, int, int]:
    try:
        parts = tuple(int(item.strip()) for item in value.split(","))
    except ValueError as exc:
        raise ValueError("--box-px must be left,top,right,bottom with integer pixels") from exc
    if len(parts) != 4:
        raise ValueError("--box-px must contain exactly four integers")
    return parts


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--box-px", required=True, help="left,top,right,bottom in source pixels; right/bottom excluded")
    parser.add_argument("--source-id", required=True)
    parser.add_argument("--locator", required=True)
    parser.add_argument("--report", help="Default: OUTPUT.json")
    args = parser.parse_args()
    source = Path(args.input).expanduser().resolve(strict=False)
    output = Path(args.output).expanduser().resolve(strict=False)
    report_path = Path(args.report).expanduser().resolve(strict=False) if args.report else output.with_suffix(".json")
    report = {"schema_version": "1.0", "status": "failed", "errors": []}
    if source == output or source == report_path or output == report_path or report_path.exists():
        print(json.dumps({"status": "failed", "errors": [{"code": "unsafe_output", "message": "Paths must be distinct and an existing report is never overwritten"}]}), file=sys.stderr)
        return 1
    try:
        if output.exists():
            raise ValueError("output image already exists; choose a new versioned path")
        if not source.is_file() or not args.source_id.strip() or not args.locator.strip():
            raise ValueError("source image, source ID, and precise locator are required")
        box = parse_box(args.box_px)
        with Image.open(source) as image:
            image.load()
            width, height = image.size
            left, top, right, bottom = box
            if not (0 <= left < right <= width and 0 <= top < bottom <= height):
                raise ValueError(f"crop {box} is outside source dimensions {(width, height)}")
            cropped = image.crop(box)
            if cropped.width < 1 or cropped.height < 1:
                raise ValueError("crop produced an empty image")
            output.parent.mkdir(parents=True, exist_ok=True)
            descriptor, temporary_name = tempfile.mkstemp(prefix=f".{output.stem}.", suffix=".png", dir=output.parent)
            os.close(descriptor)
            temporary = Path(temporary_name)
            try:
                cropped.save(temporary, format="PNG")
                with Image.open(temporary) as check:
                    check.verify()
                os.replace(temporary, output)
            finally:
                if temporary.exists():
                    temporary.unlink()
        report.update({
            "status": "complete",
            "source_id": args.source_id,
            "locator": args.locator,
            "input": {"path": str(source), "sha256": sha256_file(source), "dimensions_px": [width, height]},
            "transform": {"operation": "crop_only", "box_px": list(box), "resampled": False, "retouched": False},
            "output": {"path": str(output), "sha256": sha256_file(output), "dimensions_px": [right - left, bottom - top]},
        })
    except Exception as exc:
        report["errors"].append({"code": "crop_failed", "message": str(exc), "type": type(exc).__name__})
    try:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    except OSError as exc:
        print(json.dumps({"status": "failed", "errors": [{"code": "report_write_failed", "message": str(exc)}]}), file=sys.stderr)
        return 1
    print(json.dumps({"status": report["status"], "output": str(output), "report": str(report_path), "errors": report["errors"]}, ensure_ascii=False),
          file=sys.stdout if report["status"] == "complete" else sys.stderr)
    return 0 if report["status"] == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
