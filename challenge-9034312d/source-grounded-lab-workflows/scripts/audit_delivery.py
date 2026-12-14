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
from svg_font import normalized_font_name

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
            result["width_px"], result["height_px"] = width, height
        elif kind == b"pHYs" and length == 9:
            x_ppu, y_ppu, unit = struct.unpack(">IIB", payload)
            result["pixels_per_unit"] = [x_ppu, y_ppu, unit]
            if unit == 1:
                result["dpi_xy"] = [x_ppu * 0.0254, y_ppu * 0.0254]
        elif kind == b"IDAT":
            saw_idat = True
        elif kind == b"IEND":
            if length != 0 or end != len(raw):
                raise ValueError("invalid PNG IEND or trailing data")
            saw_iend = True
        offset = end
        if saw_iend:
            break
    if "width_px" not in result or not saw_idat or not saw_iend:
        raise ValueError("PNG lacks required nonzero IHDR dimensions, IDAT, or IEND")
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
    for name, input_path in (("case", case_path), ("result", result_path)):
        if output_path == input_path or (output_path.exists() and input_path.exists() and os.path.samefile(output_path, input_path)):
            print(f"error: audit output must differ from {name} input", file=sys.stderr)
            return 2
    try:
        case = json.loads(case_path.read_text(encoding="utf-8"))
        result = json.loads(result_path.read_text(encoding="utf-8"))
        if not isinstance(result, dict):
            raise ValueError("result root must be an object")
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
            declared_constraints = {}
            if isinstance(result.get("artifacts"), dict):
                evidence_reference = result["artifacts"].get("evidence_ledger")
                if isinstance(evidence_reference, dict):
                    evidence_reference = evidence_reference.get("path")
                if isinstance(evidence_reference, str):
                    evidence_path = Path(evidence_reference)
                    if not evidence_path.is_absolute():
                        evidence_path = result_path.parent / evidence_path
                    try:
                        evidence_payload = json.loads(evidence_path.resolve().read_text(encoding="utf-8"))
                        if isinstance(evidence_payload.get("constraints"), dict):
                            declared_constraints = evidence_payload["constraints"]
                    except (OSError, ValueError, TypeError):
                        pass
            export_check_for_quality = result["checks"].get("export", {})
            quality_formats = export_check_for_quality.get("required_formats", []) if isinstance(export_check_for_quality, dict) else []
            requested_dpi = declared_constraints.get("dpi", declared_constraints.get("resolution_dpi"))
            constraint_required = {
                "font": bool(declared_constraints.get("font")),
                "resolution": requested_dpi is not None and "png" in quality_formats,
                "color_space": bool(declared_constraints.get("color_space"))
            }
            for check_name in ("font", "resolution", "color_space"):
                check = result["checks"].get(check_name)
                required = constraint_required[check_name] or (isinstance(check, dict) and bool(check.get("required")))
                if not isinstance(check, dict):
                    if required:
                        errors.append(f"complete result lacks required {check_name} quality check")
                    continue
                if required and check.get("required") is not True:
                    errors.append(f"complete result does not mark declared {check_name} constraint as required")
                allowed = {"passed"}
                if check_name == "font":
                    allowed.add("passed_with_fallback")
                if check_name == "resolution" and "png" not in quality_formats:
                    allowed.add("not_applicable")
                if required and check.get("status") not in allowed:
                    errors.append(f"complete result has unverified required {check_name} constraints")
                if required and check_name == "font":
                    actual_names = check.get("actual") if isinstance(check.get("actual"), list) else []
                    requested_name = declared_constraints.get("font", check.get("requested"))
                    if not actual_names:
                        errors.append("complete font check lacks actual font names")
                    if normalized_font_name(check.get("requested")) != normalized_font_name(requested_name):
                        errors.append("complete font check requested family differs from evidence")
                    exact_match = any(normalized_font_name(name) == normalized_font_name(requested_name) for name in actual_names)
                    if check.get("status") == "passed" and not exact_match:
                        errors.append("complete font check claims a pass without the requested font family")
                if required and check_name == "font" and check.get("status") == "passed_with_fallback" and check.get("fallback_accepted_by_visual_review") is not True:
                    errors.append("font fallback lacks explicit visual-review acceptance")
                if required and check_name == "resolution" and check.get("status") == "passed":
                    if not isinstance(check.get("inspection"), dict) or check["inspection"].get("dimension_matches_requested_dpi") is not True:
                        errors.append("complete resolution check lacks verified PNG dimensions")
                    try:
                        if abs(float(check.get("requested_dpi")) - float(requested_dpi)) > 1e-6:
                            errors.append("complete resolution check DPI differs from evidence")
                    except (TypeError, ValueError):
                        errors.append("complete resolution check lacks a numeric requested DPI")
                if required and check_name == "color_space" and check.get("status") == "passed":
                    if str(check.get("actual", "")).casefold() != str(declared_constraints.get("color_space", "")).casefold():
                        errors.append("complete color-space check differs from evidence")
        if status == "complete":
            unresolved = [item for item in result.get("uncertainty", [])
                          if not isinstance(item, dict) or not item.get("resolved")]
            if unresolved:
                errors.append("complete result contains unresolved uncertainty entries")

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
            if path == output_path:
                record["status"] = "current audit; will be written"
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
        if status == "complete":
            for field in ("editable_source", "exports"):
                if field not in fields:
                    continue
                references = collect_artifacts(result.get(field), field)
                if not references:
                    export_check = result.get("checks", {}).get("export", {}) if isinstance(result.get("checks"), dict) else {}
                    if field != "exports" or export_check.get("required_formats") != []:
                        errors.append(f"complete contract field {field} has no artifact reference")
                for label, raw_path, _ in references:
                    reference = Path(raw_path)
                    if not reference.is_absolute():
                        reference = result_path.parent / reference
                    if str(reference.resolve()) not in artifact_hashes:
                        errors.append(f"contract artifact is absent from artifacts or missing: {label} -> {reference}")
            export_check = result.get("checks", {}).get("export", {}) if isinstance(result.get("checks"), dict) else {}
            declared_required = export_check.get("required_formats") if isinstance(export_check, dict) else None
            if declared_required is None:
                declared_required = ["png", "pdf"]
            elif not isinstance(declared_required, list) or any(fmt not in {"png", "pdf"} for fmt in declared_required):
                errors.append("checks.export.required_formats must be an array containing only png/pdf")
                declared_required = ["png", "pdf"]
            if not declared_required:
                editable_hash = None
                visual_review_path = None
                for label, raw_path, _ in artifacts:
                    reference = Path(raw_path)
                    if not reference.is_absolute():
                        reference = result_path.parent / reference
                    reference = reference.resolve()
                    if label in {"editable_source", "artifacts.editable_source"}:
                        editable_hash = artifact_hashes.get(str(reference))
                    elif label in {"visual_review_report", "artifacts.visual_review_report"}:
                        visual_review_path = reference
                if not editable_hash:
                    errors.append("SVG-only complete result lacks a readable editable-source hash")
                if visual_review_path is None:
                    errors.append("SVG-only complete result lacks a visual-review report")
                else:
                    try:
                        visual_review = json.loads(visual_review_path.read_text(encoding="utf-8"))
                        if visual_review.get("svg_sha256") != editable_hash:
                            errors.append("SVG-only visual review is not bound to the current editable SVG")
                    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
                        errors.append(f"SVG-only visual review cannot be read: {exc}")
            required_suffixes = [(".svg", "editable SVG")] + [
                (f".{fmt}", f"{fmt.upper()} export") for fmt in declared_required if fmt in {"png", "pdf"}
            ]
            for suffix, label in required_suffixes:
                if suffix not in suffixes:
                    errors.append(f"complete result lacks required {label}")
        if not artifacts and status not in {"in_progress", "blocked", "failed"}:
            errors.append("no artifact paths declared")

        current_hashes = set(artifact_hashes.values())
        source_hashes = {item["actual_sha256"] for item in details["source_files"]}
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
