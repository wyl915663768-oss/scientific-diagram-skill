#!/usr/bin/env python3
"""Build an editable, source-mapped apparatus or technical-route SVG from explicit JSON."""

import argparse
import hashlib
import json
import math
import os
import platform
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

SVG = "http://www.w3.org/2000/svg"
INKSCAPE = "http://www.inkscape.org/namespaces/inkscape"
ID_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.-]*$")
SIDES = {"left", "right", "top", "bottom"}
NODE_SHAPES = {
    "equipment": "rounded_rect", "step": "rect", "decision": "diamond",
    "terminal": "pill", "input": "pill", "output": "pill",
    "milestone": "rounded_rect", "note": "rect"
}
APPARATUS_SYMBOLS = {"reservoir", "pump", "reactor", "collector", "valve", "sensor", "heater", "filter"}
EDGE_STYLES = {
    "material": {"color": "#0072B2", "dash": "", "marker": "filled", "label": "Material flow"},
    "energy": {"color": "#D55E00", "dash": "", "marker": "filled", "label": "Energy flow"},
    "signal": {"color": "#7A5195", "dash": "7 4", "marker": "filled", "label": "Signal / information"},
    "assembly": {"color": "#3F4A56", "dash": "", "marker": "none", "label": "Physical assembly"},
    "dependency": {"color": "#666666", "dash": "5 4", "marker": "open", "label": "Sequence / dependency"},
    "waste": {"color": "#8C564B", "dash": "2 3", "marker": "filled", "label": "Waste outlet"},
    "recycle": {"color": "#008B8B", "dash": "10 4 2 4", "marker": "filled", "label": "Recycle / return"}
}
ET.register_namespace("", SVG)
ET.register_namespace("inkscape", INKSCAPE)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def assert_distinct_paths(named_paths):
    resolved = [(name, Path(path).resolve()) for name, path in named_paths]
    for index, (first_name, first_path) in enumerate(resolved):
        for second_name, second_path in resolved[index + 1:]:
            if first_path == second_path:
                raise ValueError(f"{first_name} and {second_name} must be distinct paths")
            if first_path.exists() and second_path.exists() and os.path.samefile(first_path, second_path):
                raise ValueError(f"{first_name} and {second_name} refer to the same file")


def fmt(value):
    return str(int(round(value))) if abs(value - round(value)) < 1e-9 else f"{value:.3f}".rstrip("0").rstrip(".")


def number(value, label, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{label} must be a finite number")
    result = float(value)
    if positive and result <= 0:
        raise ValueError(f"{label} must be positive")
    return result


def clean_id(value, label):
    if not isinstance(value, str) or not ID_RE.fullmatch(value):
        raise ValueError(f"{label} has invalid ID {value!r}")
    return value


def tag(name):
    return f"{{{SVG}}}{name}"


def add_layer(root, layer_id, label):
    return ET.SubElement(root, tag("g"), {
        "id": f"layer-{layer_id}", f"{{{INKSCAPE}}}groupmode": "layer",
        f"{{{INKSCAPE}}}label": label
    })


def add_text(parent, element_id, text, x, y, size, family, anchor="middle", weight="normal",
             color="#182230", source_ids=None, extra=None):
    attrs = {
        "id": element_id, "x": fmt(x), "y": fmt(y), "font-family": family,
        "font-size": fmt(size), "font-weight": str(weight), "fill": color,
        "text-anchor": anchor
    }
    if source_ids:
        attrs["data-source-ids"] = " ".join(source_ids)
    if extra:
        attrs.update(extra)
    item = ET.SubElement(parent, tag("text"), attrs)
    lines = str(text).split("\n")
    if len(lines) == 1:
        item.text = lines[0]
    else:
        line_height = size * 1.18
        item.set("y", fmt(y - (len(lines) - 1) * line_height / 2))
        for index, line in enumerate(lines):
            tspan = ET.SubElement(item, tag("tspan"), {
                "x": fmt(x), "dy": "0" if index == 0 else fmt(line_height)
            })
            tspan.text = line
    return item


def draw_apparatus_symbol(parent, node):
    """Draw a small editable apparatus glyph inside an existing equipment node."""
    symbol = node["symbol"]
    x, y, w, h = (node[key] for key in ("x", "y", "width", "height"))
    ix, iy, iw, ih = x + 13, y + 12, w - 26, h - 52
    group = ET.SubElement(parent, tag("g"), {
        "id": f"node-{node['id']}-symbol", "data-symbol": symbol,
        "data-source-ids": " ".join(node["source_ids"])
    })

    def part(name, element_id, **attrs):
        base = {"id": f"node-{node['id']}-symbol-{element_id}", "fill": "none",
                "stroke": "#40556B", "stroke-width": "1.8", "stroke-linecap": "round", "stroke-linejoin": "round"}
        base.update(attrs)
        return ET.SubElement(group, tag(name), base)

    cx, cy = ix + iw / 2, iy + ih / 2
    if symbol == "reservoir":
        part("path", "vessel", d=f"M {fmt(ix+iw*.2)} {fmt(iy+5)} L {fmt(ix+iw*.2)} {fmt(iy+ih-12)} Q {fmt(ix+iw*.2)} {fmt(iy+ih)} {fmt(cx)} {fmt(iy+ih)} Q {fmt(ix+iw*.8)} {fmt(iy+ih)} {fmt(ix+iw*.8)} {fmt(iy+ih-12)} L {fmt(ix+iw*.8)} {fmt(iy+5)}")
        part("ellipse", "rim", cx=fmt(cx), cy=fmt(iy+5), rx=fmt(iw*.3), ry="5", fill="#F2F6FA")
        part("path", "liquid", d=f"M {fmt(ix+iw*.24)} {fmt(cy)} Q {fmt(cx)} {fmt(cy-5)} {fmt(ix+iw*.76)} {fmt(cy)}", stroke="#0072B2")
    elif symbol == "pump":
        radius = min(iw, ih) * .34
        part("circle", "casing", cx=fmt(cx), cy=fmt(cy), r=fmt(radius), fill="#F2F6FA")
        part("path", "impeller", d=f"M {fmt(cx-radius*.45)} {fmt(cy-radius*.55)} L {fmt(cx+radius*.55)} {fmt(cy)} L {fmt(cx-radius*.45)} {fmt(cy+radius*.55)} Z", fill="#D9EAF4")
        part("path", "base", d=f"M {fmt(cx-radius*.7)} {fmt(cy+radius+7)} L {fmt(cx+radius*.7)} {fmt(cy+radius+7)}")
    elif symbol == "reactor":
        part("path", "vessel", d=f"M {fmt(ix+iw*.22)} {fmt(iy+9)} L {fmt(ix+iw*.22)} {fmt(iy+ih-15)} Q {fmt(ix+iw*.22)} {fmt(iy+ih)} {fmt(cx)} {fmt(iy+ih)} Q {fmt(ix+iw*.78)} {fmt(iy+ih)} {fmt(ix+iw*.78)} {fmt(iy+ih-15)} L {fmt(ix+iw*.78)} {fmt(iy+9)} Z", fill="#F2F6FA")
        part("path", "agitator", d=f"M {fmt(cx)} {fmt(iy)} L {fmt(cx)} {fmt(iy+ih*.68)} M {fmt(cx-iw*.14)} {fmt(iy+ih*.55)} L {fmt(cx+iw*.14)} {fmt(iy+ih*.72)} M {fmt(cx+iw*.14)} {fmt(iy+ih*.55)} L {fmt(cx-iw*.14)} {fmt(iy+ih*.72)}")
        part("path", "lid", d=f"M {fmt(ix+iw*.18)} {fmt(iy+9)} L {fmt(ix+iw*.82)} {fmt(iy+9)}")
    elif symbol == "collector":
        part("path", "neck", d=f"M {fmt(cx-iw*.1)} {fmt(iy)} L {fmt(cx-iw*.1)} {fmt(iy+ih*.25)} L {fmt(cx-iw*.28)} {fmt(iy+ih*.48)}")
        part("path", "body", d=f"M {fmt(cx+iw*.1)} {fmt(iy)} L {fmt(cx+iw*.1)} {fmt(iy+ih*.25)} L {fmt(cx+iw*.28)} {fmt(iy+ih*.48)} L {fmt(cx+iw*.28)} {fmt(iy+ih-8)} Q {fmt(cx+iw*.28)} {fmt(iy+ih)} {fmt(cx)} {fmt(iy+ih)} Q {fmt(cx-iw*.28)} {fmt(iy+ih)} {fmt(cx-iw*.28)} {fmt(iy+ih-8)} L {fmt(cx-iw*.28)} {fmt(iy+ih*.48)}", fill="#F2F6FA")
        part("path", "liquid", d=f"M {fmt(cx-iw*.25)} {fmt(iy+ih*.7)} L {fmt(cx+iw*.25)} {fmt(iy+ih*.7)}", stroke="#0072B2")
    elif symbol == "valve":
        part("path", "left-seat", d=f"M {fmt(ix+iw*.12)} {fmt(cy-ih*.25)} L {fmt(ix+iw*.12)} {fmt(cy+ih*.25)} L {fmt(cx)} {fmt(cy)} Z", fill="#F2F6FA")
        part("path", "right-seat", d=f"M {fmt(ix+iw*.88)} {fmt(cy-ih*.25)} L {fmt(ix+iw*.88)} {fmt(cy+ih*.25)} L {fmt(cx)} {fmt(cy)} Z", fill="#F2F6FA")
        part("path", "stem", d=f"M {fmt(cx)} {fmt(cy)} L {fmt(cx)} {fmt(iy+ih*.12)} M {fmt(cx-iw*.12)} {fmt(iy+ih*.12)} L {fmt(cx+iw*.12)} {fmt(iy+ih*.12)}")
    elif symbol == "sensor":
        radius = min(iw, ih) * .32
        part("circle", "gauge", cx=fmt(cx), cy=fmt(cy), r=fmt(radius), fill="#F2F6FA")
        part("path", "needle", d=f"M {fmt(cx)} {fmt(cy)} L {fmt(cx+radius*.45)} {fmt(cy-radius*.55)}")
        part("path", "scale", d=f"M {fmt(cx-radius*.65)} {fmt(cy-radius*.35)} L {fmt(cx-radius*.45)} {fmt(cy-radius*.15)} M {fmt(cx+radius*.65)} {fmt(cy-radius*.35)} L {fmt(cx+radius*.45)} {fmt(cy-radius*.15)}")
        part("path", "signal", d=f"M {fmt(cx)} {fmt(iy)} L {fmt(cx)} {fmt(cy-radius)}", stroke="#7A5195")
    elif symbol == "heater":
        part("rect", "housing", x=fmt(ix+iw*.15), y=fmt(iy+ih*.12), width=fmt(iw*.7), height=fmt(ih*.76), rx="6", fill="#F2F6FA")
        points = []
        for index in range(7):
            points.append((ix+iw*(.25+.5*index/6), cy + (ih*.16 if index % 2 else -ih*.16)))
        part("path", "coil", d="M " + " L ".join(f"{fmt(px)} {fmt(py)}" for px, py in points), stroke="#D55E00")
        for index, offset in enumerate((-.18, 0, .18)):
            part("path", f"heat-{index}", d=f"M {fmt(cx+iw*offset)} {fmt(iy+ih*.28)} Q {fmt(cx+iw*(offset+.05))} {fmt(iy+ih*.18)} {fmt(cx+iw*offset)} {fmt(iy+ih*.08)}", stroke="#D55E00")
    elif symbol == "filter":
        part("rect", "housing", x=fmt(ix+iw*.2), y=fmt(iy+ih*.1), width=fmt(iw*.6), height=fmt(ih*.8), rx="8", fill="#F2F6FA")
        for index in range(4):
            offset = (index - 1.5) * iw * .12
            part("path", f"mesh-{index}", d=f"M {fmt(cx+offset-iw*.12)} {fmt(iy+ih*.75)} L {fmt(cx+offset+iw*.12)} {fmt(iy+ih*.25)}")
    return group


def char_weight(char):
    return 1.75 if ord(char) > 0x2E7F else 1.0


def wrap_label(text, max_units):
    lines = []
    for paragraph in str(text).split("\n"):
        if not paragraph:
            lines.append("")
            continue
        line, units = "", 0.0
        for char in paragraph:
            weight = char_weight(char)
            if line and units + weight > max_units:
                lines.append(line)
                line, units = "", 0.0
            line += char
            units += weight
        lines.append(line)
    return lines or [""]


def source_list(item, label, source_ids):
    values = item.get("source_ids")
    if (not isinstance(values, list) or not values or
            any(not isinstance(value, str) or value not in source_ids for value in values)):
        raise ValueError(f"{label} needs declared source_ids")
    return values


def geometry(item, label, keys=("x", "y", "width", "height")):
    for key in keys:
        item[key] = number(item.get(key), f"{label}.{key}", positive=key in {"width", "height"})


def side_point(node, side, offset=0.5):
    x, y, w, h = (node[key] for key in ("x", "y", "width", "height"))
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
        if side in {"top", "bottom"} and not x + radius <= px <= x + w - radius:
            raise ValueError(f"node {node['id']} {side} port lies on a rounded corner; choose an offset on the straight segment")
        if side in {"left", "right"} and not y + radius <= py <= y + h - radius:
            raise ValueError(f"node {node['id']} {side} port lies on a rounded corner; choose an offset on the straight segment")
    return px, py


def center(node):
    return node["x"] + node["width"] / 2, node["y"] + node["height"] / 2


def segment_enters_node(start, end, node):
    """Return True when a segment has positive-length overlap with a node interior."""
    if NODE_SHAPES[node["kind"]] == "diamond":
        cx, cy = center(node)
        rx, ry = node["width"] / 2, node["height"] / 2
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
    padding = max(0.01, min(1.0, node["width"] / 4, node["height"] / 4))
    xmin, xmax = node["x"] + padding, node["x"] + node["width"] - padding
    ymin, ymax = node["y"] + padding, node["y"] + node["height"] - padding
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


def auto_side(node, toward):
    cx, cy = center(node)
    dx, dy = toward[0] - cx, toward[1] - cy
    if abs(dx) >= abs(dy):
        return "right" if dx >= 0 else "left"
    return "bottom" if dy >= 0 else "top"


def resolve_port(node, value, toward):
    ports = node.get("ports", [])
    if value in {None, "auto"}:
        waypoint_toward = toward if toward != center(node) else (node["x"] + node["width"] + 1, center(node)[1])
        return side_point(node, auto_side(node, waypoint_toward)), None, auto_side(node, waypoint_toward)
    if value in SIDES:
        return side_point(node, value), None, value
    for port in ports:
        if port["id"] == value:
            return side_point(node, port["side"], port.get("offset", 0.5)), f"{node['id']}.{port['id']}", port["side"]
    raise ValueError(f"node {node['id']} has no port or side {value!r}")


def validate(spec):
    if not isinstance(spec, dict):
        raise ValueError("specification root must be an object")
    canvas = spec.get("canvas", {})
    geometry(canvas, "canvas", keys=("width", "height"))
    if canvas["width"] < 400 or canvas["height"] < 300:
        raise ValueError("canvas must be at least 400 x 300")
    sources = spec.get("sources")
    if not isinstance(sources, list) or not sources:
        raise ValueError("at least one source is required")
    source_ids = set()
    for source in sources:
        sid = clean_id(source.get("id"), "source")
        if sid in source_ids:
            raise ValueError(f"duplicate source ID {sid}")
        if not isinstance(source.get("path"), str) or not source["path"]:
            raise ValueError(f"source {sid} needs an actual path")
        if not isinstance(source.get("locator"), str) or not source["locator"]:
            raise ValueError(f"source {sid} needs a precise locator")
        source_ids.add(sid)

    collections = {}
    all_ids = set()
    for name in ("lanes", "nodes", "edges", "annotations", "legend"):
        values = spec.get(name, [])
        if not isinstance(values, list):
            raise ValueError(f"{name} must be an array")
        for item in values:
            if not isinstance(item, dict):
                raise ValueError(f"each {name} item must be an object")
            item_id = clean_id(item.get("id"), name)
            if item_id in all_ids:
                raise ValueError(f"duplicate element ID {item_id}")
            all_ids.add(item_id)
        collections[name] = values

    lanes = {}
    for lane in collections["lanes"]:
        geometry(lane, f"lane {lane['id']}")
        source_list(lane, f"lane {lane['id']}", source_ids)
        if not isinstance(lane.get("label"), str) or not lane["label"]:
            raise ValueError(f"lane {lane['id']} needs a label")
        if (lane["x"] < 0 or lane["y"] < 0 or lane["x"] + lane["width"] > canvas["width"] or
                lane["y"] + lane["height"] > canvas["height"]):
            raise ValueError(f"lane {lane['id']} extends outside canvas")
        lanes[lane["id"]] = lane

    nodes = {}
    step_numbers = {}
    for node in collections["nodes"]:
        geometry(node, f"node {node['id']}")
        kind = node.get("kind", "equipment")
        if kind not in NODE_SHAPES:
            raise ValueError(f"node {node['id']} has unsupported kind {kind!r}")
        node["kind"] = kind
        symbol = node.get("symbol")
        if symbol is not None:
            if kind != "equipment":
                raise ValueError(f"node {node['id']} apparatus symbols require kind equipment")
            if symbol not in APPARATUS_SYMBOLS:
                raise ValueError(f"node {node['id']} has unsupported apparatus symbol {symbol!r}")
        if not isinstance(node.get("label"), str) or not node["label"]:
            raise ValueError(f"node {node['id']} needs a nonempty label")
        source_list(node, f"node {node['id']}", source_ids)
        if (node["x"] < 0 or node["y"] < 0 or node["x"] + node["width"] > canvas["width"] or
                node["y"] + node["height"] > canvas["height"]):
            raise ValueError(f"node {node['id']} extends outside canvas")
        lane_id = node.get("lane")
        if lane_id is not None and lane_id not in lanes:
            raise ValueError(f"node {node['id']} refers to unknown lane {lane_id}")
        step_number = node.get("step_number")
        if step_number is not None:
            if isinstance(step_number, bool) or not isinstance(step_number, (int, str)) or not str(step_number).strip():
                raise ValueError(f"node {node['id']} has invalid step_number")
            step_key = str(step_number)
            if step_key in step_numbers:
                raise ValueError(f"duplicate step number {step_key} on {step_numbers[step_key]} and {node['id']}")
            step_numbers[step_key] = node["id"]
        ports = node.get("ports", [])
        if not isinstance(ports, list):
            raise ValueError(f"node {node['id']} ports must be an array")
        port_ids = set()
        for port in ports:
            port_id = clean_id(port.get("id"), f"node {node['id']} port")
            if port_id in port_ids:
                raise ValueError(f"duplicate port {port_id} on node {node['id']}")
            port_ids.add(port_id)
            if port.get("side") not in SIDES:
                raise ValueError(f"port {node['id']}.{port_id} needs a valid side")
            port["offset"] = number(port.get("offset", 0.5), f"port {node['id']}.{port_id}.offset")
            if not 0.05 <= port["offset"] <= 0.95:
                raise ValueError(f"port {node['id']}.{port_id} offset must be in [0.05, 0.95]")
            source_list(port, f"port {node['id']}.{port_id}", source_ids)
        nodes[node["id"]] = node
    if not nodes:
        raise ValueError("at least one node is required")

    used_kinds = []
    kind_colors = {}
    for edge in collections["edges"]:
        if edge.get("from") not in nodes or edge.get("to") not in nodes:
            raise ValueError(f"edge {edge['id']} has an unknown endpoint")
        kind = edge.get("kind")
        if kind not in EDGE_STYLES:
            raise ValueError(f"edge {edge['id']} has unsupported kind {kind!r}")
        direction = edge.get("direction", "forward")
        if direction not in {"forward", "both", "none"}:
            raise ValueError(f"edge {edge['id']} has invalid direction")
        if kind == "assembly" and direction != "none":
            raise ValueError(f"assembly edge {edge['id']} must have direction none")
        if kind != "assembly" and direction == "none":
            raise ValueError(f"non-assembly edge {edge['id']} needs evidenced direction")
        source_list(edge, f"edge {edge['id']}", source_ids)
        effective_color = str(edge.get("color", EDGE_STYLES[kind]["color"]))
        if kind in kind_colors and kind_colors[kind] != effective_color:
            raise ValueError(f"edge kind {kind} uses inconsistent colors; one legend kind cannot represent multiple encodings")
        kind_colors[kind] = effective_color
        edge["stroke_width"] = number(edge.get("stroke_width", 2.2), f"edge {edge['id']}.stroke_width", positive=True)
        waypoints = edge.get("waypoints", [])
        if not isinstance(waypoints, list):
            raise ValueError(f"edge {edge['id']} waypoints must be an array")
        if kind == "recycle" and not waypoints:
            raise ValueError(f"recycle edge {edge['id']} needs explicit return waypoints")
        if edge["from"] == edge["to"] and not waypoints:
            raise ValueError(f"self-loop {edge['id']} needs explicit waypoints")
        for point in waypoints:
            if not isinstance(point, list) or len(point) != 2:
                raise ValueError(f"edge {edge['id']} waypoint must be [x, y]")
            point[0] = number(point[0], f"edge {edge['id']} waypoint x")
            point[1] = number(point[1], f"edge {edge['id']} waypoint y")
            if not (0 <= point[0] <= canvas["width"] and 0 <= point[1] <= canvas["height"]):
                raise ValueError(f"edge {edge['id']} has an out-of-canvas waypoint")
        if kind not in used_kinds:
            used_kinds.append(kind)

    legend = collections["legend"]
    if legend:
        legend_kinds = [item.get("kind") for item in legend]
        if len(legend_kinds) != len(set(legend_kinds)) or set(legend_kinds) != set(used_kinds):
            raise ValueError("legend must contain every used edge kind exactly once and no unused kind")
        for item in legend:
            if item["kind"] not in EDGE_STYLES or not isinstance(item.get("label"), str) or not item["label"]:
                raise ValueError(f"legend {item['id']} has invalid kind or label")

    for annotation in collections["annotations"]:
        annotation["x"] = number(annotation.get("x"), f"annotation {annotation['id']}.x")
        annotation["y"] = number(annotation.get("y"), f"annotation {annotation['id']}.y")
        if not isinstance(annotation.get("text"), str):
            raise ValueError(f"annotation {annotation['id']} needs text")
        if annotation.get("role", "scientific") not in {"panel_label", "navigation", "decorative"}:
            source_list(annotation, f"annotation {annotation['id']}", source_ids)
    return collections, source_ids


def marker_definition(defs, marker_id, style, color, width):
    marker = style["marker"]
    if marker == "none":
        return None
    ET.SubElement(defs, tag("marker"), {
        "id": marker_id, "markerWidth": "14", "markerHeight": "12", "refX": "12", "refY": "6",
        "orient": "auto-start-reverse", "markerUnits": "userSpaceOnUse", "viewBox": "0 0 14 12"
    })
    marker_node = defs[-1]
    if marker == "open":
        path_attrs = {"d": "M 1 1 L 12 6 L 1 11", "fill": "none", "stroke": color,
                      "stroke-width": fmt(max(1.5, width)), "stroke-linejoin": "round"}
    else:
        path_attrs = {"d": "M 1 1 L 12 6 L 1 11 Z", "fill": color, "stroke": color,
                      "stroke-width": "0.5", "stroke-linejoin": "round"}
    ET.SubElement(marker_node, tag("path"), path_attrs)
    return marker_id


def build(spec):
    collections, _ = validate(spec)
    canvas = spec["canvas"]
    width, height = canvas["width"], canvas["height"]
    font = spec.get("font", {})
    family = str(font.get("family", "Arial, Helvetica, sans-serif"))
    size = number(font.get("size", 18), "font.size", positive=True)
    root = ET.Element(tag("svg"), {
        "width": fmt(width), "height": fmt(height), "viewBox": f"0 0 {fmt(width)} {fmt(height)}",
        "version": "1.1", "role": "img", "aria-labelledby": "figure-title figure-description",
        "data-route-type": str(spec.get("route_type", "mixed"))
    })
    ET.SubElement(root, tag("title"), {"id": "figure-title"}).text = str(spec.get("title", "Experimental apparatus and technical route"))
    ET.SubElement(root, tag("desc"), {"id": "figure-description"}).text = str(spec.get("description", "Source-grounded editable apparatus and technical-route diagram"))
    defs = ET.SubElement(root, tag("defs"))
    layers = {name: add_layer(root, name, label) for name, label in (
        ("background", "Background"), ("lanes", "Stages and subsystems"),
        ("relations", "Connections and flows"), ("entities", "Equipment and steps"),
        ("ports", "Interfaces and ports"), ("annotations", "Labels and annotations"),
        ("legend", "Relation legend"))}
    ET.SubElement(layers["background"], tag("rect"), {
        "id": "canvas-background", "x": "0", "y": "0", "width": fmt(width), "height": fmt(height),
        "fill": str(canvas.get("background", "#ffffff"))
    })
    warnings = []

    for lane in collections["lanes"]:
        item = ET.SubElement(layers["lanes"], tag("g"), {
            "id": f"lane-{lane['id']}", "data-lane-id": lane["id"],
            "data-source-ids": " ".join(lane["source_ids"])
        })
        ET.SubElement(item, tag("rect"), {
            "id": f"lane-{lane['id']}-boundary", "x": fmt(lane["x"]), "y": fmt(lane["y"]),
            "width": fmt(lane["width"]), "height": fmt(lane["height"]),
            "rx": fmt(number(lane.get("corner_radius", 12), "lane corner_radius")),
            "fill": str(lane.get("fill", "#F5F7FA")), "fill-opacity": str(lane.get("fill_opacity", "0.55")),
            "stroke": str(lane.get("stroke", "#C7D0DB")), "stroke-width": "1.4"
        })
        add_text(item, f"lane-{lane['id']}-label", lane["label"], lane["x"] + 14, lane["y"] + 26,
                 number(lane.get("font_size", size * 0.85), "lane font_size", positive=True), family,
                 anchor="start", weight="bold", color="#43536A", source_ids=lane["source_ids"])

    nodes = {node["id"]: node for node in collections["nodes"]}
    for node in nodes.values():
        if node.get("lane"):
            lane = next(item for item in collections["lanes"] if item["id"] == node["lane"])
            if not (lane["x"] <= node["x"] and lane["y"] <= node["y"] and
                    lane["x"] + lane["width"] >= node["x"] + node["width"] and
                    lane["y"] + lane["height"] >= node["y"] + node["height"]):
                warnings.append(f"node {node['id']} extends outside declared lane {lane['id']}")

    relation_records = []
    for edge in collections["edges"]:
        source, target = nodes[edge["from"]], nodes[edge["to"]]
        waypoints = [(float(point[0]), float(point[1])) for point in edge.get("waypoints", [])]
        source_toward = waypoints[0] if waypoints else center(target)
        target_toward = waypoints[-1] if waypoints else center(source)
        start, from_interface, from_side = resolve_port(source, edge.get("from_port"), source_toward)
        end, to_interface, to_side = resolve_port(target, edge.get("to_port"), target_toward)
        points = [start] + waypoints + [end]
        if any(math.dist(points[index], points[index + 1]) < 1e-6 for index in range(len(points) - 1)):
            raise ValueError(f"edge {edge['id']} contains a zero-length segment")
        for segment_index in range(len(points) - 1):
            for node_id, node in nodes.items():
                if segment_enters_node(points[segment_index], points[segment_index + 1], node):
                    raise ValueError(f"edge {edge['id']} segment {segment_index} passes through node {node_id}; route around the node interior")
        kind, direction = edge["kind"], edge.get("direction", "forward")
        style = EDGE_STYLES[kind]
        color = str(edge.get("color", style["color"]))
        marker_id = marker_definition(defs, f"marker-{edge['id']}", style, color, edge["stroke_width"])
        attrs = {
            "id": f"edge-{edge['id']}", "d": "M " + " L ".join(f"{fmt(x)} {fmt(y)}" for x, y in points),
            "fill": "none", "stroke": color, "stroke-width": fmt(edge["stroke_width"]),
            "stroke-linecap": "round", "stroke-linejoin": "round", "data-relation": kind,
            "data-relation-id": edge["id"],
            "data-from": edge["from"], "data-to": edge["to"], "data-direction": direction,
            "data-source-ids": " ".join(edge["source_ids"]),
            "aria-label": f"{source['label']} {kind} {target['label']}"
        }
        if from_interface:
            attrs["data-from-interface"] = from_interface
        if to_interface:
            attrs["data-to-interface"] = to_interface
        if style["dash"]:
            attrs["stroke-dasharray"] = style["dash"]
        if marker_id and direction in {"forward", "both"}:
            attrs["marker-end"] = f"url(#{marker_id})"
        if marker_id and direction == "both":
            attrs["marker-start"] = f"url(#{marker_id})"
        ET.SubElement(layers["relations"], tag("path"), attrs)
        if edge.get("label"):
            segment_index = (len(points) - 2) // 2
            a, b = points[segment_index], points[segment_index + 1]
            label_x, label_y = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            offset = number(edge.get("label_offset", -10), f"edge {edge['id']}.label_offset")
            add_text(layers["relations"], f"edge-{edge['id']}-label", edge["label"], label_x, label_y + offset,
                     number(edge.get("font_size", size * 0.7), "edge font_size", positive=True), family,
                     color="#263442", source_ids=edge["source_ids"],
                     extra={"data-edge-label-for": edge["id"], "paint-order": "stroke", "stroke": "#ffffff",
                            "stroke-width": "4", "stroke-linejoin": "round"})
        relation_records.append({
            "id": edge["id"], "from": edge["from"], "to": edge["to"], "kind": kind,
            "direction": direction, "from_port": edge.get("from_port"), "to_port": edge.get("to_port"),
            "from_interface": from_interface, "to_interface": to_interface,
            "from_side": from_side, "to_side": to_side, "waypoints": waypoints,
            "source_ids": edge["source_ids"], "label": edge.get("label")
        })

    entity_records = []
    occupied = []
    for node in collections["nodes"]:
        x, y, w, h = (node[key] for key in ("x", "y", "width", "height"))
        for other_id, ox, oy, ow, oh in occupied:
            if x < ox + ow and x + w > ox and y < oy + oh and y + h > oy:
                warnings.append(f"nodes {other_id} and {node['id']} overlap; inspect layout")
        occupied.append((node["id"], x, y, w, h))
        item = ET.SubElement(layers["entities"], tag("g"), {
            "id": f"node-{node['id']}", "data-entity-id": node["id"], "data-node-kind": node["kind"],
            "data-source-ids": " ".join(node["source_ids"])
        })
        if node.get("lane"):
            item.set("data-lane", node["lane"])
        if node.get("step_number") is not None:
            item.set("data-step-number", str(node["step_number"]))
        shape_attrs = {
            "id": f"node-{node['id']}-shape", "fill": str(node.get("fill", "#F2F6FA")),
            "stroke": str(node.get("stroke", "#40556B")), "stroke-width": fmt(number(node.get("stroke_width", 1.7), "node stroke_width", positive=True))
        }
        shape = NODE_SHAPES[node["kind"]]
        if shape == "diamond":
            ET.SubElement(item, tag("polygon"), {**shape_attrs, "points": f"{fmt(x+w/2)},{fmt(y)} {fmt(x+w)},{fmt(y+h/2)} {fmt(x+w/2)},{fmt(y+h)} {fmt(x)},{fmt(y+h/2)}"})
        else:
            radius = h / 2 if shape == "pill" else (10 if shape == "rounded_rect" else 2)
            ET.SubElement(item, tag("rect"), {**shape_attrs, "x": fmt(x), "y": fmt(y), "width": fmt(w), "height": fmt(h), "rx": fmt(radius)})
        if node.get("symbol"):
            draw_apparatus_symbol(item, node)
        font_size = number(node.get("font_size", size), f"node {node['id']} font_size", positive=True)
        if node.get("symbol"):
            font_size = min(font_size, 16)
        max_units = max(4.0, (w - 26) / (font_size * 0.56))
        lines = wrap_label(node["label"], max_units)
        if len(lines) * font_size * 1.18 > h - 14 or (node.get("symbol") and len(lines) > 2):
            warnings.append(f"node {node['id']} label may exceed its available label area")
        label_y = y + h - (31 if node.get("detail") and node.get("symbol") else 19) if node.get("symbol") else y + h / 2 + font_size * 0.32
        add_text(item, f"node-{node['id']}-label", "\n".join(lines), x + w / 2, label_y,
                 font_size, family, color=str(node.get("text_color", "#182230")), weight="600",
                 source_ids=node["source_ids"])
        if node.get("step_number") is not None:
            badge_x, badge_y = x + 17, y + 17
            ET.SubElement(item, tag("circle"), {
                "id": f"step-{node['id']}-badge", "cx": fmt(badge_x), "cy": fmt(badge_y), "r": "13",
                "fill": "#182230", "data-step-number": str(node["step_number"]), "data-step-for": node["id"]
            })
            add_text(item, f"step-{node['id']}-number", str(node["step_number"]), badge_x, badge_y + font_size * 0.28,
                     font_size * 0.72, family, weight="bold", color="#ffffff", extra={"data-step-number-for": node["id"]})
        if node.get("detail"):
            add_text(item, f"node-{node['id']}-detail", node["detail"], x + w / 2, y + h - 9,
                     font_size * 0.62, family, color="#526277", source_ids=node["source_ids"])
        port_records = []
        for port in node.get("ports", []):
            px, py = side_point(node, port["side"], port.get("offset", 0.5))
            full_id = f"{node['id']}.{port['id']}"
            ET.SubElement(layers["ports"], tag("circle"), {
                "id": f"port-{node['id']}-{port['id']}", "cx": fmt(px), "cy": fmt(py), "r": "4",
                "fill": "#ffffff", "stroke": "#40556B", "stroke-width": "1.5",
                "data-interface-id": full_id, "data-entity-id": node["id"],
                "data-source-ids": " ".join(port["source_ids"])
            })
            if port.get("show_label"):
                label = str(port.get("label", port["id"]))
                anchor = "start" if port["side"] == "right" else "end" if port["side"] == "left" else "middle"
                tx = px + (10 if port["side"] == "right" else -10 if port["side"] == "left" else 0)
                ty = py + (4 if port["side"] in {"left", "right"} else -9 if port["side"] == "top" else 16)
                add_text(layers["ports"], f"port-{node['id']}-{port['id']}-label", label, tx, ty,
                         font_size * 0.58, family, anchor=anchor, color="#526277", source_ids=port["source_ids"],
                         extra={"data-interface-label-for": full_id})
            port_records.append({"id": full_id, "side": port["side"], "offset": port.get("offset", 0.5),
                                 "source_ids": port["source_ids"]})
        entity_records.append({"id": node["id"], "label": node["label"], "kind": node["kind"],
                               "symbol": node.get("symbol"), "step_number": node.get("step_number"), "lane": node.get("lane"),
                               "geometry": {key: node[key] for key in ("x", "y", "width", "height")},
                               "source_ids": node["source_ids"], "ports": port_records})

    for annotation in collections["annotations"]:
        add_text(layers["annotations"], f"note-{annotation['id']}", annotation["text"], annotation["x"], annotation["y"],
                 number(annotation.get("font_size", size), f"annotation {annotation['id']} font_size", positive=True), family,
                 anchor=str(annotation.get("anchor", "start")), weight=str(annotation.get("weight", "normal")),
                 color=str(annotation.get("color", "#182230")), source_ids=annotation.get("source_ids"),
                 extra={"data-role": annotation.get("role", "scientific")})

    used_kinds = list(dict.fromkeys(edge["kind"] for edge in collections["edges"]))
    custom_legend = {item["kind"]: item["label"] for item in collections["legend"]}
    legend_colors = {kind: str(next(edge for edge in collections["edges"] if edge["kind"] == kind).get("color", EDGE_STYLES[kind]["color"])) for kind in used_kinds}
    legend_records = []
    if used_kinds:
        x = number(spec.get("legend_x", 32), "legend_x")
        y = number(spec.get("legend_y", height - 34), "legend_y")
        start_x = x
        for kind in used_kinds:
            style = EDGE_STYLES[kind]
            label = custom_legend.get(kind, style["label"])
            entry_width = max(150, 70 + len(label) * size * 0.48)
            if x > start_x and x + entry_width > width - 20:
                x = start_x
                y += 34
            if y > height - 12:
                warnings.append("legend extends below canvas; reserve more legend space")
            marker_id = marker_definition(defs, f"marker-legend-{kind}", style, legend_colors[kind], 2.0)
            attrs = {"id": f"legend-{kind}-line", "d": f"M {fmt(x)} {fmt(y)} L {fmt(x+45)} {fmt(y)}",
                     "fill": "none", "stroke": legend_colors[kind], "stroke-width": "2",
                     "data-legend-relation": kind}
            if style["dash"]:
                attrs["stroke-dasharray"] = style["dash"]
            if marker_id:
                attrs["marker-end"] = f"url(#{marker_id})"
            ET.SubElement(layers["legend"], tag("path"), attrs)
            add_text(layers["legend"], f"legend-{kind}-label", label, x + 57, y + 5, size * 0.67,
                     family, anchor="start", color="#43536A")
            legend_records.append({"kind": kind, "label": label})
            x += entry_width

    ET.indent(root, space="  ")
    xml_bytes = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    manifest_data = {
        "route_type": spec.get("route_type", "mixed"), "sources": spec["sources"],
        "entities": entity_records, "relations": relation_records,
        "lanes": [{"id": lane["id"], "label": lane["label"], "source_ids": lane["source_ids"]} for lane in collections["lanes"]],
        "legend": legend_records
    }
    emitted_ids = [element.get("id") for element in ET.fromstring(xml_bytes).iter() if element.get("id")]
    duplicates = sorted({item for item in emitted_ids if emitted_ids.count(item) > 1})
    if duplicates:
        raise ValueError(f"generated SVG contains duplicate IDs: {duplicates[:20]}")
    return xml_bytes, warnings, manifest_data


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
        spec_raw = spec_path.read_bytes()
        spec = json.loads(spec_raw.decode("utf-8"))
        xml_bytes, warnings, manifest_data = build(spec)
        if sha256(spec_path.read_bytes()) != sha256(spec_raw):
            raise ValueError("specification changed during build; refusing success")
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(xml_bytes)
        manifest = {
            "status": "complete", "specification": str(spec_path), "spec_sha256": sha256(spec_raw),
            "editable_source": str(output), "svg_sha256": sha256(xml_bytes),
            "runtime": {"python": platform.python_version()}, **manifest_data,
            "warnings": warnings, "visual_check": "required; not performed by builder"
        }
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        for warning in warnings:
            print(f"warning: {warning}", file=sys.stderr)
        print(json.dumps({"status": "complete", "svg": str(output), "manifest": str(manifest_path), "warnings": len(warnings)}))
        return 0
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError, UnicodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
