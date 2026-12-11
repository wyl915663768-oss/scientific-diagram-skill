# Source, data-mapping, and scientific validation method

## Figure-scoped evidence ledger

Create `/app/work/evidence.json` for the current requested figure. It is a case-specific runtime file, not a Skill resource. Record excluded or disputed candidates under `issues` rather than silently dropping them.

```json
{
  "schema_version": "1.0",
  "sources": [
    {
      "source_id": "S1",
      "path": "/input/measurements.csv",
      "version": "source version stated in the input, or null",
      "sha256": "computed hash",
      "locators": ["header and rows 2-7"]
    }
  ],
  "entities": [
    {
      "entity_id": "E1",
      "source_label": "exact gene/protein/species/compound/condition wording",
      "display_label": "label on figure",
      "entity_type": "condition/group/series/other",
      "source_ids": ["S1"],
      "locator": "series column, rows 2-4",
      "inferred": false
    }
  ],
  "data_mappings": [
    {
      "element_id": "glyph-0-0",
      "source_ids": ["S1"],
      "locator": "measurements.csv row 2",
      "source_record": 1,
      "fields": {"x": "time", "y": "response", "category": "series", "y_error": "sd"},
      "values": {"x": "0", "y": 1.2, "category": "Control", "y_error": 0.1},
      "units": {"x": "min", "y": "a.u."},
      "error_meaning": "SD as stated in the source",
      "transform": "none"
    }
  ],
  "relations": [
    {
      "relation_id": "R1",
      "subject": "E1",
      "object": "E2",
      "type": "activation/inhibition/association/transition/transport/containment/parallel",
      "directed": true,
      "conditions": "exact condition or null",
      "qualifier": "source qualifier or null",
      "source_ids": ["S2"],
      "locator": "p. 4, Fig. 3 caption",
      "inferred": false
    }
  ],
  "constraints": {
    "chart_type": "bar/line/scatter or other explicitly requested type",
    "width": null,
    "height": null,
    "formats": ["svg", "png", "pdf"],
    "font": null,
    "color_space": null,
    "other": []
  },
  "issues": []
}
```

Use arrays and nulls rather than invented placeholders. Preserve exact scientific entity labels even when display labels are abbreviated; explain necessary abbreviations. An inferred statement requires `inferred: true`, a reason, and visible qualification or exclusion.

## Source extraction

1. Read the task and output contract first, then every listed file. Compute hashes of actual inputs used.
2. For tabular data, inspect headers, row counts, field types, categories, missing/nonfinite values, units, and any precomputed statistic columns. Record exact rows or JSON array indices. Do not silently impute, normalize, smooth, aggregate, drop, reorder, or convert rows.
3. For PDFs, extract text and inspect rendered pages containing the relevant figure, table, caption, or methods. Text alone can miss grouping and arrowheads; page images alone can garble labels, exponents, and numbers. Use both for figure-derived content.
4. Preserve error meanings, sample sizes, significance statements, conditions, and qualifiers exactly. Do not infer that an unlabeled error field means SD or SE and do not calculate significance in this Skill.
5. For existing SVG, inspect XML structure, layers, IDs, text, markers, linked images, and any existing data metadata. Render the original before editing.
6. For raster-only inputs, OCR is only an extraction aid. Confirm consequential labels and numbers against the clearest source. Do not describe a traced bitmap as preserved vector editability.

## Mapping and interpretation rules

- **Rows to glyphs:** Each source row used by a bar or point must map to one stable glyph; each line row must map to its series glyph. The reverse SVG metadata must locate the same source row.
- **Bar charts:** Bar position comes from x and height from y. Repeated x values within a series are not automatically averaged; supply source aggregates or request an explicit statistical workflow elsewhere.
- **Line charts:** x/y pairs remain within their declared series and order. If sorting is explicitly requested, record it and preserve original row locators.
- **Scatter charts:** Point coordinates come directly from the row's x/y fields; no binning or smoothing occurs.
- **Categories and legends:** Category values, labels, colors, and markers are one-to-one. Source category order is preserved unless the task explicitly declares another order.
- **Errors:** A y-error field must be numeric, finite, nonnegative, and accompanied by its source meaning. No error field means no invented error bars.
- **Units and scales:** Axis titles retain source units. Conversions require explicit task support and a recorded formula. Log scales require positive values and must be declared.
- **Annotations:** Sample sizes, significance marks, and scientific annotations need source support and an identified target. Statistical validity is outside this Skill.
- **Schematic relations:** Direction runs from subject to object. Activation and inhibition differ; association is undirected; sequence is transition, not activation; containment uses a group; transport crosses the relevant boundary in the supported direction.
- **Relative scale:** Schematic sizes are not quantitative unless a mapping is declared. Chart geometry is quantitative only through declared source fields and scales.

## Independent chart consistency gate

Run `scripts/audit_chart.py` after plotting and again after recorded editing. The audit independently reads the source rows and checks:

- data, specification, original SVG, and optional edit-manifest hash chain;
- full source-row coverage and absence of duplicate or unsupported mappings;
- original x/y/error values, category, series, glyph ID, and reverse source locator;
- category order and one-to-one legend labels;
- axis/title/legend text and declared units in editable SVG text;
- absence of raster image substitution.

A passed audit establishes internal source-to-figure consistency only. It does not validate statistical methods, source interpretation, chart-type appropriateness, or visual quality.

## Element-level scientific cross-check

Before finalizing, create a row for every scientific element:

| element_id | kind | display content | source_id + locator | status |
|---|---|---|---|---|
| glyph-0-0 | bar/point | x, y, error, category | S1, CSV row 2 | verified |
| series-0 | line series | all mapped x/y rows | S1, CSV rows 2-4 | verified |
| axis-y | axis label | Response (a.u.) | S1, source unit declaration | verified |
| legend-0 | legend entry | exact category label | S1, series values | verified |
| R1 | schematic relation | A activates B | S2, caption sentence 2 | verified |

`verified` means compared with the actual source and latest rendered output. Use `ambiguous`, `missing`, `inferred`, or `not_checked` where applicable. XML parsing and mapping consistency are not scientific verification.

## Rendered visual checklist

Inspect the final-size preview, not only a zoomed canvas:

- source-required series, panels, scientific entities, values, units, errors, and annotations are present; no unsupported content appeared;
- bar heights, point positions, line ordering, and error extents visually agree with the mapped data;
- axis scale, tick direction/range, units, and labels agree with the task and do not imply an undocumented conversion;
- legend category count/order/labels/colors/markers match the plotted series;
- sample size, error meaning, significance marks, and panel labels are legible and match their stated source;
- no labels, ticks, legends, error bars, annotations, or panels are clipped or overlap unintentionally;
- requested font is actually used or its fallback is recorded; no missing-glyph boxes appear;
- edited output is compared with the original preview for accidental scientific or layout changes.

Record Agent/human visual inspection with preview filename and inspection time. If no image-capable inspection is available, state `visual_check: not_performed` and do not claim readability or overlap checks passed.

## Change control

Keep original inputs immutable. Each iteration stores prior/new output hashes, changed element IDs, reasons, evidence, and unresolved issues. Regenerate exports from the newest editable source and repeat chart/schematic, structural, scientific, and visual checks as applicable. Final output should contain final source/exports and required records, not obsolete variants.
