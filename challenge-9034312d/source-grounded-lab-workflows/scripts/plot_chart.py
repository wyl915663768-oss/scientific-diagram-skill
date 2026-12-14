#!/usr/bin/env python3
"""Plot row-level source data as editable SVG without statistical processing."""

import argparse
import csv
import hashlib
import json
import math
import os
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
    elif path.suffix.lower() in {".csv", ".tsv"}:
        delimiter = "\t" if path.suffix.lower() == ".tsv" else ","
        text = raw.decode("utf-8-sig")
        reader = csv.reader(text.splitlines(), delimiter=delimiter)
        try:
            header = next(reader)
        except StopIteration as exc:
            raise ValueError("source data has no header") from exc
        if any(not field for field in header) or len(header) != len(set(header)):
            raise ValueError("CSV/TSV headers must be nonempty and unique")
        rows = list(csv.DictReader(text.splitlines(), delimiter=delimiter))
        if any(None in row or any(value is None for value in row.values()) for row in rows):
            raise ValueError("CSV/TSV rows must match the header without missing or extra fields")
    else:
        raise ValueError("data must be CSV, TSV, or JSON")
    if not rows:
        raise ValueError("source data contains no rows")
    return rows, raw


def finite(value, field, row_number):
    try:
        parsed = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"row {row_number}: {field} is not numeric: {value!r}") from exc
    if not math.isfinite(parsed):
        raise ValueError(f"row {row_number}: {field} is not finite")
    return parsed


def positive_number(value, label):
    try:
        parsed = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(parsed) or parsed <= 0:
        raise ValueError(f"{label} must be positive and finite")
    return parsed


def quantitative_domain(spec, key, values, label):
    declared = spec.get(key)
    if declared is None:
        if not values:
            raise ValueError(f"{label} has no values")
        domain = [min(values), max(values)]
    else:
        if (not isinstance(declared, list) or len(declared) != 2 or
                any(isinstance(item, bool) or not isinstance(item, (int, float)) or not math.isfinite(item) for item in declared)):
            raise ValueError(f"{key} must contain two finite numbers")
        domain = [float(item) for item in declared]
    if domain[1] <= domain[0]:
        raise ValueError(f"{key} must be increasing; constant data need an explicit reviewed domain")
    if any(value < domain[0] or value > domain[1] for value in values):
        raise ValueError(f"{label} values extend outside {key}={domain}")
    return domain


def assert_distinct_paths(named_paths):
    resolved = [(name, Path(path).resolve()) for name, path in named_paths]
    for index, (first_name, first_path) in enumerate(resolved):
        for second_name, second_path in resolved[index + 1:]:
            if first_path == second_path:
                raise ValueError(f"{first_name} and {second_name} must be distinct paths")
            if first_path.exists() and second_path.exists() and os.path.samefile(first_path, second_path):
                raise ValueError(f"{first_name} and {second_name} refer to the same file")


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
        data_path = data_path.resolve()
        output = Path(args.output).resolve()
        manifest_path = Path(args.manifest).resolve()
        assert_distinct_paths((("specification", spec_path), ("data", data_path),
                               ("output", output), ("manifest", manifest_path)))
        rows, data_raw = read_rows(data_path)
        chart_type = spec.get("chart_type")
        if chart_type not in {"bar", "line", "scatter"}:
            raise ValueError("chart_type must be bar, line, or scatter")
        requested_transform = str(spec.get("transform", "none")).strip().lower()
        if requested_transform not in {"", "none"}:
            raise ValueError("source transformation was requested; plot only preserved row-level data or provide an explicit reviewed transformed dataset")
        x_field = spec["x"]
        y_field = spec["y"]
        category_field = spec.get("category")
        color_field = spec.get("color_field")
        size_field = spec.get("size_field")
        if (color_field or size_field) and chart_type != "scatter":
            raise ValueError("continuous color_field/size_field encoding is implemented for scatter charts only")
        required = {x_field, y_field} | ({category_field} if category_field else set()) | ({color_field} if color_field else set()) | ({size_field} if size_field else set())
        missing_columns = sorted(required - set(rows[0]))
        if missing_columns:
            raise ValueError(f"missing data columns: {missing_columns}")
        for index, row in enumerate(rows, start=2):
            absent = required - set(row)
            if absent:
                raise ValueError(f"row {index}: missing fields {sorted(absent)}")
        x_type = spec.get("x_type", "category" if chart_type == "bar" else "numeric")
        if x_type not in {"category", "numeric"}:
            raise ValueError("x_type must be category or numeric")
        prepared = []
        for index, row in enumerate(rows, start=2):
            if x_type == "category" and row[x_field] is None:
                raise ValueError(f"row {index}: null categorical x value")
            x_value = finite(row[x_field], x_field, index) if x_type == "numeric" else str(row[x_field]).strip()
            if x_type == "category" and not x_value:
                raise ValueError(f"row {index}: empty categorical x value")
            if category_field and row[category_field] is None:
                raise ValueError(f"row {index}: null category")
            category = str(row[category_field]).strip() if category_field else "__single__"
            if not category:
                raise ValueError(f"row {index}: empty category")
            item = {"x": x_value, "y": finite(row[y_field], y_field, index), "category": category}
            if color_field:
                item["color_value"] = finite(row[color_field], color_field, index)
            if size_field:
                item["size_value"] = finite(row[size_field], size_field, index)
            prepared.append(item)
        observed = list(dict.fromkeys(item["category"] for item in prepared))
        mappings = spec.get("categories")
        if mappings is not None:
            if not isinstance(mappings, list) or any(not isinstance(item, dict) for item in mappings):
                raise ValueError("categories must be an array of objects")
            mapped_values = [str(item.get("value")) for item in mappings]
            if any(item.get("value") is None or not str(item.get("value")).strip() or
                   not isinstance(item.get("label", item.get("value")), str) or
                   not item.get("label", item.get("value")).strip() for item in mappings):
                raise ValueError("category values and labels must be nonnull, nonblank strings")
            if len(mapped_values) != len(set(mapped_values)):
                raise ValueError("duplicate category mapping")
            if set(mapped_values) != set(observed):
                raise ValueError(f"category/data mismatch: data={observed}, mapping={mapped_values}")
            labels = [item.get("label", item["value"]) for item in mappings]
            default_hatches = ["", "///", "\\\\", "xx", "..", "++", "--", "oo"]
            for index, item in enumerate(mappings):
                if chart_type == "bar":
                    item.setdefault("hatch", default_hatches[index % len(default_hatches)])
            pairs = [(item.get("color", "#4477AA"), item.get("marker", "o"), item.get("hatch", "")) for item in mappings]
            noncolor = [item.get("hatch", "") if chart_type == "bar" else item.get("marker", "o") for item in mappings]
            if len(labels) != len(set(labels)) or len(pairs) != len(set(pairs)):
                raise ValueError("category labels and color/marker/hatch mappings must be one-to-one")
            if len(noncolor) != len(set(noncolor)):
                channel = "hatch" if chart_type == "bar" else "marker"
                raise ValueError(f"categories need unique {channel} values so color is not the only distinguishing channel")
            mapping_by_value = {str(item["value"]): item for item in mappings}
        else:
            default_colors = ["#4477AA", "#CC6677", "#117733", "#AA4499", "#88CCEE", "#DDCC77", "#332288", "#44AA99"]
            default_markers = ["o", "s", "^", "D", "v", "P", "X", "*"]
            default_hatches = ["", "///", "\\\\", "xx", "..", "++", "--", "oo"]
            if len(observed) > len(default_colors):
                raise ValueError("more than eight categories require an explicit, reviewed noncolor encoding and direct-label strategy")
            mapping_by_value = {value: {"value": value, "label": value,
                                        "color": default_colors[i % len(default_colors)],
                                        "marker": default_markers[i % len(default_markers)],
                                        "hatch": default_hatches[i % len(default_hatches)] if chart_type == "bar" else ""}
                                for i, value in enumerate(observed)}
        ordered = mapped_values if mappings is not None else observed
        units = spec.get("units", {})
        if not isinstance(units, dict):
            raise ValueError("units must be an object with optional x/y entries")
        for axis_name, label, active in (
                ("x", spec.get("x_label", x_field), True), ("y", spec.get("y_label", y_field), True),
                ("color", spec.get("color_label", color_field), bool(color_field)),
                ("size", spec.get("size_label", size_field), bool(size_field))):
            unit = units.get(axis_name)
            if unit is not None and (not active or not isinstance(unit, str) or not unit.strip() or unit not in str(label)):
                raise ValueError(f"{axis_name} unit must be nonempty, used by its encoding, and appear in its label")
        if any(key not in {"x", "y", "color", "size"} for key in units):
            raise ValueError("units supports only x, y, color, and size")
        color_domain = quantitative_domain(spec, "color_domain", [item["color_value"] for item in prepared], color_field) if color_field else None
        size_domain = quantitative_domain(spec, "size_domain", [item["size_value"] for item in prepared], size_field) if size_field else None
        size_range = spec.get("size_range", [36, 360])
        if (not isinstance(size_range, list) or len(size_range) != 2 or
                any(isinstance(item, bool) or not isinstance(item, (int, float)) or not math.isfinite(item) or item <= 0 for item in size_range) or
                size_range[1] <= size_range[0]):
            raise ValueError("size_range must contain two increasing positive marker areas")

        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            from matplotlib import font_manager
            import numpy as np
        except ImportError as exc:
            raise RuntimeError(f"chart generation requires existing Matplotlib and NumPy: {exc}") from exc
        matplotlib.rcParams["svg.fonttype"] = "none"
        matplotlib.rcParams["svg.hashsalt"] = "source-bound-schematic"
        matplotlib.rcParams["pdf.fonttype"] = 42
        figure_spec = spec.get("figure", {})
        width = positive_number(figure_spec.get("width", 6.4), "figure.width")
        height = positive_number(figure_spec.get("height", 4.2), "figure.height")
        dpi = positive_number(figure_spec.get("dpi", 300), "figure.dpi")
        requested_font = spec.get("font_family")
        if requested_font:
            matplotlib.rcParams["font.family"] = requested_font
        try:
            font_path = font_manager.findfont(font_manager.FontProperties(family=matplotlib.rcParams["font.family"]),
                                              fallback_to_default=False)
            actual_font = font_manager.FontProperties(fname=font_path).get_name()
        except ValueError as exc:
            raise RuntimeError(f"requested font is unavailable: {requested_font}: {exc}") from exc
        figure, axis = plt.subplots(figsize=(width, height), dpi=dpi)
        series_artists = []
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
                artist = axis.bar(positions, [item["y"] for item in series], width=bar_width,
                                  color=mapping.get("color", "#4477AA"), hatch=mapping.get("hatch", ""),
                                  label=mapping.get("label", category))
                for bar_index, patch in enumerate(artist):
                    patch.set_gid(f"series-{series_index}-bar-{bar_index}")
                series_artists.append((artist, category))
            axis.set_xticks(range(len(x_values)), [str(value) for value in x_values])
        else:
            for category in ordered:
                series = [item for item in prepared if item["category"] == category]
                mapping = mapping_by_value[category]
                xs = [item["x"] for item in series]
                ys = [item["y"] for item in series]
                options = {"label": mapping.get("label", category), "marker": mapping.get("marker", "o")}
                if chart_type == "line":
                    artist = axis.plot(xs, ys, linewidth=1.8, markersize=5,
                                       color=mapping.get("color", "#4477AA"), **options)[0]
                else:
                    if size_field:
                        areas = [size_range[0] + (item["size_value"] - size_domain[0]) /
                                 (size_domain[1] - size_domain[0]) * (size_range[1] - size_range[0]) for item in series]
                    else:
                        areas = 32
                    if color_field:
                        options.update({"c": [item["color_value"] for item in series],
                                        "cmap": spec.get("color_map", "viridis"),
                                        "norm": matplotlib.colors.Normalize(vmin=color_domain[0], vmax=color_domain[1])})
                    else:
                        options["color"] = mapping.get("color", "#4477AA")
                    artist = axis.scatter(xs, ys, s=areas, **options)
                series_artists.append((artist, category))
        for index, (artist, category) in enumerate(series_artists):
            if chart_type != "bar":
                artist.set_gid(f"series-{index}")
            artist.set_label(mapping_by_value[category].get("label", category))
        axis.set_xlabel(spec.get("x_label", x_field))
        axis.set_ylabel(spec.get("y_label", y_field))
        if spec.get("title") is not None:
            axis.set_title(str(spec["title"]))
        category_legend = None
        if category_field or len(ordered) > 1:
            category_legend = axis.legend(frameon=False)
        if color_field:
            scalar_mappable = matplotlib.cm.ScalarMappable(
                norm=matplotlib.colors.Normalize(vmin=color_domain[0], vmax=color_domain[1]),
                cmap=spec.get("color_map", "viridis"))
            colorbar = figure.colorbar(scalar_mappable, ax=axis, pad=0.02)
            colorbar.set_label(spec.get("color_label", color_field))
            colorbar.ax.set_gid("continuous-colorbar")
        if size_field:
            size_legend_values = [size_domain[0], (size_domain[0] + size_domain[1]) / 2, size_domain[1]]
            size_handles = []
            for index, value in enumerate(size_legend_values):
                area = size_range[0] + (value - size_domain[0]) / (size_domain[1] - size_domain[0]) * (size_range[1] - size_range[0])
                handle = axis.scatter([], [], s=area, facecolors="none", edgecolors="#555555",
                                      marker="o", label=f"{value:.3g}")
                handle.set_gid(f"size-legend-{index}")
                size_handles.append(handle)
            if category_legend is not None:
                axis.add_artist(category_legend)
            axis.legend(handles=size_handles, title=spec.get("size_label", size_field),
                        loc="lower right", frameon=False)
        axis.spines[["top", "right"]].set_visible(False)
        figure.tight_layout()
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
        if color_field:
            root.set("data-color-field", color_field)
        if size_field:
            root.set("data-size-field", size_field)
        for index, _ in enumerate(series_artists):
            for element in root.iter():
                element_id = element.get("id", "")
                if element_id == f"series-{index}" or element_id.startswith(f"series-{index}-bar-"):
                    element.set("data-source-ids", " ".join(source_ids))
                    element.set("data-category", ordered[index])
        emitted_ids = [element.get("id") for element in root.iter() if element.get("id")]
        duplicates = sorted({item for item in emitted_ids if emitted_ids.count(item) > 1})
        if duplicates:
            raise ValueError(f"chart SVG contains duplicate IDs: {duplicates[:20]}")
        tree.write(output, encoding="utf-8", xml_declaration=True)
        warning_messages = [str(item.message) for item in caught]
        manifest = {
            "status": "complete", "specification": str(spec_path), "spec_sha256": sha256(spec_raw),
            "data": str(data_path.resolve()), "data_sha256": sha256(data_raw),
            "output": str(output.resolve()), "output_sha256": sha256(output.read_bytes()),
            "row_count": len(prepared), "chart_type": chart_type,
            "mapping": {"x": x_field, "y": y_field, "category": category_field, "x_type": x_type,
                        "color": color_field, "size": size_field},
            "units": units,
            "visual_channels": (["length"] if chart_type == "bar" else ["position"]) + (["brightness"] if color_field else []) + (["area"] if size_field else []),
            "quantitative_encodings": {
                "color": {"field": color_field, "domain": color_domain, "scale": "linear", "color_map": spec.get("color_map", "viridis")} if color_field else None,
                "size": {"field": size_field, "domain": size_domain, "scale": "linear", "marker_area_range": size_range} if size_field else None
            },
            "noncolor_encoding": "hatch" if chart_type == "bar" and len(ordered) > 1 else ("marker" if len(ordered) > 1 else "not_applicable"),
            "categories": [mapping_by_value[value] for value in ordered],
            "source_ids": source_ids, "data_locator": spec.get("data_locator"),
            "transform": "none; row-level plotting only", "warnings": warning_messages,
            "font": {"requested": requested_font, "resolved_family": actual_font, "file": font_path},
            "runtime": {"python": platform.python_version(), "matplotlib": matplotlib.__version__, "numpy": np.__version__},
            "visual_check": "required; not performed by plotter"
        }
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if sha256(spec_path.read_bytes()) != sha256(spec_raw) or sha256(data_path.read_bytes()) != sha256(data_raw):
            raise RuntimeError("specification or source data changed during plotting; refusing success")
        print(json.dumps({"status": "complete", "output": str(output), "rows": len(prepared), "warnings": warning_messages}))
        return 0
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, AttributeError, json.JSONDecodeError, UnicodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
