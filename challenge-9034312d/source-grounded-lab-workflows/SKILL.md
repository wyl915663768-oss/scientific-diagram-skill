---
name: source-grounded-lab-workflows
description: Create or edit source-traceable single-page graphical abstracts, experimental apparatus diagrams, numbered process flows, material/energy/information routing, technical research roadmaps, relationship schematics, and source-data charts with editable SVG, real PNG/PDF previews, evidence ledgers, and delivery audits. Use for problem–method–results–conclusion abstracts, multi-panel vector composition, components, interfaces, steps, stages, connections, arrow directions, values, units, legends, figure03, or an existing SVG that must remain faithful to supplied papers and data. Do not use for statistical-method selection, manuscript writing, journal page layout, poster/cover design, or artistic illustration.
---

# Source-grounded graphical abstracts and technical figures

Complete the actual workorder through one reproducible chain:

`actual inputs -> contract-preserving result -> evidence ledger -> explicit specification -> editable source -> real exports -> independent audits -> rendered inspection -> final result`.

The actual source files and `case.json.output_contract` are authoritative. Filenames, topic labels, visual conventions, and domain memory are not evidence for a component, interface, direction, value, or relationship.

## 1. Establish the runtime and preserve the contract

1. Read `/input/case.json`, `/input/task.md`, `environment/resources.yaml` when present, and every referenced source. Outside the official runtime, use the paths supplied by the user.
2. Inspect the actual PDF text and rendered pages, tables, source rows, and existing artwork. If `figure03` is named, locate the real figure, caption, and surrounding methods in the primary biological source. Do not infer its content from a label or recollection.
3. Read `output_contract` before choosing result fields. Preserve every original field, its nesting and type, and the exact `case_id`. Preserve `own16rubric` unchanged when supplied. Do not replace organizer scientific judgment with literal quotation checks or invented scores.
4. Keep inputs immutable. Work under `/app/work`; place final artifacts and `/app/output/result.json` under `/app/output`. Use relative artifact paths where possible.
5. Inventory actual PDF, font, plotting, and renderer capabilities using [references/contracts.md](references/contracts.md). Record versions only after observing them.
6. Initialize an honest checkpoint before source synthesis. Continue improving it incrementally within the 64-request/900-second runtime budget; do not spend the budget searching for hidden cases or whiteboards.

```bash
SKILL_DIR=/skills/weekly-skill  # Use the actual loaded directory elsewhere.
python3 "$SKILL_DIR/scripts/init_result.py" \
  --case /input/case.json --output /app/output/result.json
```

## 2. Build the evidence ledger before geometry

Create `/app/work/evidence.json` according to [references/evidence-and-layout.md](references/evidence-and-layout.md). Record stable source IDs, actual paths, versions, hashes, and precise page/figure/caption/table/row locators. Extract separately:

- entities and same-type component instances;
- physical interfaces, ports, containment, and assembly relations;
- numbered steps, branches, merges, loops, termination, and milestones;
- material, energy, information, waste, recycle, dependency, and regulatory relations;
- exact values, units, conditions, source qualifiers, and chart field mappings;
- requested canvas, formats, labels, legend, fonts, colors, and resolution;
- missing evidence, ambiguity, conflicts, interpretations, and required human confirmation.

For a full graphical abstract, also record `abstract_panels` and `claims`: exactly one each of `problem`, `method`, `results`, and `conclusion`, a unique reading order, a panel-to-claim mapping, and a precise source locator for every scientific claim. Decide explicitly which details belong on the canvas and which remain in the caption; do not omit a result condition, unit, scale, or qualifier when that omission changes the conclusion. The root abstract ledger references child evidence ledgers rather than duplicating their entities and relations.

Every displayed scientific object needs a stable ID and source mapping. Put `data-source-ids`, `data-entity-id`, `data-relation`, `data-relation-id`, `data-from`, `data-to`, and `data-interface-id` in generated SVG where applicable. Never silently add a plausible connector, reverse an arrow for layout convenience, renumber source steps, or convert sequence into causation.

### Connector gate

| Evidence | Required geometry | Prohibited substitution |
|---|---|---|
| A physically connects to B | assembly line between the documented interfaces | inferred material direction |
| A sends material/energy/information to B | directed path from A to B with the corresponding marker at B | reversed or dangling arrow |
| A precedes B | directed transition/dependency from A to B | activation arrow without regulatory evidence |
| A activates/promotes B | directed arrow at B | bare line or inhibition bar |
| A inhibits/suppresses B | directed line with perpendicular bar at B | arrowhead or negative sign alone |
| A binds/associates with B | nondirected association line | causal arrow by habit |
| A contains B / stage includes B | enclosing group or lane with membership metadata | unrelated connector or proximity alone |
| A and B are parallel alternatives | same-level branches without a causal link between them | upstream/downstream chain |
| A recirculates to an upstream unit | explicitly routed return path to the evidenced target | unlabeled shortcut or new loop |

If sources conflict, preserve both records and follow the stated source priority. Without one, omit the disputed claim or deliver a qualified partial figure; do not silently choose. An inferred statement must be marked `inferred: true`, exposed in `uncertainty`, and visually qualified or excluded.

## 3. Choose the editable route

### A. Apparatus, numbered process, material flow, or technical roadmap

Translate the ledger into the explicit JSON interface in [references/specification.md](references/specification.md). Declare lanes/stages, nodes, component interfaces, numbered steps, directed edges, waypoints, legend entries, and sources. For an ordinary acyclic main graph, coordinates and return waypoints may be omitted and resolved deterministically. Keep explicit geometry for complex cycles, dense custom apparatus, or an existing required layout. Use `node.symbol` only for a source-supported apparatus class; do not infer a device from appearance. Process direction must be consistent, parallel branches must remain distinct, and the legend stays outside the mechanism.

```bash
python3 "$SKILL_DIR/scripts/layout_route.py" \
  --spec /app/work/route.draft.json --output /app/work/route.spec.json \
  --report /app/output/layout-report.json
python3 "$SKILL_DIR/scripts/audit_evidence.py" \
  --evidence /app/work/evidence.json --spec /app/work/route.spec.json \
  --output /app/output/evidence-audit.json
python3 "$SKILL_DIR/scripts/build_route.py" \
  --spec /app/work/route.spec.json --output /app/output/figure.svg \
  --manifest /app/output/route-manifest.json
python3 "$SKILL_DIR/scripts/audit_route.py" \
  --spec /app/work/route.spec.json --svg /app/output/figure.svg \
  --manifest /app/output/route-manifest.json --output /app/output/route-audit.json
```

The layout resolver and builder do not infer topology or scientific meaning. The resolver emits its coordinates and generated routes for reproducibility. The builder preserves editable text, apparatus glyphs, groups, paths, ports, layers, and source metadata. The independent route audit compares final SVG topology, symbols, interfaces, geometry, and step metadata with the specification; it does not replace source or visual inspection.

### B. New mechanism or relationship schematic

Use the generic layered builder when activation, inhibition, association, transport, containment, or causal relations are required rather than apparatus-specific ports.

```bash
python3 "$SKILL_DIR/scripts/audit_evidence.py" \
  --evidence /app/work/evidence.json --spec /app/work/figure.spec.json \
  --output /app/output/evidence-audit.json
python3 "$SKILL_DIR/scripts/build_schematic.py" \
  --spec /app/work/figure.spec.json --output /app/output/figure.svg \
  --manifest /app/output/build-manifest.json
python3 "$SKILL_DIR/scripts/audit_schematic.py" \
  --spec /app/work/figure.spec.json --svg /app/output/figure.svg \
  --manifest /app/output/build-manifest.json --output /app/output/schematic-audit.json
```

Follow the relation-to-geometry gate and declare containers, parallel branches, conditions, qualifiers, and a matching legend.

### C. Edit an existing editable SVG

Render and inspect the original first. Copy only through the editor, express changes as ID-addressed operations, and record scientific reasons and source IDs.

```bash
python3 "$SKILL_DIR/scripts/edit_svg.py" \
  --source /app/work/original.svg --operations /app/work/edits.json \
  --output /app/output/figure.edited.svg --manifest /app/output/edit-manifest.json
```

Preserve untouched IDs, groups, text objects, markers, and source artwork. If input is raster-only, do not call it editable; reconstruct only from sufficient evidence, label the reconstruction, and retain the original for comparison. For Office/other native formats, edit a copy with an actual compatible editor and render real PDF/PNG previews.

### D. Source-data chart or chart-data update

Use actual CSV/TSV/JSON rows and declared field/category/color mappings. Do not reverse-engineer values from pixels when source data exist, impute missing values, aggregate silently, or perform unrequested statistical processing.

```bash
python3 "$SKILL_DIR/scripts/audit_evidence.py" \
  --evidence /app/work/evidence.json --spec /app/work/chart.spec.json \
  --output /app/output/evidence-audit.json
python3 "$SKILL_DIR/scripts/plot_chart.py" \
  --spec /app/work/chart.spec.json --output /app/output/chart.svg \
  --manifest /app/output/chart-manifest.json
python3 "$SKILL_DIR/scripts/audit_chart.py" \
  --evidence /app/work/evidence.json --spec /app/work/chart.spec.json \
  --svg /app/output/chart.svg --manifest /app/output/chart-manifest.json \
  --output /app/output/chart-audit.json
```

Retain the specification and source data so rerunning updates the chart. Axis titles must carry source units; legend categories, colors, and noncolor encodings must map one-to-one to the data. The independent chart audit is the route-D topology audit and is required again when the chart becomes an abstract panel. Optional scatter `color_field` and `size_field` encode reviewed numeric domains as brightness and marker area with a colorbar and area legend; declare their fields, units, domains, and `visual_channels` in evidence. Do not substitute decorative colors or radii for quantitative mappings.

### E. Composed single-page graphical abstract

Use this route only when the workorder requests a full problem–method–results–conclusion abstract. Do not invent four panels for a case that requests only one apparatus figure, mechanism, chart, or source-preserving edit. First build and audit every child through route A, B, or D. Then declare the four panels, claims, child specifications/evidence/audits, chart mappings, and canvas geometry using [references/specification.md](references/specification.md).

```bash
python3 "$SKILL_DIR/scripts/audit_evidence.py" \
  --evidence /app/work/abstract.evidence.json --spec /app/work/abstract.spec.json \
  --output /app/output/abstract-evidence-audit.json
python3 "$SKILL_DIR/scripts/compose_abstract.py" \
  --spec /app/work/abstract.spec.json --output /app/output/abstract.svg \
  --manifest /app/output/abstract-manifest.json
python3 "$SKILL_DIR/scripts/audit_abstract.py" \
  --spec /app/work/abstract.spec.json --evidence /app/work/abstract.evidence.json \
  --svg /app/output/abstract.svg --manifest /app/output/abstract-manifest.json \
  --output /app/output/abstract-audit.json
```

The composer embeds nested vector SVG rather than raster screenshots, prefixes XML IDs, preserves child text/paths/metadata, and binds every component and audit by hash. It rejects missing story roles, overlapping/out-of-canvas panels, duplicate semantic IDs, stale components, unsupported external/raster content, overflowing title/claim blocks, and effective child fonts below `min_effective_font_size` (default 8 SVG units). Font measurement covers inheritance, simple CSS classes, inline styles, and common transforms; unknown sizes fail closed. Increase content areas or rebuild children with larger fonts; do not lower the threshold merely to force a pass. The independent abstract audit rechecks story/evidence mappings, child evidence and chart/topology audits, claim geometry, effective font size, chart fields/units/transforms/visual channels, noncolor category encodings, and final SVG bindings. It does not replace source or rendered inspection.

## 4. Design for scientific inspection

- Use a white background unless requested otherwise. Reserve color for meaningful categories and relations; keep identical semantics visually identical.
- Separate background, lanes/containers, relations, entities, annotations, ports, and legend into named layers. Keep labels as `<text>`/`<tspan>` and connectors as editable paths.
- Preserve source labels and qualifiers. Explain abbreviations. Do not imply quantitative scale from schematic sizes or connector lengths. When a calibrated scale is required, use the audited `scale_bar` annotation with value, unit, target, length, and `geometry_mapping`; otherwise record the missing calibration.
- Declare the data-to-visual mapping before plotting: bar length or line/scatter position must represent the evidenced field; categorical color, marker, and hatch identify only their declared categories. Continuous scatter brightness and area require numeric fields, increasing domains, units, a linear scale record, and a colorbar/area legend. Preserve exact units and transformations. Never encode an unmeasured value through area, brightness, or geometry.
- Use unique hatches for multi-series bars and unique markers for multi-series line/scatter charts so categories remain distinguishable in grayscale; color cannot be the only category channel. Keep legend order, labels, colors, markers, hatches, colorbars, and area legends synchronized with the data mapping.
- Show step numbers as distinct editable badges linked to node IDs. Keep main sequence, parallel branches, recycle, and termination distinguishable without relying on color alone.
- Check final-size readability, spelling, text fit, overlaps, connector attachment, arrowheads, interface pairing, numbering, branches, crossings, panel labels, units, and legend placement.
- Use the requested installed font or record the actual fallback. Do not convert all text to paths to conceal a font problem.

## 5. Export and read back real artifacts

Meet explicit case parameters first. Otherwise 300 dpi is a preview default, not a universal journal rule.

```bash
# Select the actual output from route A/B, C, D, or E; do not reuse figure.svg blindly.
FIGURE_SVG=/app/output/figure.svg
FIGURE_BASENAME=figure
# After route C use: FIGURE_SVG=/app/output/figure.edited.svg; FIGURE_BASENAME=figure.edited
# After route D use: FIGURE_SVG=/app/output/chart.svg; FIGURE_BASENAME=chart
# After route E use: FIGURE_SVG=/app/output/abstract.svg; FIGURE_BASENAME=abstract
python3 "$SKILL_DIR/scripts/export_svg.py" \
  --input "$FIGURE_SVG" --output-dir /app/output --basename "$FIGURE_BASENAME" \
  --png --pdf --dpi 300 --timeout-seconds 240 --report /app/output/export-report.json
```

Read back the SVG, PNG, and PDF. The exporter resolves physical viewport dimensions from absolute root `width`/`height` units (`px`, `pt`, `pc`, `in`, `mm`, `cm`) rather than confusing the `viewBox` coordinate system with physical size; relative viewport units fail closed. It compares PNG pixels with the requested DPI and uses `pdfinfo`/`pdffonts` for page dimensions, actual fonts, and embedding when available; render the PDF for visual inspection too. Explicit `constraints.width/height/font` are checked against the specification, while `constraints.dpi` and `constraints.color_space` require current export/review evidence. A requested-font substitution needs embedded fallback fonts and `visual-review.font_substitution_accepted: true` after inspecting the actual output. Do not claim font embedding, CMYK, EPS/TIFF, effective resolution, or exact page size without a real check. Retain successful artifacts and mark the result partial if another required format or explicit constraint fails. For `formats: ["svg"]`, no PNG/PDF is invented, but the visual review must bind `svg_sha256` to the latest editable source.

## 6. Close the verification loop

After the source and rendered inspections, record `scientific-review.json` and `visual-review.json` using the hash-bound interfaces in [references/contracts.md](references/contracts.md). Synchronize the actual files and reports into `result.json`; do not manually transcribe hashes or upgrade an uninspected figure. The following example is for route A; substitute the actual build/edit/chart manifests and topology report for other routes.

```bash
python3 "$SKILL_DIR/scripts/finalize_result.py" \
  --case /input/case.json --result /app/output/result.json \
  --evidence /app/work/evidence.json --spec /app/work/route.spec.json \
  --editable-source /app/output/figure.svg \
  --export-report /app/output/export-report.json \
  --evidence-audit /app/output/evidence-audit.json \
  --topology-audit /app/output/route-audit.json \
  --manifest /app/output/route-manifest.json \
  --scientific-review /app/work/scientific-review.json \
  --visual-review /app/work/visual-review.json
python3 "$SKILL_DIR/scripts/audit_delivery.py" \
  --case /input/case.json --result /app/output/result.json \
  --output /app/output/delivery-audit.json --downgrade-on-error
```

The finalizer is idempotent, rejects stale manifests/exports, preserves the original contract and `own16rubric`, and emits `partial` with actionable uncertainty until the latest scientific and visual reviews satisfy the completion gate. Required raster formats come from `evidence.constraints.formats`; a failed required format retains other usable exports and prevents completion. Route D supplies `chart-audit.json` as its topology audit; only source-preserving edit deliveries may use `--topology-not-applicable`. Explicit DPI/font/color-space checks also participate in completion, and the delivery audit rederives them from the current evidence ledger rather than trusting result flags. Font matching is exact after normalizing PDF subset prefixes and weight suffixes. The subsequent delivery audit independently verifies file readability, source/evidence coverage, and JSON-to-artifact hash bindings. With `--downgrade-on-error`, a rejected `complete` claim is atomically changed to `partial` when a parseable SVG remains, otherwise `failed`; correct the artifacts and rerun finalization plus inspection before claiming completion again.

For route E, substitute `abstract.spec.json`, `abstract.svg`, `abstract-manifest.json`, and `abstract-audit.json` in the finalizer. Its manifest registers all child entities, interfaces, relations, containers, annotations, and data mappings alongside panel claims; `scientific-review.verified_elements` must cover every registered ID. Retain child specifications, ledgers, manifests, and audits as extra artifacts when the output contract permits. A top-level audit cannot compensate for an omitted child review.

Separately compare every node, interface, connector, group, number, value, unit, and legend item in the latest PNG/PDF with the evidence ledger. XML/export audits cannot establish scientific correctness or readability.

For each discrepancy, repeat the whole loop:

1. correct the evidence or interpretation if the source was misunderstood;
2. update the declarative specification/data or ID-addressed edit list;
3. regenerate the editable source without changing the original input;
4. re-export every required format;
5. rerun evidence, topology, and delivery audits and inspect the new preview;
6. append a change record with prior/final hashes, element IDs, reason, and evidence.

Never patch only the bitmap or only `result.json`. Final claims must describe the artifacts and checks that exist after the last change.

## 7. Final structured result and status

Use the common fields in [references/contracts.md](references/contracts.md) with the exact original contract. The finalizer synchronizes input identity, artifacts, sources, element/evidence mappings, data mappings, changes, actual checks, and machine-readable uncertainty; inspect any custom contract fields it cannot derive.

- `complete`: every required artifact exists and was read back; all required scientific elements are source-bound; the latest render passed visual inspection; no material limitation remains.
- `partial`: a usable figure exists but a required export, evidence item, or check remains limited.
- `blocked`: missing material or a required scientific choice prevents completion.
- `failed`: no usable requested figure could be produced.

`blocked` and `failed` may legitimately have no figure artifacts. Preserve the original contract fields and types, write the actual status, summary, and machine-readable uncertainty into the initialized result, and run `audit_delivery.py`; do not invoke the figure finalizer with a nonexistent editable source. `in_progress`, `partial`, `blocked`, and `failed` are not completion passes even when their structural audit is valid.

Distinguish missing material, ambiguous evidence, scientific conflict, capability failure, and unavailable visual inspection. Do not turn missing evidence into a confident drawing or an export pass into a scientific pass.

## 8. Minimal synthetic invocation and reuse

The bundled examples are explicitly synthetic interface documentation, not official cases or prepared answers. See [references/usage.md](references/usage.md) for complete build/edit/chart/export/audit commands, expected outputs, dependencies, maintenance, and failure examples. The `SYNTHETIC` source must never appear in a real case result.

Run the portable regression suite after changing the Skill:

```bash
python3 "$SKILL_DIR/scripts/self_test.py" -v
```

It uses temporary synthetic files and covers build/layout, topology, mixed-text editing, categorical and continuous charts with declared/source-derived domains, composed abstracts, CSS/cascade/effective fonts, long-token claims and badge typography, scale bars, physical canvas/DPI constraints, SVG-only hash-bound review, contract/status gates, stale hashes, malformed PNG, renderer failure, and finalization. Passing it does not substitute for actual rendered inspection or establish official-case performance.

Do not select this Skill solely for statistical analysis, literature review, manuscript writing, publication layout, or artistic image generation. Keep reusable methods in the Skill and all case-specific facts, specifications, and generated outputs in runtime work/output directories.
