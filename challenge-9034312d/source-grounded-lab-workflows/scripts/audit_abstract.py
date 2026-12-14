#!/usr/bin/env python3
"""Independently audit graphical-abstract story, component, chart, and hash bindings."""

import argparse
import hashlib
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

SVG = "http://www.w3.org/2000/svg"
ROLES = {"problem", "method", "results", "conclusion"}


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_json(path):
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON root must be an object: {path}")
    return value


def resolve(raw_path, base):
    path = Path(raw_path)
    return path.resolve() if path.is_absolute() else (base / path).resolve()


def normalize_text(value):
    return re.sub(r"\s+", " ", str(value)).strip()


def by_id(items, key, label, errors):
    result = {}
    for item in items if isinstance(items, list) else []:
        value = item.get(key) if isinstance(item, dict) else None
        if not isinstance(value, str) or not value:
            errors.append(f"{label} contains an item without {key}")
            continue
        if value in result:
            errors.append(f"duplicate {label} ID {value}")
        result[value] = item
    return result


def compare_sources(element_id, expected, actual, errors):
    if set(expected or []) != set(actual or []):
        errors.append(f"{element_id} source_ids differ between evidence and abstract specification")


def audit_chart(panel, child_spec, child_manifest, mappings, evidence_sources, source_base, errors):
    mapping_id = panel.get("data_element_id")
    mapping = mappings.get(mapping_id)
    if mapping is None:
        errors.append(f"chart panel {panel['id']} lacks evidence data_mapping {mapping_id}")
        return
    compare_sources(mapping_id, mapping.get("source_ids"), child_manifest.get("source_ids"), errors)
    expected_fields = {key: child_spec.get(key) for key in ("x", "y", "category") if child_spec.get(key)}
    if mapping.get("fields") != expected_fields:
        errors.append(f"data mapping {mapping_id} fields differ from chart specification")
    actual_mapping = child_manifest.get("mapping", {})
    if any(actual_mapping.get(key) != value for key, value in expected_fields.items()):
        errors.append(f"data mapping {mapping_id} fields differ from chart manifest")
    transform = normalize_text(mapping.get("transform", "none")).lower()
    actual_transform = normalize_text(child_manifest.get("transform", "")).lower()
    if transform in {"", "none"}:
        if not actual_transform.startswith("none"):
            errors.append(f"data mapping {mapping_id} declares no transform but chart used one")
    elif transform != actual_transform:
        errors.append(f"data mapping {mapping_id} transform differs from chart manifest")
    units = mapping.get("units", {})
    if units and not isinstance(units, dict):
        errors.append(f"data mapping {mapping_id} units must be an object")
        units = {}
    if mapping.get("unit") and "y" not in units:
        units = dict(units, y=mapping["unit"])
    declared_units = child_spec.get("units", {})
    for axis_name, unit in units.items():
        if axis_name not in {"x", "y"} or not isinstance(unit, str) or not unit.strip():
            errors.append(f"data mapping {mapping_id} has an invalid axis unit")
            continue
        if axis_name in declared_units and declared_units[axis_name] != unit:
            errors.append(f"data mapping {mapping_id} {axis_name}-unit differs from chart specification")
        label = child_spec.get(f"{axis_name}_label", child_spec.get(axis_name, ""))
        if unit not in str(label):
            errors.append(f"chart {axis_name}-axis label omits source unit {unit}")
    expected_channel = mapping.get("visual_channel")
    default_channel = "length" if child_spec.get("chart_type") == "bar" else "position"
    if expected_channel and expected_channel != default_channel:
        errors.append(f"data mapping {mapping_id} visual_channel {expected_channel} is not the implemented {default_channel} encoding")
    categories = child_manifest.get("categories", [])
    if len(categories) > 1:
        channel = "hatch" if child_spec.get("chart_type") == "bar" else "marker"
        noncolor = [item.get(channel, "") for item in categories]
        if len(noncolor) != len(set(noncolor)):
            errors.append(f"chart categories rely on color without unique {channel} encodings")
    if "categories" in mapping and mapping["categories"] != categories:
        errors.append(f"data mapping {mapping_id} category/color/noncolor mapping differs from chart manifest")
    data_path = resolve(child_manifest.get("data", ""), Path(child_manifest.get("specification", ".")).parent)
    if not data_path.is_file() or sha256(data_path) != child_manifest.get("data_sha256"):
        errors.append(f"chart data file/hash is stale for panel {panel['id']}")
    else:
        declared_paths = {resolve(evidence_sources[source_id]["path"], source_base)
                          for source_id in child_manifest.get("source_ids", []) if source_id in evidence_sources}
        if declared_paths and data_path not in declared_paths:
            errors.append(f"chart data file is not the declared evidence source for panel {panel['id']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", required=True)
    parser.add_argument("--evidence", required=True)
    parser.add_argument("--svg", required=True)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    output = Path(args.output).resolve()
    for name, raw_path in (("specification", args.spec), ("evidence", args.evidence),
                           ("SVG", args.svg), ("manifest", args.manifest)):
        source = Path(raw_path).resolve()
        if output == source or (output.exists() and source.exists() and os.path.samefile(output, source)):
            print(f"error: audit output must differ from {name}", file=sys.stderr)
            return 2
    errors, warnings = [], []
    details = {"panels": [], "claims": [], "components": [], "data_mappings": []}
    try:
        spec_path = Path(args.spec).resolve()
        evidence_path = Path(args.evidence).resolve()
        svg_path = Path(args.svg).resolve()
        manifest_path = Path(args.manifest).resolve()
        spec = load_json(spec_path)
        evidence = load_json(evidence_path)
        manifest = load_json(manifest_path)
        if spec.get("abstract_type") != "graphical_abstract":
            raise ValueError("specification is not a graphical abstract")
        svg_raw = svg_path.read_bytes()
        svg_hash = hashlib.sha256(svg_raw).hexdigest()
        if manifest.get("svg_sha256") != svg_hash:
            errors.append("manifest is stale for the composed SVG")
        if manifest.get("spec_sha256") != sha256(spec_path):
            errors.append("manifest is stale for the abstract specification")
        root = ET.fromstring(svg_raw)
        all_xml_ids = [element.get("id") for element in root.iter() if element.get("id")]
        if len(all_xml_ids) != len(set(all_xml_ids)):
            errors.append("composed SVG contains duplicate XML IDs")
        xml_by_id = {element.get("id"): element for element in root.iter() if element.get("id")}
        panels = spec.get("panels", [])
        if len(panels) != 4 or {panel.get("role") for panel in panels} != ROLES:
            errors.append("abstract must contain problem, method, results, and conclusion panels")
        if sorted(panel.get("reading_order") for panel in panels) != [1, 2, 3, 4]:
            errors.append("abstract reading order is not a permutation of 1, 2, 3, 4")
        panel_evidence = by_id(evidence.get("abstract_panels"), "panel_id", "abstract panels", errors)
        claim_evidence = by_id(evidence.get("claims"), "claim_id", "claims", errors)
        mappings = by_id(evidence.get("data_mappings"), "element_id", "data mappings", errors)
        evidence_sources = by_id(evidence.get("sources"), "source_id", "sources", errors)
        expected_elements = set()
        seen_claims = set()
        for panel in panels:
            panel_id = panel.get("id")
            expected_elements.add(panel_id)
            record = panel_evidence.get(panel_id)
            if record is None:
                errors.append(f"panel {panel_id} is absent from evidence abstract_panels")
            else:
                details["panels"].append({"panel_id": panel_id, "locator": record.get("locator")})
                if not record.get("locator"):
                    errors.append(f"panel {panel_id} lacks a precise evidence locator")
                for key in ("role", "title", "reading_order"):
                    if record.get(key) != panel.get(key):
                        errors.append(f"panel {panel_id} {key} differs from evidence")
                compare_sources(panel_id, record.get("source_ids"), panel.get("source_ids"), errors)
            group = xml_by_id.get(f"abstract-panel-{panel_id}")
            if group is None:
                errors.append(f"composed SVG lacks panel {panel_id}")
                continue
            if group.get("data-panel-role") != panel.get("role") or group.get("data-reading-order") != str(panel.get("reading_order")):
                errors.append(f"composed SVG panel metadata differs for {panel_id}")
            for claim in panel.get("claims", []):
                claim_id = claim.get("id")
                expected_elements.add(claim_id)
                seen_claims.add(claim_id)
                expected = claim_evidence.get(claim_id)
                if expected is None:
                    errors.append(f"claim {claim_id} is absent from evidence claims")
                else:
                    details["claims"].append({"claim_id": claim_id, "locator": expected.get("locator")})
                    if normalize_text(expected.get("text")) != normalize_text(claim.get("text")):
                        errors.append(f"claim {claim_id} text differs from evidence")
                    if not expected.get("locator"):
                        errors.append(f"claim {claim_id} lacks a precise evidence locator")
                    compare_sources(claim_id, expected.get("source_ids"), claim.get("source_ids"), errors)
                text_node = xml_by_id.get(f"abstract-claim-{claim_id}")
                if text_node is None or normalize_text(" ".join(text_node.itertext())) != normalize_text(claim.get("text")):
                    errors.append(f"composed SVG claim text differs for {claim_id}")
        for claim_id in set(claim_evidence) - seen_claims:
            errors.append(f"evidence claim {claim_id} is not displayed")
        for panel_id in set(panel_evidence) - {panel.get("id") for panel in panels}:
            errors.append(f"evidence panel {panel_id} is not displayed")

        manifest_component_list = manifest.get("components", [])
        manifest_components = {item.get("panel_id"): item for item in manifest_component_list}
        if len(manifest_components) != len(manifest_component_list):
            errors.append("abstract manifest contains duplicate component panel IDs")
        for panel in panels:
            component = panel.get("component")
            if not component:
                continue
            panel_id = panel["id"]
            base = spec_path.parent
            svg_component_path = resolve(component.get("svg", ""), base)
            spec_component_path = resolve(component.get("spec", ""), base)
            manifest_component_path = resolve(component.get("manifest", ""), base)
            evidence_component_path = resolve(component.get("evidence", ""), base)
            child_spec = load_json(spec_component_path)
            child_manifest = load_json(manifest_component_path)
            component_hash = sha256(svg_component_path)
            if (child_manifest.get("svg_sha256") or child_manifest.get("output_sha256")) != component_hash:
                errors.append(f"child manifest/SVG hash mismatch for panel {panel_id}")
            if child_manifest.get("spec_sha256") != sha256(spec_component_path):
                errors.append(f"child manifest/specification hash mismatch for panel {panel_id}")
            record = manifest_components.get(panel_id)
            if record is None:
                errors.append(f"abstract manifest lacks component {panel_id}")
                continue
            for key, actual in (("svg_sha256", component_hash), ("spec_sha256", sha256(spec_component_path)),
                                ("manifest_sha256", sha256(manifest_component_path)),
                                ("evidence_sha256", sha256(evidence_component_path))):
                if record.get(key) != actual:
                    errors.append(f"abstract manifest {key} is stale for panel {panel_id}")
            nested = xml_by_id.get(f"abstract-component-{panel_id}")
            if nested is None or nested.get("data-source-svg-sha256") != component_hash:
                errors.append(f"composed SVG does not bind the current child SVG for panel {panel_id}")
            else:
                view_values = [float(item) for item in nested.get("viewBox", "").replace(",", " ").split()]
                scale = min(float(nested.get("width")) / view_values[2], float(nested.get("height")) / view_values[3])
                child_root = ET.parse(svg_component_path).getroot()
                sizes = []
                for element in child_root.iter():
                    raw_size = element.get("font-size", "")
                    match = re.match(r"^([0-9]+(?:\.[0-9]+)?)(?:px|pt)?$", raw_size.strip())
                    if match:
                        sizes.append(float(match.group(1)))
                    sizes.extend(float(item) for item in re.findall(r"font-size:\s*([0-9]+(?:\.[0-9]+)?)(?:px|pt)?", element.get("style", "")))
                minimum = float(spec.get("min_effective_font_size", 8))
                effective_minimum = min(sizes, default=minimum) * scale
                if effective_minimum < minimum:
                    errors.append(f"component {panel_id} effective font size {effective_minimum:.2f} is below {minimum}")
                if record.get("minimum_effective_font_size") is not None and abs(float(record["minimum_effective_font_size"]) - effective_minimum) > 1e-6:
                    errors.append(f"component {panel_id} effective-font manifest value is stale")
            audit_payloads = []
            for raw_audit in component.get("audits", []):
                audit_path = resolve(raw_audit, base)
                payload = load_json(audit_path)
                audit_payloads.append(payload)
                if payload.get("status") != "passed":
                    errors.append(f"component audit did not pass for panel {panel_id}: {audit_path}")
                if "spec_sha256" in payload and payload["spec_sha256"] != sha256(spec_component_path):
                    errors.append(f"component audit/specification hash mismatch for panel {panel_id}: {audit_path}")
                if payload.get("svg_sha256") and payload["svg_sha256"] != component_hash:
                    errors.append(f"component audit/SVG hash mismatch for panel {panel_id}: {audit_path}")
            evidence_audits = [item for item in audit_payloads if item.get("evidence_sha256")]
            if not evidence_audits:
                errors.append(f"component {panel_id} lacks a passed evidence audit")
            for audit in evidence_audits:
                if audit.get("evidence_sha256") != sha256(evidence_component_path):
                    errors.append(f"component evidence-ledger hash mismatch for panel {panel_id}")
                if audit.get("spec_sha256") != sha256(spec_component_path):
                    errors.append(f"component evidence-audit/specification hash mismatch for panel {panel_id}")
            if component.get("kind") != "chart" and not any(item.get("svg_sha256") for item in audit_payloads):
                errors.append(f"component {panel_id} lacks a passed topology audit")
            details["components"].append({"panel_id": panel_id, "kind": component.get("kind"),
                                          "svg_sha256": component_hash, "audits": len(audit_payloads)})
            if component.get("kind") == "chart":
                expected_elements.add(panel.get("data_element_id"))
                audit_chart(panel, child_spec, child_manifest, mappings, evidence_sources, evidence_path.parent, errors)
                details["data_mappings"].append({"element_id": panel.get("data_element_id"), "panel_id": panel_id})
            else:
                for entity in child_manifest.get("entities", []):
                    entity_id = entity["id"]
                    expected_elements.add(entity_id)
                    if f"{panel_id}--node-{entity_id}" not in xml_by_id:
                        errors.append(f"composed SVG lacks entity {entity_id} in panel {panel_id}")
                    for port in entity.get("ports", []):
                        interface_id = port["id"]
                        expected_elements.add(interface_id)
                        port_suffix = interface_id[len(entity_id) + 1:] if interface_id.startswith(entity_id + ".") else port.get("id", "")
                        if f"{panel_id}--port-{entity_id}-{port_suffix}" not in xml_by_id:
                            errors.append(f"composed SVG lacks interface {interface_id} in panel {panel_id}")
                for relation in child_manifest.get("relations", []):
                    expected_elements.add(relation["id"])
                    if f"{panel_id}--edge-{relation['id']}" not in xml_by_id:
                        errors.append(f"composed SVG lacks relation {relation['id']} in panel {panel_id}")
                for collection in ("groups", "lanes"):
                    for item in child_manifest.get(collection, []):
                        expected_elements.add(item["id"])
                for annotation in child_spec.get("annotations", []):
                    if annotation.get("role", "scientific") not in {"panel_label", "navigation", "decorative"}:
                        expected_elements.add(annotation["id"])
        manifest_element_list = [item.get("element_id") for item in manifest.get("abstract_elements", [])]
        actual_elements = set(manifest_element_list)
        if len(manifest_element_list) != len(actual_elements):
            errors.append("abstract manifest contains duplicate semantic element IDs")
        if actual_elements != expected_elements:
            errors.append(f"abstract manifest element registry differs: missing={sorted(expected_elements - actual_elements)}, extra={sorted(actual_elements - expected_elements)}")
        for warning in manifest.get("warnings", []):
            warnings.append(f"builder: {warning}")
        report = {"status": "passed" if not errors else "failed", "errors": errors, "warnings": warnings,
                  "specification": str(spec_path), "spec_sha256": sha256(spec_path),
                  "evidence": str(evidence_path), "evidence_sha256": sha256(evidence_path),
                  "editable_source": str(svg_path), "svg_sha256": svg_hash,
                  "manifest": str(manifest_path), "manifest_sha256": sha256(manifest_path),
                  "details": details,
                  "coverage": {"panels": len(details["panels"]), "claims": len(details["claims"]),
                               "components": len(details["components"]), "data_mappings": len(details["data_mappings"])},
                  "scope": "Checks story/evidence/component/data/hash bindings; source meaning and latest rendered readability still require scientific and visual reviews."}
    except Exception as exc:
        report = {"status": "failed", "errors": [f"abstract audit could not read inputs: {exc}"],
                  "warnings": warnings, "details": details}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "errors": len(report["errors"]),
                      "warnings": len(report["warnings"]), "report": str(output)}))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
