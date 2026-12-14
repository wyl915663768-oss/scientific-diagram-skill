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

## 2. Generic mechanism/relationship specification

`build_schematic.py` accepts:

```json
{
  "schema_version": "1.0",
  "title": "Accessible figure title",
  "description": "Short accessible description",
  "canvas": {"width": 1000, "height": 600, "background": "#ffffff"},
  "font": {"family": "Arial, Helvetica, sans-serif", "size": 20},
  "groups": [
    {"id": "compartment-a", "label": "Compartment A", "x": 40, "y": 70,
     "width": 920, "height": 410, "contains": ["entity-a", "entity-b"], "source_ids": ["S1"]}
  ],
  "nodes": [
    {"id": "entity-a", "label": "Entity A", "x": 140, "y": 180, "width": 180, "height": 80,
     "shape": "rounded_rect", "group": "compartment-a", "source_ids": ["S1"]},
    {"id": "entity-b", "label": "Entity B", "x": 650, "y": 180, "width": 180, "height": 80,
     "shape": "rounded_rect", "group": "compartment-a", "source_ids": ["S1"]}
  ],
  "edges": [
    {"id": "relation-1", "from": "entity-a", "to": "entity-b", "relation": "activation",
     "label": "condition or qualifier", "source_ids": ["S1"]}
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

Node shapes are `rounded_rect`, `rect`, `ellipse`, and `process`. Relations are `activation`, `inhibition`, `association`, `transition`, `transport`, and `causal`. Activation/causal/transition use directed arrows; inhibition uses a terminal perpendicular bar; association is nondirected; transport uses an open arrow. Containment uses `groups[].contains` and `nodes[].group`, not an edge.

A source-calibrated scale bar is an annotation with `role: "scale_bar"`, `text`, `x`, `y`, `length`, `value`, `unit`, `target`, `geometry_mapping`, and `source_ids`. `target` must be a declared node/group; text contains the value/unit; positive `length` is the SVG geometry; `geometry_mapping` records how source scale converts to that geometry. The builder emits an editable horizontal line with end ticks and a label. The schematic audit checks all six points (12 numeric coordinates), target/value/unit/source metadata, stroke, and label position/binding. Do not add a scale bar to a schematic whose geometry has no evidenced quantitative mapping.

Every group, node, edge, and scientific annotation needs declared sources. Panel/navigation annotations may omit evidence. Labels may contain `\n`. Optional edge fields include `label`, `color`, `stroke_width`, `curve`, and `label_offset`. Colors must be consistent within each relation kind, and legend lines/markers use the actual relation color. The legend must contain every used relation exactly once and no unused relation. Generated edges carry `data-relation-id` in addition to relation-kind metadata. Run `audit_schematic.py` after building to check final labels, containment, annotations, endpoints, straight/quadratic path coordinates, semantic markers, colors, legend coverage, duplicate generated IDs, and manifest hashes; `audit_route.py` is only for the apparatus/route schema.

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

Every operation needs a reason. Scientific operations require nonempty source IDs and default to `evidence_role: "scientific"`; genuinely nonscientific positioning/style changes must explicitly use `evidence_role: "layout_only"`. Namespaced attributes such as `inkscape:label` are supported when declared in the source. IDs cannot be changed. Event handlers, scripts, and new external URL references are rejected. The editor checks source immutability and preservation of all element IDs, records old/new values and hashes, and requires a new rendered visual check.

Local linked artwork in SVG `image`, `use`, or `feImage` elements is resolved against the original SVG directory and embedded as a data URI, with its path/hash recorded in the manifest. Missing resources, remote references, external fragments, and resources over 50 MB fail rather than producing a relocated figure with broken links. Existing data URIs and internal `#id` references are retained. Inspect the relocated render because embedded raster artwork remains only partly editable.

For a scientific label change, verify the whole visible text, including nested `tspan` content, in the final render. Existing multiline `tspan` runs retain their number, positions, and formatting; replacement text must contain the same number of lines or the edit fails. For other complex positioned text runs, select the exact run or reconstruct only that label while preserving its anchors; do not accidentally delete sibling labels. Source/operation/output/manifest aliases are rejected, writes are atomic, and any source/specification hash change during processing fails.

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
  "units": {"x": "h", "y": "source unit"},
  "title": "a",
  "categories": [
    {"value": "control", "label": "Control", "color": "#4477AA", "marker": "o", "hatch": ""},
    {"value": "treated", "label": "Treated", "color": "#CC6677", "marker": "s", "hatch": "///"}
  ],
  "source_ids": ["S2"],
  "data_locator": "measurements.csv, all rows",
  "figure": {"width": 6.4, "height": 4.2, "dpi": 300},
  "font_family": "Arial"
}
```

CSV, TSV, and JSON arrays of row objects are accepted. `category` is optional for one series. Declared categories must exactly match observed categories and their array order controls series order. Numeric fields must be finite; missing/non-numeric values and null/blank category or categorical x values fail rather than being imputed. Duplicate CSV/TSV headers, nonunique category labels, and duplicate color/marker/hatch mappings fail. No aggregation is performed. Bar charts allow at most one row per x value within each series; repeated rows fail instead of being silently averaged.

Multi-series bars require unique category hatches; line/scatter series require unique markers. Defaults supply both color and noncolor encodings for up to eight categories; larger category sets require an explicit reviewed encoding/direct-label strategy rather than automatic color recycling. Optional `units.x`/`units.y` must appear in the corresponding axis labels. The manifest records these units and the actual noncolor channel.

Matplotlib retains editable SVG text. The manifest records data/specification hashes, field mapping, categories, row count, runtime versions, and the absence of transformations. The common SVG exporter is preferred for final PNG/PDF so the same source is checked across formats.

## 5. Composed graphical-abstract specification

Use `compose_abstract.py` after child route/schematic/chart builds and audits have passed. The root specification declares `abstract_type: "graphical_abstract"`, canvas/font constraints, sources, and exactly four panels:

```json
{
  "schema_version": "1.0",
  "abstract_type": "graphical_abstract",
  "title": "Accessible graphical abstract title",
  "description": "Accessible summary",
  "canvas": {"width": 2000, "height": 1690, "background": "#ffffff"},
  "min_effective_font_size": 8,
  "font": {"family": "Arial, Helvetica, sans-serif", "title_size": 28,
           "panel_title_size": 19, "claim_size": 15},
  "sources": [
    {"id": "S1", "path": "paper.pdf", "locator": "Fig. 3 and caption", "version": null}
  ],
  "panels": [
    {
      "id": "method-panel", "role": "method", "title": "Method",
      "reading_order": 2, "x": 1020, "y": 90, "width": 950, "height": 760,
      "source_ids": ["S1"],
      "claims": [
        {"id": "method-claim", "text": "Source-faithful method takeaway", "source_ids": ["S1"]}
      ],
      "component": {
        "kind": "route", "svg": "method.svg", "manifest": "method-manifest.json",
        "spec": "method.spec.json", "evidence": "method.evidence.json",
        "audits": ["method-evidence-audit.json", "method-route-audit.json"]
      }
    }
  ]
}
```

The actual specification must contain one each of `problem`, `method`, `results`, and `conclusion`, with reading orders 1–4 and nonoverlapping in-canvas geometry. Every panel and claim needs sources recorded in the root evidence ledger. A panel without a component needs at least one claim. A chart panel sets `data_element_id` to its root evidence data mapping; route/schematic panels must not set it. Component `kind` is `route`, `schematic`, or `chart`; existing-SVG edit deliveries remain standalone route C and are not silently treated as fully editable composed components.

Child SVGs need a four-value `viewBox`, current build manifests/specifications/evidence, and passed evidence audits; nonchart children also need passed topology audits. The builder verifies current hashes before embedding and rejects output/manifest paths that overwrite or alias any child input. The independent abstract audit requires those audits again, checks their hash bindings, and compares chart x/y/category fields, source units, transforms, visual channels, category mappings, and noncolor encodings with evidence. Root data mappings support `units`, legacy `unit` for y, `visual_channel` (`length` for bar, `position` for line/scatter), and optional exact `categories` records.

The composer prefixes all child XML IDs and internal references, nests the original vector elements, and retains editable text, paths, groups, markers, and source metadata. Raster `<image>` content, scripts/event handlers, and external resource references fail. The nested component is scaled with preserved aspect ratio. If its smallest detected child font after scaling is below `min_effective_font_size` (default 8), composition fails; change the panel/child geometry or child font rather than hiding unreadable content. Claim wrapping changes display whitespace only and is audited against the exact specification text.

The abstract manifest registers panels, claims, all child scientific elements, data mappings, component/audit hashes, scales, and effective minima. Use `audit_abstract.py` as the finalizer topology audit and the abstract manifest as its build manifest. Scientific review must cover every registered element; final PNG/PDF inspection must inspect the composed page, not only the child previews.

## 6. Export interface

```bash
python3 scripts/export_svg.py --input figure.svg --output-dir . \
  --basename figure --png --pdf --dpi 300 --timeout-seconds 240 --report export-report.json
```

Automatic renderer order is CairoSVG, Inkscape, then `rsvg-convert`. `SVG_RENDERER=cairosvg|inkscape|rsvg-convert` selects one explicitly. Explicit Inkscape/`rsvg-convert` selection does not import CairoSVG. During automatic detection, a broken/missing CairoSVG is recorded and another renderer can be used. An explicitly unavailable renderer fails rather than silently falling back. `--timeout-seconds` is a total budget across formats and fallback attempts (default 240, maximum 600); a renderer that succeeded for one format is tried first for the next. Input/output/report aliases are rejected, and an input hash change during export fails.

The report records actual commands/versions, return codes, sizes, hashes, strict PNG dimensions/CRC/IEND checks, PDF structure, probe errors, and export errors. Some successful formats are retained with `partial` status; no successful format yields `failed`. DPI is only a rasterization parameter. Font embedding, CMYK/ICC, EPS/TIFF, and exact journal dimensions require separate actual checks.
