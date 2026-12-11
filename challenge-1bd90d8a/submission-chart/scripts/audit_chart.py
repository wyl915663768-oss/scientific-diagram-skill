#!/usr/bin/env python3
"""Independently audit source rows, chart specification, SVG glyphs, and manifest."""

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_json(path):
    value = json.loads(Path(path).read_bytes().decode("utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON root must be an object: {path}")
    return value


def read_rows(path):
    path = Path(path)
    if path.suffix.lower() == ".json":
        rows = json.loads(path.read_bytes().decode("utf-8"))
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise ValueError("JSON data must be an array of row objects")
        locators = [f"JSON array[{index}]" for index in range(len(rows))]
    elif path.suffix.lower() in {".csv", ".tsv"}:
        delimiter = "\t" if path.suffix.lower() == ".tsv" else ","
        rows = list(csv.DictReader(path.read_bytes().decode("utf-8-sig").splitlines(), delimiter=delimiter))
        locators = [f"{path.name} row {index}" for index in range(2, len(rows) + 2)]
    else:
        raise ValueError("data must be CSV, TSV, or JSON")
    if not rows:
        raise ValueError("source data contains no rows")
    return rows, locators


def finite(value, field, locator):
    parsed = float(value)
    if not math.isfinite(parsed):
        raise ValueError(f"{locator}: nonfinite {field}")
    return parsed


def same_number(actual, expected):
    try:
        return math.isclose(float(actual), float(expected), rel_tol=0.0, abs_tol=1e-12)
    except (TypeError, ValueError):
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", required=True)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--svg", required=True)
    parser.add_argument("--edit-manifest", help="Optional ID-addressed edit manifest for the final edited SVG")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    errors = []
    warnings = []
    details = {}
    try:
        spec = load_json(args.spec)
        manifest = load_json(args.manifest)
        svg_path = Path(args.svg).resolve()
        spec_path = Path(args.spec).resolve()
        data_path = Path(manifest.get("data", "")).resolve()
        if manifest.get("spec_sha256") != sha256(spec_path):
            errors.append("specification hash differs from manifest")
        if manifest.get("data_sha256") != sha256(data_path):
            errors.append("source data hash differs from manifest; data may have changed after plotting")
        if args.edit_manifest:
            edit_manifest = load_json(args.edit_manifest)
            if edit_manifest.get("source_sha256_before") != manifest.get("output_sha256"):
                errors.append("edit source hash does not match the plotted SVG manifest")
            if edit_manifest.get("output_sha256") != sha256(svg_path):
                errors.append("edited SVG hash differs from edit manifest")
        elif manifest.get("output_sha256") != sha256(svg_path):
            errors.append("SVG hash differs from manifest; supply the ID-addressed edit manifest for a final edited artifact")
        if manifest.get("transform") != "none; row-level plotting only":
            errors.append("unexpected or undeclared data transformation")

        rows, locators = read_rows(data_path)
        if manifest.get("row_count") != len(rows):
            errors.append("manifest row count differs from source data")
        chart_type = spec.get("chart_type")
        if chart_type not in {"bar", "line", "scatter"}:
            errors.append(f"unsupported chart type {chart_type!r}")
        x_field = spec.get("x")
        y_field = spec.get("y")
        category_field = spec.get("category")
        error_field = spec.get("y_error")
        x_type = spec.get("x_type", "category" if chart_type == "bar" else "numeric")
        if error_field and not spec.get("error_label"):
            errors.append("error field lacks an explicit error_label")

        prepared = []
        for index, (row, locator) in enumerate(zip(rows, locators), start=1):
            for field in {x_field, y_field} | ({category_field} if category_field else set()) | ({error_field} if error_field else set()):
                if field not in row:
                    errors.append(f"{locator}: missing field {field}")
            x_value = finite(row[x_field], x_field, locator) if x_type == "numeric" else str(row[x_field])
            y_value = finite(row[y_field], y_field, locator)
            error_value = finite(row[error_field], error_field, locator) if error_field else None
            if error_value is not None and error_value < 0:
                errors.append(f"{locator}: negative error value")
            prepared.append({
                "source_record": index, "source_locator": locator,
                "x": x_value, "y": y_value, "y_error": error_value,
                "category": str(row[category_field]) if category_field else "__single__",
            })
        observed = list(dict.fromkeys(item["category"] for item in prepared))
        declared_categories = manifest.get("categories", [])
        if [str(item.get("value")) for item in declared_categories] != observed:
            errors.append("manifest category order or membership differs from source data")
        if len({item.get("label") for item in declared_categories}) != len(declared_categories):
            errors.append("legend labels are not one-to-one with displayed categories")

        expected = {}
        for series_index, category in enumerate(observed):
            series = [item for item in prepared if item["category"] == category]
            for item_index, item in enumerate(series):
                glyph_id = f"series-{series_index}" if chart_type == "line" else f"glyph-{series_index}-{item_index}"
                expected[item["source_record"]] = {**item, "glyph_id": glyph_id,
                                                   "series_id": f"series-{series_index}"}
        actual_mappings = manifest.get("row_mappings")
        if not isinstance(actual_mappings, list):
            errors.append("manifest row_mappings must be an array")
            actual_mappings = []
        actual_by_record = {}
        for mapping in actual_mappings:
            record = mapping.get("source_record")
            if record in actual_by_record:
                errors.append(f"duplicate manifest mapping for source record {record}")
            actual_by_record[record] = mapping
        if set(actual_by_record) != set(expected):
            errors.append(f"row mapping coverage mismatch: missing={sorted(set(expected)-set(actual_by_record))}, extra={sorted(set(actual_by_record)-set(expected))}")
        for record in sorted(set(expected) & set(actual_by_record)):
            wanted = expected[record]
            got = actual_by_record[record]
            for field in ("source_locator", "category", "glyph_id", "series_id"):
                if got.get(field) != wanted[field]:
                    errors.append(f"source record {record}: {field} differs from independent reconstruction")
            for field in ("x", "y", "y_error"):
                if wanted[field] is None:
                    if got.get(field) is not None:
                        errors.append(f"source record {record}: unexpected {field}")
                elif not same_number(got.get(field), wanted[field]):
                    errors.append(f"source record {record}: {field} differs from source value")

        raw_svg = svg_path.read_bytes()
        root = ET.fromstring(raw_svg)
        ids = [element.get("id") for element in root.iter() if element.get("id")]
        if len(ids) != len(set(ids)):
            errors.append("duplicate SVG element IDs")
        elements = {element.get("id"): element for element in root.iter() if element.get("id")}
        source_ids = set(spec.get("source_ids", []))
        if set(root.get("data-source-ids", "").split()) != source_ids:
            errors.append("SVG root source IDs differ from specification")
        for record, wanted in expected.items():
            element = elements.get(wanted["glyph_id"])
            if element is None:
                errors.append(f"source record {record}: mapped glyph {wanted['glyph_id']} absent from SVG")
                continue
            locators_on_glyph = [item.strip() for item in element.get("data-source-locators", "").split("|")]
            if wanted["source_locator"] not in locators_on_glyph:
                errors.append(f"source record {record}: glyph lacks reverse source locator")
            if str(record) not in element.get("data-source-records", "").split():
                errors.append(f"source record {record}: glyph lacks reverse source record")
            if element.get("data-category") != wanted["category"]:
                errors.append(f"source record {record}: glyph category mismatch")
        svg_text = " ".join(" ".join(root.itertext()).split())
        for label in (spec.get("x_label", x_field), spec.get("y_label", y_field), spec.get("title")):
            if label is not None and str(label) not in svg_text:
                errors.append(f"declared label absent from editable SVG text: {label!r}")
        for category in declared_categories:
            if len(declared_categories) > 1 and str(category.get("label")) not in svg_text:
                errors.append(f"legend label absent from SVG text: {category.get('label')!r}")
        if chart_type == "bar":
            for x_value in dict.fromkeys(item["x"] for item in prepared):
                if str(x_value) not in svg_text:
                    errors.append(f"source categorical x tick absent from SVG text: {x_value!r}")
        for unit, label_field in ((spec.get("x_unit"), "x_label"), (spec.get("y_unit"), "y_label")):
            if unit and unit not in str(spec.get(label_field, "")):
                errors.append(f"declared unit {unit!r} absent from {label_field}")
        text_count = sum(1 for element in root.iter() if element.tag.rsplit("}", 1)[-1] == "text")
        image_count = sum(1 for element in root.iter() if element.tag.rsplit("}", 1)[-1] == "image")
        if text_count == 0:
            errors.append("SVG has no editable text elements")
        if image_count:
            errors.append("SVG contains raster image elements")
        details = {
            "source_rows": len(rows), "mapped_rows": len(actual_mappings),
            "categories": observed, "mapped_glyphs": len({item.get("glyph_id") for item in actual_mappings}),
            "editable_text_elements": text_count, "raster_images": image_count,
            "data_sha256": sha256(data_path), "svg_sha256": sha256(svg_path),
        }
        report = {
            "status": "passed" if not errors else "failed",
            "errors": errors, "warnings": warnings, "details": details,
            "scope": "Bidirectional source-row/field/glyph consistency and SVG editability; chart-type appropriateness, statistical validity, and rendered visual quality require separate review.",
        }
    except Exception as exc:
        report = {"status": "failed", "errors": errors + [f"chart audit could not read or interpret inputs: {exc}"], "warnings": warnings, "details": details}
    try:
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except OSError as exc:
        print(f"error: cannot write audit report: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"status": report["status"], "errors": len(report["errors"]), "warnings": len(report["warnings"]), "report": str(output)}))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
