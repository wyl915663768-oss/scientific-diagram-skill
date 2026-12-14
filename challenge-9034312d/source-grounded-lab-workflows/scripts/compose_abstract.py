#!/usr/bin/env python3
"""Compose verified child SVGs into one editable, source-bound graphical abstract."""

import argparse
import hashlib
import json
import math
import os
import platform
import re
import sys
import textwrap
import xml.etree.ElementTree as ET
from pathlib import Path

from svg_font import text_font_sizes

SVG = "http://www.w3.org/2000/svg"
XLINK = "http://www.w3.org/1999/xlink"
INKSCAPE = "http://www.inkscape.org/namespaces/inkscape"
ROLES = {"problem", "method", "results", "conclusion"}
ID_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.-]*$")
URL_RE = re.compile(r"url\(\s*['\"]?#([^\)'\"]+)['\"]?\s*\)")
ET.register_namespace("", SVG)
ET.register_namespace("xlink", XLINK)
ET.register_namespace("inkscape", INKSCAPE)


def sha256_bytes(raw):
    return hashlib.sha256(raw).hexdigest()


def sha256(path):
    return sha256_bytes(Path(path).read_bytes())


def load_json(path):
    raw = Path(path).read_bytes()
    value = json.loads(raw.decode("utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON root must be an object: {path}")
    return value, raw


def number(value, label, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{label} must be a finite number")
    value = float(value)
    if positive and value <= 0:
        raise ValueError(f"{label} must be positive")
    return value


def fmt(value):
    if abs(value - round(value)) < 1e-9:
        return str(int(round(value)))
    return f"{value:.3f}".rstrip("0").rstrip(".")


def clean_id(value, label):
    if not isinstance(value, str) or not ID_RE.fullmatch(value):
        raise ValueError(f"{label} has invalid ID {value!r}")
    return value


def tag(name):
    return f"{{{SVG}}}{name}"


def resolve(raw_path, base):
    path = Path(raw_path)
    return path.resolve() if path.is_absolute() else (base / path).resolve()


def add_text(parent, element_id, text, x, y, size, family, anchor="start", weight="normal",
             color="#182230", source_ids=None, extra=None):
    attrs = {"id": element_id, "x": fmt(x), "y": fmt(y), "font-family": family,
             "font-size": fmt(size), "font-weight": str(weight), "fill": color,
             "text-anchor": anchor}
    if source_ids:
        attrs["data-source-ids"] = " ".join(source_ids)
    if extra:
        attrs.update(extra)
    node = ET.SubElement(parent, tag("text"), attrs)
    lines = str(text).split("\n")
    node.text = lines[0]
    for index, line in enumerate(lines[1:], start=1):
        child = ET.SubElement(node, tag("tspan"), {"x": fmt(x), "dy": fmt(size * 1.22)})
        child.text = line
    return node


def wrap_text(text, width, font_size):
    # Wrapping changes whitespace only; the specification retains the exact claim text.
    max_units = max(8, int(width / (font_size * 0.53)))
    lines = []
    for paragraph in str(text).split("\n"):
        lines.extend(textwrap.wrap(paragraph, width=max_units, break_long_words=True,
                                   break_on_hyphens=False) or [""])
    return "\n".join(lines)


def add_layer(root, name, label):
    return ET.SubElement(root, tag("g"), {"id": f"layer-{name}", f"{{{INKSCAPE}}}groupmode": "layer",
                                          f"{{{INKSCAPE}}}label": label})


def validate_sources(spec):
    sources = spec.get("sources")
    if not isinstance(sources, list) or not sources:
        raise ValueError("graphical abstract requires declared sources")
    result = {}
    for source in sources:
        source_id = clean_id(source.get("id"), "source")
        if source_id in result:
            raise ValueError(f"duplicate source ID {source_id}")
        if not source.get("path") or not source.get("locator"):
            raise ValueError(f"source {source_id} needs path and precise locator")
        result[source_id] = source
    return result


def validate_panels(spec, source_ids):
    panels = spec.get("panels")
    if not isinstance(panels, list) or len(panels) != 4:
        raise ValueError("graphical abstract requires exactly four panels")
    canvas = spec.get("canvas", {})
    canvas_width = number(canvas.get("width"), "canvas.width", True)
    canvas_height = number(canvas.get("height"), "canvas.height", True)
    seen_ids, seen_roles, seen_orders = set(), set(), set()
    semantic_ids = set()
    for panel in panels:
        panel_id = clean_id(panel.get("id"), "panel")
        if panel_id in seen_ids:
            raise ValueError(f"duplicate panel ID {panel_id}")
        seen_ids.add(panel_id)
        role = panel.get("role")
        if role not in ROLES or role in seen_roles:
            raise ValueError("panel roles must contain problem, method, results, and conclusion exactly once")
        seen_roles.add(role)
        order = panel.get("reading_order")
        if isinstance(order, bool) or not isinstance(order, int) or order not in {1, 2, 3, 4} or order in seen_orders:
            raise ValueError("reading_order must be a unique permutation of 1, 2, 3, 4")
        seen_orders.add(order)
        if not isinstance(panel.get("title"), str) or not panel["title"].strip():
            raise ValueError(f"panel {panel_id} needs a nonempty title")
        if not panel.get("source_ids") or not set(panel["source_ids"]) <= source_ids:
            raise ValueError(f"panel {panel_id} has missing or undeclared source_ids")
        for key in ("x", "y", "width", "height"):
            panel[key] = number(panel.get(key), f"panel {panel_id}.{key}", key in {"width", "height"})
        if panel["x"] < 0 or panel["y"] < 0 or panel["x"] + panel["width"] > canvas_width or panel["y"] + panel["height"] > canvas_height:
            raise ValueError(f"panel {panel_id} extends outside the canvas")
        claims = panel.get("claims", [])
        if not isinstance(claims, list):
            raise ValueError(f"panel {panel_id} claims must be an array")
        if not claims and not panel.get("component"):
            raise ValueError(f"panel {panel_id} needs a component or at least one source-bound claim")
        for claim in claims:
            claim_id = clean_id(claim.get("id"), f"panel {panel_id} claim")
            if claim_id in semantic_ids:
                raise ValueError(f"duplicate semantic element ID {claim_id}")
            semantic_ids.add(claim_id)
            if not isinstance(claim.get("text"), str) or not claim["text"].strip():
                raise ValueError(f"claim {claim_id} needs nonempty text")
            if not claim.get("source_ids") or not set(claim["source_ids"]) <= source_ids:
                raise ValueError(f"claim {claim_id} has missing or undeclared source_ids")
        if panel_id in semantic_ids:
            raise ValueError(f"panel ID collides with claim ID {panel_id}")
        semantic_ids.add(panel_id)
    for index, first in enumerate(panels):
        for second in panels[index + 1:]:
            overlaps = (first["x"] < second["x"] + second["width"] and first["x"] + first["width"] > second["x"] and
                        first["y"] < second["y"] + second["height"] and first["y"] + first["height"] > second["y"])
            if overlaps:
                raise ValueError(f"panels {first['id']} and {second['id']} overlap")
    return sorted(panels, key=lambda item: item["reading_order"]), semantic_ids


def prefix_child_tree(child_root, panel_id):
    id_map = {}
    for element in child_root.iter():
        if element.tag.rsplit("}", 1)[-1].lower() == "image":
            raise ValueError(f"component {panel_id} contains raster artwork; use an editable vector component")
        for attribute in element.attrib:
            if attribute.startswith("on") or element.tag.rsplit("}", 1)[-1].lower() == "script":
                raise ValueError(f"component {panel_id} contains active content")
        old_id = element.get("id")
        if old_id:
            if old_id in id_map:
                raise ValueError(f"component {panel_id} contains duplicate XML ID {old_id}")
            id_map[old_id] = f"{panel_id}--{old_id}"
    for element in child_root.iter():
        if element.get("id"):
            element.set("id", id_map[element.get("id")])
        for attribute, value in list(element.attrib.items()):
            updated = URL_RE.sub(lambda match: f"url(#{id_map.get(match.group(1), match.group(1))})", value)
            if attribute in {"href", f"{{{XLINK}}}href"}:
                if updated.startswith("#"):
                    target = updated[1:]
                    updated = "#" + id_map.get(target, target)
                elif updated and not updated.startswith("data:"):
                    raise ValueError(f"component {panel_id} contains an external resource reference")
            if attribute in {"aria-labelledby", "aria-describedby"}:
                updated = " ".join(id_map.get(item, item) for item in updated.split())
            element.set(attribute, updated)
        if element.text:
            for old_id, new_id in sorted(id_map.items(), key=lambda item: -len(item[0])):
                element.text = re.sub(rf"#{re.escape(old_id)}(?![A-Za-z0-9_.-])", f"#{new_id}", element.text)
    return id_map


def component_elements(panel, component, child_spec, child_manifest, child_evidence):
    records = []
    locators = {}
    for collection, key in (("entities", "entity_id"), ("interfaces", "interface_id"),
                            ("relations", "relation_id"), ("data_mappings", "element_id")):
        for item in child_evidence.get(collection, []):
            locators[item.get(key)] = item.get("locator")
    if component["kind"] == "chart":
        mapping_id = clean_id(panel.get("data_element_id"), f"panel {panel['id']} data_element_id")
        records.append({"element_id": mapping_id, "kind": "data_mapping", "panel_id": panel["id"],
                        "source_ids": child_manifest.get("source_ids", []), "locator": locators.get(mapping_id)})
        return records
    if panel.get("data_element_id") is not None:
        raise ValueError(f"nonchart panel {panel['id']} cannot declare data_element_id")
    for entity in child_manifest.get("entities", []):
        records.append({"element_id": entity["id"], "kind": "entity", "panel_id": panel["id"],
                        "source_ids": entity.get("source_ids", []), "locator": locators.get(entity["id"])})
        for port in entity.get("ports", []):
            records.append({"element_id": port["id"], "kind": "interface", "panel_id": panel["id"],
                            "source_ids": port.get("source_ids", []), "locator": locators.get(port["id"])})
    for relation in child_manifest.get("relations", []):
        records.append({"element_id": relation["id"], "kind": "relation", "panel_id": panel["id"],
                        "source_ids": relation.get("source_ids", []), "locator": locators.get(relation["id"])})
    for collection in ("groups", "lanes"):
        for item in child_manifest.get(collection, []):
            records.append({"element_id": item["id"], "kind": collection[:-1], "panel_id": panel["id"],
                            "source_ids": item.get("source_ids", []),
                            "locator": f"{collection} declaration in child specification for panel {panel['id']}"})
    for annotation in child_spec.get("annotations", []):
        if annotation.get("role", "scientific") not in {"panel_label", "navigation", "decorative"}:
            records.append({"element_id": annotation["id"], "kind": "annotation", "panel_id": panel["id"],
                            "source_ids": annotation.get("source_ids", []),
                            "locator": f"scientific annotation in child specification for panel {panel['id']}"})
    return records


def build(spec, spec_path):
    if spec.get("abstract_type") != "graphical_abstract":
        raise ValueError("abstract_type must be graphical_abstract")
    sources = validate_sources(spec)
    panels, semantic_ids = validate_panels(spec, set(sources))
    canvas = spec["canvas"]
    width, height = float(canvas["width"]), float(canvas["height"])
    font = spec.get("font", {})
    family = str(font.get("family", "Arial, Helvetica, sans-serif"))
    title_size = number(font.get("title_size", 28), "font.title_size", True)
    panel_title_size = number(font.get("panel_title_size", 19), "font.panel_title_size", True)
    claim_size = number(font.get("claim_size", 15), "font.claim_size", True)
    minimum_font = number(spec.get("min_effective_font_size", 8), "min_effective_font_size", True)
    order_size = max(16.0, minimum_font)
    for label, size in (("title", title_size), ("panel title", panel_title_size), ("claim", claim_size), ("reading-order badge", order_size)):
        if size < minimum_font:
            raise ValueError(f"{label} effective font size {size} is below required {minimum_font}")
    root = ET.Element(tag("svg"), {"width": fmt(width), "height": fmt(height),
                                   "viewBox": f"0 0 {fmt(width)} {fmt(height)}", "version": "1.1",
                                   "role": "img", "aria-labelledby": "abstract-title abstract-description",
                                   "data-abstract-type": "graphical_abstract"})
    ET.SubElement(root, tag("title"), {"id": "abstract-title"}).text = str(spec.get("title", "Graphical abstract"))
    ET.SubElement(root, tag("desc"), {"id": "abstract-description"}).text = str(spec.get("description", "Source-bound four-panel graphical abstract"))
    add_layer(root, "background", "Background")
    background = root.find(f"{{{SVG}}}g[@id='layer-background']")
    ET.SubElement(background, tag("rect"), {"id": "abstract-background", "x": "0", "y": "0",
                                            "width": fmt(width), "height": fmt(height),
                                            "fill": str(canvas.get("background", "#ffffff"))})
    title_layer = add_layer(root, "title", "Accessible title")
    wrapped_title = wrap_text(str(spec.get("title", "Graphical abstract")), width - 72, title_size)
    title_bottom = 48 + (len(wrapped_title.split("\n")) - 1) * title_size * 1.22
    if title_bottom + 18 > min(panel["y"] for panel in panels):
        raise ValueError("abstract title overlaps the panel region; shorten it or increase the title-to-panel spacing")
    add_text(title_layer, "abstract-title-text", wrapped_title,
             36, 48, title_size, family, weight="bold")
    panel_layer = add_layer(root, "panels", "Problem method results conclusion panels")
    component_layer = add_layer(root, "components", "Editable vector components")
    claim_layer = add_layer(root, "claims", "Source-bound panel claims")
    warnings, component_records, abstract_elements = [], [], []

    for panel in panels:
        panel_id = panel["id"]
        x, y, w, h = (panel[key] for key in ("x", "y", "width", "height"))
        panel_group = ET.SubElement(panel_layer, tag("g"), {"id": f"abstract-panel-{panel_id}",
                    "data-panel-id": panel_id, "data-panel-role": panel["role"],
                    "data-reading-order": str(panel["reading_order"]),
                    "data-source-ids": " ".join(panel["source_ids"])})
        ET.SubElement(panel_group, tag("rect"), {"id": f"abstract-panel-{panel_id}-boundary",
                    "x": fmt(x), "y": fmt(y), "width": fmt(w), "height": fmt(h), "rx": "12",
                    "fill": str(panel.get("fill", "#F7F9FC")), "stroke": str(panel.get("stroke", "#61738A")),
                    "stroke-width": "1.4"})
        badge_radius = max(15.0, order_size * 0.95)
        ET.SubElement(panel_group, tag("circle"), {"id": f"abstract-panel-{panel_id}-order-badge",
                    "cx": fmt(x + 24), "cy": fmt(y + 27), "r": fmt(badge_radius), "fill": "#243B53",
                    "data-reading-order-for": panel_id})
        add_text(panel_group, f"abstract-panel-{panel_id}-order", str(panel["reading_order"]),
                 x + 24, y + 27 + order_size * 0.4375, order_size, family, anchor="middle", weight="bold", color="#ffffff",
                 extra={"data-reading-order": str(panel["reading_order"])})
        wrapped_panel_title = wrap_text(panel["title"], w - 66, panel_title_size)
        panel_title_lines = len(wrapped_panel_title.split("\n"))
        header_height = max(54, 54 + (panel_title_lines - 1) * panel_title_size * 1.22)
        add_text(panel_group, f"abstract-panel-{panel_id}-title", wrapped_panel_title, x + 48, y + 34,
                 panel_title_size, family, weight="bold", source_ids=panel["source_ids"])
        abstract_elements.append({"element_id": panel_id, "kind": "abstract_panel", "panel_id": panel_id,
                                  "source_ids": panel["source_ids"]})
        claims = panel.get("claims", [])
        claim_area = number(panel.get("claim_area", max(54, 44 * len(claims))), f"panel {panel_id}.claim_area", True)
        if claim_area + header_height + 14 >= h:
            raise ValueError(f"panel {panel_id} leaves no usable component area")
        claim_y = y + h - claim_area + 24
        for claim in claims:
            wrapped = wrap_text(claim["text"], w - 34, claim_size)
            line_count = len(wrapped.split("\n"))
            claim_bottom = claim_y + (line_count - 1) * claim_size * 1.22
            if claim_bottom > y + h - 10:
                raise ValueError(f"claim {claim['id']} overflows panel {panel_id}; increase claim_area/panel height or shorten the source-faithful claim")
            add_text(claim_layer, f"abstract-claim-{claim['id']}", wrapped, x + 17, claim_y,
                     claim_size, family, source_ids=claim["source_ids"],
                     extra={"data-claim-id": claim["id"], "data-panel-id": panel_id})
            abstract_elements.append({"element_id": claim["id"], "kind": "claim", "panel_id": panel_id,
                                      "source_ids": claim["source_ids"]})
            claim_y = claim_bottom + 32
        component = panel.get("component")
        if not component:
            continue
        kind = component.get("kind")
        if kind not in {"route", "schematic", "chart"}:
            raise ValueError(f"panel {panel_id} component kind must be route, schematic, or chart")
        base = spec_path.parent
        svg_path = resolve(component.get("svg", ""), base)
        manifest_path = resolve(component.get("manifest", ""), base)
        child_spec_path = resolve(component.get("spec", ""), base)
        child_raw = svg_path.read_bytes()
        child_manifest, _ = load_json(manifest_path)
        child_spec, child_spec_raw = load_json(child_spec_path)
        if child_manifest.get("status") != "complete":
            raise ValueError(f"component build manifest is not complete for panel {panel_id}")
        expected_hash = child_manifest.get("svg_sha256") or child_manifest.get("output_sha256")
        if expected_hash != sha256_bytes(child_raw):
            raise ValueError(f"component manifest does not match current SVG for panel {panel_id}")
        if child_manifest.get("spec_sha256") != sha256_bytes(child_spec_raw):
            raise ValueError(f"component manifest does not match current specification for panel {panel_id}")
        child_root = ET.fromstring(child_raw)
        view_box = child_root.get("viewBox")
        if not view_box or len(view_box.replace(",", " ").split()) != 4:
            raise ValueError(f"component {panel_id} needs a four-value SVG viewBox")
        content_x, content_y = x + 14, y + header_height
        content_w, content_h = w - 28, h - claim_area - header_height - 14
        if content_w <= 0 or content_h <= 0:
            raise ValueError(f"panel {panel_id} has no positive component area after title and claims")
        view_x, view_y, view_w, view_h = (float(item) for item in view_box.replace(",", " ").split())
        if view_w <= 0 or view_h <= 0:
            raise ValueError(f"component {panel_id} has an invalid viewBox")
        effective_scale = min(content_w / view_w, content_h / view_h)
        child_font_sizes = [size for _, size in text_font_sizes(child_root)]
        effective_minimum = min(child_font_sizes, default=minimum_font) * effective_scale
        if effective_minimum < minimum_font:
            raise ValueError(f"component {panel_id} effective font size {effective_minimum:.2f} is below required {minimum_font}; enlarge the panel/component area or rebuild the child with larger fonts")
        prefix_child_tree(child_root, panel_id)
        nested = ET.SubElement(component_layer, tag("svg"), {"id": f"abstract-component-{panel_id}",
                    "x": fmt(content_x), "y": fmt(content_y), "width": fmt(content_w), "height": fmt(content_h),
                    "viewBox": view_box, "preserveAspectRatio": "xMidYMid meet", "overflow": "hidden",
                    "data-panel-id": panel_id, "data-component-kind": kind,
                    "data-source-svg-sha256": sha256_bytes(child_raw)})
        for child in list(child_root):
            nested.append(child)
        evidence_path = resolve(component.get("evidence", ""), base)
        child_evidence, _ = load_json(evidence_path)
        child_elements = component_elements(panel, component, child_spec, child_manifest, child_evidence)
        for record in child_elements:
            if record["element_id"] in semantic_ids:
                raise ValueError(f"duplicate semantic element ID across abstract: {record['element_id']}")
            semantic_ids.add(record["element_id"])
            if not record["source_ids"] or not set(record["source_ids"]) <= set(sources):
                raise ValueError(f"component element {record['element_id']} has missing or undeclared source IDs")
            abstract_elements.append(record)
        component_record = {"panel_id": panel_id, "kind": kind, "svg": str(svg_path),
                            "svg_sha256": sha256_bytes(child_raw), "manifest": str(manifest_path),
                            "manifest_sha256": sha256(manifest_path), "spec": str(child_spec_path),
                            "spec_sha256": sha256_bytes(child_spec_raw), "evidence": str(evidence_path),
                            "evidence_sha256": sha256(evidence_path),
                            "data_element_id": panel.get("data_element_id"),
                            "effective_scale": effective_scale, "minimum_effective_font_size": effective_minimum,
                            "audits": []}
        for raw_audit in component.get("audits", []):
            audit_path = resolve(raw_audit, base)
            component_record["audits"].append({"path": str(audit_path), "sha256": sha256(audit_path)})
        component_records.append(component_record)
    ET.indent(root, space="  ")
    xml_bytes = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    ids = [element.get("id") for element in ET.fromstring(xml_bytes).iter() if element.get("id")]
    duplicates = sorted({item for item in ids if ids.count(item) > 1})
    if duplicates:
        raise ValueError(f"generated abstract contains duplicate XML IDs: {duplicates[:20]}")
    return xml_bytes, {"abstract_type": "graphical_abstract", "panels": [
        {"id": panel["id"], "role": panel["role"], "reading_order": panel["reading_order"],
         "title": panel["title"], "source_ids": panel["source_ids"]} for panel in panels],
        "components": component_records, "abstract_elements": abstract_elements,
        "element_count": len(abstract_elements), "warnings": warnings,
        "visual_check": "required; inspect latest composed PNG and PDF, not only child previews"}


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
        if len({spec_path, output, manifest_path}) != 3:
            raise ValueError("specification, output, and manifest must be distinct")
        spec, spec_raw = load_json(spec_path)
        protected_inputs = [spec_path]
        for panel in spec.get("panels", []):
            component = panel.get("component", {})
            for key in ("svg", "manifest", "spec", "evidence"):
                if component.get(key):
                    protected_inputs.append(resolve(component[key], spec_path.parent))
            protected_inputs.extend(resolve(item, spec_path.parent) for item in component.get("audits", []))
        for protected in protected_inputs:
            for target_name, target in (("output", output), ("manifest", manifest_path)):
                if target == protected or (target.exists() and protected.exists() and os.path.samefile(target, protected)):
                    raise ValueError(f"{target_name} must not overwrite or alias component input {protected}")
        if output.exists() and manifest_path.exists() and os.path.samefile(output, manifest_path):
            raise ValueError("output and manifest refer to the same file")
        xml_bytes, manifest_data = build(spec, spec_path)
        if sha256(spec_path) != sha256_bytes(spec_raw):
            raise ValueError("abstract specification changed during composition")
        output.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(xml_bytes)
        manifest = {"status": "complete", "specification": str(spec_path),
                    "spec_sha256": sha256_bytes(spec_raw), "editable_source": str(output),
                    "svg_sha256": sha256_bytes(xml_bytes), "sources": spec["sources"],
                    "runtime": {"python": platform.python_version()}, **manifest_data}
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        for warning in manifest_data["warnings"]:
            print(f"warning: {warning}", file=sys.stderr)
        print(json.dumps({"status": "complete", "svg": str(output), "manifest": str(manifest_path),
                          "elements": manifest_data["element_count"], "warnings": len(manifest_data["warnings"])}))
        return 0
    except (OSError, ValueError, KeyError, TypeError, ET.ParseError, json.JSONDecodeError, UnicodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
