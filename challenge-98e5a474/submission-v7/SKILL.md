---
name: source-bound-scientific-figures
description: Generate or edit scientific relationship schematics, mechanism diagrams, flows and source-data charts with faithful primary-source meaning, real editable SVG, source-preserving edits and checked PNG/PDF exports. Use for research figure generation or editing from actual papers, scientific material, SVGs or data; not statistical-method selection or artistic illustration.
---

# Source-bound scientific figure generation and editing

Deliver the actual scientific workorder, preserving what each source establishes.
A valid SVG or matching quotation cannot certify biology. The final image must
communicate correct entities, polarity, direction, hierarchy, context and uncertainty.

## Runtime and priorities

Set `SKILL_DIR=/skills/weekly-skill`. Read `/input/case.json`, actual `task.md`,
`environment/resources.yaml` and actual materials. Draft under `/app/work`; final
actual artifacts and result.json go under `/app/output`. Preserve case_id and every
original output_contract field, nesting, type and status vocabulary. Preserve
`own16rubric` unchanged when supplied; never replace organizer science judgment with
literal matching or invented scores. Filenames and incorrect domain labels cannot
justify invented scientific content. Original inputs remain unchanged.

This workorder is `editable_relationship_schematic`: use primary biological sources
for figure03, actual source data for charts, real editable SVG/PNG/PDF, and actual
source-preserving edits where requested. Read the case rather than assuming all
three cases use the same operation. Cases and baseline comparisons are supplied by
the platform, not these synthetic examples. Budget is 64 model requests and 900 s.
Spend effort on source interpretation and visible correctness, not long self-reports.
Save an early truthful partial artifact; reserve at least a quarter of the time for
actual rendering, inspection and repair.

## 1. Identify the operation, obligations and evidence

```bash
python3 "$SKILL_DIR/scripts/scaffold_case.py" --case /input/case.json \
  --input-dir /input --output-dir /app/output --inventory /app/work/input_inventory.json
```

Read the original contract; the scaffold handles common schema/field forms but
cannot infer a bespoke specification. Nulls are unfulfilled values, not outputs.
Make a short obligation list from task.md: required content/edits, source file IDs,
figure/panel numbers, dimensions/formats, target fonts/colors and what must remain
unchanged. Read the whole relevant primary paper, its methods/context, figures and
captions; render figure pages as well as extracting PDF text. Use OCR only when
needed and record its uncertainty. Do not rely only on an abstract, secondary summary
or a filename. Record actual source SHA-256, stated version or `not stated`, locator
and extraction method. Missing extractors are not evidence of absent scientific facts.

Route before building auxiliary records: for a local SVG edit, inspect the original and collect evidence for the requested changes, then go directly to the edit branch. Do not rebuild a full graph manifest for a label, color or position edit. For data charts, inspect the actual CSV and retain its cell/row mapping; a molecular relationship manifest is not applicable.

For a new schematic or substantive scientific relationship changes, build `entity_relationship_manifest.json` containing entities,
relationships, groups and data, all with stable IDs and exact source locators. See
`references/scientific-interpretation.md` for primary-source and context decisions.
Each directed relation should record what was measured, species/system/condition,
which entity acts on which, polarity, direct/indirect meaning, evidence and limits.
Never infer activation from phosphorylation alone or direct binding from correlation.
Keep expression, activity, localization, isoforms and complexes distinct when the
source does. Use a neutral association or explicitly uncertain edge when direction
is unsupported; do not insert imaginary intermediate molecules.

Typical source reference: `{"ref":"actual.pdf","page":3,"quote":"short exact source
text"}`. Mark `certainty` and record actual native scientific review separately from
literal evidence checks. Every scientific entity/edge/value/unit must have evidence;
annotations and decorative styling do not become biological facts. A translated or
shortened label requires an explicit source-faithful `display_label` in the manifest.

```bash
python3 "$SKILL_DIR/scripts/verify_provenance.py" --manifest /app/work/entity_relationship_manifest.json \
  --source-root /input --out /app/output/provenance_report.json
```

Run the provenance command when a manifest is used; local edits can use their source/reason edit records and actual source inspection. This checks source files/hashes/quotes, cited PDF pages and exact CSV data when row
coordinates are given. For CSV data use `source.csv_record` (1-based data record,
header excluded), `source.column`, and optional `source.unit_column`; actual cell
values must match. Quotation substrings do not prove numeric identity. Image-only
sources require actual visual evidence/locator review, with unresolved extraction
recorded honestly. Do not spend the whole budget forcing literal matching or invent
quotes to satisfy a checker. Source conflicts and uncertain conclusions remain visible.

## 2. Choose the actual task branch

### Generate a new schematic

Use a compact evidence-led diagram spec, schema in `references/diagram-spec-schema.md`.
Automatic layout is optional; exact case geometry takes priority.

```bash
python3 "$SKILL_DIR/scripts/auto_layout.py" --manifest /app/work/entity_relationship_manifest.json \
  --out /app/work/diagram_spec.json
python3 "$SKILL_DIR/scripts/route_edges.py" --spec /app/work/diagram_spec.json \
  --out /app/work/routed_spec.json
python3 "$SKILL_DIR/scripts/audit_semantics.py" --manifest /app/work/entity_relationship_manifest.json \
  --spec /app/work/routed_spec.json --out /app/output/semantic_report.json
python3 "$SKILL_DIR/scripts/render_diagram.py" --spec /app/work/routed_spec.json \
  --out /app/output/diagram --dpi 300
```

The layout separates explicit compartment lanes and supports `groups[].parent` for
nested compartments. Declare containment as entity.group or an explicit containment
relation from a declared group ID to an entity ID. An ambiguous entity-to-entity
container is rejected for deliberate modeling; it is never silently discarded.
Fixed dimensions that cannot fit the heuristic require manual layout rather than a
change to the scientific graph. Feedback cycles are retained and reported for review.

Routing preserves endpoints/types and explicit waypoints; it avoids other node boxes.
It does not prevent every edge crossing or group-label intersection. Refine routes
and inspect actual previews. Semantic audit detects missing/extra entities and edges,
changed endpoints/polarity/containment, and false visual compartment membership. It
checks the drawing against the manifest, not the manifest against scientific truth.

All generated SVG coordinates are millimetres. Font and stroke sizes specified in
points are converted to millimetre user units before writing SVG; do not add `pt`
units back inside a millimetre viewBox. An 8 pt label is 2.822 mm, not 10.667 mm.
Optional `label_lines` gives deliberate text wrapping without changing `label`.
Inspect actual text fit; estimated overflow warnings are only heuristics. An inhibition
T end is separated from the target border so it is visible. Keep actual hierarchy,
relative scale and panel labels required by the case.

### Edit an existing SVG while preserving source

Inspect the actual source SVG's IDs, groups, text, metadata, CSS and external assets.
Preserve the original, write an edit plan with ID/action/source/reason, and output a
separate file. Prefer minimal ID-targeted edits; whole-image redraw is not source
preservation. See `references/editing-and-result.md`.

```bash
python3 "$SKILL_DIR/scripts/edit_svg.py" --input ORIGINAL.svg --edits /app/work/edits.json \
  --output /app/output/edited.svg
python3 "$SKILL_DIR/scripts/verify_edit.py" --original ORIGINAL.svg \
  --edited /app/output/edited.svg --edits /app/work/edits.json \
  --out /app/output/edit_preservation.json
python3 "$SKILL_DIR/scripts/export_svg.py" --input /app/output/edited.svg \
  --out /app/output/edited --dpi 300
```

The editor records actual before/after attributes. Target a specific text/tspan ID: a group with multiple labels is ambiguous and rejected. Whole-text replacement clears old descendant text/tails and writes at the first visible run, retaining tspan positions/styles/IDs; precise tspan replacement preserves its external tail. `move.space` defaults to parent coordinates (prepend translation); use local explicitly to translate before an existing scale/rotation. A later edit cannot target an already removed subtree.

Relation edits override stylesheet marker declarations as well as inline markers, and never reuse a conflicting marker merely because its ID looks correct. If a stylesheet defines stroke, provide the explicit source-inspected `color` in the edit; the helper does not implement a complete CSS cascade. Groups with multiple candidate edges are rejected. The verifier compares the whole edited tree to exact requested
operation replay, including anonymous XML, root attributes and markers. It shares
operation semantics with the editor; visual and scientific review remain essential.
It must not accept arbitrary changes under a permitted ancestor or an arbitrary new
sf-* element. Unsupported non-SVG edits need an actual available format-specific
editor, with losses and retained sources recorded. Do not silently reconstruct a
flattened image and call it a preserved edit.

### Replot actual source data

```bash
python3 "$SKILL_DIR/scripts/render_chart.py" --csv ACTUAL.csv --x X_COLUMN --y Y_COLUMN \
  --series SERIES_COLUMN --error ERROR_COLUMN --kind line --title "Source-supported title" \
  --xlabel "X (unit)" --ylabel "Y (unit)" --source "actual source, table/rows" \
  --out /app/output/chart --dpi 300
```

Omit nonexistent series/error arguments. Supports line/scatter/grouped bar with
numeric or category x; rejects missing/nonfinite values, negative error magnitudes
and repeated bar category/series pairs. No imputation, averaging, normalization or
new statistical inference. Error columns must be those actually supplied. SVG is
native editable text and geometry; every mark links to CSV physical start/end line
and data record in chart.mapping.json. Keep source CSV and extraction record. Re-run
from changed source data and inspect mapping/legend/hash updates. No Matplotlib is
needed. Very dense labels or many series still require deliberate case-specific
layout; this helper does not select statistical methods.

## 3. Export the final SVG and inspect real artifacts

All PNG/PDF exports come from the actual final SVG, with no independent redraw.
`export_svg.py` tries installed CairoSVG, rsvg-convert, Inkscape, then LibreOffice+
Poppler. It records actual backend/version/commands, source/output hashes, physical
size and pixels. LibreOffice uses a real temporary ODG import and normalizes Draw's
automatic page/frame expansion before PDF export. It checks one PDF page with the
requested size. PNG is a real rasterization, not a stand-in. No dependency is installed
automatically. Exports are first generated in isolation and only committed after all
requested formats validate; stale files cannot pass. Missing renderers return nonzero
and preserve SVG. `--svg-only` is explicit partial-format intent, not full completion.

Use exactly the formats required by the case. Optional EPS requires Inkscape; TIFF
requires Pillow and a real raster renderer. Review journal parameters using
`references/export-checklist.md`. Font substitution, missing glyphs, CMYK conversion,
font embedding and target-specific rules require actual inspection; a successful
backend or file signature does not prove them. Do not invent missing software state.

Open actual PNG previews and inspect entities, text fit, polarity, arrow/T positions,
branches, compartments, edge routing, legend keys, numbers, units, panel IDs and
source references. Compare critical regions with original figure pages. Review every
panel, including small labels at final print size. For edits compare before/after
regions and untouched areas. Record observed issues, repair, rerender and recheck
hashes. Export reports remain marked visual_review not performed until an actual
separate visual-review record is written; never blindly flip that field to pass.

## 4. Complete the original output contract

Copy final spec/manifest, actual data, source/edit/change records, reports and genuine
artifacts into output. Fill result.json's original fields/types/nesting and case_id,
plus required honest status/sources/uncertainty/change records. When extras are
forbidden, put audit metadata in sidecars and use permitted artifact fields. Do not
restructure the contract into a convenience schema. `success` requires complete
required files and actual scientific/visual checks; partial output names affected
panels, missing inputs/checks/formats and usable files. Human review is `not performed`
unless it actually occurred.

```bash
python3 "$SKILL_DIR/scripts/validate_outputs.py" --case /input/case.json \
  --result /app/output/result.json --output-dir /app/output \
  --manifest /app/output/entity_relationship_manifest.json \
  --provenance /app/output/provenance_report.json \
  --semantic-report /app/output/semantic_report.json \
  --export-report /app/output/diagram/diagram.export.json
```

For SVG edits pass --edit-preservation instead of a drawing-spec semantic report.
For charts use actual CSV mapping checks instead of a molecular graph audit. These
are different branches, not reasons to invent irrelevant files. The validator checks
common JSON Schema/field forms, references including spaces, SVG/PNG/PDF presence,
versions, IDs and available PDF/font checks. Fix errors, document unresolved warnings,
and preserve original rubric data. It is not a science or official-score judge.

## Examples and boundaries

examples/ contains only synthetic interface inputs. Use its manifest with auto_layout,
then route/audit/render as above, or its SVG/edits and CSV for the other branches.
Actual examples are not official answers or a baseline. The package does not compute
inferential statistics, infer missing biology, claim hidden-case scores, certify
CMYK/font embedding without tools, or guarantee arbitrary SVG renderer parity.
Run `python3 "$SKILL_DIR/scripts/validate_skill_package.py" "$SKILL_DIR"` for text
resource compliance. See README.md for observed local behavior and remaining limits.
