#!/usr/bin/env python3
"""Shared independent checks for standalone and composed source-data charts."""

import csv
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def normalize_text(value):
    return re.sub(r"\s+", " ", str(value)).strip()


def resolve(raw_path, base):
    path = Path(raw_path)
    return path.resolve() if path.is_absolute() else (base / path).resolve()


def compare_sources(element_id, expected, actual, errors):
    if set(expected or []) != set(actual or []):
        errors.append(f"{element_id} source_ids differ between evidence and chart artifacts")


def read_data_rows(path):
    if path.suffix.lower() == ".json":
        rows = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise ValueError("chart JSON data must be an array of row objects")
        return rows
    delimiter = "\t" if path.suffix.lower() == ".tsv" else ","
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter=delimiter)
        if not reader.fieldnames:
            raise ValueError("chart data has no header")
        return list(reader)


def data_row_count(path):
    return len(read_data_rows(path))


def audit_chart(panel, child_spec, child_manifest, mappings, evidence_sources, source_base, errors,
                svg_path=None):
    """Append chart errors; panel needs id and may optionally specify data_element_id."""
    panel_id = panel.get("id", "chart")
    mapping_id = panel.get("data_element_id") or child_spec.get("data_element_id")
    if mapping_id is None and len(mappings) == 1:
        mapping_id = next(iter(mappings))
    mapping = mappings.get(mapping_id)
    if mapping is None:
        errors.append(f"chart {panel_id} lacks evidence data_mapping {mapping_id}")
        return
    compare_sources(mapping_id, mapping.get("source_ids"), child_manifest.get("source_ids"), errors)
    expected_fields = {key: child_spec.get(key) for key in ("x", "y", "category", "color_field", "size_field") if child_spec.get(key)}
    expected_fields = {("color" if key == "color_field" else "size" if key == "size_field" else key): value
                       for key, value in expected_fields.items()}
    if mapping.get("fields") != expected_fields:
        errors.append(f"data mapping {mapping_id} fields differ from chart specification")
    actual_mapping = child_manifest.get("mapping", {})
    if any(actual_mapping.get(key) != value for key, value in expected_fields.items()):
        errors.append(f"data mapping {mapping_id} fields differ from chart manifest")
    if child_manifest.get("row_count", -1) < 1:
        errors.append(f"chart {panel_id} manifest has no positive source row_count")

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
    if not isinstance(units, dict):
        units = {}
    if mapping.get("unit") and "y" not in units:
        units = dict(units, y=mapping["unit"])
    declared_units = child_spec.get("units", {})
    if not isinstance(declared_units, dict):
        errors.append(f"chart {panel_id} specification units must be an object")
        declared_units = {}
    for axis_name, unit in declared_units.items():
        if units.get(axis_name) != unit:
            errors.append(f"data mapping {mapping_id} lacks the specification's {axis_name}-unit")
    for axis_name, unit in units.items():
        if axis_name not in {"x", "y", "color", "size"} or not isinstance(unit, str) or not unit.strip():
            errors.append(f"data mapping {mapping_id} has an invalid encoding unit")
            continue
        if axis_name in declared_units and declared_units[axis_name] != unit:
            errors.append(f"data mapping {mapping_id} {axis_name}-unit differs from chart specification")
        default_field = child_spec.get(f"{axis_name}_field") if axis_name in {"color", "size"} else child_spec.get(axis_name)
        label = child_spec.get(f"{axis_name}_label", default_field or "")
        if unit not in str(label):
            errors.append(f"chart {axis_name} label omits source unit {unit}")

    default_channel = "length" if child_spec.get("chart_type") == "bar" else "position"
    expected_channel = mapping.get("visual_channel")
    if expected_channel and expected_channel != default_channel:
        errors.append(f"data mapping {mapping_id} visual_channel {expected_channel} is not the implemented {default_channel} encoding")
    implemented_channels = child_manifest.get("visual_channels", [default_channel])
    if "visual_channels" in mapping and mapping["visual_channels"] != implemented_channels:
        errors.append(f"data mapping {mapping_id} visual_channels differ from chart manifest")
    elif (child_spec.get("color_field") or child_spec.get("size_field")) and "visual_channels" not in mapping:
        errors.append(f"data mapping {mapping_id} must declare visual_channels for quantitative brightness/area encodings")
    quantitative = child_manifest.get("quantitative_encodings", {})
    for encoding, channel in (("color", "brightness"), ("size", "area")):
        field = child_spec.get(f"{encoding}_field")
        record = quantitative.get(encoding) if isinstance(quantitative, dict) else None
        if field:
            if channel not in implemented_channels or not isinstance(record, dict):
                errors.append(f"chart {panel_id} lacks its declared {channel} encoding")
                continue
            if record.get("field") != field or record.get("scale") != "linear":
                errors.append(f"chart {panel_id} {encoding} field/scale differs from specification")
            domain = record.get("domain")
            expected_domain = child_spec.get(f"{encoding}_domain")
            if expected_domain is None:
                try:
                    source_data_path = resolve(child_manifest.get("data", ""), Path(child_manifest.get("specification", ".")).parent)
                    observed = [float(row[field]) for row in read_data_rows(source_data_path)]
                    expected_domain = [min(observed), max(observed)]
                except (KeyError, TypeError, ValueError):
                    expected_domain = None
            if (not isinstance(domain, list) or len(domain) != 2 or
                    any(not isinstance(value, (int, float)) for value in domain) or domain[1] <= domain[0]):
                errors.append(f"chart {panel_id} {encoding} domain is missing or invalid")
            elif domain != expected_domain:
                errors.append(f"chart {panel_id} {encoding} domain differs from specification/source rows")
            if encoding == "size":
                area_range = record.get("marker_area_range")
                if (not isinstance(area_range, list) or len(area_range) != 2 or
                        any(not isinstance(value, (int, float)) or value <= 0 for value in area_range) or area_range[1] <= area_range[0]):
                    errors.append(f"chart {panel_id} marker area range is missing or invalid")
                elif area_range != child_spec.get("size_range", [36, 360]):
                    errors.append(f"chart {panel_id} marker area range differs from specification")
        elif record is not None:
            errors.append(f"chart {panel_id} manifest has an undeclared {encoding} encoding")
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
        errors.append(f"chart data file/hash is stale for {panel_id}")
    else:
        try:
            actual_rows = data_row_count(data_path)
            if actual_rows != child_manifest.get("row_count"):
                errors.append(f"chart {panel_id} row_count differs from the actual source data")
        except (OSError, ValueError, json.JSONDecodeError, UnicodeError, csv.Error) as exc:
            errors.append(f"chart {panel_id} data cannot be independently parsed: {exc}")
        declared_paths = {resolve(evidence_sources[source_id]["path"], source_base)
                          for source_id in child_manifest.get("source_ids", []) if source_id in evidence_sources}
        if declared_paths and data_path not in declared_paths:
            errors.append(f"chart data file is not the declared evidence source for {panel_id}")

    if svg_path is not None:
        try:
            root = ET.parse(svg_path).getroot()
            if root.get("data-chart-type") != child_spec.get("chart_type"):
                errors.append(f"chart {panel_id} SVG chart type differs from specification")
            if root.get("data-source-ids", "").split() != child_manifest.get("source_ids", []):
                errors.append(f"chart {panel_id} SVG source metadata differs from manifest")
            for encoding in ("category", "color", "size"):
                expected = child_spec.get(encoding if encoding == "category" else f"{encoding}_field")
                attribute = f"data-{encoding}-field"
                if expected and root.get(attribute) != expected:
                    errors.append(f"chart {panel_id} SVG {attribute} differs from specification")
            visible = normalize_text(" ".join(root.itertext()))
            for key in ("x_label", "y_label", "color_label", "size_label", "title"):
                value = child_spec.get(key)
                if value is not None and normalize_text(value) not in visible:
                    errors.append(f"chart {panel_id} SVG omits declared {key}")
            for category in categories:
                label = normalize_text(category.get("label", category.get("value", "")))
                if label and label not in visible:
                    errors.append(f"chart {panel_id} SVG legend omits category {label}")
        except (OSError, ET.ParseError) as exc:
            errors.append(f"chart {panel_id} SVG cannot be parsed: {exc}")
