#!/usr/bin/env python3
"""Render a PPTX deck to a real PDF and one PNG per slide.

LibreOffice performs the PPTX-to-PDF conversion and Poppler's ``pdftoppm``
rasterizes that PDF.  Presentation previews or embedded thumbnails are never
used as rendering substitutes.  A JSON report is retained on both success and
failure whenever the output directory itself is writable.

Example:
    python render_deck.py --input lecture.pptx --out rendered --dpi 150
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from typing import Any, NoReturn, Sequence

import PIL
from PIL import Image
import pptx
from pptx import Presentation


PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
COMMAND_OUTPUT_LIMIT = 20_000
VERSION_TIMEOUT_SECONDS = 30
AUXILIARY_TIMEOUT_SECONDS = 60
CONVERSION_TIMEOUT_SECONDS = 600
STRICT_SLIDE_NAME = re.compile(r"slide-(\d+)\.png$")
RAW_PAGE_NAME = re.compile(r"page-(\d+)\.png$")
# Tool paths are resolved exclusively from CLI overrides or PATH.


class CLIError(Exception):
    """An invalid command line that should be reported as JSON."""


class RenderStopped(Exception):
    """A rendering step failed after its error was added to the report."""


class JSONArgumentParser(argparse.ArgumentParser):
    """Argument parser that delegates usage errors to the JSON CLI handler."""

    def error(self, message: str) -> NoReturn:
        raise CLIError(message)


def utc_now() -> str:
    """Return an ISO-8601 UTC timestamp."""

    return datetime.now(timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    """Hash a file incrementally with SHA-256."""

    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def add_issue(
    report: dict[str, Any],
    level: str,
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> None:
    """Append a structured warning or error to the render report."""

    item: dict[str, Any] = {"code": code, "message": message}
    if details:
        item["details"] = details
    report[level].append(item)


def stop(
    report: dict[str, Any],
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> NoReturn:
    """Record a fatal error and stop the current rendering run."""

    add_issue(report, "errors", code, message, details)
    raise RenderStopped(message)


def resolve_tool(
    explicit: str | None,
    default_names: Sequence[str],
    label: str,
    report: dict[str, Any],
) -> str:
    """Resolve an executable override or find a tool on PATH.

    Overrides may themselves be executable names.  Paths must name an existing,
    executable regular file; no platform-specific installation path is assumed.
    """

    candidates = [explicit] if explicit else list(default_names)
    for candidate in candidates:
        assert candidate is not None
        expanded = os.path.expanduser(candidate)
        if os.path.isabs(expanded) or os.path.dirname(expanded):
            path = Path(expanded)
            if path.is_file() and os.access(path, os.X_OK):
                return str(path.resolve())
            if explicit:
                stop(
                    report,
                    "tool_not_executable",
                    f"The explicit {label} override is not an executable file.",
                    {"override": candidate},
                )
            continue
        found = shutil.which(expanded)
        if found:
            return str(Path(found).resolve())
        if explicit:
            stop(
                report,
                "tool_not_found",
                f"The explicit {label} executable was not found on PATH.",
                {"override": candidate},
            )
    stop(
        report,
        "tool_not_found",
        f"Could not find {label}; supply its explicit --{label} override or add it to PATH.",
        {"searched": candidates},
    )


def clipped_output(value: str | None) -> str:
    """Bound subprocess text in the report while retaining the full result in memory."""

    if value is None:
        return ""
    if len(value) <= COMMAND_OUTPUT_LIMIT:
        return value
    omitted = len(value) - COMMAND_OUTPUT_LIMIT
    return value[:COMMAND_OUTPUT_LIMIT] + f"\n... [{omitted} characters omitted]"


def run_command(
    argv: Sequence[str],
    report: dict[str, Any],
    *,
    timeout: int,
) -> subprocess.CompletedProcess[str] | None:
    """Run a process without a shell and record argv, status, output, and timing."""

    command: dict[str, Any] = {
        "argv": [str(part) for part in argv],
        "started_at": utc_now(),
        "returncode": None,
        "timed_out": False,
        "stdout": "",
        "stderr": "",
    }
    report["commands"].append(command)
    started = time.monotonic()
    try:
        result = subprocess.run(
            list(argv),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        command["timed_out"] = True
        command["stdout"] = clipped_output(
            exc.stdout.decode("utf-8", errors="replace")
            if isinstance(exc.stdout, bytes)
            else exc.stdout
        )
        command["stderr"] = clipped_output(
            exc.stderr.decode("utf-8", errors="replace")
            if isinstance(exc.stderr, bytes)
            else exc.stderr
        )
        command["duration_seconds"] = round(time.monotonic() - started, 6)
        return None
    except OSError as exc:
        command["stderr"] = str(exc)
        command["duration_seconds"] = round(time.monotonic() - started, 6)
        return None

    command["returncode"] = result.returncode
    command["stdout"] = clipped_output(result.stdout)
    command["stderr"] = clipped_output(result.stderr)
    command["duration_seconds"] = round(time.monotonic() - started, 6)
    return result


def record_tool_version(
    key: str,
    executable: str,
    version_args: Sequence[str],
    report: dict[str, Any],
) -> None:
    """Record an external tool path and its actual version probe result."""

    command_index = len(report["commands"])
    result = run_command(
        [executable, *version_args], report, timeout=VERSION_TIMEOUT_SECONDS
    )
    command = report["commands"][command_index]
    version_text = (command["stdout"] + "\n" + command["stderr"]).strip()
    report["tools"][key] = {
        "path": executable,
        "version": version_text or None,
        "version_command_index": command_index,
    }
    if result is None or result.returncode != 0:
        add_issue(
            report,
            "warnings",
            "version_probe_failed",
            f"The {key} version probe did not complete successfully.",
            {"command_index": command_index},
        )


def parse_pdf_page_count(pdf_path: Path) -> tuple[int | None, str | None]:
    """Best-effort page count for systems without ``pdfinfo``.

    This intentionally small parser first counts uncompressed page objects and
    then tries page-tree ``/Count`` entries.  Compressed object streams and
    malformed PDFs may defeat it; in that case the count remains unknown rather
    than being inferred or fabricated.
    """

    data = pdf_path.read_bytes()
    page_objects = re.findall(rb"/Type\s*/Page(?![A-Za-z])", data)
    if page_objects:
        return len(page_objects), "pdf-regex-page-objects"
    counts = [
        int(value)
        for value in re.findall(rb"/Type\s*/Pages(?![A-Za-z])[\s\S]{0,1000}?/Count\s+(\d+)", data)
    ]
    if counts:
        return max(counts), "pdf-regex-page-tree"
    return None, None


def record_pdf_page_count(pdf_path: Path, report: dict[str, Any]) -> None:
    """Record PDF pages using pdfinfo when available, with an honest fallback."""

    pdfinfo = shutil.which("pdfinfo")
    count: int | None = None
    method: str | None = None
    if pdfinfo:
        pdfinfo = str(Path(pdfinfo).resolve())
        record_tool_version("pdfinfo", pdfinfo, ["-v"], report)
        command_index = len(report["commands"])
        result = run_command(
            [pdfinfo, str(pdf_path)], report, timeout=AUXILIARY_TIMEOUT_SECONDS
        )
        if result is not None and result.returncode == 0:
            match = re.search(r"^Pages:\s*(\d+)\s*$", result.stdout, re.MULTILINE)
            if match:
                count = int(match.group(1))
                method = "pdfinfo"
        if count is None:
            add_issue(
                report,
                "warnings",
                "pdfinfo_unusable",
                "pdfinfo did not provide a page count; trying direct PDF parsing.",
                {"command_index": command_index},
            )

    if count is None:
        try:
            count, method = parse_pdf_page_count(pdf_path)
        except OSError as exc:
            add_issue(
                report,
                "warnings",
                "pdf_page_count_failed",
                "The PDF page count could not be read.",
                {"error": str(exc)},
            )
        if count is None:
            add_issue(
                report,
                "warnings",
                "pdf_page_count_unknown",
                "No reliable page count was available from pdfinfo or the fallback parser.",
            )
        elif method and method.startswith("pdf-regex"):
            add_issue(
                report,
                "warnings",
                "pdf_page_count_fallback",
                "The page count came from the limited direct PDF parser, not pdfinfo.",
                {"method": method},
            )

    report["pdf_page_count"] = count
    report["pdf_page_count_method"] = method
    report["pdf"]["page_count"] = count
    report["pdf"]["page_count_method"] = method


def record_font_inventory(report: dict[str, Any]) -> None:
    """Record fontconfig family names when fc-list is installed."""

    executable = shutil.which("fc-list")
    fonts = report["fonts"]
    if not executable:
        fonts.update({"checked": False, "reason": "fc-list not found on PATH"})
        return
    executable = str(Path(executable).resolve())
    fonts["fc_list_path"] = executable
    record_tool_version("fc-list", executable, ["--version"], report)
    command_index = len(report["commands"])
    result = run_command(
        [executable, ":", "family"], report, timeout=AUXILIARY_TIMEOUT_SECONDS
    )
    if result is None or result.returncode != 0:
        fonts.update(
            {
                "checked": False,
                "reason": "fc-list failed",
                "command_index": command_index,
            }
        )
        add_issue(
            report,
            "warnings",
            "font_inventory_failed",
            "fc-list exists but the font inventory could not be read.",
            {"command_index": command_index},
        )
        return

    families: set[str] = set()
    for line in result.stdout.splitlines():
        family_field = line.strip()
        if family_field:
            families.update(
                name.strip() for name in family_field.split(",") if name.strip()
            )
    fonts.update(
        {
            "checked": True,
            "command_index": command_index,
            "line_count": len(result.stdout.splitlines()),
            "family_count": len(families),
            "families": sorted(families, key=str.casefold),
        }
    )


def inspect_png(path: Path) -> tuple[int, int, str]:
    """Verify PNG signature, structure, and decode metadata; return dimensions/format."""

    if not path.is_file() or path.stat().st_size == 0:
        raise ValueError("PNG is missing or empty")
    with path.open("rb") as stream:
        if stream.read(len(PNG_SIGNATURE)) != PNG_SIGNATURE:
            raise ValueError("invalid PNG signature")
    with Image.open(path) as image:
        if image.format != "PNG":
            raise ValueError(f"unexpected Pillow image format: {image.format!r}")
        width, height = image.size
        image.verify()
    if width <= 0 or height <= 0:
        raise ValueError(f"invalid PNG dimensions: {width}x{height}")
    return width, height, "PNG"


def prepare_output(input_path: Path, out_dir: Path, report: dict[str, Any]) -> None:
    """Create output paths and remove only artifacts owned by earlier runs."""

    source = input_path.resolve(strict=False)
    destination_ids = [
        out_dir.resolve(strict=False),
        (out_dir / f"{input_path.stem}.pdf").resolve(strict=False),
        (out_dir / "render-report.json").resolve(strict=False),
    ]
    if source in destination_ids:
        stop(
            report,
            "unsafe_output",
            "The input deck must not also be an output file or output directory.",
            {"input": str(input_path), "output": str(out_dir)},
        )
    if out_dir.exists() and not out_dir.is_dir():
        stop(
            report,
            "output_not_directory",
            "The output path exists but is not a directory.",
            {"output": str(out_dir)},
        )
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        slides_dir = out_dir / "slides"
        if slides_dir.exists() and not slides_dir.is_dir():
            raise NotADirectoryError(str(slides_dir))
        slides_dir.mkdir(exist_ok=True)

        pdf_path = out_dir / f"{input_path.stem}.pdf"
        candidates = [pdf_path]
        candidates.extend(
            path
            for path in slides_dir.iterdir()
            if STRICT_SLIDE_NAME.fullmatch(path.name)
        )
        for path in candidates:
            if path.resolve(strict=False) == source:
                stop(
                    report,
                    "unsafe_output",
                    "A generated artifact aliases the input deck.",
                    {"artifact": str(path), "input": str(input_path)},
                )
            if path.is_symlink() or path.is_file():
                path.unlink()
            elif path.exists():
                raise IsADirectoryError(str(path))
    except RenderStopped:
        raise
    except OSError as exc:
        stop(
            report,
            "output_preparation_failed",
            "The output directory could not be prepared safely.",
            {"output": str(out_dir), "error": str(exc)},
        )


def write_report(report_path: Path, report: dict[str, Any]) -> None:
    """Atomically replace the JSON report without following a report symlink."""

    temporary = report_path.with_name(f".{report_path.name}.{os.getpid()}.tmp")
    try:
        with temporary.open("w", encoding="utf-8") as stream:
            json.dump(report, stream, indent=2, ensure_ascii=False, allow_nan=False)
            stream.write("\n")
        os.replace(temporary, report_path)
    finally:
        if temporary.exists():
            temporary.unlink()


def execute_render(args: argparse.Namespace, report: dict[str, Any]) -> None:
    """Execute all rendering stages, recording evidence as each stage completes."""

    input_path = Path(args.input).expanduser().resolve(strict=False)
    out_dir = Path(args.out).expanduser().resolve(strict=False)
    pdf_path = out_dir / f"{input_path.stem}.pdf"
    slides_dir = out_dir / "slides"
    report["input"]["path"] = str(input_path)
    report["output_directory"] = str(out_dir)
    report["slides_directory"] = str(slides_dir)
    report["pdf"]["path"] = str(pdf_path)
    report["dpi"] = args.dpi

    prepare_output(input_path, out_dir, report)
    if not input_path.is_file():
        stop(
            report,
            "input_not_found",
            "The input deck is not a regular file.",
            {"input": str(input_path)},
        )
    if input_path.suffix.lower() != ".pptx":
        stop(
            report,
            "input_not_pptx",
            "The input filename must have a .pptx extension.",
            {"input": str(input_path)},
        )

    try:
        report["input"]["size_bytes"] = input_path.stat().st_size
        report["deck_sha256"] = sha256_file(input_path)
        report["input"]["sha256"] = report["deck_sha256"]
        presentation = Presentation(str(input_path))
        deck_slide_count = len(presentation.slides)
    except Exception as exc:
        stop(
            report,
            "input_invalid_pptx",
            "The input could not be opened as a PPTX presentation.",
            {"input": str(input_path), "error": str(exc)},
        )
    report["deck_slide_count"] = deck_slide_count
    report["expected_png_count"] = deck_slide_count

    soffice = resolve_tool(args.soffice, ["soffice", "libreoffice"], "soffice", report)
    pdftoppm = resolve_tool(args.pdftoppm, ["pdftoppm"], "pdftoppm", report)
    record_tool_version("soffice", soffice, ["--version"], report)
    record_tool_version("pdftoppm", pdftoppm, ["-v"], report)
    record_font_inventory(report)

    with tempfile.TemporaryDirectory(prefix="academic-slide-render-") as temporary_name:
        temporary = Path(temporary_name)
        profile = temporary / "libreoffice-profile"
        conversion_out = temporary / "pdf"
        raw_png_dir = temporary / "png"
        profile.mkdir()
        conversion_out.mkdir()
        raw_png_dir.mkdir()

        conversion_command = [
            soffice,
            f"-env:UserInstallation={profile.resolve().as_uri()}",
            "--headless",
            "--nologo",
            "--nodefault",
            "--nolockcheck",
            "--norestore",
            "--convert-to",
            "pdf",
            "--outdir",
            str(conversion_out),
            str(input_path),
        ]
        command_index = len(report["commands"])
        result = run_command(
            conversion_command, report, timeout=CONVERSION_TIMEOUT_SECONDS
        )
        if result is None or result.returncode != 0:
            stop(
                report,
                "libreoffice_conversion_failed",
                "LibreOffice did not complete the headless PDF conversion.",
                {"command_index": command_index},
            )

        generated_pdf = conversion_out / f"{input_path.stem}.pdf"
        if not generated_pdf.is_file() or generated_pdf.stat().st_size == 0:
            stop(
                report,
                "pdf_missing",
                "LibreOffice returned success but did not create a nonempty PDF.",
                {"expected_pdf": str(generated_pdf), "command_index": command_index},
            )
        with generated_pdf.open("rb") as stream:
            if not stream.read(5).startswith(b"%PDF"):
                stop(
                    report,
                    "pdf_invalid_signature",
                    "The converted PDF does not start with %PDF.",
                    {"pdf": str(generated_pdf)},
                )
        try:
            shutil.copyfile(generated_pdf, pdf_path)
            if pdf_path.stat().st_size == 0:
                raise ValueError("published PDF is empty")
            with pdf_path.open("rb") as stream:
                if stream.read(5) != b"%PDF-":
                    raise ValueError("published PDF has an invalid signature")
        except (OSError, ValueError) as exc:
            stop(
                report,
                "pdf_publish_failed",
                "The converted PDF could not be published and verified.",
                {"pdf": str(pdf_path), "error": str(exc)},
            )
        report["pdf_sha256"] = sha256_file(pdf_path)
        report["pdf"]["sha256"] = report["pdf_sha256"]
        report["pdf"]["size_bytes"] = pdf_path.stat().st_size

        record_pdf_page_count(pdf_path, report)
        if (
            report["pdf_page_count"] is not None
            and report["pdf_page_count"] != deck_slide_count
        ):
            add_issue(
                report,
                "errors",
                "pdf_page_count_mismatch",
                "The PDF page count differs from the PPTX slide count.",
                {
                    "expected": deck_slide_count,
                    "actual": report["pdf_page_count"],
                },
            )

        png_command = [
            pdftoppm,
            "-png",
            "-r",
            str(args.dpi),
            str(pdf_path),
            str(raw_png_dir / "page"),
        ]
        command_index = len(report["commands"])
        result = run_command(png_command, report, timeout=CONVERSION_TIMEOUT_SECONDS)
        if result is None or result.returncode != 0:
            stop(
                report,
                "pdftoppm_failed",
                "pdftoppm did not successfully rasterize the PDF.",
                {"command_index": command_index},
            )

        pages: list[tuple[int, Path]] = []
        for path in raw_png_dir.iterdir():
            match = RAW_PAGE_NAME.fullmatch(path.name)
            if match:
                pages.append((int(match.group(1)), path))
        pages.sort(key=lambda item: item[0])
        seen_pages: set[int] = set()
        valid_png_count = 0
        for page_number, raw_path in pages:
            destination = slides_dir / f"slide-{page_number:03d}.png"
            png_record: dict[str, Any] = {
                "page_number": page_number,
                "path": str(destination),
                "valid": False,
                "size_bytes": None,
                "width_px": None,
                "height_px": None,
                "dimensions_px": None,
                "format": None,
                "sha256": None,
            }
            report["pngs"].append(png_record)
            if page_number in seen_pages:
                add_issue(
                    report,
                    "errors",
                    "duplicate_png_page",
                    "pdftoppm produced duplicate logical page numbers.",
                    {"page_number": page_number},
                )
                continue
            seen_pages.add(page_number)
            try:
                inspect_png(raw_path)
                shutil.copyfile(raw_path, destination)
                width, height, image_format = inspect_png(destination)
                png_record.update(
                    {
                        "valid": True,
                        "size_bytes": destination.stat().st_size,
                        "width_px": width,
                        "height_px": height,
                        "dimensions_px": [width, height],
                        "format": image_format,
                        "sha256": sha256_file(destination),
                    }
                )
                valid_png_count += 1
            except (OSError, ValueError) as exc:
                png_record["error"] = str(exc)
                add_issue(
                    report,
                    "errors",
                    "png_invalid",
                    "A generated slide image is missing, empty, or not a valid PNG.",
                    {"page_number": page_number, "path": str(destination), "error": str(exc)},
                )

        report["png_count"] = len(report["pngs"])
        report["valid_png_count"] = valid_png_count
        expected_pages = set(range(1, deck_slide_count + 1))
        if seen_pages != expected_pages or len(pages) != deck_slide_count:
            add_issue(
                report,
                "errors",
                "png_count_mismatch",
                "The generated slide PNG set does not agree with the PPTX slide count.",
                {
                    "expected_count": deck_slide_count,
                    "actual_count": len(pages),
                    "missing_page_numbers": sorted(expected_pages - seen_pages),
                    "unexpected_page_numbers": sorted(seen_pages - expected_pages),
                },
            )


def new_report() -> dict[str, Any]:
    """Create the failure-safe initial report structure."""

    return {
        "schema_version": "1.0",
        "status": "failed",
        "started_at": utc_now(),
        "finished_at": None,
        "input": {"path": None, "size_bytes": None, "sha256": None},
        "deck_sha256": None,
        "deck_slide_count": None,
        "expected_png_count": None,
        "output_directory": None,
        "slides_directory": None,
        "dpi": None,
        "pdf_sha256": None,
        "pdf_page_count": None,
        "pdf_page_count_method": None,
        "pdf": {
            "path": None,
            "size_bytes": None,
            "sha256": None,
            "page_count": None,
            "page_count_method": None,
        },
        "png_count": 0,
        "valid_png_count": 0,
        "pngs": [],
        "tools": {
            "python": {
                "version": sys.version,
                "implementation": platform.python_implementation(),
            },
            "python-pptx": {"version": pptx.__version__},
            "Pillow": {"version": PIL.__version__},
        },
        "commands": [],
        "fonts": {
            "checked": False,
            "fc_list_path": None,
            "families": [],
            "family_count": 0,
        },
        "warnings": [],
        "errors": [],
    }


def positive_integer(value: str) -> int:
    """Argparse converter for a strictly positive integer."""

    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if parsed <= 0:
        raise argparse.ArgumentTypeError("must be greater than zero")
    return parsed


def build_parser() -> JSONArgumentParser:
    """Construct the explicit command-line interface."""

    parser = JSONArgumentParser(
        description="Render PPTX slides through LibreOffice PDF conversion and pdftoppm.",
        allow_abbrev=False,
    )
    parser.add_argument("--input", required=True, help="Input PPTX deck")
    parser.add_argument("--out", required=True, help="Output directory")
    parser.add_argument("--dpi", type=positive_integer, default=150, help="PNG resolution (default: 150)")
    parser.add_argument("--soffice", help="LibreOffice executable path or PATH name")
    parser.add_argument("--pdftoppm", help="pdftoppm executable path or PATH name")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the renderer and return zero only for a complete, verified slide set."""

    try:
        args = build_parser().parse_args(argv)
    except CLIError as exc:
        print(
            json.dumps(
                {
                    "status": "failed",
                    "errors": [{"code": "invalid_arguments", "message": str(exc)}],
                },
                ensure_ascii=False,
            ),
            file=sys.stderr,
        )
        return 2

    report = new_report()
    report_path = Path(args.out).expanduser().resolve(strict=False) / "render-report.json"
    try:
        execute_render(args, report)
    except RenderStopped:
        pass
    except Exception as exc:  # Last-resort guard: preserve a structured failure report.
        add_issue(
            report,
            "errors",
            "internal_error",
            "An unexpected rendering error stopped the run.",
            {"type": type(exc).__name__, "error": str(exc)},
        )

    if not report["errors"]:
        count = report["deck_slide_count"]
        complete = (
            count is not None
            and report["png_count"] == count
            and report["valid_png_count"] == count
            and bool(report["pdf_sha256"])
            and all(item.get("valid") for item in report["pngs"])
        )
        if not complete:
            add_issue(
                report,
                "errors",
                "completion_criteria_unmet",
                "The verified PDF and complete slide PNG set were not produced.",
            )
    report["status"] = "complete" if not report["errors"] else "failed"
    report["finished_at"] = utc_now()

    try:
        write_report(report_path, report)
    except OSError as exc:
        error = {
            "code": "report_write_failed",
            "message": "The render report could not be written.",
            "details": {"path": str(report_path), "error": str(exc)},
        }
        report["errors"].append(error)
        report["status"] = "failed"
        print(
            json.dumps({"status": "failed", "errors": [error]}, ensure_ascii=False),
            file=sys.stderr,
        )
        return 1

    summary = {
        "status": report["status"],
        "report": str(report_path),
        "pdf": report["pdf"]["path"],
        "slide_count": report["png_count"],
        "errors": report["errors"],
        "warnings": report["warnings"],
    }
    print(json.dumps(summary, ensure_ascii=False), file=sys.stderr if report["errors"] else sys.stdout)
    return 0 if report["status"] == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
