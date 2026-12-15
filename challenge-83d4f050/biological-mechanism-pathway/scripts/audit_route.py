#!/usr/bin/env python3
"""Independently audit route specification, manifest, and final SVG topology."""

import argparse
import hashlib
import json
import math
import os
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

SVG = "http://www.w3.org/2000/svg"
DIRECTED = {"material", "energy", "signal", "dependency", "waste", "recycle"}
NODE_SHAPES = {"equipment": "rounded_rect", "step": "rect", "decision": "diamond",
               "terminal": "pill", "input": "pill", "output": "pill",
               "milestone": "rounded_rect", "note": "rect"}
SYMBOL_PARTS = {
    "reservoir": ["vessel", "rim", "liquid"], "pump": ["casing", "impeller", "base"],
    "reactor": ["vessel", "agitator", "lid"], "collector": ["neck", "body", "liquid"],
    "valve": ["left-seat", "right-seat", "stem"], "sensor": ["gauge", "needle", "scale", "signal"],
    "heater": ["housing", "coil", "heat-0", "heat-1", "heat-2"],
    "filter": ["housing", "mesh-0", "mesh-1", "mesh-2", "mesh-3"]
}
DEFAULT_COLORS = {"material": "#0072B2", "energy": "#D55E00", "signal": "#7A5195",
                  "assembly": "#3F4A56", "dependency": "#666666", "waste": "#8C564B", "recycle": "#008B8B"}


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def local_name(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def normalized_text(element):
    return "".join("".join(element.itertext()).split())


def path_points(data):
    commands = re.findall(r"[ML]\s*(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)", data or "")
    return [(float(x), float(y)) for x, y in commands]


def close(a, b, tolerance=0.02):
    return math.isclose(a, b, abs_tol=tolerance, rel_tol=0)


def center(node):
    return float(node["x"]) + float(node["width"]) / 2, float(node["y"]) + float(node["height"]) / 2


def side_point(node, side, offset=0.5):
    x, y, w, h = (float(node[key]) for key in ("x", "y", "width", "height"))
    if side == "left":
        px, py = x, y + h * offset
    elif side == "right":
        px, py = x + w, y + h * offset
    elif side == "top":
        px, py = x + w * offset, y
    elif side == "bottom":
        px, py = x + w * offset, y + h
    else:
        raise ValueError(f"invalid side {side!r}")
    shape = NODE_SHAPES[node["kind"]]
    if shape == "diamond":
        cx, cy = x + w / 2, y + h / 2
        dx, dy = px - cx, py - cy
        scale = 1.0 / (abs(dx) / (w / 2) + abs(dy) / (h / 2))
        return cx + dx * scale, cy + dy * scale
    if shape in {"rounded_rect", "pill"}:
        radius = h / 2 if shape == "pill" else 10
        if ((side in {"top", "bottom"} and not x + radius <= px <= x + w - radius) or
                (side in {"left", "right"} and not y + radius <= py <= y + h - radius)):
            raise ValueError(f"node {node['id']} {side} port lies on a rounded corner")
    return px, py


def expected_endpoint(node, value, toward):
    if value in {None, "auto"}:
        cx, cy = center(node)
        dx, dy = toward[0] - cx, toward[1] - cy
        if dx == 0 and dy == 0:
            dx = 1
        side = ("right" if dx >= 0 else "left") if abs(dx) >= abs(dy) else ("bottom" if dy >= 0 else "top")
        return side_point(node, side)
    if value in {"left", "right", "top", "bottom"}:
        return side_point(node, value)
    for port in node.get("ports", []):
        if port["id"] == value:
            return side_point(node, port["side"], float(port.get("offset", 0.5)))
    raise ValueError(f"node {node['id']} has no port or side {value!r}")


def on_boundary(node, point):
    x, y, w, h = (float(node[key]) for key in ("x", "y", "width", "height"))
    px, py = point
    if NODE_SHAPES[node["kind"]] == "diamond":
        value = abs(px - (x + w / 2)) / (w / 2) + abs(py - (y + h / 2)) / (h / 2)
        return close(value, 1.0, tolerance=0.001)
    horizontal = (close(py, y) or close(py, y + h)) and x - 0.02 <= px <= x + w + 0.02
    vertical = (close(px, x) or close(px, x + w)) and y - 0.02 <= py <= y + h + 0.02
    return horizontal or vertical


def segment_enters_node(start, end, node):
    if NODE_SHAPES[node["kind"]] == "diamond":
        cx, cy = center(node)
        rx, ry = float(node["width"]) / 2, float(node["height"]) / 2
        u0, v0 = (start[0] - cx) / rx, (start[1] - cy) / ry
        du, dv = (end[0] - start[0]) / rx, (end[1] - start[1]) / ry
        t0, t1 = 0.0, 1.0
        for slope, intercept in ((du + dv, 1 - u0 - v0), (du - dv, 1 - u0 + v0),
                                 (-du + dv, 1 + u0 - v0), (-du - dv, 1 + u0 + v0)):
            if abs(slope) < 1e-12:
                if intercept < 0:
                    return False
                continue
            ratio = intercept / slope
            if slope > 0:
                t1 = min(t1, ratio)
            else:
                t0 = max(t0, ratio)
            if t0 >= t1 - 1e-9:
                return False
        return t0 < t1 - 1e-9
    padding = max(0.01, min(1.0, float(node["width"]) / 4, float(node["height"]) / 4))
    xmin, xmax = float(node["x"]) + padding, float(node["x"]) + float(node["width"]) - padding
    ymin, ymax = float(node["y"]) + padding, float(node["y"]) + float(node["height"]) - padding
    dx, dy = end[0] - start[0], end[1] - start[1]
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, start[0] - xmin), (dx, xmax - start[0]),
                 (-dy, start[1] - ymin), (dy, ymax - start[1])):
        if abs(p) < 1e-12:
            if q < 0:
                return False
            continue
        ratio = q / p
        if p < 0:
            t0 = max(t0, ratio)
        else:
            t1 = min(t1, ratio)
        if t0 > t1:
            return False
    return max(t0, 0.0) < min(t1, 1.0) - 1e-9


def expected_interface(node, port_value):
    if port_value in {None, "auto", "left", "right", "top", "bottom"}:
        return None
    for port in node.get("ports", []):
        if port["id"] == port_value:
            return f"{node['id']}.{port['id']}"
    return "INVALID"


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
    details = {"nodes": [], "edges": [], "legend": [], "ports": []}
    try:
        spec_path = Path(args.spec).resolve()
        svg_path = Path(args.svg).resolve()
        manifest_path = Path(args.manifest).resolve()
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("spec_sha256") != sha256(spec_path):
            errors.append("manifest specification hash does not match current specification")
        if manifest.get("svg_sha256") != sha256(svg_path):
            errors.append("manifest SVG hash does not match current SVG; rebuild after the last edit")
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
        nodes = {item["id"]: item for item in spec.get("nodes", [])}
        spec_sources = {item["id"] for item in spec.get("sources", [])}
        expected_node_ids = set()
        expected_port_ids = set()
        for node_id, node in nodes.items():
            element = elements.get(f"node-{node_id}")
            record = {"id": node_id}
            details["nodes"].append(record)
            if element is None:
                errors.append(f"missing node group node-{node_id}")
                continue
            expected_node_ids.add(f"node-{node_id}")
            checks = {
                "data-entity-id": node_id,
                "data-node-kind": node.get("kind", "equipment"),
                "data-source-ids": " ".join(node.get("source_ids", [])),
                "data-lane": node.get("lane"),
                "data-step-number": None if node.get("step_number") is None else str(node.get("step_number"))
            }
            for name, expected in checks.items():
                if expected is None:
                    if element.get(name) is not None:
                        errors.append(f"node {node_id} has unexpected {name}")
                elif element.get(name) != expected:
                    errors.append(f"node {node_id} {name} mismatch: {element.get(name)!r} != {expected!r}")
            if not set(element.get("data-source-ids", "").split()) <= spec_sources:
                errors.append(f"node {node_id} uses undeclared sources")
            symbol_group = elements.get(f"node-{node_id}-symbol")
            if node.get("symbol"):
                if symbol_group is None or symbol_group.get("data-symbol") != node["symbol"]:
                    errors.append(f"node {node_id} apparatus symbol group is missing or mismatched")
                else:
                    for part in SYMBOL_PARTS[node["symbol"]]:
                        primitive = elements.get(f"node-{node_id}-symbol-{part}")
                        if primitive is None or local_name(primitive.tag) not in {"path", "rect", "circle", "ellipse", "polygon", "line", "polyline"}:
                            errors.append(f"node {node_id} symbol {node['symbol']} lacks editable primitive {part}")
            elif symbol_group is not None:
                errors.append(f"node {node_id} has an undeclared apparatus symbol")
            label = elements.get(f"node-{node_id}-label")
            if label is None or normalized_text(label) != "".join(str(node["label"]).split()):
                errors.append(f"node {node_id} visible label differs from specification")
            if node.get("step_number") is not None:
                badge = elements.get(f"step-{node_id}-badge")
                number = elements.get(f"step-{node_id}-number")
                if badge is None or badge.get("data-step-number") != str(node["step_number"]):
                    errors.append(f"step badge mismatch for {node_id}")
                if number is None or normalized_text(number) != str(node["step_number"]):
                    errors.append(f"visible step number mismatch for {node_id}")
            for port in node.get("ports", []):
                full_id = f"{node_id}.{port['id']}"
                port_id = f"port-{node_id}-{port['id']}"
                expected_port_ids.add(port_id)
                port_element = elements.get(port_id)
                details["ports"].append({"id": full_id, "svg_id": port_id})
                if port_element is None:
                    errors.append(f"missing interface {full_id}")
                elif port_element.get("data-interface-id") != full_id:
                    errors.append(f"interface metadata mismatch for {full_id}")
                if port_element is not None:
                    expected_point = side_point(node, port["side"], float(port.get("offset", 0.5)))
                    try:
                        actual_point = (float(port_element.get("cx")), float(port_element.get("cy")))
                        if not (close(actual_point[0], expected_point[0]) and close(actual_point[1], expected_point[1])):
                            errors.append(f"interface {full_id} is not at its specified shape boundary")
                    except (TypeError, ValueError):
                        errors.append(f"interface {full_id} has invalid SVG coordinates")
            record["status"] = "checked"
        actual_node_ids = {element_id for element_id, element in elements.items() if element.get("data-entity-id") and element_id.startswith("node-")}
        for extra in sorted(actual_node_ids - expected_node_ids):
            errors.append(f"SVG contains undeclared scientific node {extra}")

        expected_edge_ids = set()
        for edge in spec.get("edges", []):
            edge_id = edge["id"]
            svg_id = f"edge-{edge_id}"
            expected_edge_ids.add(svg_id)
            element = elements.get(svg_id)
            record = {"id": edge_id}
            details["edges"].append(record)
            if element is None or local_name(element.tag) != "path":
                errors.append(f"missing edge path {svg_id}")
                continue
            kind = edge.get("kind")
            direction = edge.get("direction", "forward")
            expected = {
                "data-from": edge.get("from"), "data-to": edge.get("to"),
                "data-relation": kind, "data-relation-id": edge_id, "data-direction": direction,
                "data-source-ids": " ".join(edge.get("source_ids", []))
            }
            for name, value in expected.items():
                if element.get(name) != value:
                    errors.append(f"edge {edge_id} {name} mismatch: {element.get(name)!r} != {value!r}")
            expected_color = str(edge.get("color", DEFAULT_COLORS[kind]))
            if element.get("stroke") != expected_color:
                errors.append(f"edge {edge_id} stroke differs from specified encoding")
            source, target = nodes[edge["from"]], nodes[edge["to"]]
            for attribute, node, port_value in (
                ("data-from-interface", source, edge.get("from_port")),
                ("data-to-interface", target, edge.get("to_port"))
            ):
                expected_interface_id = expected_interface(node, port_value)
                if expected_interface_id == "INVALID":
                    errors.append(f"edge {edge_id} refers to an undeclared port")
                elif element.get(attribute) != expected_interface_id:
                    errors.append(f"edge {edge_id} {attribute} mismatch")
            points = path_points(element.get("d"))
            if len(points) < 2:
                errors.append(f"edge {edge_id} has fewer than two geometry points")
                continue
            waypoints = [(float(point[0]), float(point[1])) for point in edge.get("waypoints", [])]
            source_toward = waypoints[0] if waypoints else center(target)
            target_toward = waypoints[-1] if waypoints else center(source)
            expected_start = expected_endpoint(source, edge.get("from_port"), source_toward)
            expected_end = expected_endpoint(target, edge.get("to_port"), target_toward)
            if not (close(points[0][0], expected_start[0]) and close(points[0][1], expected_start[1])):
                errors.append(f"edge {edge_id} start differs from its specified source interface")
            if not (close(points[-1][0], expected_end[0]) and close(points[-1][1], expected_end[1])):
                errors.append(f"edge {edge_id} end differs from its specified target interface")
            if not on_boundary(source, points[0]):
                errors.append(f"edge {edge_id} does not start on source node {edge['from']}")
            if not on_boundary(target, points[-1]):
                errors.append(f"edge {edge_id} does not end on target node {edge['to']}")
            actual_waypoints = points[1:-1]
            if len(actual_waypoints) != len(waypoints) or any(
                    not (close(actual[0], expected_point[0]) and close(actual[1], expected_point[1]))
                    for actual, expected_point in zip(actual_waypoints, waypoints)):
                errors.append(f"edge {edge_id} waypoints differ from specification")
            for segment_index in range(len(points) - 1):
                for node_id, node in nodes.items():
                    if segment_enters_node(points[segment_index], points[segment_index + 1], node):
                        errors.append(f"edge {edge_id} segment {segment_index} passes through node {node_id}")
            marker_end = element.get("marker-end")
            marker_start = element.get("marker-start")
            expected_marker = f"url(#marker-{edge_id})"
            if kind in DIRECTED and direction in {"forward", "both"}:
                if marker_end != expected_marker:
                    errors.append(f"edge {edge_id} lacks the specified target marker at the object end")
            elif marker_end is not None:
                errors.append(f"edge {edge_id} has an unsupported target marker")
            if kind in DIRECTED and direction == "both":
                if marker_start != expected_marker:
                    errors.append(f"edge {edge_id} lacks the specified source marker")
            elif marker_start is not None:
                errors.append(f"edge {edge_id} has an unsupported source marker")
            if kind == "assembly" and (marker_start or marker_end):
                errors.append(f"assembly edge {edge_id} must not imply flow direction")
            record["status"] = "checked"
        actual_edge_ids = {element_id for element_id, element in elements.items() if element.get("data-relation") and element_id.startswith("edge-")}
        for extra in sorted(actual_edge_ids - expected_edge_ids):
            errors.append(f"SVG contains undeclared scientific edge {extra}")

        used_kinds = {edge.get("kind") for edge in spec.get("edges", [])}
        legend_colors = {}
        for edge in spec.get("edges", []):
            kind = edge.get("kind")
            color = str(edge.get("color", DEFAULT_COLORS[kind]))
            if kind in legend_colors and legend_colors[kind] != color:
                errors.append(f"relation kind {kind} has inconsistent colors")
            legend_colors[kind] = color
        legend_elements = [element for element in root.iter() if element.get("data-legend-relation")]
        legend_kinds = [element.get("data-legend-relation") for element in legend_elements]
        details["legend"] = legend_kinds
        if len(legend_kinds) != len(set(legend_kinds)) or set(legend_kinds) != used_kinds:
            errors.append("legend kinds do not exactly match used relation kinds")
        for element in legend_elements:
            kind = element.get("data-legend-relation")
            if kind in legend_colors and element.get("stroke") != legend_colors[kind]:
                errors.append(f"legend {kind} color differs from the represented edge encoding")
        for warning in manifest.get("warnings", []):
            warnings.append(f"builder: {warning}")
        report = {
            "status": "passed" if not errors else "failed", "errors": errors, "warnings": warnings,
            "specification": str(spec_path), "svg": str(svg_path), "manifest": str(manifest_path),
            "svg_sha256": sha256(svg_path), "details": details,
            "scope": "Checks specification/manifest/SVG identity, labels, endpoints, interfaces, direction, steps and legend; scientific meaning and visual quality require separate inspection."
        }
    except Exception as exc:
        report = {"status": "failed", "errors": [f"audit could not read inputs: {exc}"], "warnings": warnings, "details": details}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "errors": len(report["errors"]), "warnings": len(report["warnings"]), "report": str(output)}))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
