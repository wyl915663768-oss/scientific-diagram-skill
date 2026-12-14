#!/usr/bin/env python3
"""Build an editable, source-annotated scientific schematic from explicit JSON."""

import argparse
import hashlib
import json
import math
import os
import platform
import re
import sys
from pathlib import Path
import xml.etree.ElementTree as ET

SVG = "http://www.w3.org/2000/svg"
INKSCAPE = "http://www.inkscape.org/namespaces/inkscape"
XLINK = "http://www.w3.org/1999/xlink"
ID_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.-]*$")
SHAPES = {"rounded_rect", "rect", "ellipse", "process"}
RELATIONS = {"activation", "inhibition", "association", "transition", "transport", "causal"}
ET.register_namespace("", SVG)
ET.register_namespace("inkscape", INKSCAPE)
ET.register_namespace("xlink", XLINK)


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def assert_distinct_paths(named_paths):
    resolved = [(name, Path(path).resolve()) for name, path in named_paths]
    for index, (first_name, first_path) in enumerate(resolved):
        for second_name, second_path in resolved[index + 1:]:
            if first_path == second_path:
                raise ValueError(f"{first_name} and {second_name} must be distinct paths")
            if first_path.exists() and second_path.exists() and os.path.samefile(first_path, second_path):
                raise ValueError(f"{first_name} and {second_name} refer to the same file")


def load_json(path):
    try:
        raw = Path(path).read_bytes()
        return json.loads(raw.decode("utf-8")), raw
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read JSON {path}: {exc}") from exc


def number(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{label} must be a finite number")
    return float(value)


def clean_id(value, label):
    if not isinstance(value, str) or not ID_RE.fullmatch(value):
        raise ValueError(f"{label} has invalid ID {value!r}; use letters, digits, _, ., -")
    return value


def fmt(value):
    if abs(value - round(value)) < 1e-9:
        return str(int(round(value)))
    return f"{value:.3f}".rstrip("0").rstrip(".")


def svg_tag(name):
    return f"{{{SVG}}}{name}"


def add_text(parent, element_id, text, x, y, size, family, color="#222222",
             anchor="middle", weight="normal", source_ids=None, extra=None):
    attrs = {
        "id": element_id,
        "x": fmt(x), "y": fmt(y),
        "font-family": family,
        "font-size": fmt(size),
        "font-weight": str(weight),
        "fill": color,
        "text-anchor": anchor,
    }
    if source_ids:
        attrs["data-source-ids"] = " ".join(source_ids)
    if extra:
        attrs.update(extra)
    node = ET.SubElement(parent, svg_tag("text"), attrs)
    lines = str(text).split("\n")
    if len(lines) == 1:
        node.text = lines[0]
    else:
        line_height = size * 1.2
        start_y = y - (len(lines) - 1) * line_height / 2
        node.set("y", fmt(start_y))
        for index, line in enumerate(lines):
            tspan = ET.SubElement(node, svg_tag("tspan"), {
                "x": fmt(x), "dy": "0" if index == 0 else fmt(line_height)
            })
            tspan.text = line
    return node


def add_layer(root, layer_id, label):
    return ET.SubElement(root, svg_tag("g"), {
        "id": f"layer-{layer_id}",
        f"{{{INKSCAPE}}}groupmode": "layer",
        f"{{{INKSCAPE}}}label": label,
    })


def marker_definition(defs, edge_id, relation, color, width):
    marker_id = f"marker-{edge_id}"
    if relation == "association":
        return None
    if relation == "inhibition":
        marker = ET.SubElement(defs, svg_tag("marker"), {
            "id": marker_id, "markerWidth": "14", "markerHeight": "14",
            "refX": "2", "refY": "7", "orient": "auto",
            "markerUnits": "userSpaceOnUse", "viewBox": "0 0 14 14"
        })
        ET.SubElement(marker, svg_tag("path"), {
            "d": "M 2 1 L 2 13", "fill": "none", "stroke": color,
            "stroke-width": fmt(max(2.0, width))
        })
    else:
        marker = ET.SubElement(defs, svg_tag("marker"), {
            "id": marker_id, "markerWidth": "14", "markerHeight": "12",
            "refX": "12", "refY": "6", "orient": "auto",
            "markerUnits": "userSpaceOnUse", "viewBox": "0 0 14 12"
        })
        if relation == "transport":
            ET.SubElement(marker, svg_tag("path"), {
                "d": "M 1 1 L 12 6 L 1 11", "fill": "none", "stroke": color,
                "stroke-width": fmt(max(1.5, width)), "stroke-linejoin": "round"
            })
        else:
            ET.SubElement(marker, svg_tag("path"), {
                "d": "M 1 1 L 12 6 L 1 11 Z", "fill": color, "stroke": color,
                "stroke-width": "0.5", "stroke-linejoin": "round"
            })
    return marker_id


def boundary_point(node, target):
    """Intersection of a center-to-target ray with a node boundary."""
    cx = node["x"] + node["width"] / 2
    cy = node["y"] + node["height"] / 2
    dx = target[0] - cx
    dy = target[1] - cy
    if abs(dx) + abs(dy) < 1e-9:
        raise ValueError(f"self-relation on {node['id']} requires custom SVG geometry")
    if node["shape"] == "ellipse":
        rx = node["width"] / 2
        ry = node["height"] / 2
        scale = 1.0 / math.sqrt((dx * dx) / (rx * rx) + (dy * dy) / (ry * ry))
        return cx + dx * scale, cy + dy * scale
    half_w = node["width"] / 2
    half_h = node["height"] / 2
    candidates = []
    if abs(dx) > 1e-12:
        candidates.append(half_w / abs(dx))
    if abs(dy) > 1e-12:
        candidates.append(half_h / abs(dy))
    scale = min(candidates)
    return cx + dx * scale, cy + dy * scale


def validate(spec):
    if not isinstance(spec, dict):
        raise ValueError("specification root must be an object")
    canvas = spec.get("canvas", {})
    width = number(canvas.get("width"), "canvas.width")
    height = number(canvas.get("height"), "canvas.height")
    if width <= 0 or height <= 0:
        raise ValueError("canvas dimensions must be positive")
    sources = spec.get("sources", [])
    if not isinstance(sources, list) or not sources:
        raise ValueError("at least one declared source is required")
    source_ids = set()
    for item in sources:
        if not isinstance(item, dict):
            raise ValueError("each source must be an object")
        sid = clean_id(item.get("id"), "source")
        if not isinstance(item.get("path"), str) or not item["path"]:
            raise ValueError(f"source {sid} needs an actual path")
        if not isinstance(item.get("locator"), str) or not item["locator"]:
            raise ValueError(f"source {sid} needs a precise locator")
        if sid in source_ids:
            raise ValueError(f"duplicate source ID {sid}")
        source_ids.add(sid)

    all_ids = set()
    collections = {"groups": [], "nodes": [], "edges": [], "annotations": [], "legend": []}
    for name in collections:
        value = spec.get(name, [])
        if not isinstance(value, list):
            raise ValueError(f"{name} must be an array")
        collections[name] = value
        for item in value:
            if not isinstance(item, dict):
                raise ValueError(f"each {name} item must be an object")
            item_id = clean_id(item.get("id"), name)
            if item_id in all_ids:
                raise ValueError(f"duplicate element ID {item_id}")
            all_ids.add(item_id)

    nodes = {}
    if not collections["nodes"]:
        raise ValueError("a scientific schematic requires at least one node")
    for node in collections["nodes"]:
        for key in ("x", "y", "width", "height"):
            node[key] = number(node.get(key), f"node {node['id']}.{key}")
        if node["width"] <= 0 or node["height"] <= 0:
            raise ValueError(f"node {node['id']} dimensions must be positive")
        node["shape"] = node.get("shape", "rounded_rect")
        if node["shape"] not in SHAPES:
            raise ValueError(f"node {node['id']} has unsupported shape {node['shape']}")
        if not isinstance(node.get("label"), str) or not node["label"]:
            raise ValueError(f"node {node['id']} needs a nonempty label")
        if not node.get("source_ids") or not set(node["source_ids"]) <= source_ids:
            raise ValueError(f"node {node['id']} has missing or undeclared source_ids")
        nodes[node["id"]] = node

    groups = {}
    for group in collections["groups"]:
        for key in ("x", "y", "width", "height"):
            group[key] = number(group.get(key), f"group {group['id']}.{key}")
        if group["width"] <= 0 or group["height"] <= 0:
            raise ValueError(f"group {group['id']} dimensions must be positive")
        if not group.get("source_ids") or not set(group["source_ids"]) <= source_ids:
            raise ValueError(f"group {group['id']} has missing or undeclared source_ids")
        contains = group.get("contains", [])
        if not isinstance(contains, list) or any(item not in nodes for item in contains):
            raise ValueError(f"group {group['id']} contains an unknown node")
        if len(contains) != len(set(contains)):
            raise ValueError(f"group {group['id']} repeats a contained node")
        groups[group["id"]] = group

    for node in nodes.values():
        group_id = node.get("group")
        if group_id is not None:
            if group_id not in groups:
                raise ValueError(f"node {node['id']} refers to unknown group {group_id}")
            if node["id"] not in groups[group_id].get("contains", []):
                raise ValueError(f"node {node['id']} is absent from group {group_id}.contains")
    for group in groups.values():
        for node_id in group.get("contains", []):
            if nodes[node_id].get("group") != group["id"]:
                raise ValueError(f"group {group['id']} lists {node_id}, but node.group differs")

    node_ids = set(nodes)
    relation_colors = {}
    for edge in collections["edges"]:
        if edge.get("from") not in node_ids or edge.get("to") not in node_ids:
            raise ValueError(f"edge {edge['id']} has an unknown endpoint")
        relation = edge.get("relation")
        if relation not in RELATIONS:
            raise ValueError(f"edge {edge['id']} has unsupported relation {relation!r}")
        if not edge.get("source_ids") or not set(edge["source_ids"]) <= source_ids:
            raise ValueError(f"edge {edge['id']} has missing or undeclared source_ids")
        edge["curve"] = number(edge.get("curve", 0), f"edge {edge['id']}.curve")
        edge["stroke_width"] = number(edge.get("stroke_width", 2.2), f"edge {edge['id']}.stroke_width")
        if edge["stroke_width"] <= 0:
            raise ValueError(f"edge {edge['id']} stroke_width must be positive")
        effective_color = str(edge.get("color", "#333333"))
        if relation in relation_colors and relation_colors[relation] != effective_color:
            raise ValueError(f"relation {relation} uses inconsistent colors; one legend relation cannot represent multiple encodings")
        relation_colors[relation] = effective_color

    for annotation in collections["annotations"]:
        number(annotation.get("x"), f"annotation {annotation['id']}.x")
        number(annotation.get("y"), f"annotation {annotation['id']}.y")
        if not isinstance(annotation.get("text"), str):
            raise ValueError(f"annotation {annotation['id']} needs text")
        role = annotation.get("role", "scientific")
        if role not in {"panel_label", "navigation", "decorative"}:
            if not annotation.get("source_ids") or not set(annotation["source_ids"]) <= source_ids:
                raise ValueError(f"scientific annotation {annotation['id']} needs declared source_ids")
        if role == "scale_bar":
            length = number(annotation.get("length"), f"scale bar {annotation['id']}.length")
            value = number(annotation.get("value"), f"scale bar {annotation['id']}.value")
            if length <= 0 or value <= 0 or number(annotation.get("stroke_width", 2), "scale bar stroke_width") <= 0:
                raise ValueError(f"scale bar {annotation['id']} length, value, and stroke_width must be positive")
            if not isinstance(annotation.get("unit"), str) or not annotation["unit"].strip():
                raise ValueError(f"scale bar {annotation['id']} needs a source unit")
            if fmt(value) not in annotation["text"] or annotation["unit"] not in annotation["text"]:
                raise ValueError(f"scale bar {annotation['id']} text must contain its value and unit")
            if annotation.get("target") not in set(nodes) | set(groups):
                raise ValueError(f"scale bar {annotation['id']} needs a declared node/group target")
            if not isinstance(annotation.get("geometry_mapping"), str) or not annotation["geometry_mapping"].strip():
                raise ValueError(f"scale bar {annotation['id']} needs an explicit source-to-SVG geometry_mapping")
            x, y = float(annotation["x"]), float(annotation["y"])
            if x < 0 or y < 0 or x + length > width or y > height:
                raise ValueError(f"scale bar {annotation['id']} extends outside the canvas")

    used_relations = {edge["relation"] for edge in collections["edges"]}
    legend_relations = [item.get("relation") for item in collections["legend"]]
    if len(legend_relations) != len(set(legend_relations)) or set(legend_relations) != used_relations:
        raise ValueError("legend must contain every used relation exactly once and no unused relation")
    for item in collections["legend"]:
        if item.get("relation") not in RELATIONS:
            raise ValueError(f"legend {item['id']} has unsupported relation")
        if not isinstance(item.get("label"), str) or not item["label"]:
            raise ValueError(f"legend {item['id']} needs a label")
        if "color" in item and str(item["color"]) != relation_colors[item["relation"]]:
            raise ValueError(f"legend {item['id']} color differs from its represented relation")
    return collections, source_ids


def build(spec):
    collections, _ = validate(spec)
    canvas = spec["canvas"]
    width = float(canvas["width"])
    height = float(canvas["height"])
    font = spec.get("font", {})
    family = str(font.get("family", "Arial, Helvetica, sans-serif"))
    size = number(font.get("size", 20), "font.size")
    if size <= 0:
        raise ValueError("font.size must be positive")
    root = ET.Element(svg_tag("svg"), {
        "width": fmt(width), "height": fmt(height),
        "viewBox": f"0 0 {fmt(width)} {fmt(height)}",
        "version": "1.1",
        "role": "img",
        "aria-labelledby": "figure-title figure-description",
    })
    ET.SubElement(root, svg_tag("title"), {"id": "figure-title"}).text = str(spec.get("title", "Scientific schematic"))
    ET.SubElement(root, svg_tag("desc"), {"id": "figure-description"}).text = str(spec.get("description", "Source-bound editable scientific schematic"))
    defs = ET.SubElement(root, svg_tag("defs"))
    background = add_layer(root, "background", "Background")
    ET.SubElement(background, svg_tag("rect"), {
        "id": "canvas-background", "x": "0", "y": "0", "width": fmt(width), "height": fmt(height),
        "fill": str(canvas.get("background", "#ffffff"))
    })
    group_layer = add_layer(root, "groups", "Containers and hierarchy")
    edge_layer = add_layer(root, "relations", "Directed and undirected relations")
    node_layer = add_layer(root, "entities", "Scientific entities")
    annotation_layer = add_layer(root, "annotations", "Labels and annotations")
    legend_layer = add_layer(root, "legend", "Relation legend")

    warnings = []
    for group in collections["groups"]:
        item = ET.SubElement(group_layer, svg_tag("g"), {
            "id": f"group-{group['id']}", "data-group-id": group["id"],
            "data-source-ids": " ".join(group["source_ids"]),
            "data-contains": " ".join(group.get("contains", []))
        })
        ET.SubElement(item, svg_tag("rect"), {
            "id": f"group-{group['id']}-boundary",
            "x": fmt(group["x"]), "y": fmt(group["y"]),
            "width": fmt(group["width"]), "height": fmt(group["height"]),
            "rx": fmt(number(group.get("corner_radius", 12), "corner_radius")),
            "fill": str(group.get("fill", "#fafafa")), "fill-opacity": str(group.get("fill_opacity", "0.35")),
            "stroke": str(group.get("stroke", "#777777")), "stroke-width": fmt(number(group.get("stroke_width", 1.4), "stroke_width"))
        })
        add_text(item, f"group-{group['id']}-label", group.get("label", group["id"]),
                 group["x"] + 14, group["y"] + 26, number(group.get("font_size", size), "group font_size"),
                 family, anchor="start", weight="bold", source_ids=group["source_ids"])
        for node_id in group.get("contains", []):
            node = next(n for n in collections["nodes"] if n["id"] == node_id)
            if not (group["x"] <= node["x"] and group["y"] <= node["y"] and
                    group["x"] + group["width"] >= node["x"] + node["width"] and
                    group["y"] + group["height"] >= node["y"] + node["height"]):
                warnings.append(f"node {node_id} geometry extends outside declared group {group['id']}")

    nodes = {node["id"]: node for node in collections["nodes"]}
    for edge in collections["edges"]:
        source = nodes[edge["from"]]
        target = nodes[edge["to"]]
        source_center = (source["x"] + source["width"] / 2, source["y"] + source["height"] / 2)
        target_center = (target["x"] + target["width"] / 2, target["y"] + target["height"] / 2)
        dx = target_center[0] - source_center[0]
        dy = target_center[1] - source_center[1]
        curve = edge["curve"]
        if curve:
            control = ((source_center[0] + target_center[0]) / 2 - dy * curve,
                       (source_center[1] + target_center[1]) / 2 + dx * curve)
            start = boundary_point(source, control)
            end = boundary_point(target, control)
            if edge["relation"] == "inhibition":
                tangent_x, tangent_y = end[0] - control[0], end[1] - control[1]
                length = math.hypot(tangent_x, tangent_y)
                if length < 1e-9:
                    raise ValueError(f"edge {edge['id']} has an undefined inhibition tangent")
                end = (end[0] - tangent_x / length * 6, end[1] - tangent_y / length * 6)
            path_data = f"M {fmt(start[0])} {fmt(start[1])} Q {fmt(control[0])} {fmt(control[1])} {fmt(end[0])} {fmt(end[1])}"
            label_x = 0.25 * start[0] + 0.5 * control[0] + 0.25 * end[0]
            label_y = 0.25 * start[1] + 0.5 * control[1] + 0.25 * end[1]
        else:
            start = boundary_point(source, target_center)
            end = boundary_point(target, source_center)
            if edge["relation"] == "inhibition":
                tangent_x, tangent_y = end[0] - start[0], end[1] - start[1]
                length = math.hypot(tangent_x, tangent_y)
                if length < 1e-9:
                    raise ValueError(f"edge {edge['id']} has an undefined inhibition tangent")
                end = (end[0] - tangent_x / length * 6, end[1] - tangent_y / length * 6)
            path_data = f"M {fmt(start[0])} {fmt(start[1])} L {fmt(end[0])} {fmt(end[1])}"
            label_x = (start[0] + end[0]) / 2
            label_y = (start[1] + end[1]) / 2
        color = str(edge.get("color", "#333333"))
        relation = edge["relation"]
        marker_id = marker_definition(defs, edge["id"], relation, color, edge["stroke_width"])
        attrs = {
            "id": f"edge-{edge['id']}", "d": path_data, "fill": "none",
            "stroke": color, "stroke-width": fmt(edge["stroke_width"]),
            "stroke-linecap": "round", "data-relation": relation,
            "data-relation-id": edge["id"],
            "data-from": edge["from"], "data-to": edge["to"],
            "data-source-ids": " ".join(edge["source_ids"]),
            "aria-label": f"{source['label']} {relation} {target['label']}"
        }
        if relation == "transition":
            attrs["stroke-dasharray"] = "8 5"
        if marker_id:
            attrs["marker-end"] = f"url(#{marker_id})"
        ET.SubElement(edge_layer, svg_tag("path"), attrs)
        if edge.get("label"):
            offset = number(edge.get("label_offset", -12), f"edge {edge['id']}.label_offset")
            add_text(edge_layer, f"edge-{edge['id']}-label", edge["label"], label_x, label_y + offset,
                     number(edge.get("font_size", size * 0.8), "edge font_size"), family,
                     source_ids=edge["source_ids"], extra={"data-edge-label-for": edge["id"]})

    for node in collections["nodes"]:
        item = ET.SubElement(node_layer, svg_tag("g"), {
            "id": f"node-{node['id']}", "data-entity-id": node["id"],
            "data-source-ids": " ".join(node["source_ids"])
        })
        shape_attrs = {
            "id": f"node-{node['id']}-shape", "fill": str(node.get("fill", "#f2f2f2")),
            "stroke": str(node.get("stroke", "#333333")),
            "stroke-width": fmt(number(node.get("stroke_width", 1.8), "node stroke_width"))
        }
        if node["shape"] == "ellipse":
            ET.SubElement(item, svg_tag("ellipse"), {
                **shape_attrs, "cx": fmt(node["x"] + node["width"] / 2),
                "cy": fmt(node["y"] + node["height"] / 2),
                "rx": fmt(node["width"] / 2), "ry": fmt(node["height"] / 2)
            })
        else:
            radius = 12 if node["shape"] in {"rounded_rect", "process"} else 0
            ET.SubElement(item, svg_tag("rect"), {
                **shape_attrs, "x": fmt(node["x"]), "y": fmt(node["y"]),
                "width": fmt(node["width"]), "height": fmt(node["height"]), "rx": fmt(radius)
            })
        font_size = number(node.get("font_size", size), f"node {node['id']}.font_size")
        add_text(item, f"node-{node['id']}-label", node["label"],
                 node["x"] + node["width"] / 2, node["y"] + node["height"] / 2 + font_size * 0.35,
                 font_size, family, color=str(node.get("text_color", "#222222")), source_ids=node["source_ids"])
        approximate_width = max(len(line) for line in node["label"].split("\n")) * font_size * 0.58
        if approximate_width > node["width"] - 16:
            warnings.append(f"node {node['id']} label may overflow; inspect rendered preview")
        if node["x"] < 0 or node["y"] < 0 or node["x"] + node["width"] > width or node["y"] + node["height"] > height:
            warnings.append(f"node {node['id']} extends outside canvas")

    for annotation in collections["annotations"]:
        role = annotation.get("role", "scientific")
        x, y = float(annotation["x"]), float(annotation["y"])
        if role == "scale_bar":
            length = float(annotation["length"])
            color = str(annotation.get("color", "#222222"))
            ET.SubElement(annotation_layer, svg_tag("path"), {
                "id": f"scale-bar-{annotation['id']}",
                "d": f"M {fmt(x)} {fmt(y)} L {fmt(x + length)} {fmt(y)} M {fmt(x)} {fmt(y - 5)} L {fmt(x)} {fmt(y + 5)} M {fmt(x + length)} {fmt(y - 5)} L {fmt(x + length)} {fmt(y + 5)}",
                "fill": "none", "stroke": color, "stroke-width": fmt(number(annotation.get("stroke_width", 2), "scale bar stroke_width")),
                "data-scale-bar-id": annotation["id"], "data-target": annotation["target"],
                "data-value": fmt(float(annotation["value"])), "data-unit": annotation["unit"],
                "data-source-ids": " ".join(annotation["source_ids"])
            })
            add_text(annotation_layer, f"note-{annotation['id']}", annotation["text"],
                     x + length / 2, y - 10,
                     number(annotation.get("font_size", size), f"annotation {annotation['id']}.font_size"),
                     family, color=color, anchor="middle", weight=str(annotation.get("weight", "normal")),
                     source_ids=annotation.get("source_ids"), extra={"data-role": role,
                     "data-scale-bar-for": annotation["target"]})
        else:
            add_text(annotation_layer, f"note-{annotation['id']}", annotation["text"], x, y,
                     number(annotation.get("font_size", size), f"annotation {annotation['id']}.font_size"),
                     family, color=str(annotation.get("color", "#222222")),
                     anchor=str(annotation.get("anchor", "start")), weight=str(annotation.get("weight", "normal")),
                     source_ids=annotation.get("source_ids"), extra={"data-role": role})

    legend = collections["legend"]
    legend_colors = {relation: str(next(edge for edge in collections["edges"] if edge["relation"] == relation).get("color", "#333333")) for relation in {edge["relation"] for edge in collections["edges"]}}
    if legend:
        x = number(spec.get("legend_x", 45), "legend_x")
        y = number(spec.get("legend_y", height - 42), "legend_y")
        for item in legend:
            relation = item["relation"]
            color = legend_colors[relation]
            marker_id = marker_definition(defs, f"legend-{item['id']}", relation, color, 2.2)
            attrs = {
                "id": f"legend-{item['id']}-line", "d": f"M {fmt(x)} {fmt(y)} L {fmt(x + 55)} {fmt(y)}",
                "fill": "none", "stroke": color, "stroke-width": "2.2", "data-legend-relation": relation
            }
            if relation == "transition":
                attrs["stroke-dasharray"] = "8 5"
            if marker_id:
                attrs["marker-end"] = f"url(#{marker_id})"
            ET.SubElement(legend_layer, svg_tag("path"), attrs)
            add_text(legend_layer, f"legend-{item['id']}-label", item["label"], x + 70, y + 7,
                     number(item.get("font_size", size * 0.85), "legend font_size"), family, anchor="start")
            x += max(170, 85 + len(item["label"]) * size * 0.55)
        if x > width:
            warnings.append("legend may extend outside canvas; set legend coordinates or reduce entries")

    ET.indent(root, space="  ")
    xml_bytes = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    emitted_ids = [element.get("id") for element in ET.fromstring(xml_bytes).iter() if element.get("id")]
    duplicates = sorted({item for item in emitted_ids if emitted_ids.count(item) > 1})
    if duplicates:
        raise ValueError(f"generated SVG contains duplicate IDs: {duplicates[:20]}")
    return xml_bytes, warnings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--manifest", required=True)
    args = parser.parse_args()
    try:
        spec_path = Path(args.spec).resolve()
        output = Path(args.output).resolve()
        manifest_path = Path(args.manifest).resolve()
        assert_distinct_paths((("specification", spec_path), ("output", output), ("manifest", manifest_path)))
        spec, spec_raw = load_json(spec_path)
        xml_bytes, warnings = build(spec)
        if sha256_bytes(spec_path.read_bytes()) != sha256_bytes(spec_raw):
            raise ValueError("specification changed during build; refusing success")
        output.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(xml_bytes)
        manifest = {
            "status": "complete",
            "specification": str(spec_path),
            "spec_sha256": sha256_bytes(spec_raw),
            "editable_source": str(output),
            "svg_sha256": sha256_bytes(xml_bytes),
            "runtime": {"python": platform.python_version()},
            "sources": spec.get("sources", []),
            "entities": [{"id": n["id"], "label": n["label"], "source_ids": n["source_ids"]} for n in spec.get("nodes", [])],
            "relations": [{"id": e["id"], "from": e["from"], "to": e["to"], "relation": e["relation"], "source_ids": e["source_ids"]} for e in spec.get("edges", [])],
            "groups": [{"id": g["id"], "contains": g.get("contains", []), "source_ids": g["source_ids"]} for g in spec.get("groups", [])],
            "warnings": warnings,
            "visual_check": "required; not performed by builder"
        }
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        for warning in warnings:
            print(f"warning: {warning}", file=sys.stderr)
        print(json.dumps({"status": "complete", "svg": str(output), "manifest": str(manifest_path), "warnings": len(warnings)}))
        return 0
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
