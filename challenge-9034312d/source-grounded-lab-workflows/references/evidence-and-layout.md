# Evidence, scientific semantics, and layout validation

## Evidence ledger schema

Create one case-specific `/app/work/evidence.json`. Arrays and nulls are preferred over invented placeholders.

```json
{
  "schema_version": "1.1",
  "sources": [
    {
      "source_id": "S1",
      "path": "/input/paper.pdf",
      "version": "source-stated version or null",
      "sha256": "computed hash",
      "locators": ["p. 4, Fig. 3 and caption", "Methods, paragraph 2"]
    }
  ],
  "entities": [
    {
      "entity_id": "pump-1",
      "source_label": "exact source wording",
      "display_label": "label on figure",
      "entity_type": "equipment | step | decision | terminal | input | output | protein | compartment | other",
      "step_number": null,
      "source_ids": ["S1"],
      "locator": "Methods, paragraph 2",
      "inferred": false
    }
  ],
  "interfaces": [
    {
      "interface_id": "pump-1.outlet",
      "entity_id": "pump-1",
      "source_label": "exact interface wording",
      "display_label": "outlet",
      "source_ids": ["S1"],
      "locator": "Fig. 3, pump port",
      "inferred": false
    }
  ],
  "relations": [
    {
      "relation_id": "flow-1",
      "subject": "pump-1",
      "object": "reactor-1",
      "type": "material | energy | signal | assembly | dependency | waste | recycle | activation | inhibition | association | transition | transport | causal | containment | parallel",
      "directed": true,
      "from_interface": "pump-1.outlet",
      "to_interface": "reactor-1.inlet",
      "conditions": "exact condition or null",
      "qualifier": "source qualifier or null",
      "source_ids": ["S1"],
      "locator": "Fig. 3 and caption sentence 2",
      "inferred": false
    }
  ],
  "data_mappings": [
    {
      "element_id": "series-control",
      "source_ids": ["S2"],
      "locator": "data.csv rows 2-5",
      "fields": {"x": "time", "y": "response", "category": "treatment"},
      "unit": "source y unit (legacy shorthand)",
      "units": {"x": "source x unit", "y": "source y unit"},
      "visual_channel": "position for line/scatter; length for bar",
      "visual_channels": ["optional ordered position/length, brightness, area records"],
      "categories": ["optional exact value/label/color/marker/hatch records"],
      "transform": "none unless explicitly requested"
    }
  ],
  "constraints": {
    "width": null,
    "height": null,
    "formats": ["svg", "png", "pdf"],
    "font": null,
    "dpi": null,
    "color_space": null,
    "other": []
  },
  "issues": [
    {"kind": "ambiguous_source", "element_ids": ["flow-1"], "detail": "actual ambiguity",
     "impact": "affected claim or output", "resolution": "source or decision needed", "resolved": false}
  ]
}
```

For a composed graphical abstract, the root ledger keeps `entities`, `interfaces`, and `relations` empty and instead references independently audited child ledgers. Add:

```json
{
  "abstract_panels": [
    {"panel_id": "question-panel", "role": "problem", "title": "Research question",
     "reading_order": 1, "claim_ids": ["question-claim"], "source_ids": ["S1"],
     "locator": "Introduction, final paragraph"}
  ],
  "claims": [
    {"claim_id": "question-claim", "text": "Exact source-faithful display claim",
     "source_ids": ["S1"], "locator": "Introduction, final paragraph, sentence 2"}
  ]
}
```

Declare four panels with roles `problem`, `method`, `results`, and `conclusion` exactly once and reading orders 1–4. Every panel and claim needs a precise locator. `claim_ids` defines the panel-to-point mapping; all evidence claims must appear once in the specification. A panel may contain a child component, source-bound claims, or both. Chart panels reference their root `data_mappings` through `data_element_id`. The abstract evidence audit checks this story coverage; `audit_abstract.py` separately checks child audit/hash bindings and chart encodings.

`interfaces` may be empty for mechanisms and charts. `from_interface`/`to_interface` are null when the source identifies only entities or a side rather than a named port. Stable `element_id` values must be unique within each collection, including data mappings; duplicate IDs fail the evidence audit. Preserve exact source labels even when the display label is abbreviated; explain consequential abbreviations in a note or legend.

## Source extraction

1. Read the task and contract before all listed files. Compute hashes for files actually used.
2. For PDFs, use both text extraction and rendered pages for figures, tables, captions, and methods. Text alone can miss arrowheads and grouping; page images alone can garble labels.
3. Locate the primary source for `figure03`, its caption, and relevant context. A filename or incorrect domain label cannot establish its biology.
4. For source data, inspect headers, row counts, data types, categories, missing values, and units. Record exact rows/keys. Do not silently impute, normalize, smooth, aggregate, or drop rows.
5. For existing SVG, inspect XML IDs, groups, text runs, transforms, markers, CSS, and linked images. Render the original before editing so accidental changes can be detected.
6. For raster-only sources, use OCR only as an extraction aid. Confirm consequential labels and numbers against the clearest source. Tracing a raster does not preserve vector editability.

## Scientific interpretation rules

- **Identity:** distinguish repeated instances of the same component class with stable IDs and source-supported labels. Do not collapse two units into one because they share a name.
- **Direction:** relation `A -> B` stores A as subject/from and B as object/to. The marker belongs at B. Validate both metadata and final pixels.
- **Interface:** physical assembly establishes connectivity, not automatically material direction. A flow needs evidence for its endpoints and direction.
- **Sequence:** source numbering is data. Preserve it exactly, including intentional branches or non-contiguous numbers. Sequence is not molecular activation.
- **Hierarchy:** membership uses a container/lane. A `containment` relation points from a declared lane/group ID to an entity ID and must match `node.lane` or `groups[].contains`; it is not an edge. A `parallel` relation connects two declared entities, implies no causal arrow, and requires rendered inspection of same-level branch structure. Stages, subsystems, compartments, and complexes need distinct visual structures.
- **Sign:** activation and inhibition are different relations. A downward expression change alone does not prove direct inhibition.
- **Scope:** condition-specific relations retain their conditions and qualifiers when omission would mislead.
- **Loops:** recycle or feedback must have an evidenced target and explicit return geometry. Do not infer a loop to balance a layout.
- **Data:** display exact values and units. Record any explicitly requested transformation and retain original inputs. Map bars to length and lines/scatters to position for their declared fields. Multi-series bars require distinct hatches and multi-series line/scatter charts require distinct markers; color alone is insufficient. Scatter area/brightness encodings additionally require `fields.size`/`fields.color`, numeric units, increasing domains, linear scale records, `visual_channels`, and an area legend/colorbar; marker size is area, never radius. Unsupported transformations or decorative unscaled glyphs fail rather than substituting a plausible encoding.
- **Scale:** node dimensions and connector lengths are schematic unless a quantitative mapping is declared and evidenced. A `scale_bar` annotation additionally requires value, unit, target, SVG length, and `geometry_mapping`; without that mapping, omit the scale bar and record the limitation rather than inventing one.
- **Inference:** scientific judgment guides expression, not new facts. Mark unavoidable interpretations as inferred and expose them in the result.

## Layout and numbering rules

1. Choose one dominant reading direction for the main process. Place stages/subsystems in lanes and keep membership explicit.
2. Assign every repeated component its own node and every documented connection its own edge. Use named ports when interfaces matter; side-only ports are acceptable when that is all the source establishes.
3. Use separate paths for parallel branches and merges. Route return loops outside the main sequence with explicit waypoints. Avoid dangling arrows and accidental contact with unrelated nodes.
4. Render step numbers as separate badges with `data-step-number`, not as text manually prepended to labels. Preserve source order in metadata.
5. Use one visual encoding per relation type. Material, energy, signal, assembly, dependency, waste, and recycle must differ by marker/line style as well as color.
6. Include every used relation type exactly once in the legend and no unused types. Keep legend geometry outside the scientific topology.
7. Use concise source-faithful labels and explicit line breaks. Do not shrink text below readability to avoid revising layout.
8. Split an overcrowded figure into source-supported panels or stages rather than dropping required elements or caveats.

## Evidence-to-specification audit

Run `audit_evidence.py` before building. It checks declared source identity/hash, entity and relation coverage, endpoints, direction, interfaces, containment membership, parallel endpoints, chart mappings, and explicit canvas/font constraints. Omitted required entities, relations, or interfaces fail; optional omissions remain visible as warnings and may carry an `exclusion_reason`. Chart `source_ids` must identify the exact source record for `spec.data`, not merely any declared source. After plotting, `audit_chart.py` independently checks actual rows, units, transforms, channels, legend labels, and final hashes for both standalone and composed charts. An inferred displayed element requires an unresolved issue and a qualified/nonmaterial treatment; a resolved issue does not excuse a new inference. The audit cannot decide whether the interpretation is scientifically correct; that requires reading the cited source.

Every displayed scientific node and edge must map to exactly one ledger item. Lane and group IDs are layout containers and need their own sources but need not duplicate an entity. Navigational annotations may lack evidence; scientific annotations may not.

## Element-level cross-check

Maintain a row for every scientific element:

| element_id | kind | display content | relation/geometry | source + locator | status |
|---|---|---|---|---|---|
| pump-1 | entity | exact label | node with named outlet | S1, Methods para. 2 | verified |
| flow-1 | relation | pump to reactor | material arrow at reactor inlet | S1, Fig. 3 | verified |
| D1 | data mapping | response (unit) | y-axis/series | S2, named rows | verified |

`verified` means compared with the actual source and latest rendered output. Use `ambiguous`, `missing`, `inferred`, or `not_checked` where applicable. An SVG parse or literal quotation match is not scientific verification.

## Rendered visual checklist

Inspect the final-size PNG and a render of the exported PDF:

- text is readable, correctly spelled, inside its intended container, and not clipped;
- no nodes, ports, labels, legend entries, or panel letters overlap unintentionally;
- every connector attaches to the intended node/interface and has the correct marker at the correct end;
- lanes/containers include all and only their members;
- parallel branches read as parallel and numbered sequences match the source;
- branch, merge, recycle, waste, and termination paths are unambiguous;
- line/marker styles and colors match the legend exactly;
- category count/order/colors/markers/hatches match source mappings and remain distinguishable in grayscale;
- continuous colorbar domains and area-legend values match their fields, units, and normalization records;
- nested component fonts remain readable after scaling; `min_effective_font_size` is a structural minimum, not a substitute for final-size inspection;
- values, axis labels, units, conditions, scale bars, panel labels, canvas, effective resolution, and actual font/fallback match the task;
- editing introduced no unsupported entity or accidental unrelated change.

Record the preview filenames and actual inspection outcome. If image-capable inspection is unavailable, set visual checking to `not_performed`; do not claim overlap, font, or readability checks passed.

## Change control

Keep original inputs immutable. Each iteration records prior/final output hashes, changed element IDs, reason, evidence, and unresolved issues. Regenerate all exports from the newest editable source and repeat structural and visual checks. Do not patch only a preview or only the result JSON.
