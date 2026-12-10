#!/usr/bin/env python3
"""Render PPTX to a real PDF and per-slide PNGs with LibreOffice + Poppler.

No rendering is simulated. A missing converter produces a nonzero exit and an
explicit report; the editable PPTX remains available for honest partial delivery.

Usage: python3 render_deck.py --input deck.pptx --out /app/output/deck --dpi 120
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def run(command: list[str]) -> subprocess.CompletedProcess:
    result = subprocess.run(command, text=True, capture_output=True)
    if result.returncode:
        raise RuntimeError(f"{command[0]} failed ({result.returncode}): {result.stderr.strip()[-1200:]}")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path, help="Output basename without extension")
    parser.add_argument("--dpi", type=int, default=120, help="Inspection raster resolution")
    args = parser.parse_args()
    source = args.input.resolve()
    if not source.is_file():
        raise ValueError(f"PPTX does not exist: {source}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    report_path = args.out.with_suffix(".render.json")
    office = shutil.which("soffice") or shutil.which("libreoffice")
    pdftoppm = shutil.which("pdftoppm")
    report = {"schema": "pptx-render/v1", "input": str(source), "input_sha256": sha256(source),
              "office": office, "pdftoppm": pdftoppm, "outputs": {}, "warnings": []}
    if not office or not pdftoppm:
        report["error"] = "Both LibreOffice/soffice and Poppler pdftoppm are required; use the platform office-renderer if absent"
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2), file=sys.stderr)
        return 2
    try:
        report["office_version"] = run([office, "--version"]).stdout.strip()
        with tempfile.TemporaryDirectory(prefix="ppt-render-") as temporary:
            run([office, "--headless", "--convert-to", "pdf", "--outdir", temporary, str(source)])
            produced = Path(temporary) / source.with_suffix(".pdf").name
            if not produced.is_file():
                raise RuntimeError("LibreOffice returned success but produced no PDF")
            pdf = args.out.with_suffix(".pdf")
            shutil.copy2(produced, pdf)
        if pdf.read_bytes()[:5] != b"%PDF-":
            raise RuntimeError("Rendered output is not a valid PDF")
        report["outputs"]["pdf"] = {"path": str(pdf.resolve()), "bytes": pdf.stat().st_size,
                                    "sha256": sha256(pdf)}
        slides_dir = args.out.parent / f"{args.out.name}_slides"
        slides_dir.mkdir(exist_ok=True)
        run([pdftoppm, "-png", "-r", str(args.dpi), str(pdf), str(slides_dir / "slide")])
        pngs = sorted(slides_dir.glob("slide-*.png"), key=lambda p: int(p.stem.split("-")[-1]))
        if not pngs:
            raise RuntimeError("pdftoppm produced no slide PNGs")
        report["outputs"]["slides_dir"] = str(slides_dir.resolve())
        report["outputs"]["pngs"] = [{"path": str(png.resolve()), "bytes": png.stat().st_size,
                                      "sha256": sha256(png)} for png in pngs]
        report["rendered_slide_count"] = len(pngs)
        report["required_next_step"] = "Inspect every slide PNG for overflow, missing images, font substitution and stale template content"
    except Exception as exc:  # noqa: BLE001
        report["error"] = f"{type(exc).__name__}: {exc}"
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2), file=sys.stderr)
        return 2
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError) as exc:
        print(f"render_deck: {exc}", file=sys.stderr)
        raise SystemExit(2)
