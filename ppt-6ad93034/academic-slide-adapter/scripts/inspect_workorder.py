#!/usr/bin/env python3
"""Inventory actual case/material/workorder JSON without guessing scientific intent."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
from typing import Any, Iterator


FILE_SUFFIXES = {
    ".pptx", ".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".svg",
    ".csv", ".tsv", ".xlsx", ".json", ".txt", ".md", ".yaml", ".yml",
}
FIELD_ALIASES = {
    "mode": {"mode", "request_mode", "operation", "task_mode"},
    "slide_count": {"slide_count", "total_slide_count", "total_slides", "slide_total", "n_slides"},
    "duration_seconds": {"duration_seconds", "time_seconds", "presentation_seconds"},
    "duration_minutes": {"duration_minutes", "time_minutes", "presentation_minutes"},
    "audience": {"audience", "target_audience"},
    "language": {"language", "presentation_language", "output_language"},
    "template": {"template", "target_template", "template_path", "target_template_path"},
    "source_deck": {"source_deck", "starting_deck", "starting_deck_path", "input_deck"},
    "preserve_sources": {"preserve_sources", "source_preservation", "preserve_original"},
    "output_formats": {"output_formats", "export_formats", "required_outputs"},
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as stream:
        return json.load(stream)


def walk(value: Any, pointer: str = "") -> Iterator[tuple[str, Any]]:
    yield pointer or "$", value
    if isinstance(value, dict):
        for key, child in value.items():
            escaped = str(key).replace("~", "~0").replace("/", "~1")
            yield from walk(child, f"{pointer}/{escaped}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from walk(child, f"{pointer}/{index}")


def key_from_pointer(pointer: str) -> str:
    return pointer.rsplit("/", 1)[-1].replace("~1", "/").replace("~0", "~").casefold()


def looks_like_path(value: str) -> bool:
    candidate = value.strip()
    if not candidate or len(candidate) > 4096 or "\n" in candidate or "\x00" in candidate or "://" in candidate:
        return False
    return Path(candidate).suffix.casefold() in FILE_SUFFIXES


def resolve_candidates(raw: str, owner: Path) -> list[Path]:
    supplied = Path(raw.strip()).expanduser()
    bases = [owner.parent]
    input_root = Path("/input")
    if input_root.is_dir():
        bases.append(input_root)
    bases.append(Path.cwd())
    candidates: list[Path] = []
    for base in bases:
        path = supplied if supplied.is_absolute() else base / supplied
        resolved = path.resolve(strict=False)
        if resolved not in candidates:
            candidates.append(resolved)
    return candidates


def inspect_document(path: Path, role: str, collect_fields: bool) -> dict[str, Any]:
    value = load_json(path)
    record: dict[str, Any] = {
        "role": role,
        "path": str(path),
        "sha256": sha256_file(path),
        "root_type": type(value).__name__,
        "field_candidates": {},
        "file_references": [],
    }
    fields: dict[str, list[dict[str, Any]]] = {name: [] for name in FIELD_ALIASES}
    seen_files: set[tuple[str, str]] = set()
    for pointer, item in walk(value):
        if collect_fields and isinstance(item, (str, int, float, bool)):
            key = key_from_pointer(pointer)
            for canonical, aliases in FIELD_ALIASES.items():
                if key in aliases:
                    fields[canonical].append({"json_pointer": pointer, "value": item})
        if isinstance(item, str) and looks_like_path(item):
            identity = (pointer, item)
            if identity in seen_files:
                continue
            seen_files.add(identity)
            candidates = resolve_candidates(item, path)
            existing = [candidate for candidate in candidates if candidate.is_file()]
            record["file_references"].append({
                "json_pointer": pointer,
                "raw_path": item,
                "resolved_candidates": [str(candidate) for candidate in candidates],
                "existing_files": [{
                    "path": str(candidate),
                    "size_bytes": candidate.stat().st_size,
                    "sha256": sha256_file(candidate),
                } for candidate in existing],
            })
    if collect_fields:
        for canonical, candidates in fields.items():
            if not candidates:
                continue
            distinct = {json.dumps(candidate["value"], ensure_ascii=False, sort_keys=True) for candidate in candidates}
            record["field_candidates"][canonical] = {
                "occurrences": candidates,
                "unambiguous": len(distinct) == 1,
                "normalized_value": candidates[0]["value"] if len(distinct) == 1 else None,
            }
    return record


def write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.stem}.", suffix=".json", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
        os.replace(temporary_name, path)
    finally:
        if os.path.exists(temporary_name):
            os.unlink(temporary_name)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True)
    parser.add_argument("--material", required=True)
    parser.add_argument("--workorder", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    output = Path(args.out).expanduser().resolve(strict=False)
    report: dict[str, Any] = {
        "schema_version": "1.0",
        "status": "failed",
        "started_at": datetime.now(timezone.utc).isoformat(),
        "documents": [],
        "warnings": [],
        "errors": [],
        "semantic_validation": "pending_agent_review",
        "scope": (
            "Inventory of explicit JSON fields and path-like strings only. Normalized values are "
            "candidates, not permission to ignore the original wording or to infer scientific content."
        ),
    }
    try:
        inputs = {
            role: Path(value).expanduser().resolve(strict=True)
            for role, value in (("case", args.case), ("material", args.material), ("workorder", args.workorder))
        }
        if output in inputs.values():
            raise ValueError("inventory output must not overwrite an input")
        if output.exists():
            raise ValueError("inventory output already exists; choose a fresh run path")
        for role in ("case", "material", "workorder"):
            report["documents"].append(inspect_document(inputs[role], role, collect_fields=role == "workorder"))
        workorder = next(item for item in report["documents"] if item["role"] == "workorder")
        for field, record in workorder["field_candidates"].items():
            if not record["unambiguous"]:
                report["warnings"].append({
                    "code": "ambiguous_workorder_field",
                    "message": f"Multiple differing {field} values require Agent resolution from the original workorder.",
                    "field": field,
                })
        for document in report["documents"]:
            for reference in document["file_references"]:
                if not reference["existing_files"]:
                    report["warnings"].append({
                        "code": "referenced_file_not_resolved",
                        "message": "A path-like string did not resolve to a regular file; verify whether it is illustrative or missing.",
                        "document": document["role"],
                        "json_pointer": reference["json_pointer"],
                        "raw_path": reference["raw_path"],
                    })
        report["status"] = "complete"
    except Exception as exc:
        report["errors"].append({"code": "workorder_inventory_failed", "message": str(exc), "type": type(exc).__name__})
    report["finished_at"] = datetime.now(timezone.utc).isoformat()
    try:
        write_json(output, report)
    except OSError as exc:
        print(json.dumps({"status": "failed", "errors": [{"code": "report_write_failed", "message": str(exc)}]}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps({
        "status": report["status"], "output": str(output), "warnings": report["warnings"], "errors": report["errors"],
    }, ensure_ascii=False), file=sys.stdout if report["status"] == "complete" else sys.stderr)
    return 0 if report["status"] == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
