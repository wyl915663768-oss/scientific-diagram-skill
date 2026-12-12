#!/usr/bin/env python3
"""Export real PNG/PDF files from SVG with an available renderer and a report."""

import argparse
import hashlib
import importlib
import json
import os
from pathlib import Path
import platform
import shutil
import struct
import subprocess
import sys
import tempfile


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def png_dimensions(path):
    with Path(path).open("rb") as handle:
        header = handle.read(24)
    if len(header) != 24 or header[:8] != b"\x89PNG\r\n\x1a\n" or header[12:16] != b"IHDR":
        raise ValueError("invalid PNG signature or IHDR")
    return struct.unpack(">II", header[16:24])


def pdf_check(path):
    data = Path(path).read_bytes()
    if not data.startswith(b"%PDF-") or b"%%EOF" not in data[-2048:]:
        raise ValueError("invalid PDF header or missing EOF marker")
    return {"bytes": len(data)}


def run_command(command):
    completed = subprocess.run(command, text=True, capture_output=True, timeout=180, check=False)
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


def render_one(renderer, source, target, fmt, dpi):
    target = Path(target)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(prefix=target.stem + "-", suffix="." + fmt,
                                         dir=target.parent, delete=False) as handle:
            temporary = Path(handle.name)
        if renderer == "cairosvg":
            cairosvg = importlib.import_module("cairosvg")
            if fmt == "png":
                cairosvg.svg2png(url=str(source), write_to=str(temporary), dpi=dpi)
            else:
                cairosvg.svg2pdf(url=str(source), write_to=str(temporary), dpi=dpi)
            detail = {"renderer": "cairosvg", "version": getattr(cairosvg, "__version__", "unknown")}
        elif renderer == "inkscape":
            executable = shutil.which("inkscape")
            command = [executable, str(source), f"--export-type={fmt}", f"--export-filename={temporary}"]
            if fmt == "png":
                command.append(f"--export-dpi={dpi}")
            detail = run_command(command)
            if detail["returncode"] != 0:
                raise RuntimeError(f"Inkscape exited {detail['returncode']}: {detail['stderr']}")
        else:
            executable = shutil.which("rsvg-convert")
            command = [executable, "-f", fmt, "-o", str(temporary)]
            if fmt == "png":
                command.extend(["-d", str(dpi), "-p", str(dpi)])
            command.append(str(source))
            detail = run_command(command)
            if detail["returncode"] != 0:
                raise RuntimeError(f"rsvg-convert exited {detail['returncode']}: {detail['stderr']}")
        if not temporary.exists() or temporary.stat().st_size == 0:
            raise RuntimeError("renderer produced no nonempty output")
        if fmt == "png":
            dimensions = png_dimensions(temporary)
            inspection = {"width_px": dimensions[0], "height_px": dimensions[1]}
        else:
            inspection = pdf_check(temporary)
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
    parser.add_argument("--report", required=True)
    args = parser.parse_args()
    if not args.png and not args.pdf:
        parser.error("at least one of --png or --pdf is required")
    if not (0 < args.dpi <= 2400):
        parser.error("--dpi must be in (0, 2400]")
    basename = Path(args.basename).name
    if basename != args.basename or not basename:
        parser.error("--basename must be a simple filename stem")
    source = Path(args.input).resolve()
    output_dir = Path(args.output_dir).resolve()
    report_path = Path(args.report)
    results = []
    try:
        if not source.is_file() or source.stat().st_size == 0:
            raise ValueError(f"input SVG is missing or empty: {source}")
        output_dir.mkdir(parents=True, exist_ok=True)
        renderer, available, probe_errors = choose_renderer()
        requested = os.environ.get("SVG_RENDERER")
        candidates = [renderer] if requested else [renderer] + [name for name in ("cairosvg", "inkscape", "rsvg-convert") if name in available and name != renderer]
        formats = [fmt for fmt, selected in (("png", args.png), ("pdf", args.pdf)) if selected]
        for fmt in formats:
            attempts = []
            final_result = None
            for candidate in candidates:
                result = render_one(candidate, source, output_dir / f"{basename}.{fmt}", fmt, args.dpi)
                attempts.append({"renderer": candidate, "status": result["status"], "error": result.get("error")})
                final_result = result
                if result["status"] == "complete":
                    break
            final_result["attempts"] = attempts
            results.append(final_result)
        report = {
            "status": "complete" if all(item["status"] == "complete" for item in results) else "partial",
            "input": str(source), "input_sha256": sha256(source),
            "requested_dpi": args.dpi, "selected_renderer": renderer,
            "selected_renderers": sorted({item["renderer"] for item in results if item["status"] == "complete"}),
            "available_renderers": available, "renderer_probe_errors": probe_errors,
            "runtime": {"python": platform.python_version()},
            "exports": results,
            "note": "DPI is a rasterization parameter; font embedding, CMYK, and journal compliance require separate checks."
        }
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"status": report["status"], "report": str(report_path), "exports": results}))
        return 0 if report["status"] == "complete" else 1
    except Exception as exc:
        report = {
            "status": "failed", "input": str(source), "requested_dpi": args.dpi,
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
