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
    details = {"nodes": [], "edges": [], "groups": [], "annotations": [], "legend": []}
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
        expected_nodes = set()
        for node in spec.get("nodes", []):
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

        expected_edges = set()
        nodes = {node["id"]: node for node in spec.get("nodes", [])}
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
            expected_marker = None if relation == "association" else f"url(#marker-{edge_id})"
            if element.get("marker-end") != expected_marker:
                errors.append(f"relation {edge_id} marker does not match {relation}")
            if element.get("marker-start") is not None:
                errors.append(f"relation {edge_id} has an unexpected source marker")
            if relation == "transition" and element.get("stroke-dasharray") != "8 5":
                errors.append(f"transition {edge_id} lacks its dashed encoding")
            marker = elements.get(f"marker-{edge_id}") if expected_marker else None
            if expected_marker and marker is None:
                errors.append(f"relation {edge_id} marker definition is missing")
            elif marker is not None:
                paths = [child for child in marker if local_name(child.tag) == "path"]
                if len(paths) != 1:
                    errors.append(f"relation {edge_id} marker has unexpected geometry")
                else:
                    marker_path = paths[0]
                    if marker_path.get("stroke") != expected_color:
                        errors.append(f"relation {edge_id} marker stroke differs from edge color")
                    if relation == "inhibition" and marker_path.get("d") != "M 2 1 L 2 13":
                        errors.append(f"inhibition {edge_id} does not use a perpendicular terminal bar")
                    if relation == "transport" and marker_path.get("fill") != "none":
                        errors.append(f"transport {edge_id} does not use an open arrowhead")
                    if relation in {"activation", "causal", "transition"} and marker_path.get("fill") != expected_color:
                        errors.append(f"relation {edge_id} filled arrowhead color differs from edge")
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
            if role == "scale_bar":
                scale = elements.get(f"scale-bar-{annotation_id}")
                if scale is None:
                    errors.append(f"scale bar {annotation_id} lacks editable geometry")
                    continue
                x, y, length = float(annotation["x"]), float(annotation["y"]), float(annotation["length"])
                expected = [x, y, x + length, y, x, y - 5, x, y + 5,
                            x + length, y - 5, x + length, y + 5]
                actual = [float(item) for item in re.findall(NUMBER, scale.get("d", ""))]
                if len(actual) != len(expected) or any(abs(a - b) > 1e-6 for a, b in zip(actual, expected)):
                    errors.append(f"scale bar {annotation_id} geometry differs from specification")
                if (scale.get("data-scale-bar-id") != annotation_id or
                        scale.get("data-target") != annotation.get("target") or
                        scale.get("data-unit") != annotation.get("unit") or
                        not re.fullmatch(NUMBER, scale.get("data-value", "")) or
                        abs(float(scale.get("data-value", "nan")) - float(annotation["value"])) > 1e-9 or
                        scale.get("data-source-ids") != " ".join(annotation.get("source_ids", []))):
                    errors.append(f"scale bar {annotation_id} scientific metadata differs from specification")
                if element.get("data-scale-bar-for") != annotation.get("target"):
                    errors.append(f"scale bar {annotation_id} label target differs from specification")
                if (not re.fullmatch(NUMBER, element.get("x", "")) or not re.fullmatch(NUMBER, element.get("y", "")) or
                        abs(float(element.get("x", "nan")) - (x + length / 2)) > 1e-6 or
                        abs(float(element.get("y", "nan")) - (y - 10)) > 1e-6):
                    errors.append(f"scale bar {annotation_id} label position differs from specification")
                if (scale.get("stroke") != str(annotation.get("color", "#222222")) or
                        not re.fullmatch(NUMBER, scale.get("stroke-width", "")) or
                        abs(float(scale.get("stroke-width", "nan")) - float(annotation.get("stroke_width", 2))) > 1e-6):
                    errors.append(f"scale bar {annotation_id} stroke differs from specification")

        used_relations = {edge["relation"] for edge in spec.get("edges", [])}
        legend_elements = [element for element in root.iter() if element.get("data-legend-relation")]
        legend_relations = [element.get("data-legend-relation") for element in legend_elements]
        details["legend"] = legend_relations
        if len(legend_relations) != len(set(legend_relations)) or set(legend_relations) != used_relations:
            errors.append("legend does not contain every used relation exactly once and no unused relation")
        for element in legend_elements:
            relation = element.get("data-legend-relation")
            marker = element.get("marker-end")
            if relation in relation_colors and element.get("stroke") != relation_colors[relation]:
                errors.append(f"legend {relation} color differs from represented relation")
            if relation == "association" and marker is not None:
                errors.append("association legend unexpectedly has a marker")
            if relation and relation != "association" and not marker:
                errors.append(f"legend {relation} lacks its semantic marker")
            if marker and relation in relation_colors:
                match = re.fullmatch(r"url\(#([^)]+)\)", marker)
                legend_marker = elements.get(match.group(1)) if match else None
                if legend_marker is None:
                    errors.append(f"legend {relation} marker definition is missing")
                else:
                    for marker_path in [child for child in legend_marker if local_name(child.tag) == "path"]:
                        if marker_path.get("stroke") != relation_colors[relation]:
                            errors.append(f"legend {relation} marker color differs from represented relation")
        warnings.extend(f"builder: {warning}" for warning in manifest.get("warnings", []))
        report = {
            "status": "passed" if not errors else "failed", "errors": errors, "warnings": warnings,
            "specification": str(spec_path), "svg": str(svg_path), "manifest": str(manifest_path),
            "svg_sha256": sha256(svg_path), "details": details,
            "scope": "Checks generic SVG identity, labels, containment, annotations, endpoints, relation markers and legend; scientific meaning and visual quality require separate inspection."
        }
    except Exception as exc:
        report = {"status": "failed", "errors": [f"audit could not read inputs: {exc}"], "warnings": warnings, "details": details}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "errors": len(report["errors"]), "warnings": len(report["warnings"]), "report": str(output)}))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
