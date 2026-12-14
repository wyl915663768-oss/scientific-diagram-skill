#!/usr/bin/env python3
"""Export real PNG/PDF files from SVG with available renderers and a bounded report."""

import argparse
import hashlib
import importlib
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
import zlib


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def png_dimensions(path):
    data = Path(path).read_bytes()
    if len(data) < 45 or data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("invalid PNG signature or truncated file")
    offset = 8
    dimensions = None
    saw_idat = False
    saw_iend = False
    while offset + 12 <= len(data):
        length = struct.unpack(">I", data[offset:offset + 4])[0]
        kind = data[offset + 4:offset + 8]
        end = offset + 12 + length
        if end > len(data):
            raise ValueError("truncated PNG chunk")
        payload = data[offset + 8:offset + 8 + length]
        expected_crc = struct.unpack(">I", data[offset + 8 + length:end])[0]
        if zlib.crc32(kind + payload) & 0xFFFFFFFF != expected_crc:
            raise ValueError(f"PNG CRC mismatch in {kind.decode('latin1')} chunk")
        if kind == b"IHDR":
            if offset != 8 or length != 13:
                raise ValueError("invalid PNG IHDR")
            dimensions = struct.unpack(">II", payload[:8])
            if dimensions[0] == 0 or dimensions[1] == 0:
                raise ValueError("zero PNG dimension")
        elif kind == b"IDAT":
            saw_idat = True
        elif kind == b"IEND":
            if length != 0 or end != len(data):
                raise ValueError("invalid PNG IEND or trailing data")
            saw_iend = True
        offset = end
        if saw_iend:
            break
    if dimensions is None or not saw_idat or not saw_iend:
        raise ValueError("PNG lacks required IHDR, IDAT, or IEND")
    return dimensions


def pdf_check(path):
    data = Path(path).read_bytes()
    if not data.startswith(b"%PDF-") or b"%%EOF" not in data[-2048:]:
        raise ValueError("invalid PDF header or missing EOF marker")
    return {"bytes": len(data)}


def svg_length_px(value, attribute):
    match = re.fullmatch(r"\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)\s*(px|pt|pc|in|mm|cm)?\s*", str(value or ""))
    if not match:
        raise ValueError(f"SVG {attribute} must be an absolute length in px, pt, pc, in, mm, or cm")
    number = float(match.group(1))
    unit = match.group(2) or "px"
    factors = {"px": 1.0, "pt": 96 / 72, "pc": 16.0, "in": 96.0, "mm": 96 / 25.4, "cm": 96 / 2.54}
    result = number * factors[unit]
    if not math.isfinite(result) or result <= 0:
        raise ValueError(f"SVG {attribute} must be positive and finite")
    return result


def preflight_svg(path):
    raw = Path(path).read_bytes()
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise ValueError("DTD/entity declarations are not accepted")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise ValueError(f"invalid SVG XML: {exc}") from exc
    if root.tag.rsplit("}", 1)[-1].lower() != "svg":
        raise ValueError("input root is not SVG")
    for element in root.iter():
        tag = element.tag.rsplit("}", 1)[-1].lower()
        if tag in {"script", "foreignobject"}:
            raise ValueError("active SVG content is not accepted")
        for name, value in element.attrib.items():
            attribute = name.rsplit("}", 1)[-1].lower()
            lowered = str(value).strip().lower()
            if attribute.startswith("on") or "javascript:" in lowered:
                raise ValueError("event handlers and script URLs are not accepted")
            if attribute in {"href", "src"} and lowered and not lowered.startswith(("#", "data:")):
                raise ValueError("external SVG references must be embedded before export")
    view_box = root.get("viewBox")
    values = None
    if view_box:
        try:
            values = [float(item) for item in view_box.replace(",", " ").split()]
        except ValueError as exc:
            raise ValueError("SVG viewBox must be numeric") from exc
        if len(values) != 4 or any(not math.isfinite(item) for item in values) or values[2] <= 0 or values[3] <= 0:
            raise ValueError("SVG viewBox must contain four finite values with positive width/height")
    raw_width, raw_height = root.get("width"), root.get("height")
    if raw_width is not None:
        width = svg_length_px(raw_width, "width")
    if raw_height is not None:
        height = svg_length_px(raw_height, "height")
    if raw_width is None and raw_height is None:
        if values is None:
            raise ValueError("SVG needs a valid viewBox or absolute width/height for export-dimension checks")
        width, height = values[2], values[3]
    elif raw_width is None:
        if values is None:
            raise ValueError("SVG width is required when height has no viewBox aspect ratio")
        width = height * values[2] / values[3]
    elif raw_height is None:
        if values is None:
            raise ValueError("SVG height is required when width has no viewBox aspect ratio")
        height = width * values[3] / values[2]
    return {"width_user": width, "height_user": height, "view_box": view_box,
            "view_box_width": values[2] if values else None, "view_box_height": values[3] if values else None}


def pdf_tool_inspection(path):
    result = {"fonts_status": "not_checked", "fonts": [], "all_fonts_embedded": None}
    executable = shutil.which("pdfinfo")
    if executable:
        completed = subprocess.run([executable, str(path)], capture_output=True, text=True, timeout=60, check=False)
        if completed.returncode != 0:
            raise RuntimeError(f"pdfinfo failed: {(completed.stderr or completed.stdout)[-1000:]}")
        result["pdfinfo_returncode"] = 0
        pages = re.search(r"^Pages:\s+(\d+)", completed.stdout, flags=re.M)
        size = re.search(r"^Page size:\s+([0-9.]+)\s+x\s+([0-9.]+)\s+pts", completed.stdout, flags=re.M)
        if pages:
            result["pages"] = int(pages.group(1))
        if size:
            result["page_size_pts"] = [float(size.group(1)), float(size.group(2))]
    else:
        result["pdfinfo_status"] = "not_checked"
    executable = shutil.which("pdffonts")
    if executable:
        completed = subprocess.run([executable, str(path)], capture_output=True, text=True, timeout=60, check=False)
        if completed.returncode != 0:
            raise RuntimeError(f"pdffonts failed: {(completed.stderr or completed.stdout)[-1000:]}")
        fonts = []
        for line in completed.stdout.splitlines():
            match = re.match(r"^(\S+)\s+.*\s+(yes|no)\s+(yes|no)\s+(yes|no)\s+\d+\s+\d+\s*$", line.strip())
            if match:
                fonts.append({"name": match.group(1), "embedded": match.group(2) == "yes",
                              "subset": match.group(3) == "yes", "unicode": match.group(4) == "yes"})
        result["fonts"] = fonts
        result["fonts_status"] = "checked"
        result["all_fonts_embedded"] = bool(fonts) and all(item["embedded"] for item in fonts)
        result["pdffonts_returncode"] = 0
    return result


def assert_distinct_paths(named_paths):
    resolved = [(name, Path(path).resolve()) for name, path in named_paths]
    for index, (first_name, first_path) in enumerate(resolved):
        for second_name, second_path in resolved[index + 1:]:
            if first_path == second_path:
                raise ValueError(f"{first_name} and {second_name} must be distinct paths")
            if first_path.exists() and second_path.exists() and os.path.samefile(first_path, second_path):
                raise ValueError(f"{first_name} and {second_name} refer to the same file")


def run_command(command, timeout):
    if timeout <= 0:
        raise TimeoutError("export time budget expired")
    completed = subprocess.run(command, text=True, capture_output=True, timeout=timeout, check=False)
    return {
        "command": command,
        "returncode": completed.returncode,
        "stdout": completed.stdout[-4000:],
        "stderr": completed.stderr[-4000:]
    }


def choose_renderer():
    requested = os.environ.get("SVG_RENDERER")
    available = {}
    probe_errors = {}
    for name in ("inkscape", "rsvg-convert"):
        executable = shutil.which(name)
        if executable:
            available[name] = executable
    if requested in {"inkscape", "rsvg-convert"}:
        if requested not in available:
            raise ValueError(f"SVG_RENDERER={requested!r} is unavailable; detected: {sorted(available)}")
        return requested, available, probe_errors
    try:
        module = importlib.import_module("cairosvg")
        available["cairosvg"] = getattr(module, "__version__", "unknown")
    except (ImportError, OSError) as exc:
        probe_errors["cairosvg"] = str(exc)
    if requested:
        if requested not in available:
            detail = probe_errors.get(requested)
            suffix = f": {detail}" if detail else f"; detected: {sorted(available)}"
            raise ValueError(f"SVG_RENDERER={requested!r} is unavailable{suffix}")
        return requested, available, probe_errors
    for name in ("cairosvg", "inkscape", "rsvg-convert"):
        if name in available:
            return name, available, probe_errors
    raise ValueError("no supported SVG renderer; need CairoSVG, Inkscape, or rsvg-convert")


def render_one(renderer, source, target, fmt, dpi, timeout, geometry):
    target = Path(target)
    temporary = None
    try:
        if timeout <= 0:
            raise TimeoutError("export time budget expired")
        with tempfile.NamedTemporaryFile(prefix=target.stem + "-", suffix="." + fmt,
                                         dir=target.parent, delete=False) as handle:
            temporary = Path(handle.name)
        if renderer == "cairosvg":
            code = (
                "import cairosvg, sys; "
                "source, target, fmt, dpi = sys.argv[1:]; "
                "fn = cairosvg.svg2png if fmt == 'png' else cairosvg.svg2pdf; "
                "fn(url=source, write_to=target, dpi=float(dpi)); "
                "print(getattr(cairosvg, '__version__', 'unknown'))"
            )
            command = [sys.executable, "-c", code, str(source), str(temporary), fmt, str(dpi)]
            detail = run_command(command, timeout)
            detail["renderer"] = "cairosvg"
            if detail["returncode"] != 0:
                raise RuntimeError(f"CairoSVG exited {detail['returncode']}: {detail['stderr']}")
        elif renderer == "inkscape":
            executable = shutil.which("inkscape")
            command = [executable, str(source), f"--export-type={fmt}", f"--export-filename={temporary}"]
            if fmt == "png":
                command.append(f"--export-dpi={dpi}")
            detail = run_command(command, timeout)
            if detail["returncode"] != 0:
                raise RuntimeError(f"Inkscape exited {detail['returncode']}: {detail['stderr']}")
        else:
            executable = shutil.which("rsvg-convert")
            command = [executable, "-f", fmt, "-o", str(temporary)]
            if fmt == "png":
                command.extend(["-d", str(dpi), "-p", str(dpi)])
            command.append(str(source))
            detail = run_command(command, timeout)
            if detail["returncode"] != 0:
                raise RuntimeError(f"rsvg-convert exited {detail['returncode']}: {detail['stderr']}")
        if not temporary.exists() or temporary.stat().st_size == 0:
            raise RuntimeError("renderer produced no nonempty output")
        if fmt == "png":
            dimensions = png_dimensions(temporary)
            expected = [max(1, round(geometry["width_user"] * dpi / 96)), max(1, round(geometry["height_user"] * dpi / 96))]
            dimension_match = all(abs(actual - target) <= 1 for actual, target in zip(dimensions, expected))
            inspection = {"width_px": dimensions[0], "height_px": dimensions[1],
                          "expected_width_px": expected[0], "expected_height_px": expected[1],
                          "requested_dpi": dpi, "dimension_matches_requested_dpi": dimension_match}
            if not dimension_match:
                raise RuntimeError(f"PNG dimensions {dimensions} do not match SVG canvas at {dpi} dpi; expected approximately {expected}")
        else:
            inspection = pdf_check(temporary)
            inspection.update(pdf_tool_inspection(temporary))
            page_size = inspection.get("page_size_pts")
            if page_size:
                expected_points = [geometry["width_user"] * 72 / 96, geometry["height_user"] * 72 / 96]
                inspection["expected_page_size_pts"] = expected_points
                inspection["page_size_matches_svg"] = all(abs(actual - expected) <= 1 for actual, expected in zip(page_size, expected_points))
                if not inspection["page_size_matches_svg"]:
                    raise RuntimeError(f"PDF page size {page_size} pts differs from SVG canvas expectation {expected_points} pts")
        os.replace(temporary, target)
        temporary = None
        return {
            "format": fmt, "status": "complete", "path": str(target),
            "renderer": renderer, "detail": detail, "bytes": target.stat().st_size,
            "sha256": sha256(target), "inspection": inspection
        }
    except Exception as exc:
        return {"format": fmt, "status": "failed", "path": str(target), "renderer": renderer, "error": str(exc)}
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--basename", required=True)
    parser.add_argument("--png", action="store_true")
    parser.add_argument("--pdf", action="store_true")
    parser.add_argument("--dpi", type=float, default=300)
    parser.add_argument("--timeout-seconds", type=float, default=240,
                        help="Total renderer budget across formats and fallbacks (default: 240)")
    parser.add_argument("--report", required=True)
    args = parser.parse_args()
    if not args.png and not args.pdf:
        parser.error("at least one of --png or --pdf is required")
    if not (0 < args.dpi <= 2400):
        parser.error("--dpi must be in (0, 2400]")
    if not (0 < args.timeout_seconds <= 600):
        parser.error("--timeout-seconds must be in (0, 600]")
    basename = Path(args.basename).name
    if basename != args.basename or not basename:
        parser.error("--basename must be a simple filename stem")
    source = Path(args.input).resolve()
    output_dir = Path(args.output_dir).resolve()
    report_path = Path(args.report).resolve()
    formats = [fmt for fmt, selected in (("png", args.png), ("pdf", args.pdf)) if selected]
    results = []
    started = time.monotonic()
    try:
        if not source.is_file() or source.stat().st_size == 0:
            raise ValueError(f"input SVG is missing or empty: {source}")
        targets = [output_dir / f"{basename}.{fmt}" for fmt in formats]
        assert_distinct_paths((("input", source), ("report", report_path),
                               *[(f"{fmt} output", target) for fmt, target in zip(formats, targets)]))
        geometry = preflight_svg(source)
        input_hash = sha256(source)
        output_dir.mkdir(parents=True, exist_ok=True)
        renderer, available, probe_errors = choose_renderer()
        requested = os.environ.get("SVG_RENDERER")
        candidates = [renderer] if requested else [renderer] + [
            name for name in ("cairosvg", "inkscape", "rsvg-convert") if name in available and name != renderer
        ]
        for fmt in formats:
            attempts = []
            final_result = None
            for candidate in candidates:
                remaining = args.timeout_seconds - (time.monotonic() - started)
                result = render_one(candidate, source, output_dir / f"{basename}.{fmt}", fmt, args.dpi, remaining, geometry)
                attempts.append({"renderer": candidate, "status": result["status"], "error": result.get("error")})
                final_result = result
                if result["status"] == "complete":
                    # Reuse a demonstrated working renderer before probing others for the next format.
                    candidates = [candidate] + [name for name in candidates if name != candidate]
                    break
                if args.timeout_seconds - (time.monotonic() - started) <= 0:
                    break
            final_result["attempts"] = attempts
            results.append(final_result)
        completed_count = sum(item["status"] == "complete" for item in results)
        report = {
            "status": "complete" if completed_count == len(results) else "partial" if completed_count else "failed",
            "input": str(source), "input_sha256": input_hash, "svg_geometry": geometry,
            "requested_dpi": args.dpi, "time_budget_seconds": args.timeout_seconds,
            "elapsed_seconds": time.monotonic() - started,
            "selected_renderer": renderer,
            "selected_renderers": sorted({item["renderer"] for item in results if item["status"] == "complete"}),
            "available_renderers": available, "renderer_probe_errors": probe_errors,
            "runtime": {"python": platform.python_version()},
            "exports": results,
            "note": "DPI is a rasterization parameter; font embedding, CMYK, and journal compliance require separate checks."
        }
        if sha256(source) != input_hash:
            raise RuntimeError("input SVG changed during export; refusing success")
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"status": report["status"], "report": str(report_path), "exports": results}))
        return 0 if report["status"] == "complete" else 1
    except Exception as exc:
        report = {
            "status": "failed", "input": str(source), "requested_dpi": args.dpi,
            "time_budget_seconds": args.timeout_seconds, "elapsed_seconds": time.monotonic() - started,
            "runtime": {"python": platform.python_version()}, "exports": results, "error": str(exc)
        }
        try:
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        except OSError:
            pass
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
