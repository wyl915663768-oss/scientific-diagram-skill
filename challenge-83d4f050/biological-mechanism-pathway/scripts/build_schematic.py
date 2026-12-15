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
RELATIONS = {
    "activation", "inhibition", "association", "binding", "transition", "transport", "causal",
    "phosphorylation", "ubiquitination", "acetylation", "methylation", "glycosylation",
    "cleavage", "modification", "recruitment"
}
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
ENTITY_TYPES = {
    "gene", "protein", "complex", "protein_family", "cell_type", "compartment",
    "small_molecule", "receptor", "transcript", "other"
}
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


def add_endpoint_marker(parent, edge_id, relation, tip, tangent, color, width):
    """Draw semantic endpoints explicitly so PNG/PDF backends cannot drop SVG markers."""
    if relation in NONDIRECTED:
        return None
    length = math.hypot(tangent[0], tangent[1])
    if length < 1e-9:
        raise ValueError(f"edge {edge_id} has an undefined endpoint tangent")
    ux, uy = tangent[0] / length, tangent[1] / length
    px, py = -uy, ux
    marker_id = f"marker-{edge_id}"
    if relation == "inhibition":
        half = 7
        start = (tip[0] + px * half, tip[1] + py * half)
        end = (tip[0] - px * half, tip[1] - py * half)
        path_data = f"M {fmt(start[0])} {fmt(start[1])} L {fmt(end[0])} {fmt(end[1])}"
        fill = "none"
    else:
        base = (tip[0] - ux * 13, tip[1] - uy * 13)
        left = (base[0] + px * 5.5, base[1] + py * 5.5)
        right = (base[0] - px * 5.5, base[1] - py * 5.5)
        if relation == "transport":
            path_data = f"M {fmt(left[0])} {fmt(left[1])} L {fmt(tip[0])} {fmt(tip[1])} L {fmt(right[0])} {fmt(right[1])}"
            fill = "none"
        else:
            path_data = f"M {fmt(left[0])} {fmt(left[1])} L {fmt(tip[0])} {fmt(tip[1])} L {fmt(right[0])} {fmt(right[1])} Z"
            fill = color
    ET.SubElement(parent, svg_tag("path"), {
        "id": marker_id, "d": path_data, "fill": fill, "stroke": color,
        "stroke-width": fmt(max(1.5, width)), "stroke-linejoin": "round", "stroke-linecap": "round",
        "data-endpoint-marker-for": edge_id, "data-marker-relation": relation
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


def encoding_style(encoding, value):
    """Resolve one declared data value to a deterministic visual style."""
    channel = encoding["channel"]
    if encoding["mode"] == "categorical":
        for item in encoding["items"]:
            if type(item["value"]) is type(value) and item["value"] == value:
                return item["color"] if channel in {"fill", "stroke"} else item["size"], item["label"]
        raise ValueError(f"encoding {encoding['id']} has no category for value {value!r}")
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"encoding {encoding['id']} requires a finite numeric value")
    stops = encoding["stops"]
    if value < stops[0]["value"] or value > stops[-1]["value"]:
        raise ValueError(f"encoding {encoding['id']} value {value} is outside its declared domain")
    for upper in stops[1:]:
        if value <= upper["value"]:
            lower = stops[stops.index(upper) - 1]
            fraction = 0 if upper["value"] == lower["value"] else (value - lower["value"]) / (upper["value"] - lower["value"])
            rgb = []
            for index in (1, 3, 5):
                start = int(lower["color"][index:index + 2], 16)
                end = int(upper["color"][index:index + 2], 16)
                rgb.append(round(start + fraction * (end - start)))
            return "#" + "".join(f"{channel_value:02X}" for channel_value in rgb), f"{value:g}"
    return stops[-1]["color"], f"{value:g}"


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
    collections = {"groups": [], "membranes": [], "nodes": [], "edges": [], "annotations": [], "legend": [], "encodings": []}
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

    encodings = {}
    for encoding in collections["encodings"]:
        encoding_id = encoding["id"]
        if not isinstance(encoding.get("label"), str) or not encoding["label"]:
            raise ValueError(f"encoding {encoding_id} needs a legend label")
        if not encoding.get("source_ids") or not set(encoding["source_ids"]) <= source_ids:
            raise ValueError(f"encoding {encoding_id} has missing or undeclared source_ids")
        channel = encoding.get("channel")
        if channel not in {"fill", "stroke", "stroke_width", "width", "height"}:
            raise ValueError(f"encoding {encoding_id} has unsupported channel {channel!r}")
        mode = encoding.get("mode", "categorical")
        encoding["mode"] = mode
        if mode == "categorical":
            items = encoding.get("items")
            if not isinstance(items, list) or not items:
                raise ValueError(f"categorical encoding {encoding_id} needs items")
            seen_values = []
            for item in items:
                if not isinstance(item, dict) or "value" not in item or not isinstance(item.get("label"), str) or not item["label"]:
                    raise ValueError(f"encoding {encoding_id} has an invalid category")
                if any(type(old) is type(item["value"]) and old == item["value"] for old in seen_values):
                    raise ValueError(f"encoding {encoding_id} repeats category {item['value']!r}")
                seen_values.append(item["value"])
                if channel in {"fill", "stroke"}:
                    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", str(item.get("color", ""))):
                        raise ValueError(f"encoding {encoding_id} category needs a six-digit color")
                else:
                    item["size"] = number(item.get("size"), f"encoding {encoding_id} category size")
                    if item["size"] <= 0:
                        raise ValueError(f"encoding {encoding_id} category size must be positive")
        elif mode == "linear" and channel == "fill":
            stops = encoding.get("stops")
            if not isinstance(stops, list) or len(stops) < 2:
                raise ValueError(f"linear fill encoding {encoding_id} needs at least two stops")
            previous = None
            for stop in stops:
                stop["value"] = number(stop.get("value"), f"encoding {encoding_id} stop")
                if previous is not None and stop["value"] <= previous:
                    raise ValueError(f"encoding {encoding_id} stops must be strictly increasing")
                previous = stop["value"]
                if not re.fullmatch(r"#[0-9A-Fa-f]{6}", str(stop.get("color", ""))):
                    raise ValueError(f"encoding {encoding_id} stop needs a six-digit color")
        else:
            raise ValueError(f"encoding {encoding_id} supports linear mode only for fill")
        encodings[encoding_id] = encoding

    membranes = {}
    for membrane in collections["membranes"]:
        for key in ("x", "y", "width", "height"):
            membrane[key] = number(membrane.get(key), f"membrane {membrane['id']}.{key}")
        if membrane["width"] <= 0 or membrane["height"] <= 0:
            raise ValueError(f"membrane {membrane['id']} dimensions must be positive")
        if membrane.get("orientation") not in {"horizontal", "vertical"}:
            raise ValueError(f"membrane {membrane['id']} needs horizontal or vertical orientation")
        if not isinstance(membrane.get("label"), str) or not membrane["label"]:
            raise ValueError(f"membrane {membrane['id']} needs a label")
        if not membrane.get("source_ids") or not set(membrane["source_ids"]) <= source_ids:
            raise ValueError(f"membrane {membrane['id']} has missing or undeclared source_ids")
        membranes[membrane["id"]] = membrane

    nodes = {}
    if not collections["nodes"]:
        raise ValueError("a scientific schematic requires at least one node")
    used_encodings = set()
    for node in collections["nodes"]:
        for key in ("x", "y", "width", "height"):
            node[key] = number(node.get(key), f"node {node['id']}.{key}")
        entity_type = node.get("entity_type")
        if entity_type is not None and entity_type not in ENTITY_TYPES:
            raise ValueError(f"node {node['id']} has unsupported entity_type {entity_type!r}")
        identifiers = node.get("identifiers", [])
        if not isinstance(identifiers, list) or any(not isinstance(item, str) or not item for item in identifiers):
            raise ValueError(f"node {node['id']} identifiers must be an array of nonempty strings")
        node_encodings = node.get("encodings", [])
        if not isinstance(node_encodings, list):
            raise ValueError(f"node {node['id']} encodings must be an array")
        seen_node_encodings = set()
        node["resolved_encodings"] = []
        for mapping in node_encodings:
            if not isinstance(mapping, dict) or mapping.get("id") not in encodings or "value" not in mapping:
                raise ValueError(f"node {node['id']} has an invalid or undeclared encoding")
            encoding_id = mapping["id"]
            if encoding_id in seen_node_encodings:
                raise ValueError(f"node {node['id']} repeats encoding {encoding_id}")
            seen_node_encodings.add(encoding_id)
            used_encodings.add(encoding_id)
            encoding = encodings[encoding_id]
            style, category_label = encoding_style(encoding, mapping["value"])
            channel = encoding["channel"]
            if channel in node and channel in {"fill", "stroke", "stroke_width"} and str(node[channel]) != str(style):
                raise ValueError(f"node {node['id']} explicit {channel} conflicts with encoding {encoding_id}")
            node[channel] = style
            node["resolved_encodings"].append({"id": encoding_id, "value": mapping["value"], "style": style, "label": category_label})
        if node["width"] <= 0 or node["height"] <= 0:
            raise ValueError(f"node {node['id']} dimensions must be positive")
        membrane_id = node.get("membrane_id")
        if membrane_id is not None:
            if membrane_id not in membranes:
                raise ValueError(f"node {node['id']} refers to unknown membrane {membrane_id}")
            if not node.get("transmembrane"):
                raise ValueError(f"node {node['id']} with membrane_id must declare transmembrane: true")
            membrane = membranes[membrane_id]
            node_cx = node["x"] + node["width"] / 2
            node_cy = node["y"] + node["height"] / 2
            if membrane["orientation"] == "horizontal":
                crosses = node["y"] < membrane["y"] and node["y"] + node["height"] > membrane["y"] + membrane["height"]
                centered = math.isclose(node_cy, membrane["y"] + membrane["height"] / 2, abs_tol=0.01)
                along_membrane = membrane["x"] <= node_cx <= membrane["x"] + membrane["width"]
            else:
                crosses = node["x"] < membrane["x"] and node["x"] + node["width"] > membrane["x"] + membrane["width"]
                centered = math.isclose(node_cx, membrane["x"] + membrane["width"] / 2, abs_tol=0.01)
                along_membrane = membrane["y"] <= node_cy <= membrane["y"] + membrane["height"]
            if not crosses or not centered or not along_membrane:
                raise ValueError(
                    f"transmembrane node {node['id']} must cross and be centered on the midline of membrane {membrane_id}, "
                    "and lie within its longitudinal span"
                )
        elif node.get("transmembrane"):
            raise ValueError(f"transmembrane node {node['id']} needs membrane_id")
        node["shape"] = node.get("shape", "rounded_rect")
        if node["shape"] not in SHAPES:
            raise ValueError(f"node {node['id']} has unsupported shape {node['shape']}")
        if not isinstance(node.get("label"), str) or not node["label"]:
            raise ValueError(f"node {node['id']} needs a nonempty label")
        if not node.get("source_ids") or not set(node["source_ids"]) <= source_ids:
            raise ValueError(f"node {node['id']} has missing or undeclared source_ids")
        nodes[node["id"]] = node
    if used_encodings != set(encodings):
        raise ValueError("every declared encoding must be used by at least one node; remove unused legends")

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

    def require_box_inside(item, kind):
        if (item["x"] < 0 or item["y"] < 0 or item["x"] + item["width"] > width
                or item["y"] + item["height"] > height):
            raise ValueError(f"{kind} {item['id']} extends outside the declared canvas")

    for kind in ("groups", "membranes", "nodes"):
        for item in collections[kind]:
            require_box_inside(item, kind[:-1])
    for annotation in collections["annotations"]:
        if not (0 <= float(annotation["x"]) <= width and 0 <= float(annotation["y"]) <= height):
            raise ValueError(f"annotation {annotation['id']} anchor lies outside the declared canvas")
    node_list = list(nodes.values())
    for index, first in enumerate(node_list):
        for second in node_list[index + 1:]:
            overlap_x = min(first["x"] + first["width"], second["x"] + second["width"]) - max(first["x"], second["x"])
            overlap_y = min(first["y"] + first["height"], second["y"] + second["height"]) - max(first["y"], second["y"])
            if overlap_x > 0.01 and overlap_y > 0.01:
                raise ValueError(f"nodes {first['id']} and {second['id']} overlap; revise the explicit layout")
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
    background = add_layer(root, "background", "Background")
    ET.SubElement(background, svg_tag("rect"), {
        "id": "canvas-background", "x": "0", "y": "0", "width": fmt(width), "height": fmt(height),
        "fill": str(canvas.get("background", "#ffffff"))
    })
    group_layer = add_layer(root, "groups", "Compartments, complexes and hierarchy")
    membrane_layer = add_layer(root, "membranes", "Biological membranes")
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
                raise ValueError(f"node {node_id} geometry extends outside declared group {group['id']}")

    for membrane in collections["membranes"]:
        item = ET.SubElement(membrane_layer, svg_tag("g"), {
            "id": f"membrane-{membrane['id']}", "data-membrane-id": membrane["id"],
            "data-orientation": membrane["orientation"], "data-source-ids": " ".join(membrane["source_ids"])
        })
        ET.SubElement(item, svg_tag("rect"), {
            "id": f"membrane-{membrane['id']}-band", "x": fmt(membrane["x"]), "y": fmt(membrane["y"]),
            "width": fmt(membrane["width"]), "height": fmt(membrane["height"]),
            "fill": str(membrane.get("fill", "#F2E6C9")), "fill-opacity": str(membrane.get("fill_opacity", "0.7")),
            "stroke": str(membrane.get("stroke", "#8C6D3F")), "stroke-width": fmt(number(membrane.get("stroke_width", 1.2), "membrane stroke_width"))
        })
        if membrane["orientation"] == "horizontal":
            line_y = membrane["y"] + membrane["height"] / 2
            line_data = f"M {fmt(membrane['x'])} {fmt(line_y)} L {fmt(membrane['x'] + membrane['width'])} {fmt(line_y)}"
            label_x, label_y, anchor = membrane["x"] + 8, membrane["y"] - 8, "start"
        else:
            line_x = membrane["x"] + membrane["width"] / 2
            line_data = f"M {fmt(line_x)} {fmt(membrane['y'])} L {fmt(line_x)} {fmt(membrane['y'] + membrane['height'])}"
            label_x, label_y, anchor = membrane["x"] + membrane["width"] + 8, membrane["y"] + 18, "start"
        ET.SubElement(item, svg_tag("path"), {
            "id": f"membrane-{membrane['id']}-midline", "d": line_data, "fill": "none",
            "stroke": str(membrane.get("stroke", "#8C6D3F")), "stroke-width": "1", "stroke-dasharray": "5 4"
        })
        add_text(item, f"membrane-{membrane['id']}-label", membrane["label"], label_x, label_y,
                 number(membrane.get("font_size", size * 0.85), "membrane font_size"), family,
                 anchor=anchor, weight="bold", source_ids=membrane["source_ids"])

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
            marker_tip = boundary_point(target, control)
            tangent = (marker_tip[0] - control[0], marker_tip[1] - control[1])
            # The shaft meets the inhibition bar at its midpoint.  Shortening
            # the shaft would create a false visual disconnect.
            end = marker_tip
            path_data = f"M {fmt(start[0])} {fmt(start[1])} Q {fmt(control[0])} {fmt(control[1])} {fmt(end[0])} {fmt(end[1])}"
            label_x = 0.25 * start[0] + 0.5 * control[0] + 0.25 * end[0]
            label_y = 0.25 * start[1] + 0.5 * control[1] + 0.25 * end[1]
        else:
            start = boundary_point(source, target_center)
            marker_tip = boundary_point(target, source_center)
            tangent = (marker_tip[0] - start[0], marker_tip[1] - start[1])
            end = marker_tip
            path_data = f"M {fmt(start[0])} {fmt(start[1])} L {fmt(end[0])} {fmt(end[1])}"
            label_x = (start[0] + end[0]) / 2
            label_y = (start[1] + end[1]) / 2

        geometry_points = [start, marker_tip] + ([control] if curve else [])
        for point in geometry_points:
            if not (0 <= point[0] <= width and 0 <= point[1] <= height):
                raise ValueError(f"edge {edge['id']} path/control geometry extends outside the canvas")
        for sample_index in range(41):
            t = sample_index / 40
            if curve:
                point = (
                    (1 - t) ** 2 * start[0] + 2 * (1 - t) * t * control[0] + t ** 2 * end[0],
                    (1 - t) ** 2 * start[1] + 2 * (1 - t) * t * control[1] + t ** 2 * end[1],
                )
            else:
                point = (start[0] + t * (end[0] - start[0]), start[1] + t * (end[1] - start[1]))
            for other_id, other in nodes.items():
                if other_id in {edge["from"], edge["to"]}:
                    continue
                if (other["x"] + 1 < point[0] < other["x"] + other["width"] - 1
                        and other["y"] + 1 < point[1] < other["y"] + other["height"] - 1):
                    raise ValueError(f"edge {edge['id']} crosses unrelated node {other_id}; reroute it explicitly")
        color = str(edge.get("color", "#333333"))
        relation = edge["relation"]
        attrs = {
            "id": f"edge-{edge['id']}", "d": path_data, "fill": "none",
            "stroke": color, "stroke-width": fmt(edge["stroke_width"]),
            "stroke-linecap": "round", "data-relation": relation,
            "data-relation-id": edge["id"],
            "data-from": edge["from"], "data-to": edge["to"],
            "data-source-ids": " ".join(edge["source_ids"]),
            "aria-label": f"{source['label']} {relation} {target['label']}"
        }
        if relation in DASH_PATTERNS:
            attrs["stroke-dasharray"] = DASH_PATTERNS[relation]
        ET.SubElement(edge_layer, svg_tag("path"), attrs)
        marker_id = add_endpoint_marker(edge_layer, edge["id"], relation, marker_tip, tangent, color, edge["stroke_width"])
        if marker_id:
            marker_element = next(item for item in edge_layer if item.get("id") == marker_id)
            coordinates = [float(value) for value in re.findall(r"-?\d+(?:\.\d+)?", marker_element.get("d", ""))]
            for x_coord, y_coord in zip(coordinates[0::2], coordinates[1::2]):
                if not (0 <= x_coord <= width and 0 <= y_coord <= height):
                    raise ValueError(f"edge {edge['id']} endpoint marker extends outside the canvas")
        label_text = edge.get("label") or MODIFICATION_LABELS.get(relation)
        if label_text:
            offset = number(edge.get("label_offset", -12), f"edge {edge['id']}.label_offset")
            add_text(edge_layer, f"edge-{edge['id']}-label", label_text, label_x, label_y + offset,
                     number(edge.get("font_size", size * 0.8), "edge font_size"), family,
                     source_ids=edge["source_ids"], extra={"data-edge-label-for": edge["id"], "data-relation-label": relation})

    for node in collections["nodes"]:
        item = ET.SubElement(node_layer, svg_tag("g"), {
            "id": f"node-{node['id']}", "data-entity-id": node["id"],
            "data-source-ids": " ".join(node["source_ids"])
        })
        if node.get("entity_type"):
            item.set("data-entity-type", node["entity_type"])
        if node.get("identifiers"):
            # JSON preserves aliases containing whitespace or Unicode without
            # changing their identity during independent audit.
            item.set("data-identifiers", json.dumps(node["identifiers"], ensure_ascii=False, separators=(",", ":")))
        if node.get("membrane_id"):
            item.set("data-membrane-id", node["membrane_id"])
            item.set("data-transmembrane", "true")
        if node.get("resolved_encodings"):
            item.set("data-encodings", json.dumps(node["resolved_encodings"], ensure_ascii=False, separators=(",", ":")))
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
                 font_size, family, color=str(node.get("text_color", "#222222")), source_ids=node["source_ids"],
                 extra={"font-style": str(node.get("font_style", "normal"))})
        approximate_width = max(len(line) for line in node["label"].split("\n")) * font_size * 0.58
        if approximate_width > node["width"] - 16:
            warnings.append(f"node {node['id']} label may overflow; inspect rendered preview")
        # Canvas bounds and node overlap are rejected during validation; the
        # remaining label warning is approximate and requires rendered review.

    for annotation in collections["annotations"]:
        role = annotation.get("role", "scientific")
        add_text(annotation_layer, f"note-{annotation['id']}", annotation["text"],
                 float(annotation["x"]), float(annotation["y"]),
                 number(annotation.get("font_size", size), f"annotation {annotation['id']}.font_size"),
                 family, color=str(annotation.get("color", "#222222")),
                 anchor=str(annotation.get("anchor", "start")), weight=str(annotation.get("weight", "normal")),
                 source_ids=annotation.get("source_ids"), extra={"data-role": role})

    legend = collections["legend"]
    legend_colors = {relation: str(next(edge for edge in collections["edges"] if edge["relation"] == relation).get("color", "#333333")) for relation in {edge["relation"] for edge in collections["edges"]}}
    if legend:
        x = number(spec.get("legend_x", 45), "legend_x")
        y = number(spec.get("legend_y", height - 42), "legend_y")
        if x < 0 or y < 0 or y > height:
            raise ValueError("relation legend origin lies outside the canvas")
        for item in legend:
            relation = item["relation"]
            color = legend_colors[relation]
            attrs = {
                "id": f"legend-{item['id']}-line", "d": f"M {fmt(x)} {fmt(y)} L {fmt(x + 55)} {fmt(y)}",
                "fill": "none", "stroke": color, "stroke-width": "2.2", "data-legend-relation": relation
            }
            if relation in DASH_PATTERNS:
                attrs["stroke-dasharray"] = DASH_PATTERNS[relation]
            ET.SubElement(legend_layer, svg_tag("path"), attrs)
            add_endpoint_marker(legend_layer, f"legend-{item['id']}", relation, (x + 55, y), (1, 0), color, 2.2)
            add_text(legend_layer, f"legend-{item['id']}-label", item["label"], x + 70, y + 7,
                     number(item.get("font_size", size * 0.85), "legend font_size"), family, anchor="start")
            x += max(170, 85 + len(item["label"]) * size * 0.55)
        if x > width:
            raise ValueError("relation legend exceeds the canvas; set coordinates, wrap entries, or enlarge the canvas")

    if collections["encodings"]:
        encoding_y = number(spec.get("encoding_legend_y", height - 42 - (52 if legend else 0)), "encoding_legend_y")
        for encoding in collections["encodings"]:
            encoding_x = number(spec.get("encoding_legend_x", 45), "encoding_legend_x")
            add_text(legend_layer, f"encoding-{encoding['id']}-label", encoding["label"], encoding_x, encoding_y + 7,
                     number(encoding.get("font_size", size * 0.85), "encoding font_size"), family,
                     anchor="start", weight="bold", source_ids=encoding["source_ids"])
            encoding_x += max(130, len(encoding["label"]) * size * 0.6 + 20)
            entries = encoding.get("items", []) if encoding["mode"] == "categorical" else [
                {"value": stop["value"], "label": f"{stop['value']:g}", "color": stop["color"]}
                for stop in encoding["stops"]
            ]
            for entry_index, entry in enumerate(entries):
                style, _ = encoding_style(encoding, entry["value"])
                swatch_id = f"encoding-{encoding['id']}-item-{entry_index}"
                swatch_width = 30
                swatch_height = 18
                if encoding["channel"] == "width":
                    swatch_width = float(style)
                if encoding["channel"] == "height":
                    swatch_height = float(style)
                if encoding_y - swatch_height / 2 < 0 or encoding_y + swatch_height / 2 > height:
                    raise ValueError(f"encoding legend {encoding['id']} swatch extends outside the canvas vertically")
                attrs = {
                    "id": swatch_id, "x": fmt(encoding_x), "y": fmt(encoding_y - swatch_height / 2),
                    "width": fmt(swatch_width), "height": fmt(swatch_height),
                    "fill": style if encoding["channel"] == "fill" else "#FFFFFF",
                    "stroke": style if encoding["channel"] == "stroke" else "#555555",
                    "stroke-width": fmt(style if encoding["channel"] == "stroke_width" else 1.2),
                    "data-encoding-id": encoding["id"], "data-encoding-channel": encoding["channel"],
                    "data-encoding-value": str(entry["value"]), "data-encoding-style": str(style),
                    "data-source-ids": " ".join(encoding["source_ids"])
                }
                ET.SubElement(legend_layer, svg_tag("rect"), attrs)
                add_text(legend_layer, f"{swatch_id}-label", entry["label"], encoding_x + swatch_width + 7, encoding_y + 6,
                         number(encoding.get("font_size", size * 0.75), "encoding item font_size"), family, anchor="start")
                encoding_x += swatch_width + max(62, len(entry["label"]) * size * 0.5 + 24)
            if encoding_x > width:
                raise ValueError(f"encoding legend {encoding['id']} exceeds the canvas; revise its layout")
            encoding_y += 48
        if encoding_y - 48 > height:
            raise ValueError("encoding legend extends below the canvas")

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
            "entities": [{"id": n["id"], "label": n["label"], "entity_type": n.get("entity_type"),
                          "identifiers": n.get("identifiers", []), "membrane_id": n.get("membrane_id"),
                          "encodings": n.get("resolved_encodings", []), "source_ids": n["source_ids"]} for n in spec.get("nodes", [])],
            "relations": [{"id": e["id"], "from": e["from"], "to": e["to"], "relation": e["relation"], "source_ids": e["source_ids"]} for e in spec.get("edges", [])],
            "groups": [{"id": g["id"], "contains": g.get("contains", []), "source_ids": g["source_ids"]} for g in spec.get("groups", [])],
            "membranes": [{"id": m["id"], "orientation": m["orientation"], "source_ids": m["source_ids"]} for m in spec.get("membranes", [])],
            "encodings": spec.get("encodings", []),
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
