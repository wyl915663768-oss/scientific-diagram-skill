#!/usr/bin/env python3
"""Render an editable scientific diagram from a diagram-spec JSON.

Produces, from one spec (schema "sci-diagram/v1"):

  * <out>/diagram.svg  — hand-built, layered, genuinely editable source
                         (real <text>, named Inkscape layers, markers in <defs>)
  * <out>/diagram.png  — real 300-dpi render of the final SVG
  * <out>/diagram.pdf  — real export of the final SVG; inspect font embedding
  * <out>/render_report.json — what was written + validation warnings

The SVG is the authoritative editable source; PNG/PDF are previews/exports of
the same layout. Geometry is in millimetres; font sizes and stroke widths are in
points (print-accurate). SVG generation needs only the standard library. A normal
--out run requires real PNG/PDF and exits nonzero if either cannot be produced;
use --svg-only only when explicitly requesting the SVG without previews.

Usage:
  python3 render_diagram.py --spec diagram_spec.json --out OUTDIR [--dpi 300]
  python3 render_diagram.py --spec diagram_spec.json --check
"""
from __future__ import annotations

import argparse
import html
import importlib.metadata
import json
import math
import os
import re
import sys
from pathlib import Path

MM_PER_INCH = 25.4
MM_PER_PT = 25.4 / 72
sys.dont_write_bytecode = True

VALID_SCHEMAS = {"sci-diagram/v1"}
SHAPES = {"rect", "rounded_rect", "ellipse", "hexagon", "diamond", "note"}
EDGE_TYPES = {"activation", "inhibition", "binding", "conversion", "containment",
              "causal", "generic", "flow"}
ARROW_HEADS = {"vee", "bar", "none", "double", "circle", "diamond"}
LINE_STYLES = {"solid", "dashed", "dotted"}


def fail(msg: str) -> None:
    print(f"render_diagram: {msg}", file=sys.stderr)
    sys.exit(2)


def _num(v, key, default=None):
    if v is None:
        return default
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        fail(f"{key} must be a number, got {v!r}")
    value = float(v)
    if not math.isfinite(value):
        fail(f"{key} must be finite, got {v!r}")
    return value


def _str(v, key):
    if v is None:
        return ""
    return str(v)


def _hex(v, key, default="#000000"):
    if v is None:
        return default
    s = str(v)
    if not re.fullmatch(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})", s):
        fail(f"{key} must be a #hex colour, got {s!r}")
    return s


class Spec:
    def __init__(self, data: dict):
        if not isinstance(data, dict):
            fail("spec root must be an object")
        self.schema = data.get("schema", "sci-diagram/v1")
        if self.schema not in VALID_SCHEMAS:
            fail(f"unsupported schema {self.schema!r}; expected one of {sorted(VALID_SCHEMAS)}")
        self.title = _str(data.get("title"), "title") or "figure"
        self.size = data.get("size_mm") or data.get("size")
        if not isinstance(self.size, dict) or not self.size.get("width") or not self.size.get("height"):
            fail("spec.size_mm.width/.height (millimetres) are required")
        self.width = _num(self.size.get("width"), "size_mm.width")
        self.height = _num(self.size.get("height"), "size_mm.height")
        if self.width <= 0 or self.height <= 0:
            fail("size_mm must be positive")
        self.background = _hex(data.get("background"), "background", "#ffffff")
        self.font_family = _str(data.get("font_family"), "font_family") or "Arial"
        self.entities = data.get("entities") or []
        self.relationships = data.get("relationships") or []
        self.groups = data.get("groups") or []
        self.legend = data.get("legend") or []
        self.annotations = data.get("annotations") or []
        self.notes = data.get("notes") or {}
        self._entity_ids: dict[str, dict] = {}
        for e in self.entities:
            if not isinstance(e, dict) or not e.get("id"):
                fail("each entity needs an id")
            if e["id"] in self._entity_ids:
                fail(f"duplicate entity id {e['id']!r}")
            self._entity_ids[e["id"]] = e
        self._group_ids = {g.get("id") for g in self.groups if isinstance(g, dict)}

    def entity(self, eid):
        return self._entity_ids.get(eid)


def validate(spec: Spec) -> list[tuple[str, str]]:
    """Return (level, message) warnings/errors. 'error' prevents rendering."""
    out: list[tuple[str, str]] = []

    def err(m): out.append(("error", m))

    def warn(m): out.append(("warning", m))

    if not spec.entities:
        err("no entities; a schematic needs at least one entity")
    for i, e in enumerate(spec.entities):
        tag = f"entity[{i}] {e.get('id')!r}"
        shape = e.get("shape", "rounded_rect")
        if shape not in SHAPES:
            err(f"{tag}: shape {shape!r} not in {sorted(SHAPES)}")
        for key in ("x", "y"):
            _num(e.get(key), f"{tag}.{key}", None)
            if e.get(key) is None:
                err(f"{tag}: {key} is required")
        for key in ("width", "height"):
            v = _num(e.get(key), f"{tag}.{key}", None)
            if v is None or v <= 0:
                err(f"{tag}: {key} must be a positive number")
        if all(isinstance(e.get(k), (int, float)) and math.isfinite(e[k]) for k in ("x", "y", "width", "height")):
            if e["x"] - e["width"] / 2 < 0 or e["y"] - e["height"] / 2 < 0 or \
               e["x"] + e["width"] / 2 > spec.width or e["y"] + e["height"] / 2 > spec.height:
                warn(f"{tag}: entity extends beyond the canvas and may be clipped")
        if e.get("group") and e["group"] not in spec._group_ids:
            err(f"{tag}: group {e['group']!r} is not a defined group id")
        if not e.get("label"):
            warn(f"{tag}: empty label")
        if not e.get("source"):
            warn(f"{tag}: no source provenance")
        label_lines=e.get("label_lines") or str(e.get("label", "")).splitlines()
        font_mm=float(e.get("font_size",8))*MM_PER_PT
        estimated=max([sum(1 if ord(c)>255 else .56 for c in line)*font_mm for line in label_lines]+[0])
        if estimated>float(e.get("width",0))-2 or len(label_lines)*font_mm*1.2>float(e.get("height",0))-2:
            warn(f"{tag}: estimated label overflow; reflow and inspect actual export")

    for i, r in enumerate(spec.relationships):
        tag = f"relationship[{i}] {r.get('id') or ''}"
        if not r.get("from") or r["from"] not in spec._entity_ids:
            err(f"{tag}: 'from' {r.get('from')!r} is not a known entity id")
        if not r.get("to") or r["to"] not in spec._entity_ids:
            err(f"{tag}: 'to' {r.get('to')!r} is not a known entity id")
        if r.get("from") == r.get("to"):
            warn(f"{tag}: self-loop (from==to) is not rendered well")
        if r.get("type") and r["type"] not in EDGE_TYPES:
            err(f"{tag}: type {r.get('type')!r} not in {sorted(EDGE_TYPES)}")
        relation = r.get("type")
        head = r.get("arrow_head")
        required_head = {"inhibition": "bar", "activation": "vee", "causal": "vee",
                         "conversion": "vee", "flow": "vee"}.get(relation)
        if relation == "containment":
            err(f"{tag}: containment is represented by a groups container, not a connector")
        elif required_head and head is not None and head != required_head:
            err(f"{tag}: {relation} requires arrow_head={required_head!r}, got {head!r}")
        elif relation in {"binding"} and head not in (None, "none", "double"):
            err(f"{tag}: binding must be undirected (arrow_head none or double)")
        if not r.get("source"):
            warn(f"{tag}: no source provenance")

    for i, g in enumerate(spec.groups):
        tag = f"group[{i}] {g.get('id') or ''}"
        if not g.get("id"):
            err(f"{tag}: group needs an id")
        for key in ("x", "y"):
            _num(g.get(key), f"{tag}.{key}", None)
            if g.get(key) is None:
                err(f"{tag}: {key} is required")
        for key in ("width", "height"):
            v = _num(g.get(key), f"{tag}.{key}", None)
            if v is None or v <= 0:
                err(f"{tag}: {key} must be a positive number")
        if all(isinstance(g.get(k), (int, float)) and math.isfinite(g[k]) for k in ("x", "y", "width", "height")):
            if g["x"] < 0 or g["y"] < 0 or g["x"] + g["width"] > spec.width or g["y"] + g["height"] > spec.height:
                warn(f"{tag}: group extends beyond the canvas and may be clipped")

    # Detect overlapping entity bounding boxes (occlusion risk).
    ents = [e for e in spec.entities
            if all(_num(e.get(k), k, None) for k in ("x", "y", "width", "height"))]
    for i in range(len(ents)):
        for j in range(i + 1, len(ents)):
            a, b = ents[i], ents[j]
            ax, ay = _num(a["x"], "x"), _num(a["y"], "y")
            aw, ah = _num(a["width"], "w"), _num(a["height"], "h")
            bx, by = _num(b["x"], "x"), _num(b["y"], "y")
            bw, bh = _num(b["width"], "w"), _num(b["height"], "h")
            if abs(ax - bx) < (aw + bw) / 2 and abs(ay - by) < (ah + bh) / 2:
                warn(f"overlap: entity {a.get('id')!r} and {b.get('id')!r} bounding boxes intersect")

    # Legend/category consistency heuristics compare symbols, not just labels.
    used_nodes = {(_hex(e.get("fill"), "fill", "#ffffff"), e.get("shape", "rounded_rect"))
                  for e in spec.entities}
    legend_nodes = {(_hex(item.get("color"), "color", "#333333"), item.get("shape", "rect"))
                    for item in spec.legend if item.get("kind") == "node"}
    if legend_nodes and used_nodes != legend_nodes:
        warn(f"legend node symbols do not exactly match entity fill/shape pairs "
             f"(used={sorted(used_nodes)} legend={sorted(legend_nodes)})")
    elif len(used_nodes) > 1 and not legend_nodes:
        warn("entities use multiple visual categories but the figure has no node legend")

    def edge_head(edge):
        return edge.get("arrow_head") or {
            "activation": "vee", "causal": "vee", "conversion": "vee", "flow": "vee",
            "inhibition": "bar", "binding": "none", "containment": "none", "generic": "none",
        }.get(edge.get("type"), "vee")

    used_edges = {(_hex(edge.get("color"), "color", "#333333"), edge_head(edge))
                  for edge in spec.relationships}
    legend_edges = {(_hex(item.get("color"), "color", "#333333"), item.get("arrow_head", "vee"))
                    for item in spec.legend if item.get("kind") == "edge"}
    if legend_edges and used_edges != legend_edges:
        warn(f"legend edge symbols do not exactly match relationship color/arrow pairs "
             f"(used={sorted(used_edges)} legend={sorted(legend_edges)})")
    elif len(used_edges) > 1 and not legend_edges:
        warn("relationships use multiple visual semantics but the figure has no edge legend")

    return out


def _clip_times(p0x, p0y, p1x, p1y, cx, cy, w, h):
    """Liang-Barsky: clipped parameter range (t_enter, t_exit) for segment p0->p1
    against the rectangle centred at (cx, cy). Returns None when disjoint."""
    xmin, xmax = cx - w / 2, cx + w / 2
    ymin, ymax = cy - h / 2, cy + h / 2
    dx, dy = p1x - p0x, p1y - p0y
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, p0x - xmin), (dx, xmax - p0x), (-dy, p0y - ymin), (dy, ymax - p0y)):
        if abs(p) < 1e-12:
            if q < 0:
                return None
        else:
            r = q / p
            if p < 0:
                t0 = max(t0, r)
            else:
                t1 = min(t1, r)
    if t0 > t1:
        return None
    return (t0, t1)


def _edge_endpoints(sx, sy, sw, sh, dx, dy, dw, dh):
    """Tail on source boundary and head on target boundary, along the straight line
    between the two centres. Returns ((tx, ty), (hx, hy))."""
    # Source: start at centre (inside its bbox) -> exit time is t1.
    st = _clip_times(sx, sy, dx, dy, sx, sy, sw, sh)
    # Target: start outside its bbox, end at centre -> entry time is t0.
    tt = _clip_times(sx, sy, dx, dy, dx, dy, dw, dh)
    vx, vy = dx - sx, dy - sy
    if st is None or tt is None or (abs(vx) < 1e-9 and abs(vy) < 1e-9):
        return ((sx, sy), (dx, dy))
    tx, ty = sx + st[1] * vx, sy + st[1] * vy
    hx, hy = sx + tt[0] * vx, sy + tt[0] * vy
    return ((tx, ty), (hx, hy))


def _shape_radius(shape, w, h):
    if shape == "ellipse":
        return min(w, h) / 2
    return min(w, h) / 2 * 0.95


def build_svg(spec: Spec) -> str:
    W, H = spec.width, spec.height
    parts: list[str] = []
    parts.append('<?xml version="1.0" encoding="UTF-8"?>')
    parts.append(
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" '
        f'xmlns:sodipodi="http://www.inkscape.org/namespaces/sodipodi" '
        f'width="{W:.3f}mm" height="{H:.3f}mm" '
        f'viewBox="0 0 {W:.3f} {H:.3f}" font-family="{html.escape(spec.font_family)}">'
    )
    parts.append(f'  <rect id="canvas-background" width="{W:.3f}" height="{H:.3f}" fill="{spec.background}"/>')
    # Metadata (title + provenance, not rendered).
    parts.append("  <metadata>")
    parts.append(f"    <title>{html.escape(spec.title)}</title>")
    parts.append(f"    <desc>schema={spec.schema}; editable layered schematic</desc>")
    parts.append("  </metadata>")

    # Arrowheads are generated per head type and colour so the editable SVG uses
    # exactly the same mapping in every export from this SVG.
    parts.append("  <defs>")
    parts.append("  </defs>")
    marker_defs: list[str] = []
    defined_markers: set[str] = set()

    def marker_for(head: str, color: str) -> str:
        key = f"{head}-{color}"
        marker_id = "arrow-" + "".join(c for c in key if c.isalnum() or c == "-")
        if marker_id not in defined_markers:
            defined_markers.add(marker_id)
            geometry = {
                "vee": f'<path d="M 0 0 L 10 5 L 0 10 Z" fill="{color}"/>',
                "bar": f'<path d="M 9 0 L 9 10" fill="none" stroke="{color}" stroke-width="1.5"/>',
                "circle": f'<circle cx="5" cy="5" r="4" fill="{color}"/>',
                "diamond": f'<path d="M 1 5 L 5 1 L 9 5 L 5 9 Z" fill="{color}"/>',
            }.get(head)
            if geometry is None:
                fail(f"cannot create marker for arrow head {head!r}")
            marker_defs.append(
                f'    <marker id="{marker_id}" viewBox="0 0 10 10" refX="9" refY="5" '
                f'markerWidth="8" markerHeight="8" orient="auto-start-reverse">{geometry}</marker>'
            )
        return marker_id

    def style(e, default_fill="#ffffff", default_stroke="#333333"):
        fill = _hex(e.get("fill"), "fill", default_fill)
        stroke = _hex(e.get("stroke"), "stroke", default_stroke)
        sw = _num(e.get("stroke_width"), "stroke_width", 1.0)
        return f'fill="{fill}" stroke="{stroke}" stroke-width="{sw * MM_PER_PT:.3f}"'

    # Layer 1: groups (containment containers).
    parts.append('  <g id="layer-groups" inkscape:groupmode="layer" inkscape:label="groups">')
    for g in spec.groups:
        x, y = _num(g["x"], "x"), _num(g["y"], "y")
        w, h = _num(g["width"], "w"), _num(g["height"], "h")
        fill = _hex(g.get("fill"), "fill", "#f5f5f5")
        stroke = _hex(g.get("stroke"), "stroke", "#9aa0a6")
        sw = _num(g.get("stroke_width"), "stroke_width", 0.8)
        dash = ' stroke-dasharray="4 3"' if g.get("dashed") else ""
        parts.append(
            f'    <rect x="{x:.3f}" y="{y:.3f}" width="{w:.3f}" height="{h:.3f}" '
            f'rx="3" fill="{fill}" fill-opacity="0.35" stroke="{stroke}" '
            f'stroke-width="{sw * MM_PER_PT:.3f}"{dash}/>'
        )
        if g.get("label"):
            fs = _num(g.get("font_size"), "font_size", 7)
            parts.append(
                f'    <text x="{x + 2:.3f}" y="{y + 3:.3f}" font-size="{fs * MM_PER_PT:.3f}" '
                f'font-weight="bold" fill="{stroke}">{html.escape(g["label"])}</text>'
            )
    parts.append("  </g>")

    # Layer 2: edges (under entities).
    parts.append('  <g id="layer-edges" inkscape:groupmode="layer" inkscape:label="relationships">')
    for i, r in enumerate(spec.relationships):
        src, dst = spec.entity(r["from"]), spec.entity(r["to"])
        if not src or not dst:
            continue
        sx, sy = _num(src["x"], "x"), _num(src["y"], "y")
        sw_, sh_ = _num(src["width"], "w"), _num(src["height"], "h")
        dx, dy = _num(dst["x"], "x"), _num(dst["y"], "y")
        dw, dh = _num(dst["width"], "w"), _num(dst["height"], "h")
        color = _hex(r.get("color"), "color", "#333333")
        wd = _num(r.get("width"), "width", 1.2)
        dash = {"solid": "", "dashed": ' stroke-dasharray="5 4"',
                "dotted": ' stroke-dasharray="2 3"'}.get(r.get("style", "solid"), "")
        head = r.get("arrow_head") or {
            "activation": "vee", "causal": "vee", "conversion": "vee",
            "flow": "vee", "inhibition": "bar", "binding": "none",
            "containment": "none", "generic": "none",
        }.get(r.get("type"), "vee")
        if head not in ARROW_HEADS:
            fail(f"relationship {r.get('id') or i}: arrow_head {head!r} not in {sorted(ARROW_HEADS)}")
        if head in ("none", None):
            marker = ""
        elif head == "double":
            marker_id = marker_for("vee", color)
            marker = f' marker-start="url(#{marker_id})" marker-end="url(#{marker_id})"'
        else:
            marker = f' marker-end="url(#{marker_for(head, color)})"'

        # Route clipping follows the first/last actual path segment, not the
        # centre-to-centre line, so waypoints meet the correct node boundary.
        waypoints = r.get("waypoints") or []
        first = waypoints[0] if waypoints else [dx, dy]
        last = waypoints[-1] if waypoints else [sx, sy]
        (ex0, ey0), _ = _edge_endpoints(sx, sy, sw_, sh_, first[0], first[1], 0, 0)
        _, (ex1, ey1) = _edge_endpoints(last[0], last[1], 0, 0, dx, dy, dw, dh)
        if head == "bar":
            # A T end on the node border is obscured by the later node layer.
            vx, vy = ex1 - last[0], ey1 - last[1]
            length = math.hypot(vx, vy)
            if length > 1: ex1, ey1 = ex1 - vx / length, ey1 - vy / length
        pts = [(ex0, ey0)] + [(float(wp[0]), float(wp[1])) for wp in waypoints] + [(ex1, ey1)]
        d = "M " + " L ".join(f"{x:.3f} {y:.3f}" for x, y in pts)
        label = r.get("label") or ""
        lo = r.get("label_offset") or [0, -2.5]
        lengths = [math.hypot(b[0]-a[0],b[1]-a[1]) for a,b in zip(pts,pts[1:])]
        remaining = sum(lengths)/2
        lx,ly=pts[0]
        for a,b,length in zip(pts,pts[1:],lengths):
            if remaining <= length and length:
                lx=a[0]+(b[0]-a[0])*remaining/length;ly=a[1]+(b[1]-a[1])*remaining/length;break
            remaining-=length
        lx += _num(lo[0], "label_offset.x", 0)
        ly += _num(lo[1], "label_offset.y", -2.5)

        parts.append(
            f'    <path id="edge-{html.escape(str(r.get("id") or i))}" data-from="{html.escape(str(r["from"]))}" data-to="{html.escape(str(r["to"]))}" data-relation="{html.escape(str(r.get("type", "generic")))}" d="{d}" '
            f'fill="none" stroke="{color}" stroke-width="{wd * MM_PER_PT:.3f}"{dash}{marker}/>'
        )
        if label:
            fs = _num(r.get("label_font_size"), "label_font_size", 6.5)
            parts.append(
                f'    <text x="{lx:.3f}" y="{ly:.3f}" font-size="{fs * MM_PER_PT:.3f}" '
                f'text-anchor="middle" fill="#333333">{html.escape(label)}</text>'
            )
    parts.append("  </g>")

    # Layer 3: entities.
    parts.append('  <g id="layer-entities" inkscape:groupmode="layer" inkscape:label="entities">')
    for e in spec.entities:
        x, y = _num(e["x"], "x"), _num(e["y"], "y")
        w, h = _num(e["width"], "w"), _num(e["height"], "h")
        shape = e.get("shape", "rounded_rect")
        s = style(e)
        fill = _hex(e.get("fill"), "fill", "#ffffff")
        stroke = _hex(e.get("stroke"), "stroke", "#333333")
        sw = _num(e.get("stroke_width"), "stroke_width", 1.0)
        dash = ' stroke-dasharray="4 3"' if e.get("dashed") else ""
        if shape == "ellipse":
            geo = f'<ellipse cx="{x:.3f}" cy="{y:.3f}" rx="{w/2:.3f}" ry="{h/2:.3f}" fill="{fill}" stroke="{stroke}" stroke-width="{sw * MM_PER_PT:.3f}"{dash}/>'
        elif shape == "hexagon":
            pts = []
            for k in range(6):
                ang = math.pi / 6 + k * math.pi / 3
                pts.append(f"{x + w/2*math.cos(ang):.3f} {y + h/2*math.sin(ang):.3f}")
            geo = f'<polygon points="{" ".join(pts)}" fill="{fill}" stroke="{stroke}" stroke-width="{sw * MM_PER_PT:.3f}"{dash}/>'
        elif shape == "diamond":
            pts = f"{x:.3f} {y - h/2:.3f} {x + w/2:.3f} {y:.3f} {x:.3f} {y + h/2:.3f} {x - w/2:.3f} {y:.3f}"
            geo = f'<polygon points="{pts}" fill="{fill}" stroke="{stroke}" stroke-width="{sw * MM_PER_PT:.3f}"{dash}/>'
        elif shape == "note":
            fold = min(w, h) * 0.25
            geo = (f'<path d="M {x - w/2:.3f} {y - h/2:.3f} L {x + w/2 - fold:.3f} {y - h/2:.3f} '
                   f'L {x + w/2:.3f} {y - h/2 + fold:.3f} L {x + w/2:.3f} {y + h/2:.3f} '
                   f'L {x - w/2:.3f} {y + h/2:.3f} Z" fill="{fill}" stroke="{stroke}" stroke-width="{sw * MM_PER_PT:.3f}"{dash}/>')
        else:
            rx = 4 if shape == "rounded_rect" else 0
            geo = f'<rect x="{x - w/2:.3f}" y="{y - h/2:.3f}" width="{w:.3f}" height="{h:.3f}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{sw * MM_PER_PT:.3f}"{dash}/>'
        parts.append(f'    <g id="entity-{html.escape(str(e["id"]))}" data-source-ref="{html.escape(str((e.get("source") or {}).get("ref") or ""))}">')
        parts.append(f"      {geo}")
        label = _str(e.get("label"), "label")
        fs = _num(e.get("font_size"), "font_size", 8)
        tc = _hex(e.get("text_color"), "text_color", "#111111")
        if label:
            lines=e.get("label_lines") or label.splitlines()
            y0=y-(len(lines)-1)*fs*MM_PER_PT*0.6
            parts.append(f'<text font-size="{fs*MM_PER_PT:.3f}" font-weight="bold" text-anchor="middle" dominant-baseline="middle" fill="{tc}">')
            for n,line in enumerate(lines):
                parts.append(f'<tspan x="{x:.3f}" y="{y0+n*fs*MM_PER_PT*1.2:.3f}">{html.escape(line)}</tspan>')
            parts.append('</text>')
        if e.get("sub_label"):
            sub_fs = _num(e.get("sub_label_font_size"), "sub_label_font_size", 5.5)
            parts.append(
                f'      <text x="{x:.3f}" y="{y + h/2 - 2:.3f}" font-size="{sub_fs * MM_PER_PT:.3f}" '
                f'text-anchor="middle" fill="#555555">{html.escape(e["sub_label"])}</text>'
            )
        parts.append("    </g>")
    parts.append("  </g>")

    # Layer 4: legend.
    if spec.legend:
        parts.append('  <g id="layer-legend" inkscape:groupmode="layer" inkscape:label="legend">')
        lx0 = _num((spec.notes.get("legend") or {}).get("x"), "legend.x", spec.width - 28)
        ly0 = _num((spec.notes.get("legend") or {}).get("y"), "legend.y", 6)
        row = 4
        for i, lg in enumerate(spec.legend):
            ly = ly0 + i * row
            color = _hex(lg.get("color"), "color", "#333333")
            kind = lg.get("kind", "edge")
            if kind == "node":
                shape = lg.get("shape", "rect")
                if shape == "ellipse":
                    geo = f'<ellipse cx="{lx0:.3f}" cy="{ly:.3f}" rx="3" ry="1.8" fill="{color}" stroke="#333" stroke-width="0.212"/>'
                else:
                    geo = f'<rect x="{lx0 - 3:.3f}" y="{ly - 1.8:.3f}" width="6" height="3.6" rx="1" fill="{color}" stroke="#333" stroke-width="0.212"/>'
                parts.append(f"      {geo}")
            else:
                head = lg.get("arrow_head", "vee")
                marker = f' marker-end="url(#{marker_for(head, color)})"' if head != "none" else ""
                parts.append(
                    f'      <line x1="{lx0 - 4:.3f}" y1="{ly:.3f}" x2="{lx0 + 4:.3f}" y2="{ly:.3f}" '
                    f'stroke="{color}" stroke-width="0.423"{marker}/>'
                )
            parts.append(
                f'      <text x="{lx0 + 6:.3f}" y="{ly + 1:.3f}" font-size="2.117" '
                f'fill="#333333">{html.escape(str(lg.get("label", "")))}</text>'
            )
        parts.append("  </g>")

    # Layer 5: annotations (panel labels, notes).
    if spec.annotations:
        parts.append('  <g id="layer-annotations" inkscape:groupmode="layer" inkscape:label="annotations">')
        for a in spec.annotations:
            ax = _num(a.get("x"), "x", 5)
            ay = _num(a.get("y"), "y", 8)
            fs = _num(a.get("font_size"), "font_size", 12)
            fw = "bold" if a.get("bold") else "normal"
            parts.append(
                f'    <text x="{ax:.3f}" y="{ay:.3f}" font-size="{fs * MM_PER_PT:.3f}" '
                f'font-weight="{fw}" fill="#111111">{html.escape(str(a.get("text", "")))}</text>'
            )
        parts.append("  </g>")

    defs_close = parts.index("  </defs>")
    parts[defs_close:defs_close] = marker_defs
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description="Render an editable scientific diagram from a spec JSON.")
    ap.add_argument("--spec", required=True, help="path to diagram spec JSON")
    ap.add_argument("--out", default=".", help="output directory")
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--check", action="store_true", help="validate only, do not render")
    ap.add_argument("--svg-only", action="store_true",
                    help="explicitly write only SVG; do not claim PNG/PDF success")
    args = ap.parse_args()

    with open(args.spec, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    spec = Spec(data)
    problems = validate(spec)
    errors = [m for lvl, m in problems if lvl == "error"]
    warnings = [m for lvl, m in problems if lvl == "warning"]

    if args.check:
        report = {"schema": spec.schema, "title": spec.title, "errors": errors,
                  "warnings": warnings, "ok": not errors}
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 1 if errors else 0

    if errors:
        for m in errors:
            print(f"error: {m}", file=sys.stderr)
        fail(f"{len(errors)} validation error(s); fix the spec before rendering")

    os.makedirs(args.out, exist_ok=True)
    svg_text = build_svg(spec)
    svg_path = os.path.join(args.out, "diagram.svg")
    with open(svg_path, "w", encoding="utf-8") as fh:
        fh.write(svg_text)

    rendered = []
    render_error = None
    png_path = os.path.join(args.out, "diagram.png")
    pdf_path = os.path.join(args.out, "diagram.pdf")
    if args.svg_only:
        render_error = "not requested (--svg-only)"
    else:
        # Stale files from an earlier run must not masquerade as current exports.
        for path in (png_path, pdf_path):
            if os.path.exists(path):
                os.remove(path)
        try:
            from export_svg import export_all
            export = export_all(Path(svg_path), Path(args.out) / "diagram", ["png", "pdf"], args.dpi)
            if export.get("errors"):
                raise RuntimeError("; ".join(export["errors"]))
            rendered = [x["path"] for x in export["outputs"].values()]
            missing = [path for path in (png_path, pdf_path) if not os.path.isfile(path)]
            if missing:
                raise RuntimeError(f"renderer returned without required outputs: {missing}")
        except Exception as exc:  # noqa: BLE001 — keep the SVG deliverable and report honestly
            render_error = f"{type(exc).__name__}: {exc}"
            for path in (png_path, pdf_path):
                if os.path.exists(path):
                    os.remove(path)
            print(f"render_diagram: PNG/PDF rendering failed ({render_error}); SVG still written", file=sys.stderr)
    report = {
        "schema": spec.schema,
        "title": spec.title,
        "status": "success" if render_error is None else ("svg_only" if args.svg_only else "partial"),
        "ok": render_error is None or args.svg_only,
        "size_mm": {"width": spec.width, "height": spec.height},
        "warnings": warnings,
        "png_pdf_error": render_error,
        "artifacts": {
            "svg": svg_path,
            "png": os.path.join(args.out, "diagram.png") if any(p.endswith(".png") for p in rendered) else None,
            "pdf": os.path.join(args.out, "diagram.pdf") if any(p.endswith(".pdf") for p in rendered) else None,
        },
        "entity_count": len(spec.entities),
        "relationship_count": len(spec.relationships),
        "runtime": {"python": sys.version.split()[0]},
        "export_source": "final SVG; no independent redraw",
    }
    with open(os.path.join(args.out, "render_report.json"), "w", encoding="utf-8") as fh:
        fh.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if render_error is not None and not args.svg_only else 0


def _installed_version(package: str) -> str | None:
    try:
        return importlib.metadata.version(package)
    except importlib.metadata.PackageNotFoundError:
        return None


if __name__ == "__main__":
    sys.exit(main())
