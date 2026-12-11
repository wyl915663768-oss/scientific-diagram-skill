# Declarative chart, schematic, editing, and export interfaces

## Source-data chart specification

`plot_chart.py` supports row-level bar, line, and scatter plots without statistical processing. Example:

```json
{
  "data": "/input/measurements.csv",
  "chart_type": "bar",
  "x": "time",
  "y": "response",
  "y_error": "sd",
  "error_label": "SD as stated in the source",
  "category": "treatment",
  "x_type": "category",
  "x_scale": "linear",
  "y_scale": "linear",
  "x_label": "Time (h)",
  "y_label": "Response (source unit)",
  "x_unit": "h",
  "y_unit": "source unit",
  "title": "a",
  "categories": [
    {"value": "control", "label": "Control", "color": "#4477AA", "marker": "o"},
    {"value": "treated", "label": "Treated", "color": "#CC6677", "marker": "s"}
  ],
  "source_ids": ["S1"],
  "data_locator": "measurements.csv, all rows",
  "figure": {"width": 6.4, "height": 4.2, "dpi": 300},
  "font_family": "Arial",
  "style": {
    "axis_label_size": 10,
    "tick_label_size": 9,
    "title_size": 11,
    "legend_size": 9,
    "line_width": 1.8,
    "marker_size": 5,
    "error_cap_size": 3
  }
}
```

CSV, TSV, and JSON arrays of row objects are accepted. Relative `data` paths resolve from the specification directory. `category` is optional for a single series. `x_type` defaults to `category` for bars and `numeric` for line/scatter. `x_scale` and `y_scale` accept `linear` or `log`; log values must be positive.

`y_error` is optional and names an existing source field. Values must be finite and nonnegative. When present, `error_label` is required so SD/SE/CI or another meaning is not inferred. This Skill draws source-provided errors but does not compute them.

When `categories` is declared, every observed category must have exactly one mapping and no unused mapping is allowed. Labels should be one-to-one for unambiguous legends. Numeric x/y fields must be finite; missing/non-numeric values fail explicitly. No aggregation, imputation, smoothing, normalization, or row dropping is performed. Bar charts reject repeated x values within a series rather than silently averaging them; supply already aggregated source data when bars represent aggregates.

Matplotlib retains SVG text (`svg.fonttype = none`) and uses TrueType PDF fonts when exported through Matplotlib. The preferred final PNG/PDF route is the common SVG exporter so the same source is checked across formats.

### Row/glyph mapping contract

The chart manifest contains `row_mappings`, one record per source row:

```json
{
  "source_record": 1,
  "source_locator": "measurements.csv row 2",
  "x": "0",
  "y": 1.2,
  "y_error": 0.1,
  "category": "control",
  "glyph_id": "glyph-0-0",
  "series_id": "series-0"
}
```

Bars and scatter points use `glyph-{series_index}-{item_index}`. Line rows share `series-{series_index}`. SVG glyph elements carry `data-source-ids`, `data-category`, `data-source-records`, and `data-source-locators`; line series therefore map back to multiple source rows. The manifest also records actual input/specification/SVG hashes, category mappings, row counts, field mappings, scales, runtime versions, and warnings.

Run the independent audit after plotting:

```bash
python3 scripts/audit_chart.py \
  --spec chart.spec.json --manifest chart-manifest.json \
  --svg chart.svg --output chart-audit.json
```

After ID-addressed editing, add `--edit-manifest chart-edit-manifest.json` and point `--svg` to the final edited file. The audit then verifies the original-to-edited hash chain and rechecks all source mappings.

## Schematic specification

`build_schematic.py` accepts explicit coordinates in SVG user units. It deliberately does not infer topology or perform scientific auto-layout.

```json
{
  "schema_version": "1.0",
  "title": "Accessible figure title",
  "description": "Short accessible description",
  "canvas": {"width": 1000, "height": 600, "background": "#ffffff"},
  "font": {"family": "Arial, Helvetica, sans-serif", "size": 20},
  "groups": [
    {"id": "compartment-a", "label": "Compartment A", "x": 40, "y": 70,
     "width": 920, "height": 410, "contains": ["entity-a", "entity-b"], "source_ids": ["S2"]}
  ],
  "nodes": [
    {"id": "entity-a", "label": "Entity A", "x": 140, "y": 180,
     "width": 180, "height": 80, "shape": "rounded_rect", "group": "compartment-a", "source_ids": ["S2"]},
    {"id": "entity-b", "label": "Entity B", "x": 650, "y": 180,
     "width": 180, "height": 80, "shape": "rounded_rect", "group": "compartment-a", "source_ids": ["S2"]}
  ],
  "edges": [
    {"id": "relation-1", "from": "entity-a", "to": "entity-b",
     "relation": "activation", "label": "condition or qualifier", "source_ids": ["S2"]}
  ],
  "annotations": [
    {"id": "panel-a", "text": "a", "x": 30, "y": 35, "role": "panel_label"}
  ],
  "legend": [
    {"id": "legend-activation", "label": "Activation", "relation": "activation"}
  ],
  "sources": [
    {"id": "S2", "path": "paper.pdf", "locator": "Fig. 3", "version": null}
  ]
}
```

Supported node shapes are `rounded_rect`, `rect`, `ellipse`, and `process`. Supported relations are:

- `activation`: solid directed line with arrowhead;
- `inhibition`: solid directed line with terminal perpendicular bar;
- `association`: undirected solid line;
- `transition`: dashed directed line with arrowhead;
- `transport`: directed line with open arrowhead;
- `causal`: directed line with arrowhead when causation is supported but no specific regulatory sign is established.

Use containment through `groups[].contains` and `nodes[].group`, not a relation edge. Every group, node, edge, and scientific annotation needs declared source IDs. Optional node styles include `fill`, `stroke`, `text_color`, and `font_size`. Optional edge fields include `label`, `color`, `stroke_width`, `curve`, and `label_offset`. Labels may contain `\n`; each line remains a `<tspan>`. IDs receive SVG prefixes and source references use `data-source-ids`.

## Existing SVG edit operations

`edit_svg.py` accepts:

```json
{
  "operations": [
    {
      "op": "set_text", "id": "node-entity-a-label",
      "text": "Corrected label", "reason": "Match source terminology", "source_ids": ["S2"]
    },
    {
      "op": "set_attribute", "id": "glyph-0-0",
      "name": "fill", "value": "#2255AA",
      "reason": "Requested style encoding", "source_ids": ["S1"]
    },
    {
      "op": "remove_attribute", "id": "note-temporary",
      "name": "display", "reason": "Restore requested annotation"
    }
  ]
}
```

Every operation requires a nonempty `reason`; scientific changes should declare `source_ids`. `set_attribute` accepts a namespaced name such as `inkscape:label` when declared. Event handlers, scripts, external URLs, and element-ID changes are rejected. The tool checks that the original hash is unchanged and no existing element ID disappears. It records old/new values and source/output hashes.

Structural preservation does not guarantee correct scientific editing. Rerun the chart audit where applicable, inspect the new preview, and update evidence/change records.

## Export interface

```bash
python3 scripts/export_svg.py --input figure.svg --output-dir . \
  --basename figure --png --pdf --dpi 300 --report export-report.json
```

Renderer resolution order is CairoSVG, Inkscape, then `rsvg-convert`, unless `SVG_RENDERER` names `cairosvg`, `inkscape`, or `rsvg-convert`. Explicit selection of an unavailable renderer fails rather than silently falling back. At least one of `--png` or `--pdf` is required. The report records actual commands or renderer versions, exit status, file sizes, hashes, probe errors, and export errors.

The delivery audit reads PNG dimensions directly and checks PDF structure. Use external specialized checks for CMYK, EPS/TIFF, exact journal dimensions, transparency, and font licensing/embedding when required. Do not infer those properties from a file extension.
