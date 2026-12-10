#!/usr/bin/env python3
"""Export an existing SVG to real PNG/PDF files and record an export report.

No renderer is bundled or silently simulated. The first available backend is
used: CairoSVG (Python), rsvg-convert, or Inkscape. If none is installed, the
script exits nonzero and the SVG remains the honest editable deliverable.

Usage:
  python3 export_svg.py --input figure.svg --out /app/output/figure --dpi 300
  python3 export_svg.py --input figure.svg --out figure --formats png
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import struct
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

MM_PER_INCH = 25.4


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def length_inches(value: str | None, viewbox: float) -> float:
    if not value:
        return viewbox / 96.0
    match = re.fullmatch(r"\s*([0-9.]+)\s*(mm|cm|in|pt|pc|px)?\s*", value)
    if not match:
        return viewbox / 96.0
    number = float(match.group(1))
    unit = match.group(2) or "px"
    factor = {"in": 1.0, "mm": 1 / MM_PER_INCH, "cm": 10 / MM_PER_INCH,
              "pt": 1 / 72.0, "pc": 1 / 6.0, "px": 1 / 96.0}[unit]
    return number * factor


def svg_dimensions(path: Path) -> tuple[float, float, bool]:
    root = ET.parse(path).getroot()
    view = [float(v) for v in re.split(r"[\s,]+", (root.get("viewBox") or "").strip()) if v]
    vw, vh = (view[2], view[3]) if len(view) == 4 else (1200.0, 800.0)
    width, height = root.get("width"), root.get("height")
    physical = bool(width and height and not width.endswith("%") and not height.endswith("%"))
    return length_inches(width, vw), length_inches(height, vh), physical


def png_size(path: Path) -> list[int]:
    with path.open("rb") as stream:
        header = stream.read(24)
    if len(header) != 24 or header[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("Output is not a valid PNG")
    return list(struct.unpack(">II", header[16:24]))


def run(command: list[str]) -> None:
    result = subprocess.run(command, text=True, capture_output=True)
    if result.returncode:
        raise RuntimeError(f"Command failed ({result.returncode}): {command[0]}: {result.stderr.strip()[-800:]}")


def backend_version(name: str, module=None) -> str:
    if name == "cairosvg":
        return str(module.__version__)
    executable = "rsvg-convert" if name == "rsvg-convert" else "inkscape"
    result = subprocess.run([executable, "--version"], text=True, capture_output=True)
    lines = (result.stdout or result.stderr).strip().splitlines()
    return lines[0] if result.returncode == 0 and lines else "version unavailable"


def convert(backend: str, module, source: Path, target: Path, fmt: str,
            width_px: int, height_px: int, dpi: int) -> str:
    if fmt == "eps":
        inkscape = shutil.which("inkscape")
        if not inkscape:
            raise RuntimeError("EPS export requires the Inkscape CLI; no EPS file was produced")
        run([inkscape, str(source), "--export-type=eps", f"--export-filename={target}"])
        return "inkscape"
    if fmt == "tiff":
        try:
            from PIL import Image
        except ImportError as exc:
            raise RuntimeError("TIFF export requires Pillow; install Pillow and a PNG renderer") from exc
        intermediate = target.with_suffix(".render.png")
        try:
            convert(backend, module, source, intermediate, "png", width_px, height_px, dpi)
            with Image.open(intermediate) as image:
                image.save(target, format="TIFF", dpi=(dpi, dpi))
        finally:
            intermediate.unlink(missing_ok=True)
        return f"{backend}+Pillow"
    if backend == "cairosvg":
        function = module.svg2png if fmt == "png" else module.svg2pdf
        kwargs = {"url": str(source), "write_to": str(target)}
        if fmt == "png":
            kwargs.update(output_width=width_px, output_height=height_px)
        function(**kwargs)
    elif backend == "rsvg-convert":
        command = ["rsvg-convert", "-f", fmt, "-o", str(target)]
        if fmt == "png":
            command += ["-d", str(dpi), "-p", str(dpi), "-w", str(width_px), "-h", str(height_px)]
        run(command + [str(source)])
    else:
        command = ["inkscape", str(source), f"--export-type={fmt}", f"--export-filename={target}"]
        if fmt == "png":
            command.append(f"--export-dpi={dpi}")
        run(command)
    return backend


def select_backend():
    try:
        import cairosvg
        return "cairosvg", cairosvg
    except ImportError:
        pass
    for name in ("rsvg-convert", "inkscape"):
        if shutil.which(name):
            return name, None
    return None, None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path, help="Output basename without extension")
    parser.add_argument("--formats", nargs="+", choices=("png", "pdf", "eps", "tiff"), default=["png", "pdf"])
    parser.add_argument("--dpi", type=int, default=300)
    args = parser.parse_args()
    source = args.input.resolve()
    if not source.is_file():
        raise ValueError(f"Input SVG not found: {source}")
    root = ET.parse(source).getroot()
    if root.tag.rsplit("}", 1)[-1] != "svg":
        raise ValueError("Input document root is not SVG")
    if args.dpi < 72:
        raise ValueError("dpi below 72 is refused; use at least 300 for publication previews")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    report_path = args.out.with_suffix(".export.json")
    width_in, height_in, physical = svg_dimensions(source)
    width_px, height_px = round(width_in * args.dpi), round(height_in * args.dpi)
    backend, module = select_backend()
    report = {
        "schema": "svg-export/v1", "input": str(source), "backend": backend,
        "backend_version": backend_version(backend, module) if backend else None,
        "requested_dpi": args.dpi, "physical_size_declared": physical,
        "size_inches": [width_in, height_in], "outputs": {}, "output_backends": {}, "warnings": [],
    }
    if not physical:
        report["warnings"].append("SVG has no explicit physical dimensions; output size was inferred from viewBox at 96 CSS dpi")
    if not backend:
        report["error"] = "No SVG renderer found: install CairoSVG, rsvg-convert, or Inkscape, or use the platform renderer"
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2), file=sys.stderr)
        return 2

    failures: list[str] = []
    for fmt in args.formats:
        target = args.out.with_suffix(f".{fmt}")
        try:
            # Never let a previous successful export masquerade as the result of
            # a conversion that fails during this run.
            target.unlink(missing_ok=True)
            used_backend = convert(backend, module, source, target, fmt, width_px, height_px, args.dpi)
            record = {"path": str(target.resolve()), "bytes": target.stat().st_size,
                      "sha256": sha256(target)}
            if fmt == "png":
                actual = png_size(target)
                record["pixels"] = actual
                if actual != [width_px, height_px]:
                    report["warnings"].append(f"Backend produced {actual}, requested {[width_px, height_px]}")
            elif fmt == "tiff":
                try:
                    from PIL import Image
                    with Image.open(target) as image:
                        record["pixels"] = list(image.size)
                        record["dpi_metadata"] = image.info.get("dpi")
                except Exception as exc:  # noqa: BLE001
                    failures.append(f"tiff inspect: {type(exc).__name__}: {exc}")
            report["outputs"][fmt] = record
            report["output_backends"][fmt] = used_backend
        except Exception as exc:  # noqa: BLE001 — record which export failed
            target.unlink(missing_ok=True)
            failures.append(f"{fmt}: {type(exc).__name__}: {exc}")
    if failures:
        report["errors"] = failures
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 2 if failures else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, ET.ParseError) as exc:
        print(f"export_svg: {exc}", file=sys.stderr)
        raise SystemExit(2)
