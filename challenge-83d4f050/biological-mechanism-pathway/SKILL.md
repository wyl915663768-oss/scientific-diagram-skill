---
name: biological-mechanism-pathway
description: Create or edit source-grounded biological mechanism and pathway figures with editable SVG and real PNG/PDF exports. Use for genes, proteins, complexes, protein families, cell types, membranes and compartments; activation, inhibition, binding, modification, recruitment and transport; pathway direction, branches and feedback; expression/significance/confidence encodings; figure03 reconstruction; or source-preserving edits that must retain evidence, legends and change records. Do not use for statistical analysis, experimental design, manuscript writing, publication layout, artistic illustration, or apparatus-only diagrams without biological mechanisms.
---

# Biological mechanism and pathway figures

Complete the actual workorder through one reproducible chain:

`actual sources -> contract checkpoint -> biological evidence ledger -> explicit specification -> editable SVG -> real exports -> independent audits -> pixel/source inspection -> contract-preserving result`.

The actual files and `case.json.output_contract` are authoritative. Filenames, topic labels, domain memory and visual conventions are not evidence. Do not delegate the figure answer to another model or substitute a textual diagram description for the artifacts.

## 1. Read the real case and initialize delivery

1. Read `/input/case.json`, `/input/task.md`, `artifacts/figure-workorder.json` when present, `environment/resources.yaml` when present, and every referenced source. Outside the official runtime, use the paths supplied by the user.
2. Read the output contract before choosing fields. Preserve its original field names, nesting and types, exact `case_id`, and `own16rubric` unchanged. Do not replace scientific judgment with quotation matching or invented scores.
3. Inspect actual PDF text and rendered pages, captions, methods, tables, source rows and existing artwork. If `figure03` is named, locate that figure and caption in the primary biological source; never reconstruct it from the label.
4. Keep inputs immutable. Work under `/app/work`; put final artifacts and `/app/output/result.json` under `/app/output`.
5. Inventory actual renderers and fonts using [references/contracts.md](references/contracts.md). Record only observed versions. Do not install dependencies during case execution.
6. Initialize an honest checkpoint immediately. Create a usable SVG and partial result early, then refine within 64 model requests and 900 seconds. Do not search for hidden cases or whiteboards.

```bash
SKILL_DIR=/skills/weekly-skill  # Use the actual loaded directory elsewhere.
python3 "$SKILL_DIR/scripts/init_result.py" \
  --case /input/case.json --output /app/output/result.json
```

## 2. Build biological evidence before drawing

Create `/app/work/evidence.json` using [references/evidence-and-layout.md](references/evidence-and-layout.md). Record source paths, versions, actual hashes and precise page/figure/caption/table/row locators. Extract entities, localization states, relations, conditions, evidence qualifiers, data mappings, requested formats and uncertainties separately.

### Entity and naming gate

- Distinguish gene, transcript, protein, complex, protein family, cell type, compartment and small molecule. Do not infer identity from capitalization or italics alone.
- Preserve the source label and display label. Record source-supported identifiers, species and aliases; never collapse family members, distinct complexes or localization states merely because they share a name.
- Use separate stable IDs for distinct states such as `tf_cytosol` and `tf_nuclear`, and record their transport relation. A complex or family must not be drawn as one of its members unless the source licenses that simplification.
- Use gene/protein typography only when the source, species convention or task establishes it. Record `entity_type`, optional `identifiers`, and `font_style` explicitly.
- Every displayed scientific entity, relation, compartment, membrane, annotation and data encoding needs source IDs. Put `data-source-ids`, `data-entity-id`, `data-entity-type`, `data-relation-id`, `data-from` and `data-to` in generated SVG as applicable.

### Relation and direction gate

| Evidence | Declared relation and visible geometry | Prohibited substitution |
|---|---|---|
| A activates/promotes B | `activation`, filled arrow at B | bare line or inhibition bar |
| A inhibits/suppresses B | `inhibition`, perpendicular bar at B | arrowhead or a negative sign alone |
| A binds/associates with B | `binding` or `association`, nondirected line | causal arrow by habit |
| A phosphorylates B | `phosphorylation`, directed arrow plus `P` | activation without activation evidence |
| A ubiquitinates B | `ubiquitination`, directed arrow plus `Ub` | generic activation or degradation claim |
| Other stated covalent modification | `acetylation`, `methylation`, `glycosylation`, `cleavage` or `modification`, with the corresponding label | unlabeled arrow whose modification is ambiguous |
| A recruits B | `recruitment`, dashed directed arrow and label | binding or expression change |
| A transports B / B changes location | `transport`, open directed arrow between declared states | activation arrow or reversed source/target |
| A causes B but mechanism is unspecified | `causal`, directed arrow | a more specific unsupported mechanism |
| A precedes B | `transition`, dashed directed arrow | molecular activation |
| A contains B | group membership and containment record | proximity or an unrelated connector |
| A and B are parallel alternatives | same-level branches, no edge between them | upstream/downstream chain |
| A feeds back to an upstream entity | evidenced curved/return path to the exact target | a loop added to balance the layout |

`A -> B` always stores A as subject/from and B as object/to. The endpoint marker belongs at B. A downward expression change alone does not establish direct inhibition; phosphorylation alone does not establish activation. Preserve conditions and qualifiers when omission changes the claim. Put them in the visible edge label, or retain the original ledger value and record a concrete `condition_disposition`/`qualifier_disposition` in the resolved edge specification; a missing qualifier must not be silently replaced by an empty disposition.

If sources conflict, retain both records and follow stated source priority. Without one, omit the disputed claim or deliver a qualified partial figure. Mark unavoidable interpretations `inferred: true`, expose them in `exceptions`/`uncertainty`, and qualify or exclude them visually.

## 3. Translate the ledger into an explicit biological specification

For a new mechanism/pathway, use the schema in [references/specification.md](references/specification.md). Declare groups/compartments, membranes, entities, directed or nondirected relations, curves, conditions, encodings and exactly matching legends. Do not ask the builder to infer biology from prose.

### Compartment and membrane constraints

- Use `groups` for extracellular space, cytosol, nucleus, organelles, complexes or other source-supported containers. `group.contains` and each `node.group` must agree.
- Use `membranes` for a biological membrane and declare that membrane in the ledger with `entity_type: "membrane"`. A transmembrane receptor or channel declares `transmembrane: true` and `membrane_id`; its geometry must cross the band, align to its midline, and lie within its longitudinal span. Do not place it wholly inside one side or beyond either membrane end.
- A transport edge must connect the evidenced entities or localization states. Check that the rendered path and compartments express the same direction; layout convenience never reverses transport.
- Use one dominant reading direction. Keep parallel branches separate and feedback outside the main path where possible. Split an overcrowded figure into source-supported panels instead of dropping required biology.

### Data-encoding constraints

Use `encodings` for expression, significance, confidence, time or other actual source values. Supported channels are `fill`, `stroke`, `stroke_width`, `width` and `height`; categorical mappings support all channels, and linear interpolation supports `fill`.

- Give every encoding a stable ID, legend label, source IDs, and explicit categories or stops. Its evidence mapping must have a nonempty source `locator`, `unit` (including an explicit categorical/no-unit statement), and `transform`; record conditions where they affect interpretation.
- Add an evidence `data_mappings` item whose `element_id` equals the encoding ID and whose `fields.channel` matches the specification.
- Attach values only to source-supported nodes. Do not impute, normalize, aggregate or assign an unrecorded scale. Unknown categories and out-of-domain values fail rather than receiving a plausible color.
- Keep node styles and encoding declarations consistent. Every declared encoding must be used and appear in the legend; unused or mismatched legend entries fail.
- Do not imply quantitative scale from arbitrary schematic node sizes or connector lengths.

## 4. Build or edit the real editable source

### A. New biological mechanism/pathway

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

The builder preserves editable text, layers, groups, membrane bands, nodes, paths and explicit endpoint markers. Explicit arrowheads/inhibition bars are used instead of renderer-dependent `marker-end`, and an inhibition shaft meets the bar rather than stopping short. The independent audit checks IDs, visible labels, entity/membrane metadata, containment, canvas bounds, node overlap, unintended third-node crossings, geometry, direction, relation markers, dash patterns, exact data-style swatches and legends. It does not decide whether the source interpretation is correct.

### B. Source-preserving edit of an existing SVG

Render and inspect the original first. Copy only through the editor and express changes as ID-addressed operations with scientific reasons and source IDs.

```bash
python3 "$SKILL_DIR/scripts/edit_svg.py" \
  --source /app/work/original.svg --operations /app/work/edits.json \
  --output /app/output/figure.edited.svg --manifest /app/output/edit-manifest.json
```

Preserve untouched IDs, groups, text objects and source artwork. The editor reparses the exact serialized XML before publication, rejects malformed names/control characters and ambiguous mixed text/tspan replacement, and restores prior outputs if the paired write fails. Compare original and edited renders. If input is raster-only, do not call it editable: reconstruct only from sufficient evidence, label the reconstruction and retain the original. For Office/native formats, use an actual compatible editor and render real PDF/PNG previews.

### C. Source-data chart or chart-data update

Use actual CSV/TSV/JSON rows and declared field/category/color mappings. Do not reverse-engineer values from pixels when data exist or perform unrequested statistics.

```bash
python3 "$SKILL_DIR/scripts/audit_evidence.py" \
  --evidence /app/work/evidence.json --spec /app/work/chart.spec.json \
  --output /app/output/evidence-audit.json
python3 "$SKILL_DIR/scripts/plot_chart.py" \
  --spec /app/work/chart.spec.json --output /app/output/chart.svg \
  --manifest /app/output/chart-manifest.json
```

## 5. Export and inspect actual pixels

Meet explicit case parameters first. Otherwise 300 dpi is a preview default, not a universal journal rule. Select the actual output from route A, B or C; do not blindly reuse `figure.svg`.

```bash
FIGURE_SVG=/app/output/figure.svg
FIGURE_BASENAME=figure
# Route B: FIGURE_SVG=/app/output/figure.edited.svg; FIGURE_BASENAME=figure.edited
# Route C: FIGURE_SVG=/app/output/chart.svg; FIGURE_BASENAME=chart
python3 "$SKILL_DIR/scripts/export_svg.py" \
  --input "$FIGURE_SVG" --output-dir /app/output --basename "$FIGURE_BASENAME" \
  --png --pdf --dpi 300 --timeout-seconds 240 --report /app/output/export-report.json
```

Pass only the required `--png`/`--pdf` flags. For an explicitly SVG-only request, omit the export report and bind visual review to the current `svg_sha256`; do not invent PNG/PDF requirements. CairoSVG, Inkscape, `rsvg-convert`, and LibreOffice are supported when actually operational. Set `SVG_LIBREOFFICE` to a real executable when LibreOffice is not on `PATH`. LibreOffice fallback records actual pixel dimensions and `dpi_applied: false`; it does not satisfy an exact DPI requirement without separate evidence.

Read back the SVG and each requested export. Use `pdfinfo`/`pdffonts` when available and rasterize the PDF for inspection. Inspect the latest final-size PNG and PDF preview for:

- every required entity, relation, branch, feedback loop, compartment, membrane, value, unit and condition;
- correct direction and target markers, including activation versus inhibition and transport versus modification;
- label spelling, gene/protein typography, clipping, overlap, connector attachment and unintended node crossings;
- exact agreement among source values, visual encodings and legend entries;
- final-size readability, font glyphs, panel labels and legend placement.

Do not claim font embedding, CMYK, exact dimensions or effective resolution without an actual check. A zero-byte file, renamed bitmap, missing preview, renderer error or unchecked export is not success. Retain successful artifacts and mark the result partial if another required format fails.

## 6. Close the scientific and delivery loops

After source comparison and rendered inspection, create hash-bound `scientific-review.json` and `visual-review.json` using [references/contracts.md](references/contracts.md). Include every entity, relation, compartment, membrane, data mapping and scientific annotation in `verified_elements` only after comparing it with the cited source and latest render.

```bash
python3 "$SKILL_DIR/scripts/finalize_result.py" \
  --case /input/case.json --result /app/output/result.json \
  --evidence /app/work/evidence.json --spec /app/work/figure.spec.json \
  --editable-source /app/output/figure.svg \
  --export-report /app/output/export-report.json \
  --evidence-audit /app/output/evidence-audit.json \
  --topology-audit /app/output/schematic-audit.json \
  --manifest /app/output/build-manifest.json \
  --scientific-review /app/work/scientific-review.json \
  --visual-review /app/work/visual-review.json
python3 "$SKILL_DIR/scripts/audit_delivery.py" \
  --case /input/case.json --result /app/output/result.json \
  --output /app/output/delivery-audit.json --downgrade-on-error
```

Finalization is transactional: all candidate artifacts and original contract types are checked in a staging directory before commit, and touched files are restored if commit fails. Scientific and visual reviews must be separate reports bound to the exact current specification/SVG and each requested export; a hash matching some unrelated artifact is insufficient. The independent audit must not overwrite a source or declared artifact through a path or hardlink alias.

For an SVG edit, use its edited SVG/manifest, `--topology-not-applicable`, and `--extra-artifact edit_operations=/app/work/edits.json`. For charts, use the chart spec/manifest and `--topology-not-applicable`.

The finalizer preserves the original contract and populates these common biological fields when declared:

- `editable_source`: current editable SVG;
- `export_artifact`: actual successful export records;
- `content_map`: element/source mappings, data mappings, groups and membranes;
- `compliance_checks`: actual scientific, visual, evidence, topology and export states;
- `exceptions`: unresolved limitations, not an unconditional empty array.

Inspect any additional custom fields whose semantics cannot be inferred. `own16rubric` is preserved, not scored by the Skill.

For every discrepancy, repeat the full loop: correct evidence or specification, regenerate editable source, re-export all required formats, rerun audits, inspect new pixels, and append prior/final hashes, element IDs, reason and sources to the change record. Never patch only the bitmap or only `result.json`.

## 7. Status and failure handling

- `complete`: all required artifacts exist and were read back; all required biology is source-bound; latest scientific and rendered visual reviews passed; no material limitation remains.
- `partial`: a usable figure exists but an export, evidence item, required element or inspection remains limited.
- `blocked`: missing material or a required scientific choice prevents a usable figure.
- `failed`: no usable requested figure could be produced.

Distinguish missing material, ambiguous names, source conflict, unavailable renderer/font and unavailable visual inspection. Every `partial`/`blocked`/`failed` result needs at least one actionable unresolved uncertainty with `kind`, `detail`, `impact`, `resolution`, and `resolved: false`; a manually selected noncomplete outcome also needs a specific `--summary`. `blocked`/`failed` may have no figure; retain an initialized contract-preserving result and run the delivery audit without invoking the figure finalizer on a nonexistent source. Structural or export success never upgrades an unreviewed figure to `complete`.

## 8. Synthetic invocation, reuse and limits

The bundled biological example is explicitly **synthetic interface documentation**, not an official case, scientific evidence or prepared answer. It demonstrates a transmembrane receptor, three compartments, binding, activation, phosphorylation, transport, gene/protein metadata, abundance encoding and the exact public output-contract field names. See [references/usage.md](references/usage.md) for complete commands, dependencies, expected files, failure cases and maintenance.

```bash
python3 "$SKILL_DIR/scripts/self_test.py" -v
```

The regression suite uses temporary synthetic fixtures. Passing it does not substitute for actual source/pixel inspection or establish official three-case performance, comparative gains or a benchmark score. Keep reusable methods in the Skill and all case-specific facts and generated outputs in runtime work/output directories.
