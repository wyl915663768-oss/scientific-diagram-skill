# Evidence and scientific validation method

## Evidence ledger schema

Create one JSON object in the runtime work directory. This is a case-specific working file, not a Skill resource.

```json
{
  "schema_version": "1.0",
  "sources": [
    {
      "source_id": "S1",
      "path": "/input/paper.pdf",
      "version": "source version stated in the input, or null",
      "sha256": "computed hash",
      "locators": ["p. 4, Fig. 3 and caption", "Table 2, rows 3-5"]
    }
  ],
  "entities": [
    {
      "entity_id": "E1",
      "source_label": "exact wording",
      "display_label": "label on figure",
      "entity_type": "protein/compartment/process/other",
      "source_ids": ["S1"],
      "locator": "p. 4, Fig. 3",
      "inferred": false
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
      "source_ids": ["S1"],
      "locator": "p. 4, Fig. 3 caption",
      "inferred": false
    }
  ],
  "data_mappings": [
    {
      "element_id": "series-control",
      "source_ids": ["S2"],
      "locator": "data.csv rows 2-5",
      "fields": {"x": "time", "y": "response", "category": "treatment"},
      "unit": "source unit",
      "transform": "none unless explicitly requested"
    }
  ],
  "constraints": {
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

Use arrays and nulls rather than invented placeholders. Preserve exact source labels in the ledger even when the display label is abbreviated. Explain every abbreviation in a legend or note when necessary.

## Source extraction

1. Read the task and case contract first, then all listed files. Compute hashes of the actual input files used.
2. For PDFs, extract text and inspect rendered pages containing the relevant figure, table, or caption. Text extraction alone can miss arrowheads and grouping; page images alone can garble labels. Use both when relations come from a figure.
3. For source data, inspect headers, row counts, data types, category values, missing values, and units. Record exact rows or keys used. Do not silently impute, normalize, smooth, aggregate, or drop rows.
4. For existing SVG, inspect XML structure, layers, object IDs, text, markers, and linked images. Render the original before editing so later changes can be compared.
5. For raster inputs, use OCR only as an extraction aid. Confirm consequential labels and numbers against the clearest available source. Do not represent a traced raster as preserved vector editability.

## Interpretation rules

- **Direction:** A relation `A -> B` always stores A as subject and B as object. Draw the marker at the object. Validate this both in metadata and visually.
- **Sign:** Activation and inhibition are different relation types. A downward expression change does not by itself prove direct inhibition.
- **Scope:** A relation observed under one condition must not be generalized to all conditions. Attach the condition to the relation and display it when omission would mislead.
- **Hierarchy:** Membership uses a container. Distinct subunits, complexes, compartments, and parallel conditions need distinct visual structures.
- **Time:** Sequence establishes order, not molecular mechanism. Use a transition marker unless activation is explicitly supported.
- **Data:** Display values and units from source data. If a transformation was explicitly requested, record its formula and keep original inputs.
- **Relative scale:** Node dimensions and connector lengths are schematic unless a quantitative mapping is declared and evidenced.
- **Inference:** Native scientific judgment may resolve visual expression, but may not create unsupported facts. Mark unavoidable interpretation as inferred and expose it in the result.

## Element-level cross-check

Before finalizing, create a row for every scientific element:

| element_id | kind | display content | relation/geometry | source_id + locator | status |
|---|---|---|---|---|---|
| E1 | entity | exact label | node in named group | S1, p. 4 Fig. 3 | verified |
| R1 | relation | A activates B | arrow from A to B | S1, caption sentence 2 | verified |
| D1 | data mapping | response (unit) | y-axis/series | S2, named rows | verified |

`verified` means compared against the actual source and the latest rendered output. Use `ambiguous`, `missing`, `inferred`, or `not_checked` where applicable. A successful SVG parse is not scientific verification.

## Rendered visual checklist

Inspect the final-size preview, not only a zoomed canvas:

- all text is readable, spelled correctly, inside its intended container, and not clipped;
- no nodes, labels, legend entries, or panel letters overlap unintentionally;
- every connector attaches to the intended entities and has the correct marker at the correct end;
- containers include all and only their members;
- parallel branches are visually parallel and causal chains follow the intended order;
- every line/marker style used in the mechanism is explained when needed;
- category count, order, colors, and marker shapes match the legend and source mapping;
- all values, axis labels, units, conditions, and panel labels match the task;
- no unsupported entity or annotation appeared during editing;
- the edited result is compared with the original preview to detect accidental changes.

Record this as a human/Agent visual inspection with the preview filename and inspection time. If no image-capable inspection is available, state `visual_check: not_performed` and do not claim overlap or readability checks passed.

## Change control

Keep original inputs immutable. Each iteration stores the prior output hash, new output hash, changed element IDs, reason, evidence, and unresolved issues. Regenerate exports from the newest editable source and repeat both structural and visual checks. Do not delete earlier work files until the final result is verified; final output may contain only the final source and exports plus required records.
