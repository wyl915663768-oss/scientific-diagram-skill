#!/usr/bin/env python3
"""Create labeled contact sheets from a verified render report and its real PNGs."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import tempfile
from typing import Any

from PIL import Image, ImageDraw, ImageOps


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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--render-report", required=True)
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--columns", type=positive_int, default=3)
    parser.add_argument("--rows", type=positive_int, default=2)
    parser.add_argument("--thumb-width", type=positive_int, default=640)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    try:
        render_path = Path(args.render_report).expanduser().resolve(strict=True)
        render = json.loads(render_path.read_text(encoding="utf-8"))
        if render.get("status") != "complete" or render.get("errors"):
            raise ValueError("render report is not complete")
        pngs = render.get("pngs")
        if not isinstance(pngs, list) or not pngs:
            raise ValueError("render report contains no PNG records")
        out_dir = Path(args.out_dir).expanduser().resolve(strict=False)
        report_path = out_dir / "contact-sheet-report.json"
        expected_paths = [out_dir / f"sheet-{index:03d}.png" for index in range(1, math.ceil(len(pngs) / (args.columns * args.rows)) + 1)]
        if not args.force and (report_path.exists() or any(path.exists() for path in expected_paths)):
            raise ValueError("contact-sheet outputs exist; use --force deliberately")
        out_dir.mkdir(parents=True, exist_ok=True)
        per_sheet = args.columns * args.rows
        pad, label_height = 18, 34
        cell_image_height = round(args.thumb_width * 0.75)
        cell_width = args.thumb_width + 2 * pad
        cell_height = cell_image_height + label_height + 2 * pad
        sheets = []
        for sheet_index, start in enumerate(range(0, len(pngs), per_sheet), 1):
            group = pngs[start:start + per_sheet]
            rows_used = math.ceil(len(group) / args.columns)
            canvas = Image.new("RGB", (args.columns * cell_width, rows_used * cell_height), "#e9ecef")
            draw = ImageDraw.Draw(canvas)
            mappings = []
            for offset, item in enumerate(group):
                source = Path(item["path"]).expanduser().resolve(strict=True)
                with Image.open(source) as image:
                    image.load()
                    rgb = image.convert("RGB")
                    contained = ImageOps.contain(rgb, (args.thumb_width, cell_image_height), Image.Resampling.LANCZOS)
                column, row = offset % args.columns, offset // args.columns
                cell_x, cell_y = column * cell_width, row * cell_height
                x = cell_x + pad + (args.thumb_width - contained.width) // 2
                y = cell_y + pad + label_height + (cell_image_height - contained.height) // 2
                canvas.paste(contained, (x, y))
                page = start + offset + 1
                draw.text((cell_x + pad, cell_y + pad), f"Slide {page}", fill="#111111")
                draw.rectangle((cell_x + pad, cell_y + pad + label_height,
                                cell_x + pad + args.thumb_width, cell_y + pad + label_height + cell_image_height),
                               outline="#6c757d", width=2)
                mappings.append({"slide_number": page, "source_png": str(source), "source_sha256": sha256_file(source)})
            output = out_dir / f"sheet-{sheet_index:03d}.png"
            canvas.save(output, format="PNG")
            sheets.append({"path": str(output), "sha256": sha256_file(output), "pixel_size": list(canvas.size),
                           "slides": mappings})
        report = {
            "schema_version": "1.0",
            "status": "complete",
            "render_report": str(render_path),
            "render_deck_sha256": render.get("deck_sha256"),
            "columns": args.columns,
            "rows": args.rows,
            "thumb_width": args.thumb_width,
            "sheets": sheets,
            "scope": "Sequence triage only; inspect full-resolution individual PNGs for dense figures and final legibility.",
        }
        atomic_json(report_path, report)
        print(json.dumps({"status": "complete", "sheets": len(sheets), "report": str(report_path)}, ensure_ascii=False))
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "failed", "errors": [{"message": str(exc)}]}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
