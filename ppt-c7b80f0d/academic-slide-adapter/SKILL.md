---
name: academic-slide-adapter
description: Adapt research papers, starting decks, figures, and academic templates into editable PowerPoint presentations while preserving real slide-layout/master inheritance, page-level evidence mappings, speaker notes, typography and image constraints, and checked PDF/PNG renders. Use for academic presentation template application, paper-to-slides workflows, deck reformatting, or batch layout adaptation from actual source material. Do not use for standalone scientific diagrams, manuscript writing, statistical-method selection, posters, or purely artistic slide decoration.
---
# Evidence-bound academic slide adaptation

Produce a reviewable chain from actual research material and the required template to an editable deck, presenter notes, real exports, and per-slide checks. A valid PPTX container, complete JSON, or attractive cover does not establish scientific fidelity, template inheritance, or visual validity.

## Runtime and priorities

Let `SKILL_DIR=/skills/weekly-skill` in Harbor; otherwise resolve it from this loaded Skill directory. Read `/input/case.json`, the actual `/input/task.md`, `environment/resources.yaml` when present, and every relevant original PDF, template, starting deck, figure, and data file. Work under `/app/work`; write final editable artifacts, exports, evidence records, and `result.json` under `/app/output`.

Preserve `case_id` and every original `output_contract` field, nesting, value type, and status vocabulary. Original inputs remain unchanged. Do not fabricate source findings, fonts, software state, rendering, official cases, comparison baselines, timings, or scores. Prepared examples in `assets/` are synthetic interface examples, not organizer answers.

Prioritize in this order: source fidelity and required content; editable deck and early structured result; real rendering; complete source/visual review; cosmetic refinement. Save an honest partial result rather than exhausting the budget on a late cosmetic retry.

## 1. Initialize before expensive processing

Run this before PDF extraction or detailed inspection:

```bash
python "$SKILL_DIR/scripts/init_result.py" \
  --case /input/case.json --output /app/output/result.json
```

The initializer does not overwrite an existing run and selects an early status allowed by the actual contract. Record the requested audience, language, duration, exact slide count, required template/starting deck, output formats, and source-linking requirements. If a required input is absent, record `missing_input` separately from `unreadable_input`, `unsupported_input`, and `not_attempted`; stop dependent claims.

Under the Harbor budget, complete initialization and inventory within the first 5% of runtime, freeze a source-grounded plan by about 45%, obtain a first real render by 70%, and reserve the remainder for every-slide review and finalization. At most two full rebuild-render-review cycles are expected. Keep independent artifacts when a later stage fails. The organizer supplies official baselines and repetitions; do not spend case runtime constructing a substitute benchmark.

## 2. Extract source text and figures

Read [references/method.md](references/method.md) before choosing scientific content. Extract page-addressable text and real PDF page images:

```bash
python "$SKILL_DIR/scripts/extract_pdf.py" \
  --input /input/paper.pdf --out /app/work/paper-extract --dpi 140
```

Use the actual input path rather than the illustrative name. `--pages 1,3-6` limits rendering only; the full text is still extracted. Read the entire text for the research question, methods, principal results, and limitations. Inspect every cited figure/table and all rendered pages whose meaning is not recoverable from text. Little extractable text triggers an OCR/inspection warning, not a license to infer content.

For a figure/panel inside a rendered page, first inspect the page and determine exact source-pixel bounds. Crop without resampling or retouching:

```bash
python "$SKILL_DIR/scripts/crop_image.py" \
  --input /app/work/paper-extract/pages/page-007.png \
  --output /app/work/figures/paper-p007-fig3b.png \
  --box-px 120,360,1480,1730 \
  --source-id paper --locator 'v3, p. 7, Fig. 3b' \
  --report /app/work/figures/paper-p007-fig3b.crop.json
```

The coordinates above illustrate syntax only. Retain axis labels, units, legends, conditions, scale bars, and significance markers. Use supplied original figure files when available and record their hashes. Never invent a missing figure or treat a schematic as experimental data.

## 3. Inventory the real template or starting deck

```bash
python "$SKILL_DIR/scripts/inspect_template.py" \
  --input "$TEMPLATE_OR_DECK" --out /app/work/template-inventory.json
```

Record masters, layout names/parts, placeholder indices, theme fonts/colors, page dimensions, and existing slide content. The inventory lists each slide shape's actual name, ID, type, geometry, placeholder metadata, and text excerpt for deliberate adapt-mode targeting. Use **create** to apply a target template to newly authored slides or migrate a separate source deck into that template. Use **adapt** only for one-to-one editing of an existing deck in current order; its plan must contain one entry per existing slide. Every output slide must retain an internal `slideLayout` relationship and its layout must retain a `slideMaster` relationship.

Prefer real title/body placeholders. If no real title placeholder exists, use an explicit `title_fallback`; it creates a named, editable textbox and records the inheritance loss. In adapt mode, `remove_shapes` may remove only exact shape names or IDs explicitly targeted in the plan. Never leave unreported example objects behind or delete unrelated content.

## 4. Author the page-level plan and gold review basis

Create one UTF-8 JSON plan following [references/contracts.md](references/contracts.md). For each slide, define:

- `narrative_role`, one source-bounded `claim`, and `planned_seconds` within the actual time budget;
- exact title and concise visible content rather than paragraphs copied in paper order;
- `speaker_notes` that explain the conclusion, qualification, and transition without duplicating visible bullets;
- one or more precise `evidence` entries with `source_id`, locator, support relation, `evidence_type`, and `attribution`;
- `source_excerpt` for critical text-locked values or wording when available, preserving comparator, conditions, units, direction, and qualifiers;
- actual layout/placeholders, deliberate textbox fallbacks, and every uncertainty;
- image `source_id` and `locator` exactly matching a slide evidence entry, plus bounds, fit, alt text, and visible caption.

Distinguish current-work results from prior work, external context, and results computed from supplied data. Do not silently relabel source figures, strengthen causality, reconcile conflicting results, or add precision. A paper-level citation is insufficient for a numeric or figure-specific claim. The plan, source ledger, rendered pages, and review records together form the page-level gold/review basis; none alone proves scientific correctness.

## 5. Build and verify the editable PPTX

```bash
python "$SKILL_DIR/scripts/build_deck.py" \
  --plan /app/work/deck-plan.json \
  --output /app/output/presentation.pptx \
  --report /app/output/build-report.json
```

The builder verifies declared source hashes, protects inputs, checks slide/time/image-evidence constraints, writes real notes, and reopens the saved deck to verify titles, notes, layouts, and relationships. `--force` deliberately replaces a generated output, never an input. Resolve failed checks rather than marking them complete. Do not shrink text below the declared floor to hide overflow; shorten, split/recombine within the required count, reposition, or change layout.

## 6. Render the exact saved deck

```bash
python "$SKILL_DIR/scripts/render_deck.py" \
  --input /app/output/presentation.pptx \
  --out /app/output/rendered --dpi 150

python "$SKILL_DIR/scripts/make_contact_sheet.py" \
  --render-report /app/output/rendered/render-report.json \
  --out /app/output/rendered/contact-sheet.png \
  --report /app/output/rendered/contact-sheet.json
```

Rendering requires real LibreOffice conversion and Poppler rasterization. Optional explicit tool paths are `--soffice` and `--pdftoppm`. The renderer records commands, versions, fonts when available, hashes, PDF pages, and PNG dimensions/hashes. A missing renderer or conversion failure is `partial`/`blocked`, never a successful preview. The contact sheet is an overview aid, not a substitute for full-resolution slides.

## 7. Audit structure and inspect every slide

```bash
python "$SKILL_DIR/scripts/audit_deck.py" \
  --deck /app/output/presentation.pptx \
  --plan /app/work/deck-plan.json \
  --render-report /app/output/rendered/render-report.json \
  --require-render \
  --out /app/output/deck-audit.json
```

The audit checks actual layout/master relationships, titles, evidence/notes, plan and timing consistency, shape bounds, images, explicit font floors, source hashes, exact deck/render agreement, and the actual PDF/PNG files and hashes listed by the render report. It does not certify scientific meaning or visual legibility.

Use the contact sheet to check sequence and consistency, then open every full-resolution PNG. Copy `assets/example_reviews.json` to `/app/work/reviews.json`, replace its synthetic contents, and set the actual deck SHA-256. For every slide, record scientific, visual, and speaker-note checks. Mark a group `pass` only after all its listed checks were actually performed; use `warn` or `fail` with specific notes for remaining limitations. Check values/units, figure identity and attribution, claim strength, limitations, overflow/clipping, labels/legends, contrast, template consistency, notes, and transitions.

```bash
python "$SKILL_DIR/scripts/review_deck.py" \
  --deck /app/output/presentation.pptx \
  --plan /app/work/deck-plan.json \
  --render-report /app/output/rendered/render-report.json \
  --reviews /app/work/reviews.json \
  --out /app/output/review-report.json
```

After any content/layout correction, rebuild, rerender, rerun the audit, and replace reviews so their deck hash matches the new artifact. Do not reuse an earlier visual pass for a changed deck.

## 8. Finalize and validate the original contract

Fill any case-specific contract fields not populated by the standard artifacts before finalization. Then run:

```bash
python "$SKILL_DIR/scripts/finalize_result.py" \
  --case /input/case.json \
  --result /app/output/result.json \
  --plan /app/work/deck-plan.json \
  --build-report /app/output/build-report.json \
  --render-report /app/output/rendered/render-report.json \
  --audit /app/output/deck-audit.json \
  --review-report /app/output/review-report.json
```

The finalizer links actual artifacts and hashes, retains uncertainties/change records, populates standard aliases, validates the original contract without coercing types, and returns nonzero for a partial or invalid result. `complete` requires successful build and real render, no failed structural checks, complete per-slide reviews with no unresolved warning, substantive notes, and a valid contract. Otherwise use the contract's honest partial/blocked value and identify the exact failed stage. If the run ends before all reports exist, preserve the early result and record missing capabilities and unrun checks explicitly.

## Failure handling

- **Missing/encrypted/damaged PDF**: stop dependent claims; distinguish absence from read/decrypt failure. Do not infer content from labels.
- **Image-only text or equations**: inspect real renders and use available OCR; record regions that remain unreadable.
- **Broken/missing figure**: retain its locator and limitation; never redraw data from memory.
- **Missing layout/placeholder**: select another actual layout or record an explicit textbox fallback and its inheritance loss.
- **Old-deck objects**: remove only planned targets; if the requested slide count differs, use the correct create/adapt path rather than silently dropping slides.
- **Overflow/undersized text/missing font**: revise content/layout, inspect actual availability and exports, and retain a specific fallback record.
- **Export/audit/review failure**: retain PPTX and reports, mark affected outputs incomplete, and keep scientific, visual, structural, and contract checks separate.
- **Repeated failure or time exhaustion**: save the last honest partial result and unresolved checklist; do not consume the full runtime on cosmetic retries.

For a requested local comparison, use identical inputs, template, software, slide constraints, and criteria, and record elapsed time, rebuilt slides, failed checks, and scientific/visual deviations separately. Synthetic local tests establish software behavior only; official repeated fixed-case evaluation determines quality or efficiency gains.
