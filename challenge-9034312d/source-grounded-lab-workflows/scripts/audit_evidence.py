#!/usr/bin/env python3
"""Audit source, entity, interface, relation, and data coverage from ledger to specification."""

import argparse
import hashlib
import json
import math
import os
import sys
from pathlib import Path


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def resolve_path(raw_path, bases):
    path = Path(raw_path)
    if path.is_absolute():
        return path.resolve()
    for base in bases:
        candidate = (base / path).resolve()
        if candidate.exists():
            return candidate
    return (bases[0] / path).resolve()


def indexed(items, key, label, errors):
    result = {}
    for index, item in enumerate(items if isinstance(items, list) else []):
        if not isinstance(item, dict) or not isinstance(item.get(key), str) or not item.get(key):
            errors.append(f"{label}[{index}] lacks {key}")
            continue
        if item[key] in result:
            errors.append(f"duplicate {label} ID {item[key]}")
        result[item[key]] = item
    return result


def compare_sources(element_id, actual, expected, errors):
    if set(actual or []) != set(expected or []):
        errors.append(f"{element_id} source_ids differ between evidence and specification")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", required=True)
    parser.add_argument("--spec", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    output = Path(args.output).resolve()
    for name, raw_path in (("evidence", args.evidence), ("specification", args.spec)):
        input_path = Path(raw_path).resolve()
        if output == input_path or (output.exists() and input_path.exists() and os.path.samefile(output, input_path)):
            print(f"error: audit output must differ from {name} input", file=sys.stderr)
            return 2
    errors, warnings = [], []
    details = {"sources": [], "entities": [], "relations": [], "interfaces": [], "data_mappings": [],
               "abstract_panels": [], "claims": [], "constraints": []}
    try:
        evidence_path = Path(args.evidence).resolve()
        spec_path = Path(args.spec).resolve()
        evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        if not isinstance(evidence, dict) or not isinstance(spec, dict):
            raise ValueError("evidence and specification roots must be objects")
        constraints = evidence.get("constraints", {})
        if isinstance(constraints, dict):
            canvas = spec.get("canvas", spec.get("figure", {}))
            for dimension in ("width", "height"):
                expected = constraints.get(dimension)
                if expected is None:
                    continue
                try:
                    expected_number = float(expected)
                    actual_number = float(canvas.get(dimension, "nan"))
                    if not math.isfinite(expected_number) or expected_number <= 0 or not math.isfinite(actual_number):
                        raise ValueError
                    if abs(expected_number - actual_number) > 1e-6:
                        errors.append(f"constraint {dimension} {expected_number} differs from specification canvas {actual_number}")
                    details["constraints"].append({"property": dimension, "expected": expected_number, "actual": actual_number})
                except (TypeError, ValueError):
                    errors.append(f"constraint {dimension} must be a positive finite number in the specification canvas")
            requested_font = constraints.get("font")
            if requested_font:
                actual_font = spec.get("font", {}).get("family") if isinstance(spec.get("font", {}), dict) else None
                actual_font = actual_font or spec.get("font_family")
                if not isinstance(actual_font, str):
                    errors.append(f"constraint font {requested_font!r} differs from specification font {actual_font!r}")
                else:
                    normalize = lambda value: "".join(str(value).strip().strip("'\"").split()).casefold()
                    families = {normalize(item) for item in actual_font.split(",") if item.strip()}
                    if normalize(requested_font) not in families:
                        errors.append(f"constraint font {requested_font!r} differs from specification font {actual_font!r}")
                details["constraints"].append({"property": "font", "expected": requested_font, "declared": actual_font})
        evidence_sources = indexed(evidence.get("sources"), "source_id", "sources", errors)
        indexed(evidence.get("data_mappings", []), "element_id", "data mappings", errors)
        spec_sources = indexed(spec.get("sources"), "id", "specification sources", errors) if not spec.get("chart_type") else {}
        bases = [evidence_path.parent, spec_path.parent]
        resolved_sources = {}
        for source_id, source in evidence_sources.items():
            raw_path = source.get("path")
            if not isinstance(raw_path, str) or not raw_path:
                errors.append(f"source {source_id} lacks path")
                continue
            resolved = resolve_path(raw_path, bases)
            resolved_sources[source_id] = resolved
            record = {"source_id": source_id, "path": str(resolved)}
            if not resolved.is_file():
                errors.append(f"source {source_id} file is missing: {resolved}")
            else:
                actual_hash = sha256(resolved)
                record["sha256"] = actual_hash
                if source.get("sha256") and source["sha256"] != actual_hash:
                    errors.append(f"source {source_id} hash differs from ledger")
                if not source.get("locators"):
                    warnings.append(f"source {source_id} has no precise locators array")
            details["sources"].append(record)
        if not spec.get("chart_type"):
            if set(spec_sources) != set(evidence_sources):
                errors.append("specification and evidence declare different source ID sets")
            for source_id in set(spec_sources) & set(evidence_sources):
                spec_source = spec_sources[source_id]
                evidence_source = evidence_sources[source_id]
                spec_resolved = resolve_path(spec_source.get("path", ""), [spec_path.parent, evidence_path.parent])
                if source_id in resolved_sources and spec_resolved != resolved_sources[source_id]:
                    errors.append(f"source {source_id} path differs between evidence and specification")
                if not spec_source.get("locator"):
                    errors.append(f"specification source {source_id} lacks locator")
                if evidence_source.get("version") != spec_source.get("version"):
                    warnings.append(f"source {source_id} version differs or is absent in one record")

        entities = indexed(evidence.get("entities"), "entity_id", "entities", errors)
        relations = indexed(evidence.get("relations"), "relation_id", "relations", errors)
        interfaces = indexed(evidence.get("interfaces", []), "interface_id", "interfaces", errors)
        used_entities, used_relations, used_interfaces = set(), set(), set()
        issue_elements = {element_id for issue in evidence.get("issues", []) if isinstance(issue, dict) and not issue.get("resolved")
                          for element_id in issue.get("element_ids", []) if isinstance(element_id, str)}

        if spec.get("chart_type"):
            source_ids = spec.get("source_ids")
            if not isinstance(source_ids, list) or not source_ids or not set(source_ids) <= set(evidence_sources):
                errors.append("chart specification has missing or undeclared source_ids")
            data_path = resolve_path(spec.get("data", ""), [spec_path.parent, evidence_path.parent])
            if not data_path.is_file():
                errors.append(f"chart data file is missing: {data_path}")
            else:
                data_source_ids = {source_id for source_id, path in resolved_sources.items() if path == data_path}
                if not data_source_ids:
                    errors.append("chart data file is not declared as an evidence source")
                elif set(source_ids or []) != data_source_ids:
                    errors.append(f"chart source_ids {source_ids} do not identify the actual data source(s) {sorted(data_source_ids)}")
            mappings = evidence.get("data_mappings")
            if not isinstance(mappings, list) or not mappings:
                errors.append("chart requires at least one evidence data_mapping")
            else:
                expected_fields = {"x": spec.get("x"), "y": spec.get("y")}
                for spec_key, evidence_key in (("category", "category"), ("color_field", "color"), ("size_field", "size")):
                    if spec.get(spec_key):
                        expected_fields[evidence_key] = spec[spec_key]
                matched = False
                for mapping in mappings:
                    if not isinstance(mapping, dict):
                        continue
                    fields = mapping.get("fields", {})
                    if all(fields.get(key) == value for key, value in expected_fields.items()):
                        matched = True
                        compare_sources(mapping.get("element_id", "data mapping"), mapping.get("source_ids"), source_ids, errors)
                        details["data_mappings"].append(mapping)
                if not matched:
                    errors.append("no evidence data_mapping matches chart x/y/category fields")
        elif spec.get("abstract_type") == "graphical_abstract":
            if entities or relations or interfaces:
                errors.append("abstract root ledger must keep entities/relations/interfaces in the referenced child ledgers")
            expected_panels = indexed(evidence.get("abstract_panels"), "panel_id", "abstract panels", errors)
            expected_claims = indexed(evidence.get("claims"), "claim_id", "claims", errors)
            spec_panels = spec.get("panels", [])
            spec_panel_ids, spec_claim_ids, used_mappings = set(), set(), set()
            if len(spec_panels) != 4 or {panel.get("role") for panel in spec_panels} != {"problem", "method", "results", "conclusion"}:
                errors.append("graphical abstract requires problem, method, results, and conclusion panels exactly once")
            if sorted(panel.get("reading_order") for panel in spec_panels) != [1, 2, 3, 4]:
                errors.append("graphical abstract reading_order must be a permutation of 1, 2, 3, 4")
            for panel in spec_panels:
                panel_id = panel.get("id")
                spec_panel_ids.add(panel_id)
                expected = expected_panels.get(panel_id)
                details["abstract_panels"].append({"panel_id": panel_id})
                if expected is None:
                    errors.append(f"specification panel {panel_id} is absent from evidence abstract_panels")
                else:
                    for key in ("role", "title", "reading_order"):
                        if panel.get(key) != expected.get(key):
                            errors.append(f"panel {panel_id} {key} differs from evidence")
                    compare_sources(panel_id, panel.get("source_ids"), expected.get("source_ids"), errors)
                    if not expected.get("locator"):
                        errors.append(f"panel {panel_id} lacks a precise evidence locator")
                panel_claim_ids = []
                for claim in panel.get("claims", []):
                    claim_id = claim.get("id")
                    panel_claim_ids.append(claim_id)
                    spec_claim_ids.add(claim_id)
                    expected_claim = expected_claims.get(claim_id)
                    details["claims"].append({"claim_id": claim_id, "panel_id": panel_id})
                    if expected_claim is None:
                        errors.append(f"specification claim {claim_id} is absent from evidence claims")
                        continue
                    if claim.get("text") != expected_claim.get("text"):
                        errors.append(f"claim {claim_id} text differs from evidence")
                    compare_sources(claim_id, claim.get("source_ids"), expected_claim.get("source_ids"), errors)
                    if not expected_claim.get("locator"):
                        errors.append(f"claim {claim_id} lacks a precise evidence locator")
                if expected is not None and panel_claim_ids != expected.get("claim_ids", []):
                    errors.append(f"panel {panel_id} claim_ids differ from the panel-to-claim evidence mapping")
                component = panel.get("component")
                if component and component.get("kind") == "chart":
                    mapping_id = panel.get("data_element_id")
                    used_mappings.add(mapping_id)
                    mapping = next((item for item in evidence.get("data_mappings", []) if item.get("element_id") == mapping_id), None)
                    if mapping is None:
                        errors.append(f"chart panel {panel_id} lacks evidence data_mapping {mapping_id}")
                    else:
                        if not mapping.get("locator") or not mapping.get("fields"):
                            errors.append(f"data mapping {mapping_id} needs locator and fields")
                        if not mapping.get("source_ids") or not set(mapping["source_ids"]) <= set(evidence_sources):
                            errors.append(f"data mapping {mapping_id} has missing or undeclared source_ids")
                        details["data_mappings"].append(mapping)
            for panel_id in set(expected_panels) - spec_panel_ids:
                errors.append(f"evidence panel {panel_id} is not displayed")
            for claim_id in set(expected_claims) - spec_claim_ids:
                errors.append(f"evidence claim {claim_id} is not displayed")
            for mapping in evidence.get("data_mappings", []):
                if mapping.get("element_id") not in used_mappings:
                    errors.append(f"evidence data mapping {mapping.get('element_id')} is not used by a chart panel")
        else:
            spec_nodes = spec.get("nodes", [])
            for node in spec_nodes:
                entity_id = node.get("id")
                used_entities.add(entity_id)
                entity = entities.get(entity_id)
                record = {"element_id": entity_id, "kind": "node"}
                details["entities"].append(record)
                if entity is None:
                    errors.append(f"specification node {entity_id} is absent from evidence entities")
                    continue
                if node.get("label") != entity.get("display_label"):
                    errors.append(f"node {entity_id} display_label differs from evidence")
                compare_sources(entity_id, node.get("source_ids"), entity.get("source_ids"), errors)
                if node.get("step_number") != entity.get("step_number"):
                    errors.append(f"node {entity_id} step_number differs from evidence")
                if entity.get("inferred"):
                    message = f"node {entity_id} is inferred and must remain qualified and nonmaterial or be excluded"
                    (warnings if entity_id in issue_elements else errors).append(message)
                for port in node.get("ports", []):
                    interface_id = f"{entity_id}.{port.get('id')}"
                    used_interfaces.add(interface_id)
                    interface = interfaces.get(interface_id)
                    details["interfaces"].append({"interface_id": interface_id})
                    if interface is None:
                        errors.append(f"port {interface_id} is absent from evidence interfaces")
                        continue
                    if interface.get("entity_id") != entity_id:
                        errors.append(f"interface {interface_id} entity_id mismatch")
                    compare_sources(interface_id, port.get("source_ids"), interface.get("source_ids"), errors)
            for entity_id, entity in entities.items():
                if entity_id not in used_entities:
                    message = f"ledger entity {entity_id} is not displayed"
                    if entity.get("required"):
                        errors.append(f"required {message}")
                    else:
                        warnings.append(message)
            for interface_id, interface in interfaces.items():
                if interface.get("entity_id") not in entities:
                    errors.append(f"interface {interface_id} has an unknown owning entity")
                if interface_id not in used_interfaces:
                    reason = interface.get("exclusion_reason")
                    message = f"ledger interface {interface_id} is not displayed"
                    if reason:
                        message += f"; exclusion reason: {reason}"
                    if interface.get("required"):
                        errors.append(f"required {message}")
                    else:
                        warnings.append(message)

            for edge in spec.get("edges", []):
                relation_id = edge.get("id")
                used_relations.add(relation_id)
                relation = relations.get(relation_id)
                details["relations"].append({"element_id": relation_id})
                if relation is None:
                    errors.append(f"specification edge {relation_id} is absent from evidence relations")
                    continue
                relation_type = edge.get("kind") if "kind" in edge else edge.get("relation")
                if relation.get("type") != relation_type:
                    errors.append(f"relation {relation_id} type differs from evidence")
                if relation.get("subject") != edge.get("from") or relation.get("object") != edge.get("to"):
                    errors.append(f"relation {relation_id} endpoints differ from evidence")
                compare_sources(relation_id, edge.get("source_ids"), relation.get("source_ids"), errors)
                directed = edge.get("direction", "forward") != "none" if "direction" in edge else relation_type not in {"association"}
                if bool(relation.get("directed")) != directed:
                    errors.append(f"relation {relation_id} directed flag differs from geometry")
                for key, node_id, port_value in (
                    ("from_interface", edge.get("from"), edge.get("from_port")),
                    ("to_interface", edge.get("to"), edge.get("to_port"))
                ):
                    if key not in relation:
                        continue
                    expected = None
                    if port_value not in {None, "auto", "left", "right", "top", "bottom"}:
                        expected = f"{node_id}.{port_value}"
                        used_interfaces.add(expected)
                    if relation.get(key) != expected:
                        errors.append(f"relation {relation_id} {key} differs from evidence")
                if relation.get("inferred"):
                    message = f"relation {relation_id} is inferred and must remain qualified and nonmaterial or be excluded"
                    (warnings if relation_id in issue_elements else errors).append(message)
            for relation_id, relation in relations.items():
                if relation_id not in used_relations and relation.get("type") not in {"containment", "parallel"}:
                    message = f"ledger relation {relation_id} is not displayed"
                    if relation.get("required"):
                        errors.append(f"required {message}")
                    else:
                        warnings.append(message)
                elif relation.get("type") in {"containment", "parallel"}:
                    used_relations.add(relation_id)
                    subject, object_id = relation.get("subject"), relation.get("object")
                    details["relations"].append({"element_id": relation_id, "type": relation.get("type")})
                    if relation.get("type") == "parallel":
                        if subject not in entities or object_id not in entities:
                            errors.append(f"parallel relation {relation_id} must connect two declared entities")
                        details["relations"][-1]["visual_review"] = "required: same-level parallel placement; no causal arrow implied"
                    else:
                        groups = {item.get("id"): item for item in spec.get("groups", [])}
                        lanes = {item.get("id"): item for item in spec.get("lanes", [])}
                        container = groups.get(subject) or lanes.get(subject)
                        node = next((item for item in spec_nodes if item.get("id") == object_id), None)
                        if container is None or node is None:
                            errors.append(f"containment relation {relation_id} lacks a declared lane/group and entity")
                        else:
                            contained = (object_id in container.get("contains", []) if subject in groups
                                         else node.get("lane") == subject)
                            if not contained:
                                errors.append(f"containment relation {relation_id} is not represented by the specification")
                            compare_sources(relation_id, container.get("source_ids"), relation.get("source_ids"), errors)
                        if not relation.get("directed"):
                            errors.append(f"containment relation {relation_id} must be directed from container to entity")
                    if relation.get("inferred") and relation_id not in issue_elements:
                        errors.append(f"{relation.get('type')} relation {relation_id} is inferred without an unresolved issue")
        report = {
            "status": "passed" if not errors else "failed", "errors": errors, "warnings": warnings,
            "evidence": str(evidence_path), "evidence_sha256": sha256(evidence_path),
            "specification": str(spec_path), "spec_sha256": sha256(spec_path), "details": details,
            "coverage": {"entities": len(used_entities), "relations": len(used_relations),
                         "interfaces": len(used_interfaces), "sources": len(evidence_sources),
                         "abstract_panels": len(details["abstract_panels"]), "claims": len(details["claims"]),
                         "data_mappings": len(details["data_mappings"])},
            "scope": "Checks ledger-to-specification identity and coverage; cited source meaning still requires scientific review."
        }
    except Exception as exc:
        report = {"status": "failed", "errors": [f"audit could not read inputs: {exc}"], "warnings": warnings, "details": details}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "errors": len(report["errors"]), "warnings": len(report["warnings"]), "report": str(output)}))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
