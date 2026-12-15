#!/usr/bin/env python3
"""Create a labeled overview from verified slide PNGs; individual slides still require review."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import tempfile

from PIL import Image, ImageDraw


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--render-report", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--columns", type=int, default=3)
    parser.add_argument("--thumb-width", type=int, default=480)
    parser.add_argument("--report", help="Default: OUT.json")
    args = parser.parse_args()
    render_path = Path(args.render_report).expanduser().resolve(strict=False)
    output = Path(args.out).expanduser().resolve(strict=False)
    report_path = Path(args.report).expanduser().resolve(strict=False) if args.report else output.with_suffix(".json")
    report = {"status": "failed", "errors": [], "scope": "Overview aid only; not a substitute for full-resolution per-slide inspection."}
    if output == report_path or report_path.exists():
        print(json.dumps({"status": "failed", "errors": [{"code": "unsafe_output", "message": "Paths must be distinct and an existing report is never overwritten"}]}), file=sys.stderr)
        return 1
    try:
        if args.columns < 1 or args.columns > 8 or not 160 <= args.thumb_width <= 1200:
            raise ValueError("columns must be 1..8 and thumb width 160..1200")
        if output.exists():
            raise ValueError("choose a new contact-sheet output path")
        render = json.loads(render_path.read_text(encoding="utf-8"))
        if render.get("status") != "complete" or not isinstance(render.get("pngs"), list) or not render["pngs"]:
            raise ValueError("a complete render report with slide PNGs is required")
        records = sorted(render["pngs"], key=lambda item: item["page_number"])
        images: list[Image.Image] = []
        for record in records:
            path = Path(record["path"])
            with Image.open(path) as source:
                source.load()
                if source.format != "PNG":
                    raise ValueError(f"not a PNG: {path}")
                images.append(source.convert("RGB"))
        margin, label_height = 20, 30
        ratios = [image.height / image.width for image in images]
        thumb_height = max(1, round(args.thumb_width * max(ratios)))
        rows = math.ceil(len(images) / args.columns)
        canvas = Image.new("RGB", (
            margin + args.columns * (args.thumb_width + margin),
            margin + rows * (thumb_height + label_height + margin),
        ), "#d9d9d9")
        draw = ImageDraw.Draw(canvas)
        for index, image in enumerate(images):
            row, column = divmod(index, args.columns)
            x = margin + column * (args.thumb_width + margin)
            y = margin + row * (thumb_height + label_height + margin)
            contained = image.copy()
            contained.thumbnail((args.thumb_width, thumb_height), Image.Resampling.LANCZOS)
            px = x + (args.thumb_width - contained.width) // 2
            py = y + (thumb_height - contained.height) // 2
            canvas.paste(contained, (px, py))
            draw.text((x, y + thumb_height + 6), f"Slide {records[index]['page_number']}", fill="#111111")
        output.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_name = tempfile.mkstemp(prefix=f".{output.stem}.", suffix=".png", dir=output.parent)
        os.close(descriptor)
        temporary = Path(temporary_name)
        try:
            canvas.save(temporary, format="PNG")
            os.replace(temporary, output)
        finally:
            if temporary.exists():
                temporary.unlink()
        report.update({
            "status": "complete",
            "render_report": str(render_path),
            "deck_sha256": render.get("deck_sha256"),
            "slide_count": len(images),
            "output": {"path": str(output), "sha256": sha256_file(output), "dimensions_px": list(canvas.size)},
        })
    except Exception as exc:
        report["errors"].append({"code": "contact_sheet_failed", "message": str(exc), "type": type(exc).__name__})
    try:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    except OSError as exc:
        print(json.dumps({"status": "failed", "errors": [{"code": "report_write_failed", "message": str(exc)}]}), file=sys.stderr)
        return 1
    print(json.dumps({"status": report["status"], "output": str(output), "errors": report["errors"]}, ensure_ascii=False),
          file=sys.stdout if report["status"] == "complete" else sys.stderr)
    return 0 if report["status"] == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
