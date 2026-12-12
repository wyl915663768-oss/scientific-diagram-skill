#!/usr/bin/env python3
"""Render one real PDF page and optionally crop a source-faithful PNG asset."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from typing import Any

from PIL import Image


class CLIError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise CLIError(message)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def positive_int(value: str) -> int:
    parsed = int(value)
    if parsed <= 0:
        raise argparse.ArgumentTypeError("must be greater than zero")
    return parsed


def main() -> int:
    parser = Parser(description=__doc__)
    parser.add_argument("--pdf", required=True)
    parser.add_argument("--page", type=positive_int, required=True, help="One-based PDF page number")
    parser.add_argument("--out", required=True, help="Output PNG")
    parser.add_argument("--report", required=True)
    parser.add_argument("--dpi", type=positive_int, default=300)
    parser.add_argument("--pdftoppm", default="pdftoppm")
    parser.add_argument("--timeout-seconds", type=positive_int, default=120,
                        help="pdftoppm process timeout (default: 120)")
    parser.add_argument("--crop", nargs=4, type=float, metavar=("X", "Y", "W", "H"),
                        help="Normalized source-page crop; omit to retain the full page")
    parser.add_argument("--force", action="store_true")
    report_path: Path | None = None
    report_safe = False
    report: dict[str, Any] = {"schema_version": "1.0", "status": "failed", "errors": [], "warnings": []}
    try:
        args = parser.parse_args()
        pdf = Path(args.pdf).expanduser().resolve(strict=True)
        output = Path(args.out).expanduser().resolve(strict=False)
        report_path = Path(args.report).expanduser().resolve(strict=False)
        if len({pdf, output, report_path}) != 3:
            raise ValueError("PDF, PNG output, and report paths must be distinct")
        if output.suffix.lower() != ".png":
            raise ValueError("output must have a .png extension")
        if not args.force and (output.exists() or report_path.exists()):
            raise ValueError("output/report exists; use --force deliberately")
        report_safe = True
        with pdf.open("rb") as stream:
            if stream.read(5) != b"%PDF-":
                raise ValueError("input does not have a PDF signature")
        crop = args.crop
        if crop is not None:
            x, y, w, h = crop
            if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > 1 or y + h > 1:
                raise ValueError("normalized crop requires x,y >= 0; w,h > 0; x+w,y+h <= 1")
        executable = shutil.which(args.pdftoppm) if not Path(args.pdftoppm).is_file() else args.pdftoppm
        if not executable:
            raise ValueError("pdftoppm was not found; supply --pdftoppm or add it to PATH")
        report.update({
            "source": {"path": str(pdf), "sha256": sha256_file(pdf), "page": args.page},
            "dpi": args.dpi,
            "timeout_seconds": args.timeout_seconds,
            "crop_normalized": crop,
            "tool": {"path": str(Path(executable).resolve()), "name": "pdftoppm"},
            "output": {"path": str(output)},
            "scope": "Rasterized source page only; crop adequacy and legibility require visual review.",
        })
        output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="pdf-source-asset-") as temporary_name:
            temporary = Path(temporary_name)
            prefix = temporary / "page"
            command = [str(executable), "-f", str(args.page), "-l", str(args.page), "-singlefile",
                       "-png", "-r", str(args.dpi), str(pdf), str(prefix)]
            report["command"] = command
            completed = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                       text=True, errors="replace", timeout=args.timeout_seconds, check=False)
            report["process"] = {"returncode": completed.returncode, "stdout": completed.stdout[-10000:],
                                 "stderr": completed.stderr[-10000:]}
            rendered = prefix.with_suffix(".png")
            if completed.returncode != 0 or not rendered.is_file():
                raise ValueError(f"pdftoppm failed with return code {completed.returncode}")
            with Image.open(rendered) as image:
                image.load()
                full_size = image.size
                report["full_page_pixel_size"] = list(full_size)
                if crop is None:
                    shutil.copyfile(rendered, output)
                    report["crop_pixels"] = None
                else:
                    x, y, w, h = crop
                    left = round(x * full_size[0])
                    top = round(y * full_size[1])
                    right = round((x + w) * full_size[0])
                    bottom = round((y + h) * full_size[1])
                    if right <= left or bottom <= top:
                        raise ValueError("crop collapsed to an empty pixel region")
                    cropped = image.crop((left, top, right, bottom))
                    cropped.save(output, format="PNG")
                    report["crop_pixels"] = [left, top, right, bottom]
        with Image.open(output) as check:
            check.verify()
        with Image.open(output) as check:
            check.load()
        with Image.open(output) as check:
            report["output"].update({"sha256": sha256_file(output), "pixel_size": list(check.size),
                                     "bytes": output.stat().st_size, "format": check.format})
        report["status"] = "complete"
        atomic_json(report_path, report)
        print(json.dumps({"status": "complete", "output": str(output), "report": str(report_path)}, ensure_ascii=False))
        return 0
    except (CLIError, OSError, ValueError, subprocess.TimeoutExpired) as exc:
        report["errors"].append({"code": "asset_extraction_failed", "message": str(exc)})
        if report_path is not None and report_safe:
            try:
                atomic_json(report_path, report)
            except OSError:
                pass
        print(json.dumps({"status": "failed", "errors": report["errors"]}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
