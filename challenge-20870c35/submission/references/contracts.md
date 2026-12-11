# Interfaces, dependencies, and data contracts

## Runtime resources

Building and plan/deck auditing require Python 3, `python-pptx`, and Pillow. Development verification used `python-pptx 1.0.2` and Pillow `13.0.0`; these are tested versions, not guarantees about another runtime. Install only through an authorized environment mechanism when absent, for example:

```bash
python -m pip install --user python-pptx Pillow
```

Real export additionally requires a LibreOffice-compatible `soffice` and Poppler's `pdftoppm`. `pdfinfo` improves PDF page-count reporting; `fc-list` enables a font inventory. Scripts resolve tools on `PATH`; `render_deck.py` also accepts explicit `--soffice` and `--pdftoppm` paths. A missing optional inventory tool is a warning; a failed required render is an error.

No generated PPTX, PDF, PNG, font binary, official case, or prepared answer belongs in the Skill resource directory. Runtime artifacts belong under `/app/output`. The Skill resolves its own resources from `SKILL_DIR`, not the process working directory. All required code is included in `scripts/`; the PPTX build/render/audit primitives were reused and extended from the locally available `academic-slide-adapter` Skill during authoring. Runtime execution never reads that source Skill or any author-home path, and no network access is needed after dependencies and input materials are available.

## Invocation sequence

```bash
SKILL_DIR=/skills/weekly-skill
python "$SKILL_DIR/scripts/init_result.py" --case /input/case.json --output /app/output/result.json
python "$SKILL_DIR/scripts/inspect_template.py" --input TEMPLATE_OR_DECK.pptx --out /app/work/template-inventory.json
python "$SKILL_DIR/scripts/audit_plan.py" --plan /app/work/deck-plan.json \
  --report /app/output/plan-audit.json \
  --evidence-out /app/output/evidence-map.json \
  --qa-out /app/output/qa-brief.json
python "$SKILL_DIR/scripts/build_deck.py" --plan /app/work/deck-plan.json \
  --output /app/output/presentation.pptx --report /app/output/build-report.json
python "$SKILL_DIR/scripts/render_deck.py" --input /app/output/presentation.pptx \
  --out /app/output/rendered --dpi 150
python "$SKILL_DIR/scripts/audit_deck.py" --deck /app/output/presentation.pptx \
  --plan /app/work/deck-plan.json --render-report /app/output/rendered/render-report.json \
  --out /app/output/deck-audit.json
```

After actual source and image inspection, populate case-specific result fields and invoke `finalize_result.py` as shown in `SKILL.md`. Build/audit commands return zero only for their declared success conditions. Existing generated outputs require deliberate `--force` where supported; original inputs are always protected.

## Source ledger

Each plan source has:

```json
{
  "id": "paper",
  "path": "/input/materials/paper.pdf",
  "sha256": "optional-64-character-lowercase-or-uppercase-hex-digest",
  "version": "actual source version when known"
}
```

Paths may be absolute or relative to the plan file. A supplied hash must match the actual file. Stable locators include file version plus page/section/figure/table/panel or dataset/row/column, for example `v3, p. 7, Fig. 3b` or `results.csv, specimen-01…12, response column`. Do not infer a version that is absent from the source.

## Build-plan root: schema 1.1

```json
{
  "schema_version": "1.1",
  "case_id": "actual-case-id",
  "mode": "create",
  "template": "/input/materials/template.pptx",
  "sources": [],
  "presentation": {},
  "research_thread": {},
  "audit": {"min_font_pt": 16},
  "slides": [],
  "qa_plan": []
}
```

For `adapt`, replace `template` with `source_deck`. Every plan requires the following root fields:

| Field | Contract |
|---|---|
| `schema_version` | Exactly `1.1`. |
| `case_id` | Actual input case identifier. |
| `mode` | `create` or `adapt`. |
| `template` / `source_deck` | Actual input PPTX, required according to mode. |
| `sources` | Nonempty evidence-source array for a substantive presentation. |
| `presentation` | Goal, audience, timing, count, and narrative choices below. |
| `research_thread` | Source-grounded question, methods, results, limitations, and exclusions. |
| `audit.min_font_pt` | Positive explicit-font floor; default `12`. Use the case/template requirement when higher. |
| `slides` | Nonempty ordered slide specifications. |
| `qa_plan` | Source-bound anticipated questions and answers. |

### Presentation and research thread

```json
{
  "presentation": {
    "goal": "Enable reviewers to assess whether the reported evidence supports the stated advance.",
    "success_criterion": "The audience can identify the comparison, supporting figure, and limitation for each principal claim.",
    "audience": "review panel",
    "audience_prior_knowledge": "Actual assumed expertise and terminology needing explanation.",
    "audience_priorities": ["evidence strength", "robustness"],
    "duration_minutes": 12,
    "duration_includes_qa": true,
    "reserved_qa_minutes": 2,
    "main_slide_count": 8,
    "total_slide_count": 10,
    "language": "zh-CN",
    "narrative_rationale": "Lead with the decision-relevant comparison, then expose design and boundary conditions."
  },
  "research_thread": {
    "question": "Actual source-grounded research question.",
    "methods": "Actual design and analysis, without added procedures.",
    "principal_results": ["Actual principal result with necessary scope."],
    "limitations": ["Actual source-supported limitation or unresolved scope."],
    "conflicting_findings": [],
    "selection_rationale": "Why these results carry the argument for this audience and time.",
    "exclusions": [
      {
        "topic": "Secondary analysis omitted from the main talk",
        "reason": "Redundant with the stronger primary comparison; retained for Q&A.",
        "source_id": "paper",
        "locator": "v3, Supplement, Table S4"
      }
    ]
  }
}
```

Durations and counts are positive where applicable. `reserved_qa_minutes` is nonnegative and may be nonzero only when `duration_includes_qa` is true. Main-slide seconds sum to `60 * (duration_minutes - reserved_qa_minutes)` when Q&A is included, otherwise `60 * duration_minutes`; the audit permits one second of rounding error. The number of `main` slides and all slides must equal the declared counts. `total_slide_count >= main_slide_count`.

`exclusions` may be empty when nothing material was excluded. Each exclusion names its actual source and locator. Do not create an exclusion merely to populate the field.

### Slide specification

Every slide requires:

```json
{
  "id": "s03",
  "role": "main",
  "layout": "Title and Content",
  "title": "A source-faithful claim or page function",
  "purpose": "The question this page answers in the talk.",
  "claim": "One concise claim with necessary scope and qualifier.",
  "claim_type": "reported_finding",
  "evidence_strength": "direct",
  "strength_basis": "The cited panel reports this comparison under the same stated conditions.",
  "audience_relevance": "Why this page matters to the specified audience.",
  "speaker_notes": "Explain the evidence, qualification, and delivery rather than repeating the bullets.",
  "transition": "The next question raised by this page.",
  "time_seconds": 90,
  "uncertainty": "Specific remaining uncertainty, or an empty string when none is claimed.",
  "evidence": [
    {
      "source_id": "paper",
      "locator": "v3, p. 7, Fig. 3b and caption",
      "supports": "The displayed comparison, direction, conditions, and unit."
    }
  ],
  "blocks": [],
  "textboxes": [],
  "images": []
}
```

Allowed `claim_type` values are `reported_finding`, `computed_result`, `interpretation`, `context`, and `limitation`. Allowed `evidence_strength` values are `direct`, `derived`, `interpretive`, `contextual`, and `unsupported`. `unsupported` fails the plan audit when attached to an affirmative slide claim. `role` is `main` or `backup`; backup slides have `time_seconds: 0` and are used only when permitted.

Every slide, including cover/context pages, requires at least one precise evidence entry. `source_id` must reference `sources`; `locator` and `supports` must be nonempty. `speaker_notes` must differ from the claim and visible placeholder text. A transition is required for each slide; the last main slide may explicitly state that it closes the talk.

### Placeholder blocks

```json
{
  "placeholder": "body",
  "paragraphs": [
    {"text": "Source-faithful visible text", "level": 0},
    {"text": "Explicit local emphasis", "font_size": 20, "bold": true}
  ]
}
```

`placeholder` accepts an integer placeholder `idx`, exact shape name, or `title`, `subtitle`, and `body`. Body selects the first body/object placeholder other than title/subtitle. Missing required placeholders fail. `optional: true` permits a genuinely nonessential block to be skipped with a warning.

Paragraphs accept `text`, `level` 0–8, `bold`, `italic`, `font_size`, `font_family`, and `color` as `#RRGGBB`. Unset run properties remain inherited. Automatic shrinking is disabled; explicit sizes below the audit floor fail.

### Explicit textboxes

```json
{
  "id": "figure-caption",
  "x": 4.5, "y": 6.6, "w": 7.8, "h": 0.45,
  "text": "Source: paper Fig. 3b; conditions retained in notes.",
  "font_size": 16,
  "font_family": "Arial",
  "color": "#444444"
}
```

Coordinates and dimensions are inches in slide coordinates. Textboxes require `font_size` and `font_family` because they do not inherit layout body styling. All boxes must remain inside the slide. `caption` in an image record is metadata; use a separate visible textbox when the source caption must appear on the slide.

### Images and evidence binding

```json
{
  "id": "main-result",
  "path": "/app/work/figures/paper-fig3b.png",
  "x": 4.5, "y": 1.5, "w": 7.8, "h": 4.9,
  "fit": "contain",
  "alt_text": "Paper Fig. 3b; actual comparison and conditions.",
  "caption": "Source: paper Fig. 3b",
  "evidence_indices": [0],
  "crop_rationale": "Required only for cover; contain preserves the full panel."
}
```

`fit` is `contain` or `cover`. Every image requires nonempty `alt_text`, `caption`, and `evidence_indices`; indices are zero-based positions in that slide's `evidence` array. `cover` additionally requires a specific `crop_rationale`. Pillow decodes the image before insertion. Alt text is stored in PPTX picture metadata; the build report records fitting and symmetric crop values.

### Creation and adaptation

For `create`, layouts are selected by actual name or zero-based index from the template inventory. Example slides are removed through presentation relationships while masters, layouts, and themes remain. For `adapt`, each plan entry addresses the same one-based slide position in `source_deck`; counts must match and existing non-targeted objects remain. An optional layout expectation is checked before editing.

The builder writes editable notes using these prefixes:

```text
Slide-ID: <id>
Role: <main|backup>
Claim: <claim>
Claim-Type: <claim_type>
Evidence-Strength: <evidence_strength> | <strength_basis>
Speaker notes: <speaker_notes>
Transition: <transition>
Time-Seconds: <time_seconds>
Evidence: <source_id> | <locator> | <supports>
Uncertainty: <uncertainty>
```

Evidence lines repeat for multiple entries. Optional uncertainty is omitted when absent; other schema-1.1 metadata is expected by the plan audit.

## Q&A plan

```json
{
  "id": "q01",
  "concern": "method",
  "question": "Why can this design answer the stated question?",
  "answer_points": [
    {
      "text": "Answer at the same strength as the cited material.",
      "source_id": "paper",
      "locator": "v3, p. 4, Methods, Design subsection"
    }
  ],
  "linked_slide_ids": ["s02"],
  "backup_slide_ids": [],
  "boundary": "The supplied material does not test conditions beyond the stated scope."
}
```

Allowed concerns are `method`, `data`, `control`, `mechanism`, `limitation`, `scope`, and `other`. At least three questions are required, including `method`, `data`, and either `limitation` or `scope`; add control/mechanism entries when relevant. Every answer point has a declared source and precise locator. Linked slide IDs must exist; backup IDs must refer to `backup` slides. Do not add backup pages when the case disallows them.

## Plan-audit outputs

`audit_plan.py` writes:

- `plan-audit.json`: normalized `pass`/`fail` checks for schema, sources, audience/goal, research thread, time/count consistency, notes, evidence strength, image bindings, and Q&A;
- `evidence-map.json`: case ID, plan hash, presentation/research-thread decisions, and per-slide claim/evidence/visual mappings;
- `qa-brief.json`: case ID, plan hash, and source-bound Q&A entries.

These exports are derived from the exact plan, not independent scientific validation. Rerun the audit after every plan change. Build and finalization compare plan hashes so stale evidence/Q&A files cannot support a complete result.

## Scientific review record

Copy `assets/example_scientific_review.json`, remove all example flags, and replace its contents only after actual source comparison:

```json
{
  "schema_version": "1.0",
  "case_id": "actual-case-id",
  "deck_sha256": "actual-built-deck-sha256",
  "status": "pass",
  "slides": [
    {
      "id": "s01",
      "status": "pass",
      "claim_supported": true,
      "locators_checked": true,
      "figures_tables_checked": true,
      "notes_aligned": true,
      "strength_appropriate": true,
      "issues": [],
      "uncertainty": []
    }
  ],
  "qa_checked": true,
  "selection_and_exclusions_checked": true,
  "issues": [],
  "uncertainty": []
}
```

Every planned slide must appear exactly once. `pass` requires all applicable booleans true and no unresolved issue. Record a failed item honestly; do not convert uncertainty into a generic success warning.

## Visual review record

Copy `assets/example_visual_review.json`, remove example flags, and replace its contents only after opening every rendered PNG:

```json
{
  "schema_version": "1.0",
  "case_id": "actual-case-id",
  "deck_sha256": "actual-built-deck-sha256",
  "render_pdf_sha256": "actual-rendered-pdf-sha256",
  "status": "pass",
  "slides": [
    {
      "id": "s01",
      "status": "pass",
      "rendered_png": "/app/output/rendered/slides/slide-001.png",
      "legible": true,
      "no_clipping_or_overflow": true,
      "template_conformance": true,
      "figure_labels_intact": true,
      "issues": [],
      "uncertainty": []
    }
  ],
  "full_sequence_and_timing_checked": true,
  "issues": [],
  "uncertainty": []
}
```

Every slide must map to the correct valid PNG. Any uninspected page, stale deck/PDF hash, clipping, unreadable text, or broken figure prevents `complete`.

## Result finalization

`init_result.py` creates `in_progress` and adds all discoverable root `output_contract` fields without overwriting an existing result. Before finalization, fill each original field with the required actual value. The finalizer preserves those fields, updates standard artifacts/evidence/slides/render/check records, and verifies contract-field presence and non-null values unless the supplied schema permits null.

Standard result sections include `case_id`, `status`, `summary`, `artifacts`, `sources`, `evidence`, `slides`, `template`, `speaker_notes`, `render`, `change_records`, `checks`, `reviews`, and `uncertainty`. If the case defines a status enum, the finalizer uses the closest allowed vocabulary and retains the internal state separately.

`complete` requires all of the following:

- plan audit passes and evidence/Q&A exports match the plan hash;
- build and real render complete for the exact deck hash;
- structural audit has no failed check;
- scientific and visual reviews cover every slide, match the current deck/PDF hashes, and pass;
- notes, evidence, Q&A, required artifacts, and all original contract fields are present.

Useful artifacts with an unresolved requirement produce `partial`; no usable deck produces `blocked`. Missing source material, unreadable evidence, failed build, failed export, and failed scientific interpretation remain distinct in checks and uncertainty.

## Self-check and maintenance

Run scripts with `--help` for explicit interfaces. A minimal synthetic fixture should test plan rejection, successful PPTX construction, notes/layout audit, missing-renderer behavior, and refusal to finalize without both reviews. Keep scripts deterministic and inputs/outputs explicit. Update tested dependency versions only after an actual test. Synthetic examples demonstrate syntax only and never establish benchmark improvement.
