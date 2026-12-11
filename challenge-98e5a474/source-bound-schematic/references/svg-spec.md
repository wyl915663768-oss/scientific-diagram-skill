# Declarative SVG, editing, chart, and export interfaces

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
    {
      "id": "compartment-a", "label": "Compartment A",
      "x": 40, "y": 70, "width": 920, "height": 410,
      "contains": ["entity-a", "entity-b"], "source_ids": ["S1"]
    }
  ],
  "nodes": [
    {
      "id": "entity-a", "label": "Entity A", "x": 140, "y": 180,
      "width": 180, "height": 80, "shape": "rounded_rect",
      "group": "compartment-a", "source_ids": ["S1"]
    },
    {
      "id": "entity-b", "label": "Entity B", "x": 650, "y": 180,
      "width": 180, "height": 80, "shape": "rounded_rect",
      "group": "compartment-a", "source_ids": ["S1"]
    }
  ],
  "edges": [
    {
      "id": "relation-1", "from": "entity-a", "to": "entity-b",
      "relation": "activation", "label": "condition or qualifier",
      "source_ids": ["S1"]
    }
  ],
  "annotations": [
    {"id": "panel-a", "text": "a", "x": 30, "y": 35, "role": "panel_label"}
  ],
  "legend": [
    {"id": "legend-activation", "label": "Activation", "relation": "activation"}
  ],
  "sources": [
    {"id": "S1", "path": "paper.pdf", "locator": "Fig. 3", "version": null}
  ]
}
```

Supported node shapes are `rounded_rect`, `rect`, `ellipse`, and `process`. Supported relations are:

- `activation`: solid directed line with arrowhead;
- `inhibition`: solid directed line with terminal perpendicular bar;
- `association`: undirected solid line;
- `transition`: dashed directed line with arrowhead;
- `transport`: directed line with open arrowhead;
- `causal`: directed line with arrowhead when the evidence supports causation but not a specific regulatory sign.

Use containment through `groups[].contains` and `nodes[].group`, not a relation edge. `contains` must list exactly the intended members. Each node with `group` must also appear in that group's `contains` list. Every source needs a stable `id`, actual `path`, and precise `locator`; use `version: null` when no version is available. Every group, node, and edge needs at least one declared `source_id`. Panel labels and purely navigational annotations may omit evidence; scientific annotations must include `source_ids`.

Optional node style fields are `fill`, `stroke`, `text_color`, and `font_size`. Optional edge fields are `label`, `color`, `stroke_width`, `curve` (`0` for straight; nonzero for a quadratic bend), and `label_offset`. Optional annotation fields are `font_size`, `color`, `anchor`, `weight`, and `source_ids`. Keep styling consistent and source-independent.

Labels may contain `\n`; each line remains a `<tspan>`. IDs become SVG IDs with prefixes (`node-`, `edge-`, `group-`, `note-`) to avoid collisions. Source references are space-separated in `data-source-ids`. The manifest contains the topology, source mapping, hashes, and layout warnings.

## Existing SVG edit operations

`edit_svg.py` accepts:

```json
{
  "operations": [
    {
      "op": "set_text", "id": "node-entity-a-label",
      "text": "Corrected label", "reason": "Match source terminology",
      "source_ids": ["S1"]
    },
    {
      "op": "set_attribute", "id": "edge-relation-1",
      "name": "stroke", "value": "#b2182b",
      "reason": "Requested encoding", "source_ids": ["S1"]
    },
    {
      "op": "remove_attribute", "id": "note-temporary",
      "name": "display", "reason": "Restore requested annotation"
    }
  ]
}
```

Every operation requires a nonempty `reason`; scientific changes should also declare `source_ids`. `set_attribute` accepts a namespaced name such as `inkscape:label` when the prefix is declared in the source. Event-handler attributes, script elements, and external URL references are rejected. Element IDs cannot be changed. The tool checks that the original hash is unchanged and that no existing element ID disappeared. It records each old/new value and the source/output hashes.

This structural preservation does not guarantee correct scientific editing. Inspect the new rendered preview and update evidence/change records.

## Chart specification

`plot_chart.py` supports bar, line, and scatter plots without statistical processing. Example:

```json
{
  "data": "/input/measurements.csv",
  "chart_type": "line",
  "x": "time",
  "y": "response",
  "category": "treatment",
  "x_label": "Time (h)",
  "y_label": "Response (source unit)",
  "title": "a",
  "categories": [
    {"value": "control", "label": "Control", "color": "#4477AA", "marker": "o"},
    {"value": "treated", "label": "Treated", "color": "#CC6677", "marker": "s"}
  ],
  "source_ids": ["S2"],
  "data_locator": "measurements.csv, all rows",
  "figure": {"width": 6.4, "height": 4.2, "dpi": 300},
  "font_family": "Arial"
}
```

CSV, TSV, and JSON arrays of row objects are accepted. `category` is optional for a single series. When categories are declared, every source category must have exactly one mapping and no unused mapping is allowed. Numeric x/y fields must be finite; missing/non-numeric values fail explicitly rather than being imputed. No aggregation is performed. Bar charts draw grouped row-level positions and allow at most one row per x value within each category/series. Supply already aggregated source data when the requested bars represent aggregates; repeated x rows within a series fail rather than being silently averaged.

Matplotlib is configured to retain SVG text (`svg.fonttype = none`) and use TrueType PDF fonts when exported through Matplotlib. The preferred final PNG/PDF route is still the common SVG exporter so the same source is checked across formats. The chart manifest records input and specification hashes, column mapping, categories, row counts, and runtime version.

## Export interface

```bash
python3 scripts/export_svg.py --input figure.svg --output-dir . \
  --basename figure --png --pdf --dpi 300 --report export-report.json
```

Renderer resolution order is CairoSVG, Inkscape, then `rsvg-convert`, unless `SVG_RENDERER` names `cairosvg`, `inkscape`, or `rsvg-convert`. Explicit Inkscape/`rsvg-convert` selection does not import CairoSVG. During automatic detection, a missing CairoSVG package or Cairo dynamic library is recorded in `renderer_probe_errors` and another available renderer is used. A requested unavailable renderer fails rather than silently falling back. At least one of `--png` or `--pdf` is required. The report records actual commands or renderer versions, exit status, file sizes, hashes, probe errors, and export errors.

The audit reads PNG dimensions directly and checks PDF structure. Use external specialized checks for CMYK, EPS/TIFF, exact journal dimensions, and font licensing/embedding when required. Do not infer those properties from the file extension.
