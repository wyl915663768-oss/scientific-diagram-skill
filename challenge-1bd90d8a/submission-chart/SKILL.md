---
name: source-value-chart
description: Create or edit source-traceable scientific bar, line, and scatter charts with editable SVG, bidirectional source-row/field/glyph mappings, source-provided error bars, reusable style settings, real PNG/PDF exports, and independent audits. Also use for source-preserving SVG chart edits or source-bound figure03/mechanism schematics accompanying a chart task. Do not use to choose statistical methods, compute significance, impute or aggregate data without an explicit request, design experiments, write manuscripts, or make posters and decorative artwork.
---

# Source-value scientific charts

Deliver a reproducible chain rather than an attractive but unverifiable chart:

`actual inputs -> output contract -> source/data ledger -> explicit chart specification -> editable SVG -> row/glyph audit -> recorded edits -> real exports -> rendered inspection -> delivery audit -> structured result`.

The actual case, primary sources, source rows, and existing artwork are authoritative. Filenames, domain labels, visual conventions, and domain memory are not evidence for values, units, entities, error meaning, significance, or relationships.

## 1. Read the actual task and save an honest result early

1. In the official runtime, read `/input/case.json`, `/input/task.md`, every referenced source file, and `environment/resources.yaml` when present. Elsewhere use the paths supplied by the user. Keep inputs read-only; work under `/app/work` and deliver under `/app/output`.
2. Read `case.json.output_contract` before choosing result fields. Preserve every original field and add the exact `case_id`; never substitute a generic result schema.
3. Inspect actual PDF text and relevant rendered pages, captions, tables, source data, and existing artwork. When `figure03` is named, locate that figure and its caption/context in the primary biological source; do not infer content from a filename or presumed answer layer.
4. Identify the requested route: new source-data chart, source-preserving chart/SVG edit, specified schematic, or a combination. Record explicit chart type, panels, dimensions, fonts, colors, formats, units, scale, legend, error, sample-size, significance, and export constraints.
5. Inventory available renderers, PDF tools, fonts, and Python packages using [references/contracts.md](references/contracts.md). Do not claim unavailable fonts, embedding, color space, resolution, or exports.
6. Initialize `result.json` early and improve it incrementally within the runtime budget. Save usable partial artifacts before optional refinements.

```bash
SKILL_DIR=/skills/weekly-skill  # Replace with the actual loaded directory outside the official runtime.
python3 "$SKILL_DIR/scripts/init_result.py" \
  --case /input/case.json --output /app/output/result.json
```

## 2. Establish source and data evidence before plotting

Create `/app/work/evidence.json` following [references/method.md](references/method.md). Record:

- source identity, version, cryptographic hash, and exact table/figure/caption/row locators;
- scientific entity names exactly as supported by the source, display abbreviations, conditions, and units;
- data fields, source rows, category order, values, missing cells, and every requested transformation;
- axis/legend/error/sample-size/significance meanings and the evidence for each annotation;
- requested style/export constraints and all missing, ambiguous, or conflicting evidence.

Use stable `source_id`, entity, series, and mapping IDs. Never silently impute, smooth, normalize, aggregate, drop, reorder, or convert values. Do not digitize pixels when actual source data are supplied. If source data contain already computed statistics, preserve their meaning; do not recalculate or relabel SD, SE, CI, significance, or sample size.

### Data-to-geometry gate

| Source evidence | Required encoding | Forbidden substitution |
|---|---|---|
| One row/category supplies x and y | bar position/height or point coordinates from those fields | visual estimation, silent averaging, row omission |
| Ordered x values within a series | line through that series in declared/source order | connecting unrelated categories or sorting without disclosure |
| Category values and legend mapping | one-to-one category, label, color, and marker mapping | reused/mismatched legend entries or unexplained recoloring |
| Source-provided y error field | symmetric error bar using the stated field and `error_label` | inventing SD/SE/CI or calculating significance |
| Source unit/scale | axis label and scale consistent with the data and task | dropped unit, undocumented conversion, misleading log scale |
| Source-supported annotation | editable text linked to its source and target | unsupported stars, sample sizes, claims, or entity names |

If evidence conflicts, retain both records and follow only an explicitly stated priority. Otherwise omit the disputed content or deliver a qualified partial result.

## 3. Declare and generate the source-data chart

Create `/app/work/chart.spec.json` using [references/svg-spec.md](references/svg-spec.md). The deterministic driver supports bar, line, and scatter charts with CSV, TSV, or JSON row objects, optional source-provided y errors, category/style mappings, linear/log scales, and explicit labels.

```bash
python3 "$SKILL_DIR/scripts/plot_chart.py" \
  --spec /app/work/chart.spec.json \
  --output /app/output/chart.svg \
  --manifest /app/output/chart-manifest.json
```

The driver performs no statistical aggregation. Bar charts reject repeated x values within a series instead of silently averaging them. Numeric fields must be finite, error values nonnegative, log-scale values positive, and declared categories exactly equal to observed categories. Labels remain SVG text.

Each bar or point receives a stable `glyph_id`; each line series maps to all of its source rows. The manifest stores source records/locators, original x/y/error values, categories, and field mappings. SVG glyphs store reverse source records/locators, categories, and source IDs, while the root retains chart field metadata. Keep the original data, specification, and manifest with the deliverables.

## 4. Run the independent source-row/glyph audit

```bash
python3 "$SKILL_DIR/scripts/audit_chart.py" \
  --spec /app/work/chart.spec.json \
  --manifest /app/output/chart-manifest.json \
  --svg /app/output/chart.svg \
  --output /app/output/chart-audit.json
```

The audit independently rereads the source data and reconstructs expected row/glyph mappings. It checks data/specification/SVG hashes, row coverage, values, categories, legend labels, units, editable text, reverse SVG locators, and raster contamination. It does not prove that the requested chart type or statistical method is appropriate; scientific and rendered visual reviews remain separate.

A failed audit must be resolved in the data interpretation, specification, or plotting step. Never edit the audit report to obtain a pass.

## 5. Preserve source mappings during editing

For an existing editable SVG, inspect its IDs, groups, text, markers, and references and render the original before editing. Apply only ID-addressed operations to a copy. Record every scientific/style reason and source ID.

```bash
python3 "$SKILL_DIR/scripts/edit_svg.py" \
  --source /app/output/chart.svg \
  --operations /app/work/chart-edits.json \
  --output /app/output/chart.edited.svg \
  --manifest /app/output/chart-edit-manifest.json
```

For a chart produced by the driver, rerun the independent audit with the edit manifest:

```bash
python3 "$SKILL_DIR/scripts/audit_chart.py" \
  --spec /app/work/chart.spec.json \
  --manifest /app/output/chart-manifest.json \
  --svg /app/output/chart.edited.svg \
  --edit-manifest /app/output/chart-edit-manifest.json \
  --output /app/output/chart-edited-audit.json
```

This verifies the hash chain `original SVG -> recorded operations -> final SVG` and rechecks every mapping. Unrecorded SVG changes fail. Preserve untouched IDs and text objects. A raster-only input is not editable vector artwork; reconstruct only where evidence suffices, label it as a reconstruction, and retain the original.

## 6. Source-bound schematic companion route

When the case requires a new mechanism/relationship schematic rather than a data chart, create an explicit specification and use the deterministic builder:

```bash
python3 "$SKILL_DIR/scripts/build_schematic.py" \
  --spec /app/work/figure.spec.json \
  --output /app/output/figure.svg \
  --manifest /app/output/build-manifest.json
```

Declare entities, relations, groups, legends, annotations, and sources according to [references/svg-spec.md](references/svg-spec.md). Apply the relation-to-geometry rules in [references/method.md](references/method.md): activation, inhibition, association, transition, transport, and containment are not interchangeable. Do not encode sequence as activation or correlation as causation. For existing SVG, use the same ID-addressed editing route and record all changes.

## 7. Style, export, and rendered inspection

Treat style as a reproducible specification, not manual patchwork. Keep figure size, font family/sizes, category colors/markers, line width, error cap size, scales, labels, and legend mapping in the chart specification. For complex multipanel, boxplot, heatmap, pie, journal-specific, or Office output not supported by the deterministic driver, use available documented tools on actual source data while preserving equivalent mapping evidence; do not fabricate support or rename formats.

Export the final SVG with an actually available renderer:

```bash
python3 "$SKILL_DIR/scripts/export_svg.py" \
  --input /app/output/chart.edited.svg \
  --output-dir /app/output --basename chart \
  --png --pdf --dpi 300 \
  --report /app/output/export-report.json
```

Use explicit case parameters first; otherwise 300 dpi is a preview default, not a universal journal rule. Read back SVG, PNG, and PDF and record actual renderer, dimensions, hashes, font checks, color/transparency checks, and errors. Retain successful formats if another fails and mark the result partial.

Inspect the final-size preview for every source value, entity label, axis title, unit, tick/scale, legend entry, error bar, annotation, panel label, clipping, overlap, and unintended style change. Compare original and edited previews. XML/hash audits do not establish scientific correctness or visual quality; if image-capable inspection is unavailable, set visual checking to `not_performed`.

## 8. Close the correction loop and deliver the structured result

After updating `result.json`, run:

```bash
python3 "$SKILL_DIR/scripts/audit_delivery.py" \
  --case /input/case.json --result /app/output/result.json \
  --output /app/output/delivery-audit.json
```

For any discrepancy: correct the evidence/specification/edit list, regenerate the editable source, rerun chart/schematic audits, regenerate every export, inspect the newest preview, update hashes/evidence/checks/uncertainty, append a change record, and rerun the delivery audit. Never patch only a bitmap or only `result.json`.

Merge the original output contract with the common fields in [references/contracts.md](references/contracts.md): `case_id`, `status`, `summary`, `artifacts`, `sources`, `evidence`, `data_mappings`, `change_records`, `checks`, and machine-readable `uncertainty`.

Use `complete` only when all required fields/artifacts exist, all source values and annotations are checked against the latest rendering, exports were read back, final hashes/records agree, and no unresolved material limitation remains. Use `partial`, `blocked`, or `failed` otherwise and identify the exact missing material, ambiguity, conflict, capability failure, or visual-check limitation.

## 9. Minimal synthetic invocation

The bundled six-row dataset and chart are explicitly synthetic interface documentation, not an official case, scientific evidence, or a prepared answer.

```bash
SKILL_DIR=/skills/weekly-skill  # Replace outside the official runtime.
python3 "$SKILL_DIR/scripts/init_result.py" \
  --case "$SKILL_DIR/assets/example_case.json" --output /app/work/example-result.json
python3 "$SKILL_DIR/scripts/plot_chart.py" \
  --spec "$SKILL_DIR/assets/example_chart_spec.json" \
  --output /app/work/example-chart.svg --manifest /app/work/example-chart-manifest.json
python3 "$SKILL_DIR/scripts/audit_chart.py" \
  --spec "$SKILL_DIR/assets/example_chart_spec.json" \
  --manifest /app/work/example-chart-manifest.json --svg /app/work/example-chart.svg \
  --output /app/work/example-chart-audit.json
python3 "$SKILL_DIR/scripts/edit_svg.py" \
  --source /app/work/example-chart.svg --operations "$SKILL_DIR/assets/example_chart_edits.json" \
  --output /app/work/example-chart.edited.svg --manifest /app/work/example-chart-edit-manifest.json
python3 "$SKILL_DIR/scripts/audit_chart.py" \
  --spec "$SKILL_DIR/assets/example_chart_spec.json" \
  --manifest /app/work/example-chart-manifest.json --svg /app/work/example-chart.edited.svg \
  --edit-manifest /app/work/example-chart-edit-manifest.json \
  --output /app/work/example-chart-edited-audit.json
python3 "$SKILL_DIR/scripts/export_svg.py" \
  --input /app/work/example-chart.edited.svg --output-dir /app/work \
  --basename example-chart --png --pdf --report /app/work/example-export.json
```

Illustrative outputs are the editable original/edited SVG, data/specification, row/glyph manifests, chart audits, and—only with an available renderer—PNG/PDF and an export report. Populate the initialized result with actual paths and checks before running `audit_delivery.py`. The `SYNTHETIC` source must never appear in a real case result.

## Boundaries and dependencies

Statistical method selection, significance computation, unrequested data transformation, experimental design, and manuscript writing remain outside this Skill. Keep reusable methods in the Skill and case-specific data/specifications/outputs in runtime work/output directories. Normal execution requires no network installation: core SVG and audit tools use the Python standard library, charts require existing Matplotlib and NumPy, and exports require an actually available supported renderer.
