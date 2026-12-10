#!/usr/bin/env python3
"""Render a source-data chart to editable SVG plus PNG/PDF previews.

Reads observations directly from CSV; never imputes, aggregates, normalizes or
invents values. Supports an optional series column, numeric or categorical x,
and an optional error column. A mapping JSON links every plotted point/bar to
its original CSV line, series, colour and marker.

Usage:
  python3 render_chart.py --csv data.csv --x time --y response --series group \
    --kind line --title "Measured response" --xlabel "Time (h)" \
    --ylabel "Response (unit)" --source "source.pdf, Table 2" \
    --out /app/output/figure03
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.metadata
import json
import math
import sys
from pathlib import Path

COLORS = ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#000000"]
MARKERS = ["o", "s", "^", "D", "v", "P", "X"]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def number(value: str, column: str, line: int) -> float:
    try:
        result = float(value)
    except ValueError as exc:
        raise ValueError(f"Non-numeric {column!r} at CSV line {line}: {value!r}") from exc
    if not math.isfinite(result):
        raise ValueError(f"Non-finite {column!r} at CSV line {line}")
    return result


def read_data(args) -> tuple[list[dict], list[str]]:
    path = args.csv
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        required = [args.x, args.y] + ([args.series] if args.series else []) + ([args.error] if args.error else [])
        if not reader.fieldnames:
            raise ValueError("CSV has no header")
        missing = [name for name in required if name not in reader.fieldnames]
        if missing:
            raise ValueError(f"CSV lacks required columns: {missing}; available: {reader.fieldnames}")
        rows: list[dict] = []
        series_order: list[str] = []
        for line, raw in enumerate(reader, 2):
            for name in required:
                if not (raw.get(name) or "").strip():
                    raise ValueError(f"Missing {name!r} at CSV line {line}; no imputation is performed")
            x_raw = raw[args.x].strip()
            y_raw = raw[args.y].strip()
            error_raw = raw[args.error].strip() if args.error else None
            series = raw[args.series].strip() if args.series else args.y
            if series not in series_order:
                series_order.append(series)
            rows.append({
                "line": line, "x_raw": x_raw, "y_raw": y_raw, "y": number(y_raw, args.y, line),
                "series": series,
                "error_raw": error_raw,
                "error": number(error_raw, args.error, line) if args.error else None,
            })
            if rows[-1]["error"] is not None and rows[-1]["error"] < 0:
                raise ValueError(f"Negative error magnitude at CSV line {line}; error values must be non-negative")
    if not rows:
        raise ValueError("CSV contains no observations")
    if len(series_order) > len(COLORS):
        raise ValueError(f"At most {len(COLORS)} series are supported without an explicit expanded palette")
    return rows, series_order


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", required=True, type=Path)
    parser.add_argument("--x", required=True)
    parser.add_argument("--y", required=True)
    parser.add_argument("--series")
    parser.add_argument("--error")
    parser.add_argument("--kind", required=True, choices=("scatter", "line", "bar"))
    parser.add_argument("--title", required=True)
    parser.add_argument("--xlabel", required=True, help="Include the source unit when applicable")
    parser.add_argument("--ylabel", required=True, help="Include the source unit when applicable")
    parser.add_argument("--source", required=True, help="Source file and page/table/row extraction location")
    parser.add_argument("--out", required=True, type=Path, help="Output basename without extension")
    parser.add_argument("--width-mm", type=float, default=180)
    parser.add_argument("--height-mm", type=float, default=120)
    parser.add_argument("--dpi", type=int, default=300)
    args = parser.parse_args()
    if args.dpi < 300:
        raise ValueError("Use at least 300 dpi; use 600 for line-art requirements")
    if args.width_mm <= 0 or args.height_mm <= 0:
        raise ValueError("Figure dimensions must be positive")

    rows, series_order = read_data(args)
    numeric_x = args.kind != "bar"
    x_values: dict[str, float] = {}
    if numeric_x:
        try:
            for row in rows:
                x_values[row["x_raw"]] = number(row["x_raw"], args.x, row["line"])
        except ValueError:
            # Categorical x is legitimate for categorical scatter/line plots; the
            # mapping records this choice instead of silently treating text as numbers.
            numeric_x = False
            x_values = {}
    categories = list(dict.fromkeys(row["x_raw"] for row in rows))
    if args.kind == "bar":
        seen: set[tuple[str, str]] = set()
        for row in rows:
            key = (row["x_raw"], row["series"])
            if key in seen:
                raise ValueError(
                    f"Repeated bar category/series pair {key!r}; bars would overlap. "
                    "Use scatter/line for replicate observations or provide a source-authorized summary table."
                )
            seen.add(key)
    if not numeric_x:
        x_values = {label: float(i) for i, label in enumerate(categories)}

    try:
        import matplotlib
        matplotlib.use("Agg")
        matplotlib.rcParams.update({"svg.fonttype": "none", "pdf.fonttype": 42,
                                    "ps.fonttype": 42, "font.family": "sans-serif",
                                    "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"]})
        import matplotlib.pyplot as plt
    except ImportError as exc:
        raise ValueError("matplotlib is required for chart SVG/PNG/PDF export") from exc

    fig, ax = plt.subplots(figsize=(args.width_mm / 25.4, args.height_mm / 25.4),
                           dpi=args.dpi, constrained_layout=True)
    mapping: list[dict] = []
    for index, series in enumerate(series_order):
        selected = [row for row in rows if row["series"] == series]
        if args.kind == "line":
            selected.sort(key=lambda row: x_values[row["x_raw"]])
        xs = [x_values[row["x_raw"]] for row in selected]
        ys = [row["y"] for row in selected]
        errors = [row["error"] for row in selected] if args.error else None
        color, marker = COLORS[index], MARKERS[index]
        label = series if args.series else None
        if args.kind == "bar":
            # Categorical bars are grouped by series without changing source values.
            category_index = {name: i for i, name in enumerate(categories)}
            group_width = 0.8 / len(series_order)
            positions = [category_index[row["x_raw"]] - 0.4 + group_width * (index + 0.5) for row in selected]
            ax.bar(positions, ys, width=group_width, yerr=errors, color=color,
                   edgecolor="#333333", linewidth=0.5, label=label, capsize=2)
        elif args.kind == "line":
            ax.errorbar(xs, ys, yerr=errors, color=color, marker=marker, linewidth=1.2,
                        markersize=4, label=label, capsize=2)
        else:
            ax.errorbar(xs, ys, yerr=errors, color=color, marker=marker, linestyle="none",
                        markersize=4, label=label, capsize=2)
        for row, xpos in zip(selected, positions if args.kind == "bar" else xs):
            mapping.append({"csv_line": row["line"], "x": row["x_raw"], "x_coordinate": xpos,
                            "y_source_text": row["y_raw"], "y_plotted_numeric": row["y"],
                            "error_source_text": row["error_raw"], "error_plotted_numeric": row["error"],
                            "series": row["series"],
                            "color": color, "marker": marker})

    if not numeric_x or args.kind == "bar":
        ax.set_xticks(range(len(categories)), categories)
    if args.series:
        ax.legend(frameon=False, fontsize=8, title=None)
    ax.set_title(args.title, fontsize=11, fontweight="bold")
    ax.set_xlabel(args.xlabel, fontsize=9)
    ax.set_ylabel(args.ylabel, fontsize=9)
    ax.tick_params(labelsize=8, width=0.6)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#dddddd", linewidth=0.5, alpha=0.7)
    ax.set_axisbelow(True)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    paths = {fmt: args.out.with_suffix(f".{fmt}") for fmt in ("svg", "png", "pdf")}
    fig.savefig(paths["svg"], format="svg")
    fig.savefig(paths["png"], format="png", dpi=args.dpi)
    fig.savefig(paths["pdf"], format="pdf")
    plt.close(fig)
    report = {
        "schema": "source-chart/v1", "source_csv": args.csv.name,
        "source_csv_sha256": sha256(args.csv), "source_reference": args.source,
        "kind": args.kind, "x_axis": "numeric" if numeric_x else "categorical",
        "observation_count": len(rows), "series": series_order,
        "legend_count": len(series_order) if args.series else 0,
        "transformations": "none; line observations ordered by x for plotting; CSV row numbers retained",
        "outputs": {key: path.name for key, path in paths.items()},
        "runtime": {"python": sys.version.split()[0],
                    "matplotlib": importlib.metadata.version("matplotlib")},
        "mapping": mapping,
    }
    args.out.with_suffix(".mapping.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "mapping"},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, csv.Error) as exc:
        print(f"render_chart: {exc}", file=sys.stderr)
        raise SystemExit(2)
