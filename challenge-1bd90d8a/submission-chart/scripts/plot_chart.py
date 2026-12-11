#!/usr/bin/env python3
"""Plot row-level source data as editable SVG with bidirectional glyph mappings."""

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import platform
import sys
import warnings
import xml.etree.ElementTree as ET

ET.register_namespace("", "http://www.w3.org/2000/svg")
ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def read_rows(path):
    raw = path.read_bytes()
    if path.suffix.lower() == ".json":
        rows = json.loads(raw.decode("utf-8"))
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise ValueError("JSON data must be an array of row objects")
        locators = [f"JSON array[{index}]" for index in range(len(rows))]
    elif path.suffix.lower() in {".csv", ".tsv"}:
        delimiter = "\t" if path.suffix.lower() == ".tsv" else ","
        text = raw.decode("utf-8-sig")
        rows = list(csv.DictReader(text.splitlines(), delimiter=delimiter))
        locators = [f"{path.name} row {index}" for index in range(2, len(rows) + 2)]
    else:
        raise ValueError("data must be CSV, TSV, or JSON")
    if not rows:
        raise ValueError("source data contains no rows")
    return rows, locators, raw


def finite(value, field, locator):
    try:
        parsed = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{locator}: {field} is not numeric: {value!r}") from exc
    if not math.isfinite(parsed):
        raise ValueError(f"{locator}: {field} is not finite")
    return parsed


def positive_number(value, label, allow_zero=False):
    try:
        parsed = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be numeric") from exc
    lower_ok = parsed >= 0 if allow_zero else parsed > 0
    if not math.isfinite(parsed) or not lower_ok:
        comparator = "nonnegative" if allow_zero else "positive"
        raise ValueError(f"{label} must be {comparator} and finite")
    return parsed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--manifest", required=True)
    args = parser.parse_args()
    try:
        spec_path = Path(args.spec).resolve()
        spec_raw = spec_path.read_bytes()
        spec = json.loads(spec_raw.decode("utf-8"))
        source_ids = spec.get("source_ids")
        if not isinstance(source_ids, list) or not source_ids or any(not isinstance(item, str) or not item for item in source_ids):
            raise ValueError("source_ids must be a nonempty string array")
        data_path = Path(spec["data"])
        if not data_path.is_absolute():
            data_path = spec_path.parent / data_path
        rows, locators, data_raw = read_rows(data_path)
        chart_type = spec.get("chart_type")
        if chart_type not in {"bar", "line", "scatter"}:
            raise ValueError("chart_type must be bar, line, or scatter")
        x_field = spec["x"]
        y_field = spec["y"]
        category_field = spec.get("category")
        error_field = spec.get("y_error")
        required = {x_field, y_field} | ({category_field} if category_field else set()) | ({error_field} if error_field else set())
        missing_columns = sorted(required - set(rows[0]))
        if missing_columns:
            raise ValueError(f"missing data columns: {missing_columns}")
        if error_field and (not isinstance(spec.get("error_label"), str) or not spec["error_label"].strip()):
            raise ValueError("error_label is required when y_error is used; do not infer SD/SE/CI meaning")
        x_type = spec.get("x_type", "category" if chart_type == "bar" else "numeric")
        if x_type not in {"category", "numeric"}:
            raise ValueError("x_type must be category or numeric")
        x_scale = spec.get("x_scale", "linear")
        y_scale = spec.get("y_scale", "linear")
        if x_scale not in {"linear", "log"} or y_scale not in {"linear", "log"}:
            raise ValueError("x_scale and y_scale must be linear or log")

        prepared = []
        for index, (row, locator) in enumerate(zip(rows, locators), start=1):
            absent = required - set(row)
            if absent:
                raise ValueError(f"{locator}: missing fields {sorted(absent)}")
            x_value = finite(row[x_field], x_field, locator) if x_type == "numeric" else str(row[x_field])
            if x_type == "category" and not x_value:
                raise ValueError(f"{locator}: empty categorical x value")
            category = str(row[category_field]) if category_field else "__single__"
            if not category:
                raise ValueError(f"{locator}: empty category")
            y_value = finite(row[y_field], y_field, locator)
            error_value = positive_number(row[error_field], f"{locator} {error_field}", allow_zero=True) if error_field else None
            if x_scale == "log" and x_type == "numeric" and x_value <= 0:
                raise ValueError(f"{locator}: log x scale requires positive x values")
            if y_scale == "log" and y_value <= 0:
                raise ValueError(f"{locator}: log y scale requires positive y values")
            prepared.append({
                "source_record": index, "source_locator": locator,
                "x": x_value, "y": y_value, "y_error": error_value, "category": category,
            })

        observed = list(dict.fromkeys(item["category"] for item in prepared))
        mappings = spec.get("categories")
        if mappings is not None:
            if not isinstance(mappings, list) or any(not isinstance(item, dict) for item in mappings):
                raise ValueError("categories must be an array of objects")
            mapped_values = [str(item.get("value")) for item in mappings]
            if len(mapped_values) != len(set(mapped_values)):
                raise ValueError("duplicate category mapping")
            if set(mapped_values) != set(observed):
                raise ValueError(f"category/data mismatch: data={observed}, mapping={mapped_values}")
            mapping_by_value = {str(item["value"]): item for item in mappings}
        else:
            default_colors = ["#4477AA", "#CC6677", "#117733", "#AA4499", "#88CCEE", "#DDCC77", "#332288", "#44AA99"]
            mapping_by_value = {value: {"value": value, "label": value, "color": default_colors[i % len(default_colors)], "marker": "o"} for i, value in enumerate(observed)}
        ordered = observed

        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            import numpy as np
        except ImportError as exc:
            raise RuntimeError(f"chart generation requires existing Matplotlib and NumPy: {exc}") from exc
        matplotlib.rcParams["svg.fonttype"] = "none"
        matplotlib.rcParams["svg.hashsalt"] = "source-value-chart"
        matplotlib.rcParams["pdf.fonttype"] = 42
        figure_spec = spec.get("figure", {})
        width = positive_number(figure_spec.get("width", 6.4), "figure.width")
        height = positive_number(figure_spec.get("height", 4.2), "figure.height")
        dpi = positive_number(figure_spec.get("dpi", 300), "figure.dpi")
        if spec.get("font_family"):
            matplotlib.rcParams["font.family"] = spec["font_family"]
        style = spec.get("style", {})
        line_width = positive_number(style.get("line_width", 1.8), "style.line_width")
        marker_size = positive_number(style.get("marker_size", 5), "style.marker_size")
        error_cap_size = positive_number(style.get("error_cap_size", 3), "style.error_cap_size", allow_zero=True)
        figure, axis = plt.subplots(figsize=(width, height), dpi=dpi)
        axis.set_xscale(x_scale)
        axis.set_yscale(y_scale)
        row_mappings = []
        series_glyph_ids = {category: [] for category in ordered}

        if chart_type == "bar":
            x_values = list(dict.fromkeys(item["x"] for item in prepared))
            x_positions = {value: index for index, value in enumerate(x_values)}
            bar_width = 0.8 / len(ordered)
            for series_index, category in enumerate(ordered):
                series = [item for item in prepared if item["category"] == category]
                seen = [item["x"] for item in series]
                if len(seen) != len(set(seen)):
                    raise ValueError(f"bar series {category!r} has repeated x rows; supply aggregated data or request an explicit statistic")
                positions = [x_positions[item["x"]] - 0.4 + bar_width * (series_index + 0.5) for item in series]
                mapping = mapping_by_value[category]
                errors = [item["y_error"] for item in series] if error_field else None
                container = axis.bar(positions, [item["y"] for item in series], width=bar_width,
                                     yerr=errors, capsize=error_cap_size if error_field else 0,
                                     color=mapping.get("color", "#4477AA"), label=mapping.get("label", category))
                for item_index, (patch, item) in enumerate(zip(container.patches, series)):
                    glyph_id = f"glyph-{series_index}-{item_index}"
                    patch.set_gid(glyph_id)
                    series_glyph_ids[category].append(glyph_id)
                    row_mappings.append({**item, "glyph_id": glyph_id, "series_id": f"series-{series_index}"})
            axis.set_xticks(range(len(x_values)), [str(value) for value in x_values])
        elif chart_type == "line":
            for series_index, category in enumerate(ordered):
                series = [item for item in prepared if item["category"] == category]
                mapping = mapping_by_value[category]
                xs = [item["x"] for item in series]
                ys = [item["y"] for item in series]
                options = {"color": mapping.get("color", "#4477AA"), "label": mapping.get("label", category), "marker": mapping.get("marker", "o")}
                if error_field:
                    container = axis.errorbar(xs, ys, yerr=[item["y_error"] for item in series], linewidth=line_width,
                                              markersize=marker_size, capsize=error_cap_size, **options)
                    artist = container.lines[0]
                else:
                    artist = axis.plot(xs, ys, linewidth=line_width, markersize=marker_size, **options)[0]
                glyph_id = f"series-{series_index}"
                artist.set_gid(glyph_id)
                series_glyph_ids[category].append(glyph_id)
                for item in series:
                    row_mappings.append({**item, "glyph_id": glyph_id, "series_id": glyph_id})
        else:
            for series_index, category in enumerate(ordered):
                series = [item for item in prepared if item["category"] == category]
                mapping = mapping_by_value[category]
                for item_index, item in enumerate(series):
                    options = {"color": mapping.get("color", "#4477AA"), "marker": mapping.get("marker", "o")}
                    if item_index == 0:
                        options["label"] = mapping.get("label", category)
                    artist = axis.scatter([item["x"]], [item["y"]], s=marker_size ** 2, **options)
                    glyph_id = f"glyph-{series_index}-{item_index}"
                    artist.set_gid(glyph_id)
                    series_glyph_ids[category].append(glyph_id)
                    if error_field:
                        axis.errorbar([item["x"]], [item["y"]], yerr=[item["y_error"]], fmt="none",
                                      ecolor=mapping.get("color", "#4477AA"), capsize=error_cap_size)
                    row_mappings.append({**item, "glyph_id": glyph_id, "series_id": f"series-{series_index}"})

        axis.set_xlabel(spec.get("x_label", x_field), fontsize=positive_number(style.get("axis_label_size", 10), "axis_label_size"))
        axis.set_ylabel(spec.get("y_label", y_field), fontsize=positive_number(style.get("axis_label_size", 10), "axis_label_size"))
        axis.tick_params(labelsize=positive_number(style.get("tick_label_size", 9), "tick_label_size"))
        if spec.get("title") is not None:
            axis.set_title(str(spec["title"]), fontsize=positive_number(style.get("title_size", 11), "title_size"))
        if category_field or len(ordered) > 1:
            axis.legend(frameon=False, fontsize=positive_number(style.get("legend_size", 9), "legend_size"))
        axis.spines[["top", "right"]].set_visible(False)
        figure.tight_layout()
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            figure.savefig(output, format="svg", metadata={"Date": None})
        plt.close(figure)

        tree = ET.parse(output)
        root = tree.getroot()
        root.set("data-source-ids", " ".join(source_ids))
        root.set("data-chart-type", chart_type)
        root.set("data-x-field", x_field)
        root.set("data-y-field", y_field)
        if category_field:
            root.set("data-category-field", category_field)
        if error_field:
            root.set("data-y-error-field", error_field)
            root.set("data-error-label", spec["error_label"])
        elements = {element.get("id"): element for element in root.iter() if element.get("id")}
        mappings_by_glyph = {}
        for mapping in row_mappings:
            mappings_by_glyph.setdefault(mapping["glyph_id"], []).append(mapping)
        for glyph_id, glyph_mappings in mappings_by_glyph.items():
            element = elements.get(glyph_id)
            if element is None:
                raise RuntimeError(f"SVG renderer did not preserve glyph ID {glyph_id}")
            element.set("data-source-ids", " ".join(source_ids))
            element.set("data-category", glyph_mappings[0]["category"])
            element.set("data-source-records", " ".join(str(item["source_record"]) for item in glyph_mappings))
            element.set("data-source-locators", " | ".join(item["source_locator"] for item in glyph_mappings))
        for series_index, category in enumerate(ordered):
            element = elements.get(f"series-{series_index}")
            if element is not None:
                element.set("data-source-ids", " ".join(source_ids))
                element.set("data-category", category)
        tree.write(output, encoding="utf-8", xml_declaration=True)
        warning_messages = [str(item.message) for item in caught]
        manifest = {
            "status": "complete", "specification": str(spec_path), "spec_sha256": sha256(spec_raw),
            "data": str(data_path.resolve()), "data_sha256": sha256(data_raw),
            "output": str(output.resolve()), "output_sha256": sha256(output.read_bytes()),
            "row_count": len(prepared), "chart_type": chart_type,
            "mapping": {"x": x_field, "y": y_field, "category": category_field, "y_error": error_field,
                        "error_label": spec.get("error_label"), "x_type": x_type, "x_scale": x_scale, "y_scale": y_scale},
            "categories": [mapping_by_value[value] for value in ordered],
            "series_glyph_ids": series_glyph_ids,
            "row_mappings": row_mappings,
            "source_ids": source_ids, "data_locator": spec.get("data_locator"),
            "transform": "none; row-level plotting only", "warnings": warning_messages,
            "runtime": {"python": platform.python_version(), "matplotlib": matplotlib.__version__, "numpy": np.__version__},
            "visual_check": "required; not performed by plotter"
        }
        manifest_path = Path(args.manifest)
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"status": "complete", "output": str(output), "rows": len(prepared), "glyph_mappings": len(row_mappings), "warnings": warning_messages}))
        return 0
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, json.JSONDecodeError, UnicodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
