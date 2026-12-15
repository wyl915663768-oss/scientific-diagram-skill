#!/usr/bin/env python3
"""Audit case fields, artifact existence, SVG editability, sources, PNG and PDF."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zlib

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
    semantic_ids = set()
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
        for attribute in ("data-entity-id", "data-relation-id", "data-interface-id"):
            if element.get(attribute):
                semantic_ids.add(element.get(attribute))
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
    checks.update({"editable_text_elements": text_count, "groups": group_count,
                   "raster_images": image_count, "semantic_ids": sorted(semantic_ids)})
    return checks, source_refs


def check_png(path):
    raw = path.read_bytes()
    if len(raw) < 45 or raw[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("invalid PNG signature or truncated file")
    result = {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
    offset = 8
    saw_idat = False
    saw_iend = False
    idat_parts = []
    png_header = None
    while offset + 12 <= len(raw):
        length = struct.unpack(">I", raw[offset:offset + 4])[0]
        kind = raw[offset + 4:offset + 8]
        end = offset + 12 + length
        if end > len(raw):
            raise ValueError("truncated PNG chunk")
        payload = raw[offset + 8:offset + 8 + length]
        expected_crc = struct.unpack(">I", raw[offset + 8 + length:end])[0]
        if zlib.crc32(kind + payload) & 0xFFFFFFFF != expected_crc:
            raise ValueError(f"PNG CRC mismatch in {kind.decode('latin1')} chunk")
        if kind == b"IHDR":
            if offset != 8 or length != 13:
                raise ValueError("invalid PNG IHDR")
            width, height = struct.unpack(">II", payload[:8])
            if width == 0 or height == 0:
                raise ValueError("zero PNG dimension")
            png_header = struct.unpack(">IIBBBBB", payload)
            result["width_px"], result["height_px"] = width, height
        elif kind == b"pHYs" and length == 9:
            x_ppu, y_ppu, unit = struct.unpack(">IIB", payload)
            result["pixels_per_unit"] = [x_ppu, y_ppu, unit]
            if unit == 1:
                result["dpi_xy"] = [x_ppu * 0.0254, y_ppu * 0.0254]
        elif kind == b"IDAT":
            saw_idat = True
            idat_parts.append(payload)
        elif kind == b"IEND":
            if length != 0 or end != len(raw):
                raise ValueError("invalid PNG IEND or trailing data")
            saw_iend = True
        offset = end
        if saw_iend:
            break
    if "width_px" not in result or not saw_idat or not saw_iend:
        raise ValueError("PNG lacks required nonzero IHDR dimensions, IDAT, or IEND")
    try:
        decompressor = zlib.decompressobj()
        pixels = decompressor.decompress(b"".join(idat_parts)) + decompressor.flush()
        if not decompressor.eof or decompressor.unused_data:
            raise ValueError("truncated or trailing PNG compressed data")
    except zlib.error as exc:
        raise ValueError(f"invalid PNG IDAT zlib stream: {exc}") from exc
    width, height, bit_depth, color_type, compression, filter_method, interlace = png_header
    if compression != 0 or filter_method != 0:
        raise ValueError("unsupported PNG compression or filter method")
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(color_type)
    allowed_depths = {0: {1, 2, 4, 8, 16}, 2: {8, 16}, 3: {1, 2, 4, 8},
                      4: {8, 16}, 6: {8, 16}}
    if channels is None or bit_depth not in allowed_depths[color_type]:
        raise ValueError("invalid PNG color-type/bit-depth combination")
    if interlace not in {0, 1}:
        raise ValueError("invalid PNG interlace method")

    def validate_pass(pass_width, pass_height, offset):
        if pass_width == 0 or pass_height == 0:
            return offset
        row_bytes = (pass_width * channels * bit_depth + 7) // 8
        pass_length = pass_height * (row_bytes + 1)
        if offset + pass_length > len(pixels):
            raise ValueError("PNG decompressed scanlines are truncated for IHDR/interlace passes")
        for row in range(pass_height):
            if pixels[offset + row * (row_bytes + 1)] > 4:
                raise ValueError("PNG contains an invalid row filter")
        return offset + pass_length

    if interlace == 0:
        offset = validate_pass(width, height, 0)
    else:
        offset = 0
        adam7 = ((0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4),
                 (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2))
        for start_x, start_y, step_x, step_y in adam7:
            pass_width = (width - start_x + step_x - 1) // step_x if width > start_x else 0
            pass_height = (height - start_y + step_y - 1) // step_y if height > start_y else 0
            offset = validate_pass(pass_width, pass_height, offset)
    if offset != len(pixels):
        raise ValueError("PNG decompressed scanline length differs from IHDR/interlace passes")
    result["pixel_stream_validated"] = True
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
            if completed.returncode != 0:
                raise ValueError(f"{tool} failed with exit {completed.returncode}")
        else:
            result[tool] = {"status": "not_checked", "reason": f"{tool} unavailable"}
    renderer = shutil.which("pdftoppm")
    if renderer:
        with tempfile.TemporaryDirectory(prefix="svg-delivery-pdf-") as directory:
            target = Path(directory) / "first-page"
            completed = subprocess.run([renderer, "-f", "1", "-singlefile", "-png", str(path), str(target)],
                                       capture_output=True, text=True, timeout=60, check=False)
            rendered = target.with_suffix(".png")
            if completed.returncode != 0 or not rendered.is_file():
                raise ValueError(f"pdftoppm could not render PDF: {(completed.stderr or completed.stdout)[-2000:]}")
            result["pdftoppm"] = {"returncode": 0, "preview": check_png(rendered)}
    else:
        result["pdftoppm"] = {"status": "not_checked", "reason": "pdftoppm unavailable"}
    return result


def atomic_write_json(path, payload):
    path = Path(path)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, prefix=path.name + ".",
                                         suffix=".tmp", delete=False) as handle:
            temporary = Path(handle.name)
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(temporary, path)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True)
    parser.add_argument("--result", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--downgrade-on-error", action="store_true",
                        help="Atomically downgrade a rejected complete result to partial/failed with an audit uncertainty")
    args = parser.parse_args()
    errors = []
    warnings = []
    details = {"svg": [], "png": [], "pdf": [], "artifacts": [], "source_files": [], "json_bindings": []}
    output_path = Path(args.output).resolve()
    case_path = Path(args.case).resolve()
    result_path = Path(args.result).resolve()
    unsafe_output = False
    for name, input_path in (("case", case_path), ("result", result_path)):
        if output_path == input_path or (output_path.exists() and input_path.exists() and os.path.samefile(output_path, input_path)):
            print(f"error: audit output must differ from {name} input", file=sys.stderr)
            return 2
    try:
        case = json.loads(case_path.read_text(encoding="utf-8"))
        result = json.loads(result_path.read_text(encoding="utf-8"))
        if not isinstance(result, dict):
            raise ValueError("result root must be an object")
        # Preflight every declared reference before detailed parsing. A malformed
        # early record must not prevent discovery of a later protected alias.
        alias_candidates = []
        raw_sources = result.get("sources", [])
        if isinstance(raw_sources, list):
            for index, source in enumerate(raw_sources):
                if isinstance(source, dict) and isinstance(source.get("path"), str):
                    alias_candidates.append((f"sources[{index}]", source["path"]))
        alias_candidates.extend(collect_artifacts(result.get("artifacts", {})))
        delivery_value = result.get("artifacts", {}).get("delivery_audit") if isinstance(result.get("artifacts"), dict) else None
        delivery_path = Path(delivery_value) if isinstance(delivery_value, str) else None
        if delivery_path is not None and not delivery_path.is_absolute():
            delivery_path = result_path.parent / delivery_path
        for label, raw_reference, *_ in alias_candidates:
            try:
                reference = Path(raw_reference)
                if not reference.is_absolute():
                    reference = result_path.parent / reference
                reference = reference.resolve()
                aliases_output = (reference == output_path or (reference.exists() and output_path.exists()
                                  and os.path.samefile(reference, output_path)))
                allowed_current_audit = (label == "artifacts.delivery_audit" or
                                         (label.startswith("artifacts.audits[") and delivery_path is not None
                                          and reference == delivery_path.resolve()))
                if aliases_output and not allowed_current_audit:
                    errors.append(f"audit output aliases declared source/artifact {label}: {reference}")
                    unsafe_output = True
            except (OSError, TypeError, ValueError):
                # Detailed validation reports malformed references without
                # weakening the output overwrite guard.
                continue
        if unsafe_output:
            print("error: refusing to write an audit over a declared source or artifact", file=sys.stderr)
            return 2
        expected_id = case.get("case_id", case.get("id"))
        if result.get("case_id") != expected_id:
            errors.append(f"case_id mismatch: expected {expected_id!r}, got {result.get('case_id')!r}")
        if "own16rubric" in case and result.get("own16rubric") != case.get("own16rubric"):
            errors.append("own16rubric is missing or changed")
        status = result.get("status")
        if not isinstance(result.get("summary"), str):
            errors.append("summary must be a string")
        if not isinstance(result.get("case_id"), str) or not result.get("case_id"):
            errors.append("case_id must be a nonempty string")
        if not isinstance(result.get("checks"), dict):
            errors.append("checks must be an object")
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
                if not isinstance(check, dict):
                    errors.append(f"complete result lacks a structured {check_name} check")
                elif check.get("status") not in {"passed", "not_applicable"}:
                    errors.append(f"complete result has unpassed {check_name} check")
        if status == "complete":
            unresolved = [item for item in result.get("uncertainty", [])
                          if not isinstance(item, dict) or not item.get("resolved")]
            if unresolved:
                errors.append("complete result contains unresolved uncertainty entries")
        elif status in {"partial", "blocked", "failed"}:
            uncertainties = result.get("uncertainty", [])
            actionable = [item for item in uncertainties if isinstance(item, dict)
                          and item.get("resolved") is False
                          and all(isinstance(item.get(key), str) and item[key].strip()
                                  for key in ("kind", "detail", "impact", "resolution"))]
            if not actionable:
                errors.append("partial/blocked/failed result lacks an actionable unresolved uncertainty record")

        source_ids = set()
        for index, source in enumerate(result.get("sources", []) if isinstance(result.get("sources"), list) else []):
            if not isinstance(source, dict) or not isinstance(source.get("source_id"), str):
                errors.append(f"sources[{index}] lacks source_id")
                continue
            source_id = source["source_id"]
            if source_id in source_ids:
                errors.append(f"duplicate result source_id {source_id}")
            source_ids.add(source_id)
            if status == "complete":
                if not source.get("path"):
                    errors.append(f"complete source {source_id} lacks path")
                if not source.get("locator") and not source.get("locators"):
                    errors.append(f"complete source {source_id} lacks a precise locator")
                if not source.get("sha256"):
                    errors.append(f"complete source {source_id} lacks an actual sha256")
            source_path = source.get("path")
            if source_path:
                resolved_source = Path(source_path)
                if not resolved_source.is_absolute():
                    resolved_source = result_path.parent / resolved_source
                resolved_source = resolved_source.resolve()
                if (output_path == resolved_source or (output_path.exists() and resolved_source.exists()
                        and os.path.samefile(output_path, resolved_source))):
                    errors.append(f"audit output aliases declared source {source_id}: {resolved_source}")
                    unsafe_output = True
                if resolved_source.is_file():
                    actual_hash = file_hash(resolved_source)
                    record = {"source_id": source_id, "path": str(resolved_source), "actual_sha256": actual_hash}
                    if source.get("sha256") and source["sha256"] != actual_hash:
                        errors.append(f"source hash mismatch for {source_id}")
                    record["hash_match"] = not source.get("sha256") or source["sha256"] == actual_hash
                    details["source_files"].append(record)
                elif status == "complete":
                    errors.append(f"declared source file missing for {source_id}: {resolved_source}")

        evidence_ids = set()
        for index, item in enumerate(result.get("evidence", []) if isinstance(result.get("evidence"), list) else []):
            if not isinstance(item, dict):
                errors.append(f"evidence[{index}] must be an object")
                continue
            element_id = item.get("element_id")
            if not isinstance(element_id, str) or not element_id:
                errors.append(f"evidence[{index}] lacks element_id")
                continue
            if element_id in evidence_ids:
                errors.append(f"duplicate evidence element_id {element_id}")
            evidence_ids.add(element_id)
            if status == "complete":
                if item.get("status") != "verified":
                    errors.append(f"evidence element {element_id} is not verified")
                if not item.get("source_ids") or not set(item.get("source_ids", [])) <= source_ids:
                    errors.append(f"evidence element {element_id} has missing or undeclared source_ids")
                if not item.get("locator") or not item.get("verification"):
                    errors.append(f"evidence element {element_id} lacks locator or verification")
        if status == "complete" and not evidence_ids:
            errors.append("complete result has no element-level evidence records")

        artifacts = collect_artifacts(result.get("artifacts", {}))
        suffixes = set()
        artifact_hashes = {}
        all_svg_refs = set()
        for label, raw_path, declared_hash in artifacts:
            path = Path(raw_path)
            if not path.is_absolute():
                path = result_path.parent / path
            path = path.resolve()
            record = {"field": label, "path": str(path)}
            details["artifacts"].append(record)
            suffixes.add(path.suffix.lower())
            aliases_output = (path == output_path or (path.exists() and output_path.exists()
                              and os.path.samefile(path, output_path)))
            delivery_value = result.get("artifacts", {}).get("delivery_audit")
            delivery_path = Path(delivery_value) if isinstance(delivery_value, str) else None
            if delivery_path is not None and not delivery_path.is_absolute():
                delivery_path = result_path.parent / delivery_path
            is_audit_list_entry = (label.startswith("artifacts.audits[") and delivery_path is not None
                                   and path == delivery_path.resolve())
            if aliases_output and (label == "artifacts.delivery_audit" or is_audit_list_entry):
                record["status"] = "current audit; will be written"
                continue
            if aliases_output:
                errors.append(f"audit output aliases declared artifact {label}: {path}")
                unsafe_output = True
                continue
            if not path.is_file() or path.stat().st_size == 0:
                errors.append(f"artifact missing or empty: {label} -> {path}")
                continue
            actual_hash = file_hash(path)
            record["sha256"] = actual_hash
            artifact_hashes[str(path)] = actual_hash
            if declared_hash and declared_hash != actual_hash:
                errors.append(f"artifact hash mismatch: {label}")
            try:
                if result_path.parent not in path.parents and path != result_path.parent:
                    message = f"artifact is outside result directory: {path}"
                    (errors if status == "complete" else warnings).append(message)
            except OSError:
                pass
            if path.suffix.lower() == ".svg":
                svg_check, refs = check_svg(path, source_ids)
                details["svg"].append(svg_check)
                all_svg_refs.update(refs)
                errors.extend(f"{path.name}: {item}" for item in svg_check["errors"])
                warnings.extend(f"{path.name}: {item}" for item in svg_check["warnings"])
                if status == "complete":
                    missing_evidence = sorted(set(svg_check.get("semantic_ids", [])) - evidence_ids)
                    if missing_evidence:
                        errors.append(f"{path.name}: semantic elements lack evidence records: {missing_evidence[:30]}")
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
        if unsafe_output:
            print("error: refusing to write an audit over a declared source or artifact", file=sys.stderr)
            return 2
        def declared_artifact_path(role):
            raw_value = result.get("artifacts", {}).get(role)
            raw_path = raw_value.get("path") if isinstance(raw_value, dict) else raw_value
            if not isinstance(raw_path, str) or not raw_path:
                return None
            path = Path(raw_path)
            return (path if path.is_absolute() else result_path.parent / path).resolve()

        required_formats = set()
        evidence_payload = None
        if status == "complete":
            evidence_path = declared_artifact_path("evidence_ledger")
            try:
                evidence_payload = json.loads(evidence_path.read_text(encoding="utf-8"))
                formats = evidence_payload.get("constraints", {}).get("formats")
                if not isinstance(formats, list) or not formats:
                    raise ValueError("formats are not explicitly declared")
                normalized = [str(fmt).lower().lstrip(".") for fmt in formats]
                if any(fmt not in {"svg", "png", "pdf"} for fmt in normalized) or len(normalized) != len(set(normalized)):
                    raise ValueError("formats contain unsupported or duplicate entries")
                required_formats = set(normalized) & {"png", "pdf"}
            except Exception as exc:
                errors.append(f"cannot derive required formats from current evidence ledger: {exc}")
            for field in ("editable_source", "exports", "export_artifact"):
                if field not in fields:
                    continue
                if field in {"exports", "export_artifact"} and not required_formats:
                    continue  # SVG-only delivery is represented by editable_source.
                references = collect_artifacts(result.get(field), field)
                if not references:
                    errors.append(f"complete contract field {field} has no artifact reference")
                for label, raw_path, _ in references:
                    reference = Path(raw_path)
                    if not reference.is_absolute():
                        reference = result_path.parent / reference
                    if str(reference.resolve()) not in artifact_hashes:
                        errors.append(f"contract artifact is absent from artifacts or missing: {label} -> {reference}")
            export_check = result.get("checks", {}).get("export", {}) if isinstance(result.get("checks"), dict) else {}
            declared_required = export_check.get("required_formats") if isinstance(export_check, dict) else None
            if declared_required != sorted(required_formats):
                errors.append("checks.export.required_formats does not match the current evidence constraints")
            required_suffixes = [(".svg", "editable SVG")] + [
                (f".{fmt}", f"{fmt.upper()} export") for fmt in sorted(required_formats)
            ]
            for suffix, label in required_suffixes:
                if suffix not in suffixes:
                    errors.append(f"complete result lacks required {label}")
            if "pdf" in required_formats:
                for pdf_check in details["pdf"]:
                    if pdf_check.get("pdftoppm", {}).get("status") == "not_checked":
                        errors.append(f"{Path(pdf_check['path']).name}: complete PDF requires actual rendered readback")
        if not artifacts and status not in {"in_progress", "blocked", "failed"}:
            errors.append("no artifact paths declared")

        current_hashes = set(artifact_hashes.values())
        source_hashes = {item["actual_sha256"] for item in details["source_files"]}
        json_payloads = {}
        for raw_path, actual_hash in artifact_hashes.items():
            path = Path(raw_path)
            if path.suffix.lower() != ".json":
                continue
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError) as exc:
                errors.append(f"JSON artifact cannot be read: {path.name}: {exc}")
                continue
            if not isinstance(payload, dict):
                errors.append(f"JSON audit/manifest root must be an object: {path.name}")
                continue
            json_payloads[str(path)] = payload
            binding = {"path": str(path), "fields": []}
            details["json_bindings"].append(binding)
            for key in ("svg_sha256", "output_sha256", "input_sha256", "spec_sha256",
                        "evidence_sha256", "png_sha256", "pdf_sha256", "operations_sha256"):
                value = payload.get(key)
                if value is None:
                    continue
                binding["fields"].append(key)
                if value not in current_hashes:
                    message = f"{path.name}: {key} is not bound to a current declared artifact"
                    (errors if status == "complete" else warnings).append(message)
            if payload.get("data_sha256") and payload["data_sha256"] not in current_hashes | source_hashes:
                message = f"{path.name}: data_sha256 does not match a declared source or artifact"
                (errors if status == "complete" else warnings).append(message)
            if "source_sha256_before" in payload and payload.get("source_sha256_after") != payload.get("source_sha256_before"):
                errors.append(f"{path.name}: source SVG hash changed during editing")
            if "exports" in payload:
                if not isinstance(payload["exports"], list):
                    errors.append(f"{path.name}: exports must be an array")
                else:
                    for index, item in enumerate(payload["exports"]):
                        if not isinstance(item, dict):
                            errors.append(f"{path.name}: exports[{index}] must be an object")
                            continue
                        if payload.get("status") == "complete" and item.get("status") != "complete":
                            errors.append(f"{path.name}: complete export report contains an incomplete export")
                        if item.get("sha256") and item["sha256"] not in current_hashes:
                            message = f"{path.name}: exports[{index}] hash is not a current declared export"
                            (errors if status == "complete" else warnings).append(message)
        if status == "complete":
            spec_path = declared_artifact_path("specification")
            editable_path = declared_artifact_path("editable_source")
            evidence_path = declared_artifact_path("evidence_ledger")
            spec_hash = artifact_hashes.get(str(spec_path))
            editable_hash = artifact_hashes.get(str(editable_path))
            evidence_hash = artifact_hashes.get(str(evidence_path))
            for role, actual_hash in (("specification", spec_hash), ("editable_source", editable_hash),
                                      ("evidence_ledger", evidence_hash)):
                if actual_hash is None:
                    errors.append(f"complete result lacks a readable designated {role} artifact")

            def linked_check_payload(check_name):
                check = result.get("checks", {}).get(check_name, {})
                report_value = check.get("report") if isinstance(check, dict) else None
                if not isinstance(report_value, str) or not report_value:
                    errors.append(f"complete {check_name} check lacks a report pointer")
                    return None, None
                report_path = Path(report_value)
                report_path = (report_path if report_path.is_absolute() else result_path.parent / report_path).resolve()
                payload = json_payloads.get(str(report_path))
                if payload is None:
                    errors.append(f"complete {check_name} report is missing, unreadable, or not a declared JSON artifact: {report_path}")
                return payload, report_path

            scientific_payload, scientific_path = linked_check_payload("scientific")
            visual_payload, visual_path = linked_check_payload("visual")
            if scientific_path is not None and scientific_path == visual_path:
                errors.append("scientific and visual checks must reference distinct review reports")
            if scientific_payload is not None:
                if scientific_payload.get("spec_sha256") != spec_hash:
                    errors.append("scientific review is not bound specifically to the current specification")
                if scientific_payload.get("svg_sha256") != editable_hash:
                    errors.append("scientific review is not bound specifically to the current editable SVG")
                verified = scientific_payload.get("verified_elements")
                if not isinstance(verified, list) or set(verified) != evidence_ids or len(verified) != len(set(verified)):
                    errors.append("scientific review verified_elements must exactly cover current evidence element IDs")
                operations_path = declared_artifact_path("edit_operations")
                if operations_path is not None:
                    operations_hash = artifact_hashes.get(str(operations_path))
                    if scientific_payload.get("operations_sha256") != operations_hash:
                        errors.append("scientific review is not bound to the current edit operations")
            if visual_payload is not None:
                for fmt in sorted(required_formats or {"svg"}):
                    target_path = editable_path if fmt == "svg" else declared_artifact_path(f"preview_{fmt}")
                    expected_hash = artifact_hashes.get(str(target_path))
                    if target_path is None or expected_hash is None:
                        errors.append(f"visual review lacks its designated current {fmt.upper()} artifact")
                    elif not visual_payload.get(f"{fmt}_sha256") or visual_payload.get(f"{fmt}_sha256") != expected_hash:
                        errors.append(f"visual review is not bound specifically to the current {fmt.upper()} artifact")
            evidence_report, _ = linked_check_payload("evidence")
            if evidence_report is not None:
                if evidence_report.get("spec_sha256") != spec_hash:
                    errors.append("evidence audit is not bound specifically to the current specification")
                if evidence_report.get("evidence_sha256") != evidence_hash:
                    errors.append("evidence audit is not bound specifically to the current evidence ledger")
            topology_check = result.get("checks", {}).get("topology", {})
            if topology_check.get("status") == "passed":
                topology_report_path = topology_check.get("report")
                topology_report = json_payloads.get(str((result_path.parent / topology_report_path).resolve())) if topology_report_path else None
                if topology_report is None or topology_report.get("svg_sha256") != editable_hash:
                    errors.append("topology audit is not bound specifically to the current editable SVG")
            export_check = result.get("checks", {}).get("export", {})
            export_report_path = export_check.get("report") if isinstance(export_check, dict) else None
            if required_formats:
                export_report = json_payloads.get(str((result_path.parent / export_report_path).resolve())) if export_report_path else None
                if export_report is None or export_report.get("input_sha256") != editable_hash:
                    errors.append("export report is not bound specifically to the current editable SVG")
                else:
                    export_entries = export_report.get("exports", [])
                    if not isinstance(export_entries, list):
                        errors.append("export report exports must be an array")
                        export_entries = []
                    for fmt in sorted(required_formats):
                        expected_path = declared_artifact_path(f"preview_{fmt}")
                        expected_hash = artifact_hashes.get(str(expected_path))
                        matching = [item for item in export_entries if isinstance(item, dict)
                                    and str(item.get("format", "")).lower().lstrip(".") == fmt]
                        if expected_hash is None:
                            errors.append(f"export report lacks its designated current {fmt.upper()} artifact")
                        if len(matching) != 1 or matching[0].get("status") != "complete" or matching[0].get("sha256") != expected_hash:
                            errors.append(f"export report entry is not bound specifically to the current {fmt.upper()} export")
        downgraded_from_complete = False
        if args.downgrade_on_error and status == "complete" and errors:
            svg_usable = any(not item.get("errors") for item in details["svg"])
            new_status = "partial" if svg_usable else "failed"
            result["status"] = new_status
            result["summary"] = ((result.get("summary", "") + " ").strip() +
                                 f"Independent delivery audit rejected complete; status downgraded to {new_status}.")
            retained = [item for item in result.get("uncertainty", [])
                        if not isinstance(item, dict) or item.get("origin") != "audit_delivery"]
            retained.append({"kind": "other", "element_ids": [],
                             "detail": "Delivery audit rejected claimed complete: " + " | ".join(errors[:8]),
                             "impact": "the previous complete claim is invalid",
                             "resolution": "correct the listed artifact/check bindings, rerun finalization and inspection, then audit again",
                             "resolved": False, "origin": "audit_delivery"})
            result["uncertainty"] = retained
            if isinstance(result.get("checks"), dict):
                result["checks"]["structural"] = {"status": "failed", "report": "delivery-audit.json"}
            atomic_write_json(result_path, result)
            status = new_status
            downgraded_from_complete = True
            warnings.append(f"result.json was atomically downgraded from complete to {new_status}")
        report = {
            "status": "passed" if not errors else "failed",
            "delivery_complete": status == "complete" and not errors,
            "downgraded_from_complete": downgraded_from_complete,
            "case_id": result.get("case_id"), "result_status": status,
            "result": str(result_path), "errors": errors, "warnings": warnings,
            "source_references_in_svg": sorted(all_svg_refs), "details": details,
            "scope": "Structural and file checks only; scientific correctness and visual quality require separate inspection."
        }
    except Exception as exc:
        report = {"status": "failed", "delivery_complete": False,
                  "errors": [f"audit could not read inputs: {exc}"], "warnings": warnings, "details": details}
    if unsafe_output:
        print("error: refusing to write an audit over a declared source or artifact", file=sys.stderr)
        return 2
    try:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_json(output_path, report)
    except OSError as exc:
        print(f"error: cannot write audit report: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"status": report["status"], "delivery_complete": report.get("delivery_complete", False),
                      "errors": len(report["errors"]), "warnings": len(report.get("warnings", [])), "report": str(output_path)}))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
