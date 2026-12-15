# Declarative apparatus, schematic, editing, chart, and export interfaces

## 1. Apparatus and technical-route specification

`layout_route.py` can resolve missing geometry from the declared graph; `build_route.py` accepts the resulting explicit SVG user-unit geometry. Neither infers topology or scientific relations from prose. Run `audit_evidence.py` on the resolved specification before building and `audit_route.py` afterward.

```json
{
  "schema_version": "1.1",
  "route_type": "apparatus | process | technical_route | mixed",
  "title": "Accessible figure title",
  "description": "Short accessible description",
  "canvas": {"width": 1200, "height": 720, "background": "#ffffff"},
  "font": {"family": "Arial, Helvetica, sans-serif", "size": 18},
  "sources": [
    {"id": "S1", "path": "paper.pdf", "locator": "p. 4, Fig. 3 and Methods para. 2", "version": null, "sha256": "optional actual hash"}
  ],
  "lanes": [
    {
      "id": "stage-1", "label": "Source-supported stage", "x": 40, "y": 90,
      "width": 500, "height": 470, "source_ids": ["S1"]
    }
  ],
  "nodes": [
    {
      "id": "pump-1", "label": "Source-supported pump", "kind": "equipment", "symbol": "pump",
      "x": 90, "y": 210, "width": 190, "height": 130, "lane": "stage-1",
      "step_number": null, "detail": "optional source-faithful condition",
      "ports": [
        {"id": "outlet", "label": "outlet", "side": "right", "offset": 0.5,
         "show_label": true, "source_ids": ["S1"]}
      ],
      "source_ids": ["S1"]
    },
    {
      "id": "reactor-1", "label": "Source-supported reactor", "kind": "step",
      "x": 350, "y": 210, "width": 170, "height": 82, "step_number": "1",
      "ports": [
        {"id": "inlet", "label": "inlet", "side": "left", "offset": 0.5,
         "source_ids": ["S1"]}
      ],
      "source_ids": ["S1"]
    }
  ],
  "edges": [
    {
      "id": "flow-1", "from": "pump-1", "to": "reactor-1", "kind": "material",
      "direction": "forward", "from_port": "outlet", "to_port": "inlet",
      "waypoints": [], "label": "optional documented material", "source_ids": ["S1"]
    }
  ],
  "annotations": [
    {"id": "panel-a", "text": "a", "x": 32, "y": 38, "role": "panel_label", "weight": "bold"}
  ],
  "legend": [
    {"id": "legend-material", "kind": "material", "label": "Material flow"}
  ],
  "legend_x": 32,
  "legend_y": 680
}
```

### Deterministic layout and apparatus symbols

For nodes without `x`/`y`, the layout resolver assigns ranks only from declared non-recycle, non-assembly edges, places parallel nodes on separate rows, and preserves every explicit coordinate and dimension. It supports an acyclic main graph and simple exterior recycle routes. Lanes used by automatic placement require explicit geometry. Cyclic main graphs, insufficient space, or routes without a safe candidate fail with a request for explicit geometry. The resolved specification and `layout-report.json` record all generated coordinates and waypoints; rerun the complete evidence/build/export/audit chain from that resolved file.

Optional `node.symbol` is limited to `equipment` and supports `reservoir`, `pump`, `reactor`, `collector`, `valve`, `sensor`, `heater`, and `filter`. Select a symbol only when the source identifies that equipment class. Symbols are grouped editable SVG primitives with `data-symbol`; unknown symbols fail. A symbol does not change node identity, interface semantics, source requirements, or connector geometry. Omit it for an unknown or source-specific device and retain the neutral equipment node.

### Node and lane rules

Supported node kinds are `equipment`, `step`, `decision`, `terminal`, `input`, `output`, `milestone`, and `note`. All scientific nodes and lanes need nonempty `source_ids`. `node.lane` declares membership; the node geometry should lie inside that lane. Pure layout lanes still need evidence for the stage/subsystem they represent.

`step_number` may be an integer or source-faithful string. Numbers must be unique and are rendered as separate editable badges. Null means unnumbered. Do not invent a continuous sequence when the source uses another numbering scheme.

A node's `ports` array distinguishes documented interfaces. Port IDs are unique within the node. `side` is `left`, `right`, `top`, or `bottom`; `offset` is in `[0.05, 0.95]`. Decision-node offsets are projected from the nominal side onto the actual diamond boundary. Rounded-rectangle/pill ports must lie on a straight side segment rather than a rounded corner, otherwise the build fails. Set `show_label: true` only when the interface label is required and readable. Port evidence is inherited through explicit `source_ids`, not guessed from the node.

Optional node style fields are `fill`, `stroke`, `text_color`, `font_size`, and `stroke_width`. Optional lane fields are `fill`, `fill_opacity`, `stroke`, `corner_radius`, and `font_size`. Styling does not establish scientific meaning.

### Edge rules

Supported kinds and default encodings:

| kind | Encoding | Direction |
|---|---|---|
| `material` | solid blue, filled arrow | forward/both as evidenced |
| `energy` | solid orange, filled arrow | forward/both as evidenced |
| `signal` | dashed purple, filled arrow | forward/both as evidenced |
| `assembly` | solid dark gray, no marker | must be `none` |
| `dependency` | dashed gray, open arrow | forward/both as evidenced |
| `waste` | dotted brown, filled arrow | forward/both as evidenced |
| `recycle` | teal dash-dot, filled arrow | forward/both; explicit waypoints required |

`from_port`/`to_port` accept a declared port ID, a side, `auto`, or null. Named ports produce `data-from-interface`/`data-to-interface`. Use `waypoints: [[x, y], ...]` for bends, branches, and return loops. Self-loops and recycle edges require explicit waypoints in the resolved builder input; `layout_route.py` may generate simple recycle routes before this stage. Zero-length segments, out-of-canvas geometry, and any segment passing through a node interior fail; approach the target boundary from outside rather than routing through its body.

If `legend` is supplied, it must contain every used edge kind exactly once and no unused kind. If omitted, default labels are generated for exactly the used kinds. A custom `edge.color` must be consistent across all edges of that kind; the legend uses the actual color and the route audit compares both encodings. Reserve canvas space below/around the topology for the legend.

The manifest records specification/SVG hashes, runtime, sources, entities, interfaces, steps, relations, actual endpoints, waypoints, legend, and layout warnings. Generated edges carry both `data-relation` (encoding kind) and `data-relation-id` (stable evidence ID); ports carry `data-interface-id`. The independent route audit compares these IDs and rejects missing/extra nodes or edges, changed labels, reversed endpoints, missing target markers, assembly arrows, interface mismatches, incorrect port/edge coordinates (including diamond boundaries), node-interior crossings, step-number changes, duplicate generated IDs, stale manifests, and legend mismatches. Layout/build inputs, outputs, and reports must be distinct files, including hardlink aliases; a source hash change during processing fails.

## 2. Biological mechanism/relationship specification

`build_schematic.py` accepts the following schema. The complete runnable biological example is `assets/example_pathway_spec.json` with `example_pathway_evidence.json` and `example_pathway_source.md`; all are synthetic interface fixtures.

```json
{
  "schema_version": "2.0",
  "title": "Accessible figure title",
  "description": "Short accessible description",
  "canvas": {"width": 1200, "height": 760, "background": "#FFFFFF"},
  "font": {"family": "Arial, Helvetica, sans-serif", "size": 19},
  "groups": [
    {"id": "cytosol", "label": "Cytosol", "x": 40, "y": 320, "width": 570, "height": 250,
     "contains": ["kinase"], "source_ids": ["S1"]}
  ],
  "membranes": [
    {"id": "plasma_membrane", "label": "Plasma membrane", "orientation": "horizontal",
     "x": 40, "y": 240, "width": 1120, "height": 60, "source_ids": ["S1"]}
  ],
  "encodings": [
    {"id": "abundance", "label": "Abundance (source unit)", "channel": "fill", "mode": "categorical",
     "source_ids": ["S1"], "items": [
       {"value": "low", "label": "Low", "color": "#DEEBF7"},
       {"value": "high", "label": "High", "color": "#9ECAE1"}
     ]}
  ],
  "nodes": [
    {"id": "receptor", "label": "Receptor R", "entity_type": "receptor", "identifiers": ["source-ID"],
     "x": 225, "y": 215, "width": 150, "height": 110, "shape": "rect",
     "transmembrane": true, "membrane_id": "plasma_membrane", "source_ids": ["S1"]},
    {"id": "kinase", "label": "Kinase K", "entity_type": "protein", "x": 225, "y": 390,
     "width": 150, "height": 80, "group": "cytosol",
     "encodings": [{"id": "abundance", "value": "high"}], "source_ids": ["S1"]}
  ],
  "edges": [
    {"id": "r_phosphorylate", "from": "receptor", "to": "kinase", "relation": "phosphorylation",
     "color": "#6A51A3", "source_ids": ["S1"]}
  ],
  "annotations": [
    {"id": "panel-a", "text": "a", "x": 30, "y": 35, "role": "panel_label"}
  ],
  "legend": [
    {"id": "leg-phosphorylation", "label": "Phosphorylation (P)", "relation": "phosphorylation"}
  ],
  "legend_x": 45,
  "legend_y": 700,
  "encoding_legend_x": 45,
  "encoding_legend_y": 625,
  "sources": [
    {"id": "S1", "path": "paper.pdf", "locator": "Fig. 3 and caption", "version": null}
  ]
}
```

### Entities, compartments and membranes

Node shapes are `rounded_rect`, `rect`, `ellipse` and `process`. Optional `entity_type` values are `gene`, `protein`, `complex`, `protein_family`, `cell_type`, `compartment`, `small_molecule`, `receptor`, `transcript` and `other`. `identifiers` is an array of source-supported strings. `font_style` can preserve established gene/protein typography; it does not establish identity.

Every group, membrane, node, edge, encoding and scientific annotation needs declared sources. Panel/navigation/decorative annotations may omit evidence. Labels may contain `\n`. `groups[].contains` and `nodes[].group` must agree. Each membrane needs horizontal or vertical orientation and actual band geometry. A node with `transmembrane: true` requires `membrane_id`; the builder rejects it unless it crosses the band, is centered on the midline, and remains inside the membrane's longitudinal span. The evidence ledger must contain the membrane as an `entity_type: "membrane"` entity with the same ID, label and sources.

### Relations and explicit endpoint geometry

Supported relations:

| Relation | Endpoint and line semantics |
|---|---|
| `activation`, `causal` | filled target arrow |
| `inhibition` | perpendicular target bar |
| `association`, `binding` | nondirected line, no target marker |
| `transport` | open target arrow |
| `transition` | dashed filled target arrow |
| `phosphorylation` | filled target arrow plus automatic `P` label |
| `ubiquitination` | dashed filled target arrow plus `Ub` |
| `acetylation`, `methylation`, `glycosylation` | relation-specific dash pattern plus `Ac`, `Me` or `Gly` |
| `cleavage`, `modification` | relation-specific dash pattern plus explicit modification label |
| `recruitment` | dashed filled target arrow plus `recruitment` |

An explicit edge `label` overrides the automatic modification/recruitment label and can carry a source condition. If a ledger `conditions` or `qualifier` is not visible in that label, retain the original ledger value and provide a concrete `condition_disposition` or `qualifier_disposition` in the resolved edge; an inferred relation also requires an unresolved issue. Other optional edge fields are `color`, `stroke_width`, `curve` and `label_offset`. `curve` is a signed dimensionless multiplier of the endpoint delta, not an absolute pixel offset: the quadratic control is $\mathrm{midpoint}+(-\Delta y\,\mathrm{curve},\Delta x\,\mathrm{curve})$. Use it for readable feedback or parallel routed relations while keeping the control and path on-canvas and outside unrelated nodes; the endpoint still identifies the target. Colors must be consistent within each relation kind. The legend must contain every used relation exactly once and no unused relation.

Arrowheads, open transport arrows and inhibition bars are explicit editable SVG paths with `data-endpoint-marker-for`, not SVG `marker-end` definitions. This prevents renderers with incomplete marker support from dropping scientific semantics. An inhibition shaft terminates at the bar midpoint without a visual gap. Generated edges also carry `data-relation-id`, `data-from`, `data-to` and source metadata.

### Node data encodings

Encoding channels are `fill`, `stroke`, `stroke_width`, `width` and `height`. Categorical encodings support every channel: color channels require six-digit `color`, and size channels require positive `size`. Linear mode supports only `fill` and requires at least two strictly increasing numeric `stops`, each with `value` and six-digit `color`. Intermediate colors use channel-wise RGB interpolation; out-of-domain and unknown category values fail.

Attach mappings through `nodes[].encodings: [{"id": "encoding-id", "value": ...}]`. A node may use each encoding at most once. An explicit node fill/stroke/stroke-width that conflicts with its encoding fails. Width/height encodings update node geometry before connector endpoints are calculated. Every declared encoding must be used by at least one node and is rendered with source-bound legend swatches. Set `encoding_legend_x/y` to reserve nonoverlapping canvas space.

For each encoding, the evidence ledger needs a data mapping with the same `element_id`, matching `source_ids` and `fields.channel`, plus nonempty `locator`, `unit`, and `transform`. An explicit categorical/no-physical-unit statement is preferable to an invented unit. The audit verifies this linkage and final SVG style/legend agreement, including exact width/height swatches; it does not establish that the source value is correct.

`audit_schematic.py` independently checks visible labels, gene/protein font style, entity and membrane metadata, containment, canvas bounds, node overlap, unintended third-node crossings, annotations, endpoints, straight/quadratic paths, explicit marker geometry/direction/stroke width, relation dash patterns, encoding legends, duplicate IDs and manifest hashes. `audit_route.py` is only for the apparatus/route schema.

## 3. Existing SVG edit operations

`edit_svg.py` accepts an operations object:

```json
{
  "operations": [
    {
      "op": "set_text", "id": "node-pump-1-label", "text": "Corrected label",
      "reason": "Match source terminology", "source_ids": ["S1"]
    },
    {
      "op": "set_attribute", "id": "edge-flow-1", "name": "stroke", "value": "#0072B2",
      "reason": "Requested encoding", "source_ids": ["S1"]
    },
    {
      "op": "remove_attribute", "id": "note-temporary", "name": "display",
      "reason": "Restore requested annotation", "evidence_role": "layout_only"
    }
  ]
}
```

Every operation needs a reason. Scientific operations require nonempty source IDs and default to `evidence_role: "scientific"`; genuinely nonscientific positioning/style changes must explicitly use `evidence_role: "layout_only"`. Namespaced attributes such as `inkscape:label` are supported when declared in the source. IDs cannot be changed. Event handlers, scripts, and new external URL references are rejected. The editor checks source immutability and preservation of all element IDs, reparses the exact serialized output before writing to reject malformed XML names/values, records old/new values and hashes, and requires a new rendered visual check.

Local linked artwork in SVG `image`, `use`, or `feImage` elements is resolved against the original SVG directory and embedded as a data URI, with its path/hash recorded in the manifest. Missing resources, remote references, external fragments, and resources over 50 MB fail rather than producing a relocated figure with broken links. Existing data URIs and internal `#id` references are retained. Inspect the relocated render because embedded raster artwork remains only partly editable.

For a scientific label change, verify the whole visible text, including nested `tspan` content, in the final render. Existing multiline `tspan` runs retain their number, positions, and formatting; replacement text must contain the same number of lines or the edit fails. Mixed direct text plus `tspan` content is rejected unless the caller selects a precise run, preventing a visible prefix/suffix from surviving a claimed whole-label replacement. Source/operation/output/manifest aliases are rejected, writes are atomic, prior outputs are restored on paired-write failure, and any source/specification hash change during processing fails.

## 4. Chart specification

`plot_chart.py` supports row-level bar, line, and scatter plots without statistical processing:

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

CSV, TSV, and JSON arrays of row objects are accepted. RFC-style quoted multiline CSV/TSV fields are parsed as fields rather than split into false rows. `category` is optional for one series. Declared categories must exactly match observed categories and their array order controls series order. Numeric fields must be finite; missing/non-numeric values and null/blank category or categorical x values fail rather than being imputed. Duplicate CSV/TSV headers, nonunique category labels, and duplicate color/marker pairs fail. No aggregation is performed. Bar charts allow at most one row per x value within each series; repeated rows fail instead of being silently averaged.

Matplotlib retains editable SVG text. The manifest records data/specification hashes, field mapping, categories, row count, runtime versions, and the absence of transformations. The common SVG exporter is preferred for final PNG/PDF so the same source is checked across formats.

## 5. Export interface

```bash
python3 scripts/export_svg.py --input figure.svg --output-dir . \
  --basename figure --png --pdf --dpi 300 --timeout-seconds 240 --report export-report.json
```

Automatic renderer order is CairoSVG, Inkscape, `rsvg-convert`, then LibreOffice. `SVG_RENDERER=cairosvg|inkscape|rsvg-convert|libreoffice` selects one explicitly. Set `SVG_LIBREOFFICE=/absolute/path/to/soffice` when LibreOffice is not on `PATH`; no machine-specific path is stored in the Skill. Explicit Inkscape/`rsvg-convert` selection does not import CairoSVG. During automatic detection, any broken/missing CairoSVG import is recorded with its exception type and another renderer can be used. An explicitly unavailable renderer fails rather than silently falling back. `--timeout-seconds` is a total budget across formats and fallback attempts (default 240, maximum 600); a renderer that succeeded for one format is tried first for the next. Input/output/report aliases are rejected, and an input hash change during export fails.

The report records actual commands/versions, return codes, sizes, hashes, PNG dimensions/CRC/IEND plus zlib/scanline validation, PDF structure, probe errors, and export errors. LibreOffice conversion records `dpi_applied: false` and actual PNG dimensions/resolution; it must not be represented as satisfying a requested DPI. Some successful formats are retained with `partial` status; no successful format yields `failed`. DPI is only a rasterization parameter. Font embedding, CMYK/ICC, EPS/TIFF, and exact journal dimensions require separate actual checks.
