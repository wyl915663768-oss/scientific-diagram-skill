---
name: academic-slide-adapter
description: Adapt research papers, starting decks, figures, and academic templates into editable PowerPoint presentations while preserving real slide-layout/master inheritance, page-level evidence mappings, speaker notes, typography and image constraints, and checked PDF/PNG renders. Use for academic presentation template application, paper-to-slides workflows, deck reformatting, or batch layout adaptation from actual source material. Do not use for standalone scientific diagrams, manuscript writing, statistical-method selection, posters, or purely artistic slide decoration.
---
# Evidence-bound academic slide adaptation

Produce a reviewable chain from the actual research material and required template to an editable deck, presenter notes, real exports, and per-slide checks. A valid PPTX container or an attractive first slide does not establish template inheritance, scientific fidelity, or visual validity.

## Runtime and priorities

Let `SKILL_DIR=/skills/weekly-skill` in Harbor; otherwise resolve it from this loaded Skill directory. Read `/input/case.json`, the actual `/input/task.md`, `environment/resources.yaml` when present, and every relevant original PDF, template, starting deck, figure, and data file. Work under `/app/work`; write final editable artifacts, exports, evidence records, and `result.json` under `/app/output`.

Preserve `case_id` and every original `output_contract` field, nesting, value type, and status vocabulary. Original inputs remain unchanged. Keep an early `in_progress` result and improve it incrementally within the runtime budget. Do not fabricate source findings, fonts, software state, rendering, official cases, comparison baselines, or scores.

Use only actual source files as scientific evidence. Do not infer results from filenames, an incorrect domain label, expected biology, or a template's example text. Prepared examples in `assets/` are synthetic interface examples, not organizer answers. See [references/example.md](references/example.md) for the minimum runnable interface and its required placeholder inputs.

## 1. Inventory and initialize

1. Identify the requested audience, duration, slide count, required template, starting deck, output formats, language, and whether figures must remain linked to source data.
2. Read the paper's actual sections, captions, tables, and limitations. Use a native PDF parser where available and inspect rendered pages for equations or figures whose meaning is not recoverable from text alone.
3. Inventory template masters, layout names, placeholder indices, theme fonts/colors, page dimensions, and existing slide content. Distinguish a template with example slides from a starting deck whose content must be edited. Set `TEMPLATE_OR_DECK` to the actual input PPTX and retain a deterministic inventory:

```bash
python "$SKILL_DIR/scripts/inspect_template.py" \
  --input "$TEMPLATE_OR_DECK" --out /app/work/template-inventory.json
```

4. Initialize the result without overwriting an existing run:

```bash
python "$SKILL_DIR/scripts/init_result.py" \
  --case /input/case.json --output /app/output/result.json
```

Create a source ledger containing stable source IDs, actual paths, SHA-256 values when available, document versions, section/page/figure/table locators, and uncertainty. A page number alone is insufficient when the document has several versions; retain the file identity.

## 2. Choose the correct adaptation path

Use **create** when a target template must be applied to newly authored slides or when a separate source deck must be migrated into a different target template. `build_deck.py` starts from the real target PPTX, retains its masters/layouts/theme, removes only its example slides, and adds slides using named or zero-based indexed layouts.

Use **adapt** only when editing an existing deck while retaining its current layout relationships and non-targeted objects. The plan must contain one entry per existing slide in current order. This mode changes specified titles/placeholders and explicitly added objects; it does not silently restyle or delete unrelated shapes.

Do not claim template inheritance because colors were copied manually. Each output slide must retain an internal `slideLayout` relationship and its layout must retain a `slideMaster` relationship. If the requested layout or required placeholder is absent, stop or use an explicit textbox fallback and record the loss of placeholder inheritance. Never silently drop content.

## 3. Author the page-level plan

Read [references/method.md](references/method.md) before deciding scientific and narrative content. Create one UTF-8 JSON plan based on [references/contracts.md](references/contracts.md), with these decisions explicit:

- the research question, methods, principal results, and limitations forming one spoken argument;
- one page-level claim per slide and the order in which the audience should encounter it;
- exact title, figure/table number, quotation/numeric value, unit, and source locator;
- speaker notes explaining the transition, not a paragraph copied from the paper;
- source and uncertainty entries supporting every substantive slide, including title/context slides;
- layout name/index and placeholders to use, plus any deliberate textbox fallback;
- image bounds and `contain` versus `cover` behavior, alt text, visible caption, and source figure identity.

Prefer real placeholders for titles and body text. Leave font, color, and paragraph properties unset when the template should supply them. Textboxes require explicit font family and size because they do not inherit layout text styling. Do not reduce text below the planned minimum to force apparent fit; shorten, split, or reposition content.

Keep a direct relationship between scientific statements and their support. When a page combines results from multiple figures or sections, list multiple evidence entries. A citation to an entire paper is not a sufficient locator for a numeric result or figure-specific claim.

## 4. Build an editable PPTX

```bash
python "$SKILL_DIR/scripts/build_deck.py" \
  --plan /app/work/deck-plan.json \
  --output /app/output/presentation.pptx \
  --report /app/output/build-report.json
```

The builder verifies source hashes when supplied, refuses source/input overwrite, preserves template and starting-deck originals, and reopens the saved deck to verify slide count, titles, notes, layouts, and relationships. Use `--force` only to replace a generated output deliberately; it never authorizes input replacement.

Check the build report before exporting. Resolve missing layouts/placeholders, incomplete evidence, undersized explicit fonts, out-of-slide objects, and missing images rather than marking them complete. An optional missing placeholder may be skipped only when its content is genuinely nonessential; the report records the omission.

## 5. Render the actual deck

The rendering dependency chain is real LibreOffice conversion followed by Poppler rasterization:

```bash
python "$SKILL_DIR/scripts/render_deck.py" \
  --input /app/output/presentation.pptx \
  --out /app/output/rendered --dpi 150
```

Optional explicit tool paths are `--soffice` and `--pdftoppm`. The renderer uses an isolated LibreOffice profile and retains commands, versions, font inventory when available, file hashes, PDF page count, PNG dimensions, warnings, and errors. It returns success only after verifying a real PDF and one valid PNG per PPTX slide.

A missing renderer or failed conversion produces `status: failed` in the render report. Keep the editable deck and evidence records, set the case result to `partial` or `blocked` as appropriate, and identify the missing capability. Do not substitute an embedded PowerPoint thumbnail or claim a render from a valid ZIP.

## 6. Run structural and provenance checks

```bash
python "$SKILL_DIR/scripts/audit_deck.py" \
  --deck /app/output/presentation.pptx \
  --plan /app/work/deck-plan.json \
  --render-report /app/output/rendered/render-report.json \
  --out /app/output/deck-audit.json
```

The audit checks actual layout/master relationships, slide count and titles, evidence lines in notes, source references and available hashes, shape bounds, nonzero images, explicit font floors, and consistency with the exact rendered deck. Warnings remain visible; failed checks produce a nonzero exit.

This audit is deliberately limited. It does not certify that a claim is scientifically correct, that a citation supports the stated interpretation, or that a rendered slide is legible. Those require source review and visual inspection.

## 7. Inspect every rendered slide

Open the PNGs at useful resolution and inspect the complete deck, not only the cover and first content slides. Check:

- title/body overflow, clipping, unintended line breaks, tiny text, and inherited-font substitution;
- contrast, alignment, margins, page numbers, footers, title positions, and repeated styles;
- aspect ratio, crop boundaries, axis labels, legends, captions, and figure-number agreement;
- slide order, claim/evidence agreement, lecturer notes, transitions, and time coverage;
- missing images, blank pages, accidental template example content, and PDF/PNG page mismatches.

Return to the plan or selected layout for corrections, rebuild, and rerender all affected outputs. Re-run the audit against the new deck hash. Record remaining limitations specifically rather than using a generic visual-quality assertion.

## 8. Finalize the structured result

Update `/app/output/result.json` while preserving all original contract fields. Include:

- `case_id`, `status`, and a concise summary;
- editable PPTX, PDF, PNG preview paths, plan/build/audit/render reports and their versions or hashes;
- source ledger and per-slide evidence mappings;
- template/layout results, speaker-note status, visual/structural/scientific check states;
- changes made during adaptation and uncertainties or unsupported claims.

Use `complete` only when the required scientific content, editable deck, notes, provenance, real exports, structural audit, and full-slide visual inspection all passed. Use `partial` when useful artifacts exist but a required capability or check remains unresolved. Distinguish missing source material, unreadable evidence, failed build, failed export, and failed scientific interpretation; these are not interchangeable errors.

## Failure handling

- **Missing paper/figure/template**: stop dependent claims, list the missing input, and preserve any independent audit that can still run.
- **Missing layout or placeholder**: choose another actual layout or author an explicit fallback; report inheritance consequences.
- **Text overflow or undersized font**: reduce authored content, split a slide within the requested count constraints, or change the box/layout; do not hide overflow by shrinking below the declared floor.
- **Missing font**: inspect actual availability and the rendered result; use an available deliberate fallback and record it rather than asserting theme fidelity without qualification.
- **Broken figure source**: retain the citation and identify the missing image; do not redraw scientific data from memory.
- **Export failure**: retain the PPTX and reports, provide structured renderer errors, and mark the corresponding deliverables incomplete.
- **Repeated validation failure**: save the last honest partial result and reports instead of consuming the full runtime on cosmetic retries.
