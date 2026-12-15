#!/usr/bin/env python3
"""Independently audit generic mechanism/relationship specification, manifest, and SVG."""

import argparse
import hashlib
import json
import math
import os
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def local_name(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def normalized_text(element):
    return "".join("".join(element.itertext()).split())


NUMBER = r"-?\d+(?:\.\d+)?"
LINE_PATH = re.compile(rf"^\s*M\s+({NUMBER})\s+({NUMBER})\s+L\s+({NUMBER})\s+({NUMBER})\s*$")
CURVE_PATH = re.compile(rf"^\s*M\s+({NUMBER})\s+({NUMBER})\s+Q\s+({NUMBER})\s+({NUMBER})\s+({NUMBER})\s+({NUMBER})\s*$")
NONDIRECTED = {"association", "binding"}
MODIFICATION_LABELS = {
    "phosphorylation": "P", "ubiquitination": "Ub", "acetylation": "Ac",
    "methylation": "Me", "glycosylation": "Gly", "cleavage": "cleavage",
    "modification": "modification", "recruitment": "recruitment"
}
DASH_PATTERNS = {
    "transition": "8 5", "recruitment": "8 5", "ubiquitination": "6 3",
    "acetylation": "2 3", "methylation": "10 3 2 3", "glycosylation": "1 3",
    "cleavage": "12 4", "modification": "4 2 1 2"
}


def center(node):
    return float(node["x"]) + float(node["width"]) / 2, float(node["y"]) + float(node["height"]) / 2


def boundary_point(node, target):
    cx, cy = center(node)
    dx, dy = target[0] - cx, target[1] - cy
    if abs(dx) + abs(dy) < 1e-9:
        raise ValueError(f"self-relation on {node['id']} has undefined geometry")
    if node.get("shape", "rounded_rect") == "ellipse":
        rx, ry = float(node["width"]) / 2, float(node["height"]) / 2
        scale = 1.0 / math.sqrt((dx * dx) / (rx * rx) + (dy * dy) / (ry * ry))
        return cx + dx * scale, cy + dy * scale
    candidates = []
    if abs(dx) > 1e-12:
        candidates.append((float(node["width"]) / 2) / abs(dx))
    if abs(dy) > 1e-12:
        candidates.append((float(node["height"]) / 2) / abs(dy))
    scale = min(candidates)
    return cx + dx * scale, cy + dy * scale


def expected_path(edge, nodes):
    source, target = nodes[edge["from"]], nodes[edge["to"]]
    source_center, target_center = center(source), center(target)
    dx, dy = target_center[0] - source_center[0], target_center[1] - source_center[1]
    curve = float(edge.get("curve", 0))
    if curve:
        control = ((source_center[0] + target_center[0]) / 2 - dy * curve,
                   (source_center[1] + target_center[1]) / 2 + dx * curve)
        start, end = boundary_point(source, control), boundary_point(target, control)
        if edge["relation"] == "inhibition":
            tx, ty = end[0] - control[0], end[1] - control[1]
            length = math.hypot(tx, ty)
            end = (end[0] - tx / length * 6, end[1] - ty / length * 6)
        return "Q", (start, control, end)
    start, end = boundary_point(source, target_center), boundary_point(target, source_center)
    if edge["relation"] == "inhibition":
        tx, ty = end[0] - start[0], end[1] - start[1]
        length = math.hypot(tx, ty)
        end = (end[0] - tx / length * 6, end[1] - ty / length * 6)
    return "L", (start, end)


def actual_path(data):
    line = LINE_PATH.fullmatch(data or "")
    if line:
        values = [float(value) for value in line.groups()]
        return "L", ((values[0], values[1]), (values[2], values[3]))
    curve = CURVE_PATH.fullmatch(data or "")
    if curve:
        values = [float(value) for value in curve.groups()]
        return "Q", ((values[0], values[1]), (values[2], values[3]), (values[4], values[5]))
    return None, ()


def paths_match(expected, actual):
    expected_command, expected_points = expected
    actual_command, actual_points = actual
    return (expected_command == actual_command and len(expected_points) == len(actual_points) and
            all(math.isclose(a[0], b[0], abs_tol=0.02, rel_tol=0) and
                math.isclose(a[1], b[1], abs_tol=0.02, rel_tol=0)
                for a, b in zip(expected_points, actual_points)))


def encoding_style(encoding, value):
    channel = encoding["channel"]
    if encoding.get("mode", "categorical") == "categorical":
        for item in encoding.get("items", []):
            if type(item.get("value")) is type(value) and item.get("value") == value:
                return item.get("color") if channel in {"fill", "stroke"} else float(item.get("size"))
        raise ValueError(f"encoding {encoding.get('id')} has no category for {value!r}")
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"encoding {encoding.get('id')} requires a finite number")
    stops = encoding.get("stops", [])
    if len(stops) < 2 or value < float(stops[0]["value"]) or value > float(stops[-1]["value"]):
        raise ValueError(f"encoding {encoding.get('id')} value is outside its domain")
    for index in range(1, len(stops)):
        upper = stops[index]
        if value <= float(upper["value"]):
            lower = stops[index - 1]
            fraction = (value - float(lower["value"])) / (float(upper["value"]) - float(lower["value"]))
            channels = []
            for offset in (1, 3, 5):
                start, end = int(lower["color"][offset:offset + 2], 16), int(upper["color"][offset:offset + 2], 16)
                channels.append(round(start + fraction * (end - start)))
            return "#" + "".join(f"{item:02X}" for item in channels)
    return stops[-1]["color"]


def resolved_node(node, encodings):
    resolved = dict(node)
    resolved_mappings = []
    for mapping in node.get("encodings", []):
        encoding = encodings[mapping["id"]]
        style = encoding_style(encoding, mapping["value"])
        resolved[encoding["channel"]] = style
        resolved_mappings.append({"id": mapping["id"], "value": mapping["value"], "style": style})
    return resolved, resolved_mappings


def fmt(value):
    if abs(value - round(value)) < 1e-9:
        return str(int(round(value)))
    return f"{value:.3f}".rstrip("0").rstrip(".")


def expected_marker_geometry(edge, nodes):
    source, target = nodes[edge["from"]], nodes[edge["to"]]
    source_center, target_center = center(source), center(target)
    curve = float(edge.get("curve", 0))
    if curve:
        dx, dy = target_center[0] - source_center[0], target_center[1] - source_center[1]
        control = ((source_center[0] + target_center[0]) / 2 - dy * curve,
                   (source_center[1] + target_center[1]) / 2 + dx * curve)
        start = boundary_point(source, control)
        tip = boundary_point(target, control)
        tangent = (tip[0] - control[0], tip[1] - control[1])
    else:
        start = boundary_point(source, target_center)
        tip = boundary_point(target, source_center)
        tangent = (tip[0] - start[0], tip[1] - start[1])
    length = math.hypot(*tangent)
    ux, uy = tangent[0] / length, tangent[1] / length
    px, py = -uy, ux
    relation = edge["relation"]
    if relation == "inhibition":
        first = (tip[0] + px * 7, tip[1] + py * 7)
        second = (tip[0] - px * 7, tip[1] - py * 7)
        return f"M {fmt(first[0])} {fmt(first[1])} L {fmt(second[0])} {fmt(second[1])}", "none"
    base = (tip[0] - ux * 13, tip[1] - uy * 13)
    left = (base[0] + px * 5.5, base[1] + py * 5.5)
    right = (base[0] - px * 5.5, base[1] - py * 5.5)
    path = f"M {fmt(left[0])} {fmt(left[1])} L {fmt(tip[0])} {fmt(tip[1])} L {fmt(right[0])} {fmt(right[1])}"
    if relation == "transport":
        return path, "none"
    return path + " Z", str(edge.get("color", "#333333"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", required=True)
    parser.add_argument("--svg", required=True)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    output = Path(args.output).resolve()
    for name, raw_path in (("specification", args.spec), ("SVG", args.svg), ("manifest", args.manifest)):
        input_path = Path(raw_path).resolve()
        if output == input_path or (output.exists() and input_path.exists() and os.path.samefile(output, input_path)):
            print(f"error: audit output must differ from {name} input", file=sys.stderr)
            return 2
    errors, warnings = [], []
    details = {"nodes": [], "edges": [], "groups": [], "membranes": [], "annotations": [], "legend": [], "encodings": []}
    try:
        spec_path = Path(args.spec).resolve()
        svg_path = Path(args.svg).resolve()
        manifest_path = Path(args.manifest).resolve()
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("spec_sha256") != sha256(spec_path):
            errors.append("manifest specification hash does not match current specification")
        if manifest.get("svg_sha256") != sha256(svg_path):
            errors.append("manifest SVG hash does not match current SVG")
        raw = svg_path.read_bytes()
        if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
            errors.append("DTD/entity declarations are not accepted")
        root = ET.fromstring(raw)
        if local_name(root.tag) != "svg":
            raise ValueError("artifact root is not SVG")
        elements = {}
        for element in root.iter():
            element_id = element.get("id")
            if element_id:
                if element_id in elements:
                    errors.append(f"duplicate SVG ID {element_id}")
                elements[element_id] = element
        source_ids = {item["id"] for item in spec.get("sources", [])}
        encodings = {item["id"]: item for item in spec.get("encodings", [])}
        resolved_nodes = {}
        expected_nodes = set()
        for node in spec.get("nodes", []):
            resolved_node_spec, resolved_mappings = resolved_node(node, encodings)
            resolved_nodes[node["id"]] = resolved_node_spec
            node_id = node["id"]
            svg_id = f"node-{node_id}"
            expected_nodes.add(svg_id)
            element = elements.get(svg_id)
            details["nodes"].append(node_id)
            if element is None:
                errors.append(f"missing scientific node {svg_id}")
                continue
            if element.get("data-entity-id") != node_id:
                errors.append(f"node {node_id} entity metadata mismatch")
            if element.get("data-source-ids") != " ".join(node.get("source_ids", [])):
                errors.append(f"node {node_id} source metadata mismatch")
            if not set(element.get("data-source-ids", "").split()) <= source_ids:
                errors.append(f"node {node_id} uses undeclared sources")
            if element.get("data-entity-type") != node.get("entity_type"):
                errors.append(f"node {node_id} entity type metadata mismatch")
            if element.get("data-identifiers", "").split() != node.get("identifiers", []):
                errors.append(f"node {node_id} identifier metadata mismatch")
            if element.get("data-membrane-id") != node.get("membrane_id"):
                errors.append(f"node {node_id} membrane metadata mismatch")
            if (element.get("data-transmembrane") == "true") != bool(node.get("transmembrane")):
                errors.append(f"node {node_id} transmembrane metadata mismatch")
            actual_mappings = json.loads(element.get("data-encodings", "[]"))
            simplified_mappings = [{key: item.get(key) for key in ("id", "value", "style")} for item in actual_mappings]
            if simplified_mappings != resolved_mappings:
                errors.append(f"node {node_id} encoding metadata mismatch")
            shape = elements.get(f"node-{node_id}-shape")
            if shape is None:
                errors.append(f"node {node_id} shape is missing")
            else:
                expected_style = {
                    "fill": str(resolved_node_spec.get("fill", "#f2f2f2")),
                    "stroke": str(resolved_node_spec.get("stroke", "#333333")),
                    "stroke-width": str(float(resolved_node_spec.get("stroke_width", 1.8)))
                }
                for attribute, expected_value in expected_style.items():
                    actual_value = shape.get(attribute)
                    if attribute == "stroke-width":
                        matches = actual_value is not None and math.isclose(float(actual_value), float(expected_value), abs_tol=0.001)
                    else:
                        matches = actual_value == expected_value
                    if not matches:
                        errors.append(f"node {node_id} {attribute} differs from specification/encoding")
                geometry = ({"cx": float(resolved_node_spec["x"]) + float(resolved_node_spec["width"]) / 2,
                             "cy": float(resolved_node_spec["y"]) + float(resolved_node_spec["height"]) / 2,
                             "rx": float(resolved_node_spec["width"]) / 2, "ry": float(resolved_node_spec["height"]) / 2}
                            if resolved_node_spec.get("shape", "rounded_rect") == "ellipse" else
                            {key: float(resolved_node_spec[key]) for key in ("x", "y", "width", "height")})
                for attribute, expected_value in geometry.items():
                    actual_value = shape.get(attribute)
                    if actual_value is None or not math.isclose(float(actual_value), expected_value, abs_tol=0.02, rel_tol=0):
                        errors.append(f"node {node_id} geometry {attribute} differs from specification/encoding")
            label = elements.get(f"node-{node_id}-label")
            if label is None or normalized_text(label) != "".join(str(node["label"]).split()):
                errors.append(f"node {node_id} visible label differs from specification")
        actual_nodes = {element_id for element_id, element in elements.items()
                        if element_id.startswith("node-") and element.get("data-entity-id")}
        for extra in sorted(actual_nodes - expected_nodes):
            errors.append(f"SVG contains undeclared scientific node {extra}")

        expected_groups = set()
        for group in spec.get("groups", []):
            group_id = group["id"]
            svg_id = f"group-{group_id}"
            expected_groups.add(svg_id)
            element = elements.get(svg_id)
            details["groups"].append(group_id)
            if element is None:
                errors.append(f"missing group {svg_id}")
                continue
            if element.get("data-group-id") != group_id:
                errors.append(f"group {group_id} metadata mismatch")
            actual_contains = element.get("data-contains", "").split()
            if actual_contains != group.get("contains", []):
                errors.append(f"group {group_id} containment differs from specification")
            if element.get("data-source-ids") != " ".join(group.get("source_ids", [])):
                errors.append(f"group {group_id} source metadata mismatch")
        actual_groups = {element_id for element_id, element in elements.items()
                         if element_id.startswith("group-") and element.get("data-group-id")}
        for extra in sorted(actual_groups - expected_groups):
            errors.append(f"SVG contains undeclared group {extra}")

        expected_membranes = set()
        for membrane in spec.get("membranes", []):
            membrane_id = membrane["id"]
            svg_id = f"membrane-{membrane_id}"
            expected_membranes.add(svg_id)
            element = elements.get(svg_id)
            details["membranes"].append(membrane_id)
            if element is None:
                errors.append(f"missing membrane {svg_id}")
                continue
            if element.get("data-membrane-id") != membrane_id or element.get("data-orientation") != membrane.get("orientation"):
                errors.append(f"membrane {membrane_id} identity/orientation metadata mismatch")
            if element.get("data-source-ids") != " ".join(membrane.get("source_ids", [])):
                errors.append(f"membrane {membrane_id} source metadata mismatch")
            band = elements.get(f"membrane-{membrane_id}-band")
            if band is None:
                errors.append(f"membrane {membrane_id} band is missing")
            else:
                for attribute in ("x", "y", "width", "height"):
                    actual_value = band.get(attribute)
                    if actual_value is None or not math.isclose(float(actual_value), float(membrane[attribute]), abs_tol=0.02, rel_tol=0):
                        errors.append(f"membrane {membrane_id} geometry {attribute} mismatch")
        actual_membranes = {element_id for element_id, element in elements.items()
                            if element_id.startswith("membrane-") and element.get("data-membrane-id")}
        for extra in sorted(actual_membranes - expected_membranes):
            errors.append(f"SVG contains undeclared membrane {extra}")

        expected_edges = set()
        nodes = resolved_nodes
        relation_colors = {}
        for edge in spec.get("edges", []):
            edge_id = edge["id"]
            svg_id = f"edge-{edge_id}"
            expected_edges.add(svg_id)
            element = elements.get(svg_id)
            details["edges"].append(edge_id)
            if element is None or local_name(element.tag) != "path":
                errors.append(f"missing relation path {svg_id}")
                continue
            relation = edge["relation"]
            expected = {"data-from": edge["from"], "data-to": edge["to"],
                        "data-relation": relation, "data-relation-id": edge_id,
                        "data-source-ids": " ".join(edge.get("source_ids", []))}
            for name, value in expected.items():
                if element.get(name) != value:
                    errors.append(f"relation {edge_id} {name} mismatch")
            expected_color = str(edge.get("color", "#333333"))
            if relation in relation_colors and relation_colors[relation] != expected_color:
                errors.append(f"relation kind {relation} uses inconsistent colors")
            relation_colors[relation] = expected_color
            if element.get("stroke") != expected_color:
                errors.append(f"relation {edge_id} stroke differs from specification")
            if not paths_match(expected_path(edge, nodes), actual_path(element.get("d"))):
                errors.append(f"relation {edge_id} path geometry differs from node boundaries/curve specification")
            if element.get("marker-end") is not None or element.get("marker-start") is not None:
                errors.append(f"relation {edge_id} must use explicit editable endpoint geometry, not renderer-dependent SVG markers")
            expected_dash = DASH_PATTERNS.get(relation)
            if element.get("stroke-dasharray") != expected_dash:
                errors.append(f"relation {edge_id} dash encoding differs from {relation}")
            expected_label = edge.get("label") or MODIFICATION_LABELS.get(relation)
            label = elements.get(f"edge-{edge_id}-label")
            if expected_label and (label is None or normalized_text(label) != "".join(str(expected_label).split())):
                errors.append(f"relation {edge_id} modification/condition label differs from specification")
            marker = elements.get(f"marker-{edge_id}")
            if relation in NONDIRECTED:
                if marker is not None:
                    errors.append(f"nondirected relation {edge_id} unexpectedly has an endpoint marker")
            elif marker is None or local_name(marker.tag) != "path":
                errors.append(f"relation {edge_id} explicit endpoint marker is missing")
            else:
                expected_d, expected_fill = expected_marker_geometry(edge, nodes)
                if marker.get("d") != expected_d:
                    errors.append(f"relation {edge_id} endpoint marker geometry/direction differs from specification")
                if marker.get("fill") != expected_fill or marker.get("stroke") != expected_color:
                    errors.append(f"relation {edge_id} endpoint marker style differs from {relation}")
                if marker.get("data-endpoint-marker-for") != edge_id or marker.get("data-marker-relation") != relation:
                    errors.append(f"relation {edge_id} endpoint marker metadata mismatch")
        actual_edges = {element_id for element_id, element in elements.items()
                        if element_id.startswith("edge-") and element.get("data-relation")}
        for extra in sorted(actual_edges - expected_edges):
            errors.append(f"SVG contains undeclared relation {extra}")

        for annotation in spec.get("annotations", []):
            annotation_id = annotation["id"]
            element = elements.get(f"note-{annotation_id}")
            details["annotations"].append(annotation_id)
            if element is None:
                errors.append(f"missing annotation note-{annotation_id}")
                continue
            if normalized_text(element) != "".join(str(annotation.get("text", "")).split()):
                errors.append(f"annotation {annotation_id} visible text differs from specification")
            role = annotation.get("role", "scientific")
            if element.get("data-role") != role:
                errors.append(f"annotation {annotation_id} role mismatch")
            if role not in {"panel_label", "navigation", "decorative"}:
                if element.get("data-source-ids") != " ".join(annotation.get("source_ids", [])):
                    errors.append(f"scientific annotation {annotation_id} source metadata mismatch")

        used_relations = {edge["relation"] for edge in spec.get("edges", [])}
        legend_elements = [element for element in root.iter() if element.get("data-legend-relation")]
        legend_relations = [element.get("data-legend-relation") for element in legend_elements]
        details["legend"] = legend_relations
        if len(legend_relations) != len(set(legend_relations)) or set(legend_relations) != used_relations:
            errors.append("legend does not contain every used relation exactly once and no unused relation")
        legend_specs = {f"legend-{item['id']}-line": item for item in spec.get("legend", [])}
        for element in legend_elements:
            relation = element.get("data-legend-relation")
            legend_spec = legend_specs.get(element.get("id"), {})
            marker = elements.get(f"marker-legend-{legend_spec.get('id')}")
            if relation in relation_colors and element.get("stroke") != relation_colors[relation]:
                errors.append(f"legend {relation} color differs from represented relation")
            if relation in NONDIRECTED and marker is not None:
                errors.append(f"{relation} legend unexpectedly has a marker")
            if relation and relation not in NONDIRECTED and marker is None:
                errors.append(f"legend {relation} lacks its explicit semantic marker")
            if element.get("stroke-dasharray") != DASH_PATTERNS.get(relation):
                errors.append(f"legend {relation} dash encoding differs from represented relation")
            if marker is not None:
                if marker.get("data-marker-relation") != relation or marker.get("stroke") != relation_colors.get(relation):
                    errors.append(f"legend {relation} marker semantics/color differ from represented relation")
                expected_fill = "none" if relation in {"transport", "inhibition"} else relation_colors.get(relation)
                if marker.get("fill") != expected_fill:
                    errors.append(f"legend {relation} marker fill differs from represented relation")
        encoding_elements = [element for element in root.iter() if element.get("data-encoding-id")]
        expected_encoding_swatches = []
        for encoding in spec.get("encodings", []):
            entries = encoding.get("items", []) if encoding.get("mode", "categorical") == "categorical" else encoding.get("stops", [])
            for entry in entries:
                expected_encoding_swatches.append((encoding, entry))
        details["encodings"] = [f"{encoding['id']}={entry['value']}" for encoding, entry in expected_encoding_swatches]
        if len(encoding_elements) != len(expected_encoding_swatches):
            errors.append("encoding legend swatch count differs from declared categories/stops")
        for encoding, entry in expected_encoding_swatches:
            matches = [element for element in encoding_elements
                       if element.get("data-encoding-id") == encoding["id"] and element.get("data-encoding-value") == str(entry["value"])]
            if len(matches) != 1:
                errors.append(f"encoding legend {encoding['id']}={entry['value']} is missing or duplicated")
                continue
            swatch = matches[0]
            expected_style = encoding_style(encoding, entry["value"])
            if swatch.get("data-encoding-channel") != encoding["channel"] or swatch.get("data-encoding-style") != str(expected_style):
                errors.append(f"encoding legend {encoding['id']}={entry['value']} channel/style mismatch")
            if swatch.get("data-source-ids") != " ".join(encoding.get("source_ids", [])):
                errors.append(f"encoding legend {encoding['id']} source metadata mismatch")
            if encoding["channel"] in {"fill", "stroke"}:
                attribute = "fill" if encoding["channel"] == "fill" else "stroke"
                if swatch.get(attribute) != expected_style:
                    errors.append(f"encoding legend {encoding['id']}={entry['value']} visible color mismatch")
            if encoding["channel"] == "stroke_width" and not math.isclose(float(swatch.get("stroke-width", "nan")), float(expected_style), abs_tol=0.001):
                errors.append(f"encoding legend {encoding['id']}={entry['value']} visible width mismatch")
        warnings.extend(f"builder: {warning}" for warning in manifest.get("warnings", []))
        report = {
            "status": "passed" if not errors else "failed", "errors": errors, "warnings": warnings,
            "specification": str(spec_path), "svg": str(svg_path), "manifest": str(manifest_path),
            "svg_sha256": sha256(svg_path), "details": details,
            "scope": "Checks SVG identity, labels, entity/membrane metadata, containment, annotations, endpoints, relation markers, dash encodings, node/encoding styles and legends; scientific meaning and visual quality require separate inspection."
        }
    except Exception as exc:
        report = {"status": "failed", "errors": [f"audit could not read inputs: {exc}"], "warnings": warnings, "details": details}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "errors": len(report["errors"]), "warnings": len(report["warnings"]), "report": str(output)}))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
