#!/usr/bin/env python3
"""Audit case fields, artifact existence, SVG editability, sources, PNG and PDF."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import xml.etree.ElementTree as ET

from init_result import contract_fields

ARTIFACT_EXTENSIONS = {".svg", ".png", ".pdf", ".json", ".csv", ".tsv", ".pptx", ".odp", ".eps", ".tif", ".tiff"}
VALID_STATUS = {"complete", "partial", "blocked", "failed", "in_progress"}


def file_hash(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def local_name(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def collect_artifacts(value, prefix="artifacts"):
    collected = []
    if isinstance(value, str):
        if Path(value).suffix.lower() in ARTIFACT_EXTENSIONS:
            collected.append((prefix, value, None))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            collected.extend(collect_artifacts(item, f"{prefix}[{index}]"))
    elif isinstance(value, dict):
        path_value = value.get("path", value.get("file"))
        if isinstance(path_value, str):
            collected.append((prefix, path_value, value.get("sha256")))
        else:
            for key, item in value.items():
                if key != "sha256":
                    collected.extend(collect_artifacts(item, f"{prefix}.{key}"))
    return collected


def validate_schema(value, schema, path, errors, allow_placeholder=False):
    """Validate the JSON Schema subset used by case contracts, recursively."""
    if not isinstance(schema, dict):
        return
    schema_type = schema.get("type")
    allowed_types = schema_type if isinstance(schema_type, list) else ([schema_type] if schema_type else [])
    if value is None:
        if allow_placeholder or "null" in allowed_types or not allowed_types:
            return
        errors.append(f"{path} is null but contract requires {allowed_types}")
        return
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path} value {value!r} is outside contract enum {schema['enum']}")
    type_checks = {
        "object": lambda item: isinstance(item, dict),
        "array": lambda item: isinstance(item, list),
        "string": lambda item: isinstance(item, str),
        "boolean": lambda item: isinstance(item, bool),
        "number": lambda item: isinstance(item, (int, float)) and not isinstance(item, bool),
        "integer": lambda item: isinstance(item, int) and not isinstance(item, bool),
        "null": lambda item: item is None,
    }
    if allowed_types and not any(type_checks.get(kind, lambda item: True)(value) for kind in allowed_types):
        errors.append(f"{path} type does not match contract {allowed_types}")
        return
    if isinstance(value, dict):
        for required in schema.get("required", []):
            if isinstance(required, str) and required not in value:
                errors.append(f"{path} lacks required nested field {required}")
        for key, child_schema in schema.get("properties", {}).items():
            if key in value:
                validate_schema(value[key], child_schema, f"{path}.{key}", errors, allow_placeholder)
    if isinstance(value, list) and isinstance(schema.get("items"), dict):
        for index, item in enumerate(value):
            validate_schema(item, schema["items"], f"{path}[{index}]", errors, allow_placeholder)


def check_svg(path, result_source_ids):
    checks = {"path": str(path), "errors": [], "warnings": []}
    raw = path.read_bytes()
    checks["sha256"] = hashlib.sha256(raw).hexdigest()
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        checks["errors"].append("DTD/entity declaration present")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        checks["errors"].append(f"invalid XML: {exc}")
        return checks, set()
    if local_name(root.tag) != "svg":
        checks["errors"].append("root element is not svg")
        return checks, set()
    checks["viewBox"] = root.get("viewBox")
    if not root.get("viewBox"):
        checks["warnings"].append("SVG has no viewBox")
    ids = []
    text_count = 0
    group_count = 0
    image_count = 0
    source_refs = set()
    for element in root.iter():
        tag = local_name(element.tag)
        if element.get("id"):
            ids.append(element.get("id"))
        if tag == "text":
            text_count += 1
        elif tag == "g":
            group_count += 1
        elif tag == "image":
            image_count += 1
        refs = element.get("data-source-ids", "").split()
        source_refs.update(refs)
        unknown = set(refs) - result_source_ids
        if unknown:
            checks["errors"].append(f"element {element.get('id', tag)} uses undeclared result sources {sorted(unknown)}")
        if element.get("data-entity-id") and not refs:
            checks["errors"].append(f"entity {element.get('id')} lacks data-source-ids")
        if element.get("data-relation"):
            if not element.get("data-from") or not element.get("data-to"):
                checks["errors"].append(f"relation {element.get('id')} lacks endpoints")
            if not refs:
                checks["errors"].append(f"relation {element.get('id')} lacks data-source-ids")
        for name, value in element.attrib.items():
            if local_name(name) in {"href", "src"} and value and not value.startswith("#") and not value.startswith("data:"):
                checks["warnings"].append(f"external reference on {element.get('id', tag)}: {value}")
    duplicates = sorted({item for item in ids if ids.count(item) > 1})
    if duplicates:
        checks["errors"].append(f"duplicate SVG IDs: {duplicates[:20]}")
    if text_count == 0:
        checks["errors"].append("no editable SVG text elements")
    if group_count == 0:
        checks["warnings"].append("no SVG groups/layers")
    if image_count:
        checks["warnings"].append(f"contains {image_count} raster image element(s); editability is mixed")
    checks.update({"editable_text_elements": text_count, "groups": group_count, "raster_images": image_count})
    return checks, source_refs


def check_png(path):
    raw = path.read_bytes()
    if len(raw) < 24 or raw[:8] != b"\x89PNG\r\n\x1a\n" or raw[12:16] != b"IHDR":
        raise ValueError("invalid PNG signature or IHDR")
    width, height = struct.unpack(">II", raw[16:24])
    if width == 0 or height == 0:
        raise ValueError("zero PNG dimension")
    result = {"width_px": width, "height_px": height, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
    offset = 8
    while offset + 12 <= len(raw):
        length = struct.unpack(">I", raw[offset:offset + 4])[0]
        kind = raw[offset + 4:offset + 8]
        if kind == b"pHYs" and length == 9:
            x_ppu, y_ppu, unit = struct.unpack(">IIB", raw[offset + 8:offset + 17])
            result["pixels_per_unit"] = [x_ppu, y_ppu, unit]
            if unit == 1:
                result["dpi_xy"] = [x_ppu * 0.0254, y_ppu * 0.0254]
            break
        offset += 12 + length
    return result


def check_pdf(path):
    raw = path.read_bytes()
    if not raw.startswith(b"%PDF-") or b"%%EOF" not in raw[-2048:]:
        raise ValueError("invalid PDF header or missing EOF")
    result = {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
    for tool in ("pdfinfo", "pdffonts"):
        executable = shutil.which(tool)
        if executable:
            completed = subprocess.run([executable, str(path)], capture_output=True, text=True, timeout=60, check=False)
            result[tool] = {"returncode": completed.returncode, "output": (completed.stdout + completed.stderr)[-8000:]}
        else:
            result[tool] = {"status": "not_checked", "reason": f"{tool} unavailable"}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True)
    parser.add_argument("--result", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    errors = []
    warnings = []
    details = {"svg": [], "png": [], "pdf": [], "artifacts": [], "source_files": []}
    output_path = Path(args.output).resolve()
    try:
        case = json.loads(Path(args.case).read_text(encoding="utf-8"))
        result_path = Path(args.result).resolve()
        result = json.loads(result_path.read_text(encoding="utf-8"))
        if not isinstance(result, dict):
            raise ValueError("result root must be an object")
        expected_id = case.get("case_id", case.get("id"))
        if result.get("case_id") != expected_id:
            errors.append(f"case_id mismatch: expected {expected_id!r}, got {result.get('case_id')!r}")
        if "own16rubric" in case and result.get("own16rubric") != case.get("own16rubric"):
            errors.append("own16rubric is missing or changed")
        status = result.get("status")
        if status not in VALID_STATUS:
            errors.append(f"invalid or missing status {status!r}")
        fields, schemas = contract_fields(case)
        for field in fields:
            if field not in result:
                errors.append(f"missing output_contract field {field}")
                continue
            if status == "complete" and result[field] is None:
                warnings.append(f"complete result has null contract field {field}")
            validate_schema(result[field], schemas.get(field), field, errors, allow_placeholder=status != "complete")
        for field in ("sources", "evidence", "data_mappings", "change_records", "uncertainty"):
            if field not in result:
                errors.append(f"missing common field {field}")
            elif not isinstance(result[field], list):
                errors.append(f"{field} must be an array")
        if not isinstance(result.get("artifacts"), dict):
            errors.append("artifacts must be an object")
        if not isinstance(result.get("checks"), dict):
            errors.append("checks must be an object")
        elif status == "complete":
            visual = result["checks"].get("visual", {})
            if visual.get("status") != "passed":
                errors.append("complete result lacks a passed visual check")
            scientific = result["checks"].get("scientific", {})
            if scientific.get("status") != "passed":
                errors.append("complete result lacks a passed scientific source comparison")
            for check_name in ("evidence", "topology", "export"):
                check = result["checks"].get(check_name)
                if isinstance(check, dict) and check.get("status") not in {None, "passed", "not_applicable"}:
                    errors.append(f"complete result has unpassed {check_name} check")
        if status == "complete" and result.get("uncertainty"):
            warnings.append("complete result contains uncertainty entries; confirm they are nonmaterial/resolved")

        source_ids = set()
        for index, source in enumerate(result.get("sources", []) if isinstance(result.get("sources"), list) else []):
            if not isinstance(source, dict) or not isinstance(source.get("source_id"), str):
                errors.append(f"sources[{index}] lacks source_id")
                continue
            source_id = source["source_id"]
            if source_id in source_ids:
                errors.append(f"duplicate result source_id {source_id}")
            source_ids.add(source_id)
            source_path = source.get("path")
            if source_path:
                resolved_source = Path(source_path)
                if not resolved_source.is_absolute():
                    resolved_source = result_path.parent / resolved_source
                if resolved_source.is_file():
                    actual_hash = file_hash(resolved_source)
                    record = {"source_id": source_id, "path": str(resolved_source), "actual_sha256": actual_hash}
                    if source.get("sha256") and source["sha256"] != actual_hash:
                        errors.append(f"source hash mismatch for {source_id}")
                    record["hash_match"] = not source.get("sha256") or source["sha256"] == actual_hash
                    details["source_files"].append(record)
                elif status == "complete":
                    errors.append(f"declared source file missing for {source_id}: {resolved_source}")

        artifacts = collect_artifacts(result.get("artifacts", {}))
        suffixes = set()
        all_svg_refs = set()
        for label, raw_path, declared_hash in artifacts:
            path = Path(raw_path)
            if not path.is_absolute():
                path = result_path.parent / path
            path = path.resolve()
            record = {"field": label, "path": str(path)}
            details["artifacts"].append(record)
            suffixes.add(path.suffix.lower())
            if path == output_path:
                record["status"] = "current audit; will be written"
                continue
            if not path.is_file() or path.stat().st_size == 0:
                errors.append(f"artifact missing or empty: {label} -> {path}")
                continue
            actual_hash = file_hash(path)
            record["sha256"] = actual_hash
            if declared_hash and declared_hash != actual_hash:
                errors.append(f"artifact hash mismatch: {label}")
            try:
                if result_path.parent not in path.parents and path != result_path.parent:
                    warnings.append(f"artifact is outside result directory: {path}")
            except OSError:
                pass
            if path.suffix.lower() == ".svg":
                svg_check, refs = check_svg(path, source_ids)
                details["svg"].append(svg_check)
                all_svg_refs.update(refs)
                errors.extend(f"{path.name}: {item}" for item in svg_check["errors"])
                warnings.extend(f"{path.name}: {item}" for item in svg_check["warnings"])
            elif path.suffix.lower() == ".png":
                try:
                    details["png"].append({"path": str(path), **check_png(path)})
                except ValueError as exc:
                    errors.append(f"{path.name}: {exc}")
            elif path.suffix.lower() == ".pdf":
                try:
                    details["pdf"].append({"path": str(path), **check_pdf(path)})
                except (ValueError, subprocess.SubprocessError) as exc:
                    errors.append(f"{path.name}: {exc}")
        if status == "complete":
            for suffix, label in ((".svg", "editable SVG"), (".png", "PNG preview"), (".pdf", "PDF export")):
                if suffix not in suffixes:
                    errors.append(f"complete result lacks required {label}")
        if not artifacts:
            errors.append("no artifact paths declared")
        report = {
            "status": "passed" if not errors else "failed",
            "case_id": result.get("case_id"), "result_status": status,
            "result": str(result_path), "errors": errors, "warnings": warnings,
            "source_references_in_svg": sorted(all_svg_refs), "details": details,
            "scope": "Structural and file checks only; scientific correctness and visual quality require separate inspection."
        }
    except Exception as exc:
        report = {"status": "failed", "errors": [f"audit could not read inputs: {exc}"], "warnings": warnings, "details": details}
    try:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except OSError as exc:
        print(f"error: cannot write audit report: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"status": report["status"], "errors": len(report["errors"]), "warnings": len(report.get("warnings", [])), "report": str(output_path)}))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
