---
name: source-bound-schematic
description: Create or edit source-traceable scientific mechanism diagrams, relationship schematics, experimental workflows, structural figures, and data-driven charts with editable SVG sources, PNG/PDF previews, evidence ledgers, and export audits. Use when a task requires scientific entities, relations, hierarchy, labels, values, units, legends, or an existing SVG/figure to remain faithful to supplied papers, source data, or figure03 while preserving editability. Do not use for statistical method selection, manuscript/literature writing, poster or cover layout, or purely artistic illustration.
---

# Source-bound scientific schematics

Deliver a reproducible chain, not an attractive but unverifiable picture:

`actual inputs -> evidence ledger -> explicit visual specification -> editable source -> real exports -> rendered inspection -> structured result`.

The scientific source and the case contract are the authorities. A visual convention is never evidence for an entity, direction, value, or relationship.

## 1. Read the actual task before drawing

1. Read `/input/case.json`, `/input/task.md`, every referenced source file, and `environment/resources.yaml` when present. In another runtime, use the corresponding input and output locations supplied by the user.
2. Inspect the actual PDF text, pages, figures, tables, CSV/TSV/JSON data, and existing artwork. If the case names `figure03`, locate the real figure and its caption/context in the primary biological source; do not infer content from a filename, domain label, or recollection. PDF parsing receives the actual PDF, not a presumed answer layer.
3. Read `case.json.output_contract` before choosing result fields. Preserve every field it requires and add `case_id`; never replace the contract with a generic summary.
4. Work under `/app/work`; put final deliverables under `/app/output`. Keep inputs read-only. Use unique, descriptive filenames and relative paths in `result.json` when possible.
5. Inventory available renderers, PDF tools, fonts, and Python packages by running the capability checks in [references/contracts.md](references/contracts.md). Do not claim an unavailable tool, font, embedding mode, or export.
6. Create an honest `result.json` early with `status: "in_progress"`; update it as artifacts become available. The initializer refuses to overwrite an existing result.

Resolve the loaded Skill directory from the Skill location, not the process working directory. In the official runtime it is `/skills/weekly-skill`.

```bash
SKILL_DIR=/skills/weekly-skill  # Replace with the actual loaded directory outside the official runtime.
python3 "$SKILL_DIR/scripts/init_result.py" \
  --case /input/case.json --output /app/output/result.json
```

## 2. Establish the evidence ledger before layout

Create `/app/work/evidence.json` using the model in [references/method.md](references/method.md). Record:

- source identity, version, cryptographic hash when computable, and exact page/table/figure/row/caption locators;
- every scientific entity with source wording and normalized display label;
- every relation with subject, object, type, direction, sign, conditions, and evidence;
- containment, parallelism, sequence, causality, and transport separately;
- every value with its exact number, unit, condition, and source row;
- requested dimensions, formats, fonts, colors, panel labels, and export constraints;
- conflicts, missing evidence, interpretation choices, and items requiring human confirmation.

Use one stable `source_id` per source and stable IDs for entities and relations. Put those IDs in the SVG as `data-source-ids`, `data-entity-id`, and `data-relation`. A statement inferred by the Agent must be marked `inferred: true`, explained, and visually qualified or excluded; it must not be presented as a sourced fact.

### Relation-to-geometry gate

Apply this gate before drawing any connector:

| Evidence | Required visual encoding | Forbidden substitution |
|---|---|---|
| A activates/promotes B | directed line from A to B with arrowhead at B | reversed arrow, bare line, inhibition bar |
| A inhibits/suppresses B | directed line from A to B with perpendicular bar at B | arrowhead, negative sign alone |
| A binds/associates with B | non-directional association line unless direction is explicit | causal arrow by visual habit |
| A precedes/leads to B | directed transition from A to B | activation arrow when regulation is not established |
| A contains B | enclosing group boundary and membership metadata | unrelated connector or side-by-side boxes |
| A and B are parallel alternatives | same-level aligned nodes without causal connector | upstream/downstream chain |
| A transports to compartment B | directed path crossing the relevant boundary | activation or generic biochemical regulation |

Do not encode correlation as causation, sequence as activation, or membership as interaction. Do not introduce genes, proteins, concentrations, time points, units, diseases, or experimental conditions absent from the sources. Preserve source qualifiers such as “may”, “in vitro”, and condition-specific effects when they affect interpretation.

If two sources conflict, retain both records, identify the exact conflict, and follow the task’s stated source priority. Without a stated priority, do not silently choose: omit the disputed claim or deliver a qualified partial figure and request confirmation.

## 3. Select the appropriate editable route

### A. New relationship schematic, mechanism, structure, or workflow

Translate the evidence ledger into an explicit JSON specification following [references/svg-spec.md](references/svg-spec.md). Declare canvas, layers, groups, nodes, directed relations, legends, annotations, and sources. Use the deterministic builder:

```bash
python3 "$SKILL_DIR/scripts/build_schematic.py" \
  --spec /app/work/figure.spec.json \
  --output /app/output/figure.svg \
  --manifest /app/output/build-manifest.json
```

The builder creates real SVG text, groups, paths, markers, and Inkscape-compatible layers. It does not make scientific judgments or auto-layout a mechanism. Choose coordinates deliberately from the verified topology: upstream to downstream, containers around members, parallel branches at the same level, and legends outside the mechanism.

### B. Edit an existing editable SVG

Copy the source into the output only through the edit tool; never modify the original. First inspect IDs, groups, text, and references. Express each change as an ID-addressed operation. Use `set_text` for labels and `set_attribute`/`remove_attribute` for styles or geometry. Record scientific reasons and source IDs in the operations file.

```bash
python3 "$SKILL_DIR/scripts/edit_svg.py" \
  --source /app/work/original.svg \
  --operations /app/work/edits.json \
  --output /app/output/figure.edited.svg \
  --manifest /app/output/edit-manifest.json
```

Preserve untouched IDs, groups, text objects, and source artwork. If the input is raster-only, do not call it editable. Trace required content into a new SVG only when evidence is sufficient, label the result as a reconstruction, and retain the original for comparison. For Office or other editable formats, use the appropriate native editor on a copy and produce a real rendered PDF/PNG preview; do not rename an SVG or bitmap to another extension.

### C. Data-driven chart generation or source-data update

Use the actual rows and fields; do not reverse-engineer values from pixels when source data are supplied. Statistical computation and method selection remain outside this Skill. For an already specified bar, line, or scatter chart, use the chart driver and its declared column/category/color mapping:

```bash
python3 "$SKILL_DIR/scripts/plot_chart.py" \
  --spec /app/work/chart.spec.json \
  --output /app/output/chart.svg \
  --manifest /app/output/chart-manifest.json
```

Keep the specification and original data so changing data and rerunning updates the chart. Ensure axis titles carry source units, legend entries equal the displayed categories, and color/marker mappings are one-to-one. If Matplotlib is unavailable, use an available plotting tool or report the dependency failure; never fabricate a chart image.

## 4. Design for inspection and maintenance

- Use a white background unless the task specifies otherwise. Reserve color for meaningful categories or relations, not decoration.
- Keep labels as SVG `<text>`/`<tspan>`, not outlines or raster screenshots. Use editable paths for connectors and grouped elements for logical units.
- Use stable, unique IDs; separate background, containers, relations, entities, annotations, and legend into named layers.
- Keep line style and marker semantics consistent. Define activation, inhibition, association, and transition in a legend whenever more than one relation type appears or the task requires a legend.
- Preserve relative sizes only when supported by evidence. Otherwise use schematic sizes and avoid quantitative implications.
- Check small-size readability, alignment, text overflow, overlap, connector attachment, arrow direction, crossings, panel labels, units, and legend placement in the rendered preview. An XML/export audit does not replace visual inspection.
- Use the requested font if installed. Record substitutions explicitly. Do not convert all text to paths merely to hide a font problem.

## 5. Export real deliverables

Export SVG to PNG and PDF with an actually available renderer:

```bash
python3 "$SKILL_DIR/scripts/export_svg.py" \
  --input /app/output/figure.svg \
  --output-dir /app/output --basename figure \
  --png --pdf --dpi 300 \
  --report /app/output/export-report.json
```

Meet explicit case parameters first. Otherwise use 300 dpi as a preview default, not a universal journal rule. Do not claim EPS/TIFF, CMYK, font embedding, effective resolution, or a specific page size without producing and checking it. Use dedicated available tools for formats not handled by the exporter.

Read back both the SVG and exported files. A zero-byte file, renamed source, renderer error, missing preview, or unchecked output is not a successful export. If one format fails, retain successful artifacts and mark the overall result partial with the exact renderer error.

## 6. Run independent audits and close the loop

Run the delivery audit after writing `result.json`:

```bash
python3 "$SKILL_DIR/scripts/audit_delivery.py" \
  --case /input/case.json --result /app/output/result.json \
  --output /app/output/delivery-audit.json
```

The audit checks required contract fields, artifact existence, hashes, SVG XML and editable text, source references, PNG/PDF signatures, and case identity. It cannot establish scientific correctness or visual quality. Separately inspect the rendered PNG/PDF and compare every node, connector, group, value, unit, and legend item against the evidence ledger.

For every discrepancy, repeat the full loop:

1. correct the evidence ledger or interpretation if the source was misunderstood;
2. update the declarative spec/data or ID-addressed edit list;
3. regenerate the editable source without overwriting the original input;
4. re-export both formats;
5. rerun structural audits and visually inspect the new preview;
6. append a change record describing the correction and its evidence.

Do not patch only the bitmap or only `result.json`. The final claim must describe the artifact that actually exists after the last change.

## 7. Final structured result

Use the exact case contract plus the common fields defined in [references/contracts.md](references/contracts.md). At minimum, maintain:

- `case_id`, `status`, `summary`;
- `artifacts`: editable source(s), specification/data where applicable, PNG/PDF exports, manifests, and audit;
- `sources`: stable IDs, paths, versions, hashes, and precise locators;
- `evidence` or the contract’s equivalent: element/relation/data-to-source mapping;
- `change_records`: original-to-final modifications, reasons, source IDs, and human confirmation when obtained;
- `checks`: structural, export, font/color/resolution checks actually performed, with commands or tool names and outcomes;
- `uncertainty`: machine-readable missing-material, ambiguity, capability, and visual-check limitations.

Use `complete` only when all required artifacts exist, every required scientific element is source-bound, required exports have been read back, and no unresolved material limitation remains. Use `partial` for a usable but limited deliverable, `blocked` when missing material or a required choice prevents scientific completion, and `failed` when no usable requested figure can be produced. Distinguish these explicitly in `uncertainty`; never convert missing evidence into a confident diagram.

## 8. Minimal synthetic invocation

The bundled example is synthetic interface documentation, not an official case or prepared answer. It contains three entities, one activation and one inhibition, and declares its own evidence.

```bash
SKILL_DIR=/skills/weekly-skill  # Replace with the actual loaded directory outside the official runtime.
python3 "$SKILL_DIR/scripts/build_schematic.py" \
  --spec "$SKILL_DIR/assets/example_spec.json" \
  --output /app/work/example.svg \
  --manifest /app/work/example-manifest.json
python3 "$SKILL_DIR/scripts/edit_svg.py" \
  --source /app/work/example.svg \
  --operations "$SKILL_DIR/assets/example_edits.json" \
  --output /app/work/example.edited.svg \
  --manifest /app/work/example-edit-manifest.json
python3 "$SKILL_DIR/scripts/export_svg.py" \
  --input /app/work/example.edited.svg --output-dir /app/work \
  --basename example --png --pdf --report /app/work/example-export.json
```

Expected illustrative outputs are editable `example.svg` and `example.edited.svg`, build/edit manifests, and—only when a renderer is available—`example.png`, `example.pdf`, and an export report. The example’s `SYNTHETIC` source must never appear in a real case result.

## Boundaries and reuse

Do not select this Skill solely for statistical analysis, manuscript writing, literature review, poster/cover design, or artistic image generation. Use domain-specific scientific judgment only to interpret retrieved evidence, not to fill gaps from memory. Keep reusable methods in the Skill and all case-specific facts, generated specifications, and outputs in the runtime work/output directories.
