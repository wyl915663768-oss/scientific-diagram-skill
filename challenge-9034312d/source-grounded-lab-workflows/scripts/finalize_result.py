#!/usr/bin/env python3
"""Synchronize result.json from actual artifacts without inventing scientific/visual checks."""

import argparse
import copy
import hashlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

from init_result import contract_fields
from svg_font import normalized_font_name


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def atomic_write_json(path, payload):
    temporary = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=Path(path).parent,
                                         prefix=Path(path).name + ".", suffix=".tmp", delete=False) as handle:
            temporary = Path(handle.name)
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(temporary, path)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


def load_json(path, required=True):
    if path is None:
        return None
    path = Path(path).resolve()
    if not path.is_file():
        if required:
            raise ValueError(f"required JSON is missing: {path}")
        return None
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON root must be an object: {path}")
    return value


def relative_path(path, base):
    path = Path(path).resolve()
    try:
        return str(path.relative_to(base))
    except ValueError:
        return str(path)


def copy_into(path, base, preferred_name, protected=None):
    source = Path(path).resolve()
    if not source.is_file():
        raise ValueError(f"artifact is missing: {source}")
    target = source if base in source.parents else base / preferred_name
    if protected is not None and target == Path(protected).resolve():
        raise ValueError(f"artifact copy would overwrite or self-declare the active result: {target}")
    if source != target:
        if target.exists() and os.path.samefile(source, target):
            raise ValueError(f"source and target refer to the same file: {source}")
        before = sha256(source)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=target.parent, prefix=target.name + ".", suffix=".tmp", delete=False) as handle:
                temporary = Path(handle.name)
            shutil.copy2(source, temporary)
            if sha256(source) != before or sha256(temporary) != before:
                raise ValueError(f"artifact changed during copy: {source}")
            os.replace(temporary, target)
        finally:
            if temporary is not None and temporary.exists():
                temporary.unlink()
    return target


def artifact_record(path, base):
    return {"path": relative_path(path, base), "sha256": sha256(path)}


def typed_value(schema, record, many=False):
    records = record if isinstance(record, list) else [record]
    schema_type = schema.get("type") if isinstance(schema, dict) else None
    types = schema_type if isinstance(schema_type, list) else [schema_type]
    if "array" in types or (schema_type is None and many):
        item_schema = schema.get("items", {}) if isinstance(schema, dict) else {}
        item_type = item_schema.get("type") if isinstance(item_schema, dict) else None
        return records if item_type == "object" else [item["path"] for item in records]
    if not records:
        return None
    if len(records) != 1:
        raise ValueError("contract field accepts one value but multiple exports were produced")
    if "object" in types:
        return records[0]
    return records[0]["path"]


def review_path(review, key, base):
    value = review.get(key)
    if not value:
        return None
    path = Path(value)
    return path if path.is_absolute() else base / path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True)
    parser.add_argument("--result", required=True)
    parser.add_argument("--evidence", required=True)
    parser.add_argument("--spec", required=True)
    parser.add_argument("--editable-source", required=True)
    parser.add_argument("--export-report")
    parser.add_argument("--evidence-audit")
    parser.add_argument("--topology-audit")
    parser.add_argument("--topology-not-applicable", action="store_true")
    parser.add_argument("--manifest", action="append", default=[])
    parser.add_argument("--visual-review")
    parser.add_argument("--scientific-review")
    parser.add_argument("--change-record", action="append", default=[])
    parser.add_argument("--extra-artifact", action="append", default=[], help="ROLE=PATH")
    parser.add_argument("--summary")
    parser.add_argument("--outcome", choices=["auto", "partial", "blocked", "failed"], default="auto")
    args = parser.parse_args()
    try:
        case = load_json(args.case)
        result_path = Path(args.result).resolve()
        result = load_json(result_path)
        evidence = load_json(args.evidence)
        spec_path = Path(args.spec).resolve()
        spec = load_json(spec_path)
        base = result_path.parent
        base.mkdir(parents=True, exist_ok=True)
        expected_id = case.get("case_id", case.get("id"))
        if result.get("case_id") != expected_id:
            raise ValueError("result case_id does not match the case")
        original_rubric = copy.deepcopy(case.get("own16rubric")) if "own16rubric" in case else None
        source_path = Path(args.editable_source).resolve()
        if source_path.suffix.lower() != ".svg" or not source_path.is_file():
            raise ValueError("editable source must be an existing SVG")
        source_hash = sha256(source_path)
        spec_copy = copy_into(spec_path, base, "figure.spec.json", protected=result_path)
        evidence_copy = copy_into(Path(args.evidence), base, "evidence.json", protected=result_path)
        spec_hash = sha256(spec_copy)
        evidence_hash = sha256(evidence_copy)
        manifests = []
        manifest_payloads = []
        for raw in args.manifest:
            manifest_path = Path(raw).resolve()
            manifest = load_json(manifest_path)
            if manifest.get("svg_sha256") and manifest["svg_sha256"] != source_hash:
                raise ValueError(f"stale build manifest: {manifest_path}")
            if manifest.get("output_sha256") and manifest["output_sha256"] != source_hash:
                raise ValueError(f"stale edit manifest: {manifest_path}")
            if manifest.get("spec_sha256") and manifest["spec_sha256"] != sha256(spec_path):
                raise ValueError(f"manifest specification is stale: {manifest_path}")
            manifests.append(copy_into(manifest_path, base, manifest_path.name, protected=result_path))
            manifest_payloads.append(manifest)
        export_report = load_json(args.export_report, required=False)
        exports = []
        export_inspections = {}
        export_failures = []
        constraints = evidence.get("constraints", {})
        declared_formats = constraints.get("formats", []) if isinstance(constraints, dict) else []
        required_formats = {str(fmt).lower().lstrip(".") for fmt in declared_formats} & {"png", "pdf"} if isinstance(declared_formats, list) else set()
        if export_report:
            if export_report.get("input_sha256") != source_hash:
                raise ValueError("export report does not match the current editable source")
            for item in export_report.get("exports", []):
                path = Path(item["path"]).resolve()
                fmt = item.get("format", path.suffix.lstrip("."))
                if item.get("status") != "complete" or not path.is_file() or path.stat().st_size == 0:
                    export_failures.append({
                        "format": fmt,
                        "detail": item.get("error") or f"export is incomplete or missing: {path}"
                    })
                    continue
                if item.get("sha256") and item["sha256"] != sha256(path):
                    raise ValueError(f"export hash is stale: {path}")
                retained = copy_into(path, base, f"figure.{fmt}", protected=result_path)
                exports.append({"format": fmt, **artifact_record(retained, base), "renderer": item.get("renderer")})
                export_inspections[fmt] = item.get("inspection", {}) if isinstance(item.get("inspection", {}), dict) else {}
            if export_report.get("status") != "complete" and not export_report.get("exports"):
                export_failures.append({"format": "all", "detail": export_report.get("error", "export did not complete")})
            manifests.append(copy_into(Path(args.export_report), base, Path(args.export_report).name, protected=result_path))
        if not required_formats and export_report:
            required_formats = {str(item.get("format", "")).lower() for item in export_report.get("exports", [])} & {"png", "pdf"}
        successful_formats = {item["format"] for item in exports}
        failed_formats = {item["format"] for item in export_failures}
        for fmt in sorted(required_formats - successful_formats - failed_formats):
            export_failures.append({"format": fmt, "detail": f"required {fmt.upper()} export is absent from the export report"})
        export_passed = ((not required_formats and not export_report) or
                         (bool(exports) and required_formats <= successful_formats and not export_failures and
                          bool(export_report) and export_report.get("status") == "complete"))
        evidence_audit = load_json(args.evidence_audit, required=False)
        topology_audit = load_json(args.topology_audit, required=False)
        if args.topology_not_applicable and args.topology_audit:
            raise ValueError("choose --topology-audit or --topology-not-applicable, not both")
        visual = load_json(args.visual_review, required=False) or {}
        scientific = load_json(args.scientific_review, required=False) or {}

        artifacts = {
            "editable_source": relative_path(source_path, base),
            "specification": relative_path(spec_copy, base),
            "evidence_ledger": relative_path(evidence_copy, base),
            "manifests": [relative_path(path, base) for path in manifests]
        }
        audits = []
        for label, path in (("evidence", args.evidence_audit), ("topology", args.topology_audit),
                            ("visual_review", args.visual_review), ("scientific_review", args.scientific_review)):
            if path:
                copied = copy_into(Path(path), base, Path(path).name, protected=result_path)
                audits.append(relative_path(copied, base))
                artifacts[f"{label}_report"] = relative_path(copied, base)
        for export in exports:
            artifacts[f"preview_{export['format']}"] = export["path"]
        artifacts["delivery_audit"] = "delivery-audit.json"
        audits.append("delivery-audit.json")
        for assignment in args.extra_artifact:
            role, separator, raw_path = assignment.partition("=")
            if not separator or not role:
                raise ValueError("--extra-artifact must be ROLE=PATH")
            copied = copy_into(Path(raw_path), base, Path(raw_path).name, protected=result_path)
            artifacts[role] = relative_path(copied, base)
        artifacts["audits"] = audits

        source_records = []
        result_sources = []
        source_files = {}
        for source in evidence.get("sources", []):
            source_id = source["source_id"]
            raw_path = source.get("path")
            resolved = None
            if raw_path:
                resolved = Path(raw_path)
                if not resolved.is_absolute():
                    resolved = Path(args.evidence).resolve().parent / resolved
                if resolved.is_file():
                    source_files[source_id] = resolved
            used_for = []
            for collection, key in (("entities", "entity_id"), ("relations", "relation_id"), ("interfaces", "interface_id"),
                                            ("abstract_panels", "panel_id"), ("claims", "claim_id")):
                used_for.extend(item[key] for item in evidence.get(collection, []) if source_id in item.get("source_ids", []))
            used_for.extend(item["element_id"] for item in evidence.get("data_mappings", [])
                            if item.get("element_id") and source_id in item.get("source_ids", []))
            record = {
                "source_id": source_id, "path": str(resolved) if resolved else raw_path,
                "version": source.get("version"),
                "locator": "; ".join(source.get("locators", [])),
                "used_for": used_for
            }
            if resolved and resolved.is_file():
                actual = sha256(resolved)
                if source.get("sha256") and source["sha256"] != actual:
                    raise ValueError(f"source hash mismatch for {source_id}")
                record["sha256"] = actual
            source_records.append(record)
            result_sources.append(record)

        element_records = []
        for collection, key in (("entities", "entity_id"), ("interfaces", "interface_id"), ("relations", "relation_id"),
                                ("abstract_panels", "panel_id"), ("claims", "claim_id")):
            for item in evidence.get(collection, []):
                element_records.append({
                    "element_id": item[key], "source_ids": item.get("source_ids", []),
                    "locator": item.get("locator"), "verification": "mapped in evidence; final comparison not supplied",
                    "status": "mapped"
                })
        for index, item in enumerate(evidence.get("data_mappings", [])):
            element_records.append({
                "element_id": item.get("element_id", f"data-mapping-{index + 1}"),
                "source_ids": item.get("source_ids", []), "locator": item.get("locator"),
                "verification": "mapped fields/unit/transform; final comparison not supplied", "status": "mapped"
            })
        for collection in ("lanes", "groups"):
            for item in spec.get(collection, []):
                element_records.append({
                    "element_id": item["id"], "source_ids": item.get("source_ids", []),
                    "locator": f"{collection} declaration in resolved specification",
                    "verification": "mapped in evidence; final comparison not supplied", "status": "mapped"
                })
        for item in spec.get("annotations", []):
            if item.get("role", "scientific") in {"panel_label", "navigation", "decorative"}:
                continue
            element_records.append({
                "element_id": item["id"], "source_ids": item.get("source_ids", []),
                "locator": "scientific annotation in resolved specification",
                "verification": "mapped in evidence; final comparison not supplied", "status": "mapped"
            })
        if spec.get("abstract_type") == "graphical_abstract":
            known_element_ids = {record["element_id"] for record in element_records}
            for manifest in manifest_payloads:
                for item in manifest.get("abstract_elements", []):
                    element_id = item.get("element_id")
                    if not element_id or element_id in known_element_ids:
                        continue
                    element_records.append({
                        "element_id": element_id, "source_ids": item.get("source_ids", []),
                        "locator": item.get("locator") or f"{item.get('kind', 'element')} in panel {item.get('panel_id')}; see child evidence ledger",
                        "verification": "mapped through composed abstract manifest; final comparison not supplied",
                        "status": "mapped"
                    })
                    known_element_ids.add(element_id)
                    for source in result_sources:
                        if source["source_id"] in item.get("source_ids", []) and element_id not in source["used_for"]:
                            source["used_for"].append(element_id)
        raw_verified = scientific.get("verified_elements", [])
        if not isinstance(raw_verified, list) or any(not isinstance(item, str) or not item for item in raw_verified):
            raise ValueError("scientific review verified_elements must be an array of nonempty IDs")
        if len(raw_verified) != len(set(raw_verified)):
            raise ValueError("scientific review verified_elements contains duplicate IDs")
        verified_elements = set(raw_verified)
        for record in element_records:
            if record["element_id"] in verified_elements:
                record["status"] = "verified"
                record["verification"] = scientific.get("method", "element-level source comparison")

        changes = [item for item in result.get("change_records", []) if item.get("origin") != "finalize_result"]
        for raw in args.change_record:
            record = load_json(raw)
            record["origin"] = "finalize_result"
            changes.append(record)
        for manifest_path in args.manifest:
            manifest = load_json(manifest_path)
            for change in manifest.get("changes", []):
                changes.append({
                    "element_ids": [change.get("element_id")], "before": change.get("before"),
                    "after": change.get("after"), "reason": change.get("reason"),
                    "source_ids": change.get("source_ids", []), "human_confirmation": "not_requested",
                    "origin": "finalize_result"
                })

        checks = dict(result.get("checks", {}))
        checks.update({
            "scientific": {"status": scientific.get("status", "not_checked"), "method": scientific.get("method"),
                           "report": artifacts.get("scientific_review_report")},
            "visual": {"status": visual.get("status", "not_checked"), "detail": visual.get("detail"),
                       "svg_sha256": visual.get("svg_sha256"), "report": artifacts.get("visual_review_report")},
            "evidence": {"status": evidence_audit.get("status", "not_checked") if evidence_audit else "not_checked",
                         "report": artifacts.get("evidence_report")},
            "topology": {"status": "not_applicable" if args.topology_not_applicable else (topology_audit.get("status", "not_checked") if topology_audit else "not_checked"),
                         "report": artifacts.get("topology_report")},
            "structural": {"status": "external", "report": "delivery-audit.json",
                           "detail": "Independent structural verdict is produced after finalization"},
            "export": {"status": ("not_applicable" if not required_formats and not export_report else
                                   "passed" if export_passed else (export_report.get("status", "not_checked") if export_report else "not_checked")),
                       "report": relative_path(Path(args.export_report).resolve(), base) if export_report else None,
                       "required_formats": sorted(required_formats)}
        })

        manual_uncertainty = [item for item in result.get("uncertainty", []) if item.get("origin") not in {"finalize_result", "evidence_ledger", "audit_delivery"}]
        for issue in evidence.get("issues", []):
            if issue.get("resolved") or issue.get("status") == "resolved":
                continue
            manual_uncertainty.append({
                "kind": issue.get("kind", "other"), "element_ids": issue.get("element_ids", []),
                "detail": issue.get("detail", issue.get("description", "Unresolved evidence-ledger issue")),
                "impact": issue.get("impact", "completion status remains partial"),
                "resolution": issue.get("resolution", "Resolve the evidence-ledger issue and rerun finalization"),
                "origin": "evidence_ledger"
            })
        automatic = []
        def limit(kind, detail, resolution):
            automatic.append({"kind": kind, "element_ids": [], "detail": detail, "impact": "completion status remains partial",
                              "resolution": resolution, "origin": "finalize_result"})
        quality_checks = {
            "font": {"status": "not_applicable", "required": False},
            "resolution": {"status": "not_applicable", "required": False},
            "color_space": {"status": "not_applicable", "required": False}
        }
        requested_dpi = constraints.get("dpi", constraints.get("resolution_dpi")) if isinstance(constraints, dict) else None
        if requested_dpi is not None:
            quality_checks["resolution"] = {"status": "not_checked", "required": True, "requested_dpi": requested_dpi}
            if "png" not in required_formats:
                quality_checks["resolution"]["status"] = "not_applicable"
            else:
                try:
                    dpi_matches = abs(float(export_report.get("requested_dpi")) - float(requested_dpi)) <= 1e-6
                except (TypeError, ValueError, AttributeError):
                    dpi_matches = False
                png_inspection = export_inspections.get("png", {})
                if dpi_matches and png_inspection.get("dimension_matches_requested_dpi") is True:
                    quality_checks["resolution"].update({"status": "passed", "inspection": png_inspection})
                else:
                    limit("capability_failure", f"Requested {requested_dpi} DPI is not verified by the current PNG export",
                          "Export at the requested DPI and require export_svg.py dimension_matches_requested_dpi=true")
        requested_font = constraints.get("font") if isinstance(constraints, dict) else None
        if requested_font:
            actual_fonts = set()
            embedding_values = []
            for fmt, inspection in export_inspections.items():
                for record in inspection.get("fonts", []):
                    if isinstance(record, dict) and record.get("name"):
                        actual_fonts.add(str(record["name"]))
                if inspection.get("all_fonts_embedded") is not None:
                    embedding_values.append(bool(inspection["all_fonts_embedded"]))
                if inspection.get("embedded") is not None:
                    embedding_values.append(bool(inspection["embedded"]))
                inspected_fonts = inspection.get("actual_fonts", [])
                if isinstance(inspected_fonts, str):
                    inspected_fonts = [inspected_fonts]
                for name in inspected_fonts if isinstance(inspected_fonts, list) else []:
                    actual_fonts.add(str(name))
            for manifest in manifest_payloads:
                font_record = manifest.get("font", {})
                if isinstance(font_record, dict) and font_record.get("resolved_family"):
                    actual_fonts.add(str(font_record["resolved_family"]))
            visual_font = visual.get("font", {}) if isinstance(visual.get("font", {}), dict) else {}
            visual_actual = visual_font.get("actual", visual.get("actual_fonts", []))
            if isinstance(visual_actual, str):
                visual_actual = [visual_actual]
            for name in visual_actual if isinstance(visual_actual, list) else []:
                actual_fonts.add(str(name))
            font_check = {"required": True, "requested": requested_font,
                          "actual": sorted(actual_fonts), "embedding_values": embedding_values}
            if actual_fonts and any(normalized_font_name(requested_font) == normalized_font_name(name) for name in actual_fonts):
                font_check["status"] = "passed" if all(embedding_values or [True]) else "not_checked"
            elif actual_fonts and visual.get("font_substitution_accepted") is True:
                font_check["status"] = "passed_with_fallback"
                font_check["fallback_accepted_by_visual_review"] = True
            else:
                font_check["status"] = "not_checked"
            if "pdf" in required_formats and (not embedding_values or not all(embedding_values)):
                font_check["status"] = "not_checked"
            quality_checks["font"] = font_check
            if font_check["status"] == "not_checked":
                limit("capability_failure", f"Requested font {requested_font} or PDF font embedding is not verified; actual={sorted(actual_fonts)}",
                      "Inspect actual exported fonts; use the requested font or record an explicit visual-review font_substitution_accepted decision with embedded fallback fonts")
        requested_color_space = constraints.get("color_space") if isinstance(constraints, dict) else None
        if requested_color_space:
            color_review = visual.get("color_space", {}) if isinstance(visual.get("color_space", {}), dict) else {}
            color_matches = (color_review.get("status") == "passed" and
                             str(color_review.get("actual", "")).casefold() == str(requested_color_space).casefold())
            quality_checks["color_space"] = {"required": True, "requested": requested_color_space,
                                             "actual": color_review.get("actual"),
                                             "status": "passed" if color_matches else "not_checked"}
            if not color_matches:
                limit("capability_failure", f"Requested color space {requested_color_space} is not verified",
                      "Run an actual color-space inspection and record it in the current visual review")
        checks.update(quality_checks)
        if not exports and required_formats:
            limit("capability_failure", "No complete required PNG/PDF exports are recorded", "Run export_svg.py with the required formats")
        for failure in export_failures:
            limit("capability_failure", f"{str(failure['format']).upper()} export did not complete: {failure['detail']}",
                  "Resolve the reported renderer/export failure, rerun export, and inspect the new file")
        required_audits = [("evidence", evidence_audit)] if args.topology_not_applicable else [("evidence", evidence_audit), ("topology", topology_audit)]
        for name, report in required_audits:
            if not report or report.get("status") != "passed":
                limit("other", f"{name} audit has not passed", f"Run the {name} audit and resolve its errors")
        if evidence_audit and evidence_audit.get("spec_sha256") != spec_hash:
            limit("other", "Evidence audit is not bound to the current specification hash", "Rerun audit_evidence.py on the resolved specification")
        if evidence_audit and evidence_audit.get("evidence_sha256") != evidence_hash:
            limit("other", "Evidence audit is not bound to the current evidence-ledger hash", "Rerun audit_evidence.py on the current evidence ledger")
        if topology_audit and topology_audit.get("svg_sha256") != source_hash:
            limit("other", "Topology audit is not bound to the current editable SVG hash", "Rerun the topology audit on the current SVG")
        if scientific.get("status") != "passed":
            limit("other", "Scientific source comparison is not passed", "Compare every scientific element with its source")
        elif scientific.get("spec_sha256") != spec_hash:
            limit("other", "Scientific review is not bound to the current specification hash", "Review the regenerated specification and record spec_sha256")
        elif scientific.get("svg_sha256") != source_hash:
            limit("other", "Scientific review is not bound to the current editable SVG hash", "Review the current SVG and record svg_sha256")
        known_elements = {record["element_id"] for record in element_records}
        unknown_verified = sorted(verified_elements - known_elements)
        if unknown_verified:
            automatic.append({"kind": "other", "element_ids": unknown_verified,
                              "detail": "Scientific review contains IDs absent from the final evidence/specification",
                              "impact": "completion status remains partial",
                              "resolution": "Review the current element IDs and remove stale or unknown IDs",
                              "origin": "finalize_result"})
        missing_verification = [record["element_id"] for record in element_records if record["status"] != "verified"]
        if missing_verification:
            automatic.append({"kind": "other", "element_ids": missing_verification, "detail": "Elements lack final scientific verification",
                              "impact": "completion status remains partial", "resolution": "Include these IDs in verified_elements after source comparison",
                              "origin": "finalize_result"})
        export_by_format = {item["format"]: item for item in exports}
        if visual.get("status") != "passed":
            limit("visual_check", "Rendered visual inspection is not passed", "Inspect the latest PNG/PDF and record the review")
        else:
            for fmt in sorted(required_formats):
                export = export_by_format.get(fmt)
                if not export:
                    limit("capability_failure", f"Missing {fmt.upper()} export", f"Export and inspect {fmt.upper()}")
                elif visual.get(f"{fmt}_sha256") != export["sha256"]:
                    limit("visual_check", f"Visual review is not bound to the current {fmt.upper()} hash",
                          f"Inspect the current {fmt.upper()} and record {fmt}_sha256")
            if not required_formats and visual.get("svg_sha256") != source_hash:
                limit("visual_check", "SVG-only visual review is not bound to the current editable SVG hash",
                      "Inspect the current rendered SVG and record svg_sha256")
        unresolved = [item for item in manual_uncertainty if not item.get("resolved")]
        can_complete = not automatic and not unresolved and source_path.is_file() and (bool(exports) or not required_formats)
        status = args.outcome
        if status == "auto":
            status = "complete" if can_complete else "partial"

        result.update({
            "case_id": expected_id, "status": status,
            "summary": args.summary or ("Actual artifacts, source mappings and completion prerequisites are synchronized; see the independent delivery audit." if status == "complete"
                                        else "Usable artifacts synchronized; unresolved checks are listed in uncertainty."),
            "artifacts": artifacts, "sources": result_sources, "evidence": element_records,
            "data_mappings": evidence.get("data_mappings", []), "change_records": changes,
            "checks": checks, "uncertainty": manual_uncertainty + automatic
        })
        fields, schemas = contract_fields(case)
        source_contract = artifact_record(source_path, base)
        for field in fields:
            if field == "editable_source":
                result[field] = typed_value(schemas.get(field), source_contract)
            elif field == "exports":
                records = [{key: value for key, value in item.items() if key != "format"} for item in exports]
                result[field] = typed_value(schemas.get(field), records, many=True) if records else []
            elif field == "source_log":
                result[field] = result_sources if not isinstance(schemas.get(field), dict) or schemas[field].get("type") in {None, "array"} else result[field]
        if "own16rubric" in case:
            if "own16rubric" in result and result["own16rubric"] != original_rubric:
                raise ValueError("own16rubric was changed")
            result["own16rubric"] = original_rubric
        atomic_write_json(result_path, result)
        print(json.dumps({"status": status, "result": str(result_path), "artifacts": len(artifacts),
                          "elements": len(element_records), "uncertainty": len(result["uncertainty"])}))
        return 0
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
