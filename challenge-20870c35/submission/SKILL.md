---
name: evidence-led-academic-slides
description: Organize supplied papers, research records, templates, or starting decks into audience- and time-specific academic presentations with one evidence-bound claim per slide, editable PPTX notes, source locators, Q&A preparation, and verified PDF/PNG exports. Use for group meetings, defenses, review talks, template adaptation, or slide reorganization where scientific fidelity and page-level provenance matter. Do not use for writing a paper from scratch, inventing research results or figures, standalone graphic design, or generic presentations without scholarly source material.
---

# Evidence-led academic slide organization

Build a reviewable chain from the **actual case inputs** to a talk that a specified audience can deliver within the stated time and slide constraints. A valid PPTX container, copied theme colors, or an attractive cover does not establish scientific fidelity, template inheritance, or a complete talk.

## Runtime contract and priorities

In Harbor, set `SKILL_DIR=/skills/weekly-skill`; elsewhere resolve it from this loaded Skill directory. Read `/input/case.json`, the actual `/input/task.md`, `environment/resources.yaml` when present, and every relevant original paper, supplement, research record, template, starting deck, figure, and data file. Work under `/app/work`; put final editable artifacts, exports, evidence records, and `result.json` under `/app/output`.

Preserve `case_id` and every original `output_contract` field, nesting, value type, and status vocabulary. Never modify original inputs. Initialize an honest `in_progress` result early, save useful partial artifacts after each stage, and improve them incrementally within the runtime budget. Do not fabricate source findings, review outcomes, fonts, software state, renderings, official cases, baselines, or scores.

Use only actual source files as scientific evidence. Do not infer findings from filenames, domain labels, expected mechanisms, or template example text. Synthetic files in `assets/` demonstrate interfaces only; they are not organizer answers.

For the fixed 900-second/64-request budget, record a monotonic start time and reserve the final 120 seconds for reviews, result finalization, and reopening key artifacts. Target a source ledger and audited plan by 300 seconds, a built PPTX plus partial checkpoint by 450 seconds, and real rendering plus structural audit by 650 seconds; compress optional figure work before delaying these checkpoints. Batch related file reads and reviews instead of spending one request per small item. Use contact sheets for sequence triage, then inspect full-resolution pages. Retry a failed stage only after a diagnosed change and at most twice for the same cause. Scripts cannot enforce the agent's request count, so track it explicitly.

## Required outcome and closest non-triggers

The required outcome is a source-faithful, editable presentation whose page order, emphasis, spoken notes, timing, and Q&A are explicitly adapted to the case. Every substantive statement must have a precise source locator and a stated evidence strength. This Skill does not perform paper-writing, generate missing scientific results, or redraw scientific data without source data and a transformation record.

Read [references/narrative.md](references/narrative.md) before choosing scientific or narrative content and [references/contracts.md](references/contracts.md) before writing JSON. The deterministic scripts check structure and consistency; they do not replace source comparison or rendered-slide inspection.

## 1. Inventory inputs and initialize the result

1. Extract the report goal, audience, prior knowledge, duration, whether duration includes Q&A, main and total slide counts, language, required template/starting deck, output fields, and any appendix rule. Resolve conflicts by following the actual case instructions; record unresolved ambiguity instead of guessing silently.
2. Read actual sections, captions, tables, equations, limitations, and supplied research records. Use native PDF parsing where available and rendered PDF pages for equations or figures whose meaning is not recoverable from text alone.
3. Distinguish a target template from a starting deck whose content must be edited. Inventory actual masters, layouts, placeholder indices, theme fonts/colors, dimensions, and existing slides:

```bash
python "$SKILL_DIR/scripts/init_result.py" \
  --case /input/case.json --output /app/output/result.json

python "$SKILL_DIR/scripts/inspect_template.py" \
  --input /app/work/TEMPLATE_OR_DECK.pptx \
  --out /app/output/template-inventory.json
```

4. Create `/app/output/source-ledger.json` with stable source IDs, actual paths, versions, SHA-256 values when available, and section/page/figure/table/data locators. A page number without file identity is insufficient when versions may differ.
5. When a source figure or table must appear on a slide, render the actual PDF page with `extract_pdf_asset.py`; omit crop for a full page or use normalized coordinates only after inspecting that page. Keep its asset report under `/app/output/source-assets/` and inspect the output for retained labels and legibility:

```bash
python "$SKILL_DIR/scripts/extract_pdf_asset.py" \
  --pdf /input/materials/paper.pdf --page 7 --dpi 300 \
  --crop 0.08 0.12 0.84 0.55 \
  --out /app/work/figures/paper-p7-fig3.png \
  --report /app/output/source-assets/paper-p7-fig3.json
```

6. If required material is missing, distinguish `missing_material`, `unreadable_source`, and `unsupported_claim`. Preserve independent audits and do not author dependent scientific claims.

## 2. Establish the argument before choosing layouts

Create a source-grounded research thread: question, methods, principal results, limitations, and conflicting findings. Classify each candidate statement as a reported finding, computed result, interpretation, context, or limitation. Preserve the source's comparator, population/model, conditions, units, direction, uncertainty, and unfavorable results.

Translate the goal into an observable success criterion. Use the audience's prior knowledge and likely objections to decide background depth, terminology, methodological detail, and evidence depth. Choose a spoken sequence rather than copying the paper's section order. Record important exclusions and their reasons so another reviewer can reconstruct the selection.

Allocate available speaking seconds across main slides. If Q&A is included in the stated duration, reserve it before allocating talk time. Main-slide times must sum to the available talk time; backup slides consume zero talk time. Respect exact slide-count rules: do not add appendix slides unless the case permits them. If appendices are not permitted, map Q&A to existing slides and retain `qa-brief.json` without adding pages.

## 3. Author one auditable page plan

Write `/app/output/deck-plan.json` using schema `1.2` and the contract. For every slide, specify:

- stable ID, `main` or `backup` role, purpose, exact title, one concise claim, and audience relevance;
- claim type, evidence strength, and the basis for that strength;
- precise evidence entries and figure/table/data bindings for every substantive statement and image;
- `title_evidence_indices` for each visible title and `evidence_indices` for every nonempty placeholder paragraph, textbox, and image;
- speaker notes that explain the inference, qualification, and transition rather than repeat visible text;
- time allocation, actual layout/placeholders, bounded visuals, and any uncertainty;
- deliberate textbox fallback when no suitable placeholder exists.

Use `reported_finding` only for directly reported results, `computed_result` only with retained inputs and operations, and `interpretation` for presenter inference. `unsupported` cannot remain as an affirmative on-slide claim: downgrade it to an explicit open question with support or remove it.

Bind each inserted image to one or more evidence entries with `evidence_indices`. Prefer `contain`; use `cover` only after checking that the discarded regions contain no necessary axis, legend, scale bar, condition, or significance marker. Record crop rationale. Keep visible source captions and local/source figure-number correspondence consistent.

Prepare at least three source-bound Q&A entries covering method, data/evidence, and limitation/scope when the material supports them. Add mechanism and control questions when relevant. Each answer must use the same claim strength as the deck, cite exact locators, link to existing slides, identify any permitted backup slide, and state the answer boundary. Do not invent a control, negative result, or mechanism to complete a category.

## 4. Audit narrative, timing, evidence, and Q&A before building

```bash
python "$SKILL_DIR/scripts/audit_plan.py" \
  --plan /app/output/deck-plan.json \
  --report /app/output/plan-audit.json \
  --evidence-out /app/output/evidence-map.json \
  --qa-out /app/output/qa-brief.json
```

A nonzero exit means the plan is not build-ready. Correct the plan rather than overriding the audit. Keep the generated evidence map and Q&A brief synchronized with the exact plan used for the deck; after any plan edit, rerun this step and all downstream steps.

## 5. Build the editable PPTX through the real template

Choose the mode deliberately:

- **create**: apply an actual target template to newly authored slides, or deliberately rebuild from a starting deck's masters/layouts when the case permits replacement of its slides. The builder removes example/original slides only in the output copy while retaining masters, layouts, and theme.
- **adapt**: edit an existing deck while retaining its current layout relationships and non-targeted objects. One plan entry is required per existing slide in current order; count must remain unchanged. Classify actual top-level shapes from the inventory. Use `remove_shapes` only for explicitly identified obsolete content and record each removal; all unlisted objects remain. Do not use this mode for unreported deletion, reordering, or wholesale restyling.

```bash
python "$SKILL_DIR/scripts/build_deck.py" \
  --plan /app/output/deck-plan.json \
  --output /app/output/presentation.pptx \
  --report /app/output/build-report.json
```

Prefer real title/body placeholders and leave formatting unset when the layout/theme should supply it. Textboxes require explicit font and bounds and must be recorded as inheritance fallbacks. Resolve missing layouts/placeholders, incomplete evidence, out-of-slide objects, missing images, and undersized explicit fonts instead of hiding overflow through aggressive shrinking.

The builder reopens the output and verifies slide count, titles, notes, layouts, and slide-layout/master relationships. `--force` is only for deliberately replacing generated outputs during iteration; it never authorizes input replacement.

Keep the current plan, template inventory, source-asset reports, and build report under `/app/output` from the start. After a successful build—or immediately after a later-stage failure—populate available contract fields and run the step-9 finalizer as a checkpoint even when render/review files are still missing. It will retain an honest `partial` result with actual artifact links. Do not leave the initialized `in_progress` JSON as the only deliverable until the time budget expires.

## 6. Render the exact saved deck

```bash
python "$SKILL_DIR/scripts/render_deck.py" \
  --input /app/output/presentation.pptx \
  --out /app/output/rendered --dpi 150
```

The required chain is real LibreOffice conversion followed by Poppler rasterization. The report retains commands, versions, font inventory when available, hashes, PDF page count, PNG dimensions, warnings, and errors. Conversion and rasterization default to 120 seconds each; use `--conversion-timeout-seconds` deliberately within the case budget. The renderer stages and validates the full PDF/PNG set before publishing it; a missing input, failed conversion, or invalid rasterization does not delete the previous valid export. A missing renderer or failed conversion leaves an honest partial result; a PPTX thumbnail, valid ZIP, or screenshot of a plan is not a substitute.

After a complete render, generate labeled contact sheets for efficient sequence triage:

```bash
python "$SKILL_DIR/scripts/make_contact_sheet.py" \
  --render-report /app/output/rendered/render-report.json \
  --out-dir /app/output/rendered/contact-sheets --columns 3 --rows 2
```

Use the sheets to inspect order, consistency, blank pages, and template residue. Open every individual PNG for final review, with particular attention to dense figures; a contact sheet alone does not establish legibility.

## 7. Run structural and provenance checks

```bash
python "$SKILL_DIR/scripts/audit_deck.py" \
  --deck /app/output/presentation.pptx \
  --plan /app/output/deck-plan.json \
  --render-report /app/output/rendered/render-report.json \
  --out /app/output/deck-audit.json
```

Resolve every failed check. Warnings remain visible and require a specific disposition. Structural success does not certify that a citation supports a claim or that a rendered slide is legible.

## 8. Perform separate scientific and full-deck visual reviews

Copy and complete the two review schemas in [references/contracts.md](references/contracts.md); synthetic examples are in `assets/`. Record the actual deck SHA-256 in both.

**Scientific review:** compare every visible title, bullet/paragraph, textbox, number, comparator, unit, figure/table reference, caption, note, evidence-strength label, and Q&A answer against the actual source. Follow each element's `evidence_indices` to its cited locator and check that the locator supports that specific wording. Check that selection and ordering serve the audience and that exclusions or explicit shape removals did not remove contradictory or limiting evidence. Record each slide independently.

**Visual review:** open every generated PNG at useful resolution. Check clipping, overflow, unintended wrapping, tiny text, CJK/Latin substitution, contrast, alignment, masters/layouts, footers, page numbers, crop boundaries, axes, legends, scale bars, figure identity, blank/template-example content, and PDF/PNG count agreement. Check the full sequence and time coverage, not only the cover.

If either review fails, update the plan or layout, then rerun plan audit → build → render → deck audit → both reviews. Append each substantive correction to `change_records` with the reason, affected slides, and before/after artifact hashes when available. Do not reuse review records from an earlier deck hash. After two failures with the same cause, retain the last honest partial artifacts and diagnose the blocker rather than spending the budget on cosmetic retries.

## 9. Finalize the structured result

Populate all case-specific `output_contract` fields in `/app/output/result.json` with actual artifact paths/values, then run:

```bash
python "$SKILL_DIR/scripts/finalize_result.py" \
  --case /input/case.json \
  --plan /app/output/deck-plan.json \
  --result /app/output/result.json \
  --plan-audit /app/output/plan-audit.json \
  --evidence-map /app/output/evidence-map.json \
  --qa-brief /app/output/qa-brief.json \
  --template-inventory /app/output/template-inventory.json \
  --build-report /app/output/build-report.json \
  --render-report /app/output/rendered/render-report.json \
  --deck-audit /app/output/deck-audit.json \
  --scientific-review /app/output/scientific-review.json \
  --visual-review /app/output/visual-review.json
```

The finalizer preserves original contract fields, types, nesting, and status vocabulary. It emits `complete` only when current-plan hashes match build/structural reports; actual PPTX/PDF/PNG files match recorded hashes and decode correctly; all contract fields and real exports pass; and both hash-matched, non-example, executed review records cover every slide and visible element. Missing or stale evidence yields `partial`; absence of a usable deck yields `blocked` or the closest case-defined status. These are consistency gates, not proof that a human or model actually performed a review; the scientific and visual judgments still require the inspections in step 8. Review the final JSON and open the PPTX, PDF, and representative PNGs after finalization.

## Failure handling

- **Missing paper/figure/template:** stop dependent claims, list the exact input, and preserve independent records.
- **Unreadable equation/symbol:** inspect the rendered source page; do not reconstruct from expectation. Record unresolved glyphs and affected claims.
- **Missing layout/placeholder:** select another actual layout or use an explicit bounded textbox and record lost inheritance.
- **Template/content conflict:** shorten or reallocate content within fixed constraints; never silently drop evidence or use unreadably small text.
- **Low-resolution or broken figure:** retain the precise citation, use a legible supported alternative, and record the limitation; do not redraw data from memory.
- **Missing font:** inspect availability and actual rendering, choose an available deliberate fallback, and record requested versus observed behavior.
- **Export failure/timeout:** retain PPTX, evidence, commands, and structured errors; mark exports incomplete and avoid repeated identical retries.
- **Insufficient time:** prioritize a valid partial PPTX, evidence map, Q&A brief, and honest result over an unaudited claim of completion.

See [references/example.md](references/example.md) for the minimum synthetic invocation, dependencies, outputs, and non-trigger example.
