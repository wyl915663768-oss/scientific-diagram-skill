---
name: academic-slide-adapter
description: Adapt research papers, starting decks, figures, and academic templates into editable PowerPoint presentations while preserving real slide-layout/master inheritance, page-level evidence mappings, speaker notes, typography and image constraints, version diffs, and checked PDF/PNG renders. Use for academic presentation template application, paper-to-slides workflows, deck reformatting, or batch layout adaptation from actual source material. Do not use for standalone scientific diagrams, manuscript writing, statistical-method selection, posters, or purely artistic slide decoration.
---
# Evidence-bound academic slide generation and editing

Produce a reviewable chain from actual research material and the required workorder/template to an editable deck, presenter notes, real exports, per-slide diffs, and per-slide checks. A valid PPTX container, complete JSON, or attractive cover does not establish scientific fidelity, template inheritance, or visual validity.

## Runtime and priorities

Let `SKILL_DIR=/skills/weekly-skill` in Harbor; otherwise resolve it from this loaded Skill directory. Read `/input/case.json`, `/input/material.json`, `/input/artifacts/slide-workorder.json`, the actual `/input/task.md`, `environment/resources.yaml` when present, and every relevant original PDF, template, starting deck, figure, and data file. Work under `/app/work`; write final editable artifacts, exports, evidence records, version records, and `result.json` under `/app/output`.

The workorder governs the requested mode, total slide count, audience, language, duration, source preservation, template/starting deck, and output formats; the case governs `case_id` and `output_contract`; original research materials govern scientific claims. Do not silently resolve conflicting instructions. Record the conflict in `exceptions`, preserve the stricter explicit constraint when feasible, and stop dependent claims when the conflict prevents delivery.

Preserve every original `output_contract` field, nesting, value type, and status vocabulary. Original inputs remain unchanged. Do not fabricate source findings, fonts, software state, rendering, official cases, comparison baselines, timings, or scores. Prepared examples in `assets/` are synthetic interface examples, not organizer answers.

Prioritize source fidelity and required content, then an editable deck and early structured result, real rendering, complete source/visual review, and cosmetic refinement. Complete initialization and inventory within the first 5% of runtime, freeze a source-grounded plan by about 45%, obtain a first real render by 70%, and reserve the remainder for every-slide review and finalization. At most two full rebuild-render-review cycles are expected. Save an honest partial result rather than exhausting the 900-second budget on a late cosmetic retry.

## 1. Initialize and inspect the actual workorder

Run before PDF extraction or detailed inspection:

```bash
python "$SKILL_DIR/scripts/init_result.py" \
  --case /input/case.json --output /app/output/result.json

python "$SKILL_DIR/scripts/inspect_workorder.py" \
  --case /input/case.json --material /input/material.json \
  --workorder /input/artifacts/slide-workorder.json \
  --out /app/work/workorder-inventory.json
```

The initializer does not overwrite an existing run and selects an early status allowed by the actual contract. The inspector inventories explicit fields, repeated/ambiguous values, path-like strings, existing files, and hashes. Its normalized values are candidates only: read the original wording and resolve ambiguity before authoring the plan. Record `missing_input` separately from `unreadable_input`, `unsupported_input`, and `not_attempted`.

## 2. Extract source text and figures

Read [references/method.md](references/method.md) before choosing scientific content. Extract page-addressable text and real PDF page images:

```bash
python "$SKILL_DIR/scripts/extract_pdf.py" \
  --input /input/paper.pdf --out /app/work/paper-extract --dpi 140
```

Use the actual input path rather than the illustrative name. `--pages 1,3-6` limits rendering only; full text is still extracted. Read the entire text for the research question, methods, principal results, and limitations. Inspect every cited figure/table and all rendered pages whose meaning is not recoverable from text. Little extractable text triggers an OCR/inspection warning, not a license to infer content.

For a figure/panel inside a rendered page, first inspect the page and determine exact source-pixel bounds. Crop without resampling or retouching:

```bash
python "$SKILL_DIR/scripts/crop_image.py" \
  --input /app/work/paper-extract/pages/page-007.png \
  --output /app/work/figures/paper-p007-fig3b.png \
  --box-px 120,360,1480,1730 \
  --source-id paper --locator 'v3, p. 7, Fig. 3b' \
  --report /app/work/figures/paper-p007-fig3b.crop.json
```

The coordinates illustrate syntax only. Retain axis labels, units, legends, conditions, scale bars, and significance markers. Use supplied original figure files when available and record their hashes. Never invent a missing figure or treat a schematic as experimental data.

## 3. Inventory the real template or starting deck

```bash
python "$SKILL_DIR/scripts/inspect_template.py" \
  --input "$TEMPLATE_OR_DECK" --out /app/work/template-inventory.json
```

Record masters, layout names/parts, placeholder indices, theme fonts/colors, page dimensions, and existing slide content. The inventory lists each slide shape's actual name, ID, type, geometry, placeholder metadata, and text excerpt for deliberate adapt-mode targeting. Inspect both files separately when a target template and a separate starting deck are supplied.

Use **create** to apply a target template to newly authored slides or to rebuild a separate source deck's source-grounded narrative in that template. Use **adapt** only for one-to-one editing of an existing deck in current order; its plan must contain one entry per existing slide and retains that deck's layouts. Do not claim that adapt mode applies a different target template. Every output slide must retain an internal `slideLayout` relationship and its layout must retain a `slideMaster` relationship.

Prefer real title/body placeholders. If no real title placeholder exists, use an explicit `title_fallback`; it creates a named, editable textbox and records the inheritance loss. In adapt mode, `remove_shapes` may remove only exact shape names or IDs explicitly targeted in the plan. Never leave unreported example objects behind, cover an old object as a substitute for deletion, or delete unrelated content.

## 4. Author the page-level plan and review basis

Create one UTF-8 JSON plan following [references/contracts.md](references/contracts.md). For each slide, define:

- `narrative_role`, one source-bounded `claim`, and `planned_seconds` within the actual time budget;
- exact title and concise visible content rather than paragraphs copied in paper order;
- `speaker_notes` that explain the conclusion, qualification, and transition without duplicating visible bullets;
- one or more precise `evidence` entries with `source_id`, locator, support relation, `evidence_type`, and `attribution`;
- `source_excerpt` for critical text-locked values or wording when available, preserving comparator, conditions, units, direction, and qualifiers;
- actual layout/placeholders, deliberate textbox fallbacks, and every uncertainty;
- image `source_id` and `locator` exactly matching a slide evidence entry, plus bounds, fit, alt text, and visible caption.

Distinguish current-work results from prior work, external context, and results computed from supplied data. Do not silently relabel source figures, strengthen causality, reconcile conflicting results, or add precision. A paper-level citation is insufficient for a numeric or figure-specific claim. The plan, source ledger, rendered pages, diff, and review records together form the page-level review basis; none alone proves scientific correctness.

## 5. Build the editable PPTX and retain versions

```bash
python "$SKILL_DIR/scripts/build_deck.py" \
  --plan /app/work/deck-plan.json \
  --output /app/output/presentation.pptx \
  --report /app/output/build-report.json
```

The builder verifies declared source hashes, protects inputs, checks slide/time/image-evidence constraints, writes real notes, and reopens the saved deck to verify titles, notes, layouts, and relationships. `--force` deliberately replaces a generated output, never an input. Before any rebuild, copy the current deck, plan, build report, render report, and reviews into a new `/app/work/versions/vN/` directory; never overwrite the only prior version. Resolve failed checks rather than marking them complete. Do not shrink text below the declared floor to hide overflow; shorten, split/recombine within the required count, reposition, or change layout.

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

## 7. Audit structure and generate the version diff

```bash
python "$SKILL_DIR/scripts/audit_deck.py" \
  --deck /app/output/presentation.pptx \
  --plan /app/work/deck-plan.json \
  --render-report /app/output/rendered/render-report.json \
  --require-render \
  --out /app/output/deck-audit.json

python "$SKILL_DIR/scripts/diff_decks.py" \
  --before "$BEFORE_DECK" --after /app/output/presentation.pptx \
  --plan /app/work/deck-plan.json --out /app/output/version-diff.json
```

The audit checks actual layout/master relationships, titles, evidence/notes, plan and timing consistency, shape bounds, images, explicit font floors, source hashes, exact deck/render agreement, and the actual PDF/PNG files and hashes. It does not certify scientific meaning or visual legibility.

For adapt mode, `BEFORE_DECK` is the original starting deck. For a revision, use the retained immediately previous version. For a first create-mode run with no previous version, the target template is an acceptable positional structural baseline, but its example-slide removals must not be described as scientific revisions. The diff records slide/layout/notes/title changes and added, removed, or modified shapes with text, geometry, placeholders, alt text, crops, and image hashes. It does not judge whether a change was justified.

## 8. Inspect every slide

Use the contact sheet to check sequence and consistency, then open every full-resolution PNG. Copy `assets/example_reviews.json` to `/app/work/reviews.json`, replace its synthetic contents, and set the actual deck SHA-256. For every slide, record scientific, visual, and speaker-note checks. Mark a group `pass` only after all its listed checks were actually performed; use `warn` or `fail` with specific notes for remaining limitations. Check values/units, figure identity and attribution, claim strength, limitations, overflow/clipping, labels/legends, contrast, template consistency, notes, and transitions.

```bash
python "$SKILL_DIR/scripts/review_deck.py" \
  --deck /app/output/presentation.pptx \
  --plan /app/work/deck-plan.json \
  --render-report /app/output/rendered/render-report.json \
  --reviews /app/work/reviews.json \
  --out /app/output/review-report.json
```

After any content/layout correction, archive the prior version, rebuild, rerender, rerun the audit and diff, and replace reviews so their deck hash matches the new artifact. Do not reuse an earlier visual pass for a changed deck. To roll back, restore an archived deck as a new current version, rerender it, and create a new diff; do not erase the failed version's records.

## 9. Finalize and validate the original contract

Fill any case-specific contract fields not populated by the standard artifacts before finalization. Then run:

```bash
python "$SKILL_DIR/scripts/finalize_result.py" \
  --case /input/case.json --result /app/output/result.json \
  --plan /app/work/deck-plan.json \
  --workorder-report /app/work/workorder-inventory.json \
  --build-report /app/output/build-report.json \
  --render-report /app/output/rendered/render-report.json \
  --diff-report /app/output/version-diff.json \
  --audit /app/output/deck-audit.json \
  --review-report /app/output/review-report.json
```

The finalizer links actual artifacts and hashes, retains uncertainties/change records, validates the original contract without coercing types, and returns nonzero for a partial or invalid result. For this task it populates `editable_source` with the actual PPTX path, `export_artifact` with the actual PDF path, `content_map` with page claims/evidence/notes/layouts, `compliance_checks` with separate workorder/scientific/visual/structural/version/contract checks, and `exceptions` with unresolved stages and report errors. Empty artifact strings in a partial result mean unavailable, not produced.

If a stage is absent or its report is unreadable, run the same command with `--allow-partial` and omit unavailable report arguments. This writes the current honest result and failed-stage list; it never promotes the run to `complete`. `complete` requires successful build and real render, no failed structural checks, a matching diff, complete per-slide reviews with no unresolved warning, substantive notes, a readable workorder inventory, and a valid contract. Otherwise use the contract's honest partial/blocked value and identify the exact failed stage.

## Failure handling

- **Missing/encrypted/damaged PDF**: stop dependent claims; distinguish absence from read/decrypt failure. Do not infer content from labels.
- **Image-only text or equations**: inspect real renders and use available OCR; record regions that remain unreadable.
- **Broken/missing figure**: retain its locator and limitation; never redraw data from memory.
- **Missing layout/placeholder**: select another actual layout or record an explicit textbox fallback and its inheritance loss.
- **Old-deck objects**: remove only planned targets; if the requested slide count differs, use the correct create/adapt path rather than silently dropping slides.
- **Overflow/undersized text/missing font**: revise content/layout, inspect actual availability and exports, and retain a specific fallback record.
- **Export/audit/review failure**: retain PPTX and reports, mark affected outputs incomplete, and keep scientific, visual, structural, version, and contract checks separate.
- **Repeated failure or time exhaustion**: save the last honest partial result and unresolved checklist; do not consume the full runtime on cosmetic retries.

For a requested local comparison, use identical inputs, template, software, slide constraints, and criteria, and record elapsed time, rebuilt slides, failed checks, and scientific/visual deviations separately. Synthetic local tests establish software behavior only; official repeated fixed-case evaluation determines quality or efficiency gains.
