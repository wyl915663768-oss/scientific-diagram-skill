# Interfaces and data contracts

## Dependencies and resources

Building and auditing require Python 3, `python-pptx`, and Pillow. The tested development versions are `python-pptx 1.0.2` and Pillow `13.0.0`, not guarantees about an unseen runtime. PDF extraction requires Poppler's `pdftotext` and `pdftoppm`; `pdfinfo` is optional but improves page/encryption metadata. Real deck export requires a LibreOffice-compatible `soffice` and `pdftoppm`; `pdfinfo` and `fc-list` add page/font records.

Scripts resolve executables on `PATH` or through documented explicit options. Use only the environment's authorized package mechanism when installation is necessary. The Skill contains UTF-8 text resources only. Runtime PPTX/PDF/PNG artifacts belong in `/app/output`, not in the submission directory.

## Workorder inventory

`inspect_workorder.py` requires the actual `--case`, `--material`, `--workorder`, and a fresh `--out` path. It recursively records explicit workorder fields for mode, slide count, duration, audience, language, template/starting deck, source preservation, and output formats. It also inventories path-like strings in all three documents and hashes files that resolve locally. A repeated field with differing values is reported as ambiguous and its `normalized_value` remains `null`.

The report's `status: complete` means the JSON inventory ran, not that the Agent interpreted the requirements or that referenced content is scientifically valid. Read the original workorder before selecting normalized candidates. The Agent must reconcile the actual wording with the plan; the script does not infer constraints from filenames or narrative labels.

## Build-plan root

Paths may be absolute or relative to the plan file. The builder never modifies a declared template, starting deck, source file, or source image.

| Field | Type | Meaning |
|---|---|---|
| `schema_version` | string | Exactly `1.0`. |
| `case_id` | string | Actual input case identifier. |
| `mode` | string | `create` or `adapt`. |
| `template` | path | Required for `create`; actual target PPTX. |
| `source_deck` | path | Required for `adapt`; original deck, preserved unchanged. |
| `constraints` | object | Actual audience/language, optional positive `duration_seconds` and exact positive integer `slide_count`. |
| `sources` | array | Evidence files with stable IDs, paths, and optional SHA-256 values. |
| `audit.min_font_pt` | number | Minimum explicit font size; default `12`, override for the task/template. |
| `slides` | nonempty array | Ordered slide specifications; count must match the requested output. |

Each source has `id`, `path`, and optional `sha256`. A supplied hash must contain 64 hexadecimal characters and match the file. The builder computes actual source hashes even when no expected hash was supplied; retain them in the source ledger.

Every slide requires:

| Field | Type | Meaning |
|---|---|---|
| `id` | string | Stable unique slide ID. |
| `layout` | string or integer | Required for `create`: actual layout name or zero-based index. Optional expectation for `adapt`. |
| `title` | nonempty string | Visible slide title in a real title placeholder or declared fallback. |
| `narrative_role` | nonempty string | Function in the spoken argument, such as question, design, principal result, or limitation. |
| `claim` | nonempty string | One source-bounded page claim retained in notes. |
| `planned_seconds` | positive number | Speaking-time allocation; total may not exceed `constraints.duration_seconds`. |
| `speaker_notes` | nonempty string | Explanation, qualification, and transition; not a copy of visible bullets. |
| `uncertainty` | string | Optional material limitation or unresolved interpretation. |
| `evidence` | nonempty array | Source mappings described below. |
| `blocks` | array | Placeholder text content. |
| `textboxes` | array | Explicitly formatted bounded fallback text. |
| `images` | array | Bounded, source-linked images with controlled fitting. |
| `title_fallback` | object | Optional explicit title geometry/font when no real title placeholder exists. |
| `remove_shapes` | array | Adapt mode only: exact existing shape names or integer shape IDs to remove deliberately. |

## Evidence entries

```json
{
  "source_id": "paper",
  "locator": "v2, p. 7, Fig. 3b",
  "supports": "Direction and conditions of the reported comparison",
  "evidence_type": "figure",
  "attribution": "current_work",
  "source_excerpt": "Optional exact source wording for a text-locked claim"
}
```

`source_id` must reference a declared source. `locator` and `supports` must be nonempty. `evidence_type` is one of `figure`, `table`, `equation`, `section`, `data`, `supplement`, or `other`. `attribution` is one of `current_work`, `prior_work`, `external_context`, `computed_from_source`, or `unclear`; resolve or disclose `unclear` during review. `source_excerpt` is optional and must come from the actual source, never from an expected answer. Figure meaning that cannot be captured by text requires visual source inspection.

## Placeholder blocks

```json
{
  "placeholder": "body",
  "paragraphs": [
    {"text": "Question supported by the source", "level": 0},
    {"text": "Explicit local emphasis", "font_size": 20, "bold": true}
  ]
}
```

`placeholder` accepts an integer placeholder `idx`, exact shape name, or `title`, `subtitle`, and `body`. A body request selects the first body/object placeholder other than title/subtitle. The builder fails if a required placeholder is missing. `optional: true` allows genuinely nonessential content to be skipped with a warning, not silently substituted.

Paragraphs accept `text`, `level` from 0–8, `bold`, `italic`, `font_size`, `font_family`, and `color` as `#RRGGBB`. Unset run properties remain inherited. Automatic shrinking is disabled.

## Explicit textboxes and title fallback

```json
{
  "id": "scope-note",
  "x": 0.7, "y": 6.1, "w": 8.6, "h": 0.6,
  "text": "Multi-omics cohort; results are associative.",
  "font_size": 16,
  "font_family": "Arial",
  "color": "#444444"
}
```

Coordinates and dimensions are inches in slide coordinates. `font_size` and `font_family` are required because a textbox does not inherit layout body styling. All boxes must remain inside the slide. A `title_fallback` uses the same geometry/font fields without `id` or `text`; the slide title supplies its text. It creates a named `Title` textbox and the build report records the loss of title-placeholder inheritance.

## Images

```json
{
  "id": "main-result",
  "path": "figures/paper-fig3b.png",
  "source_id": "paper",
  "locator": "v2, p. 7, Fig. 3b",
  "x": 0.8, "y": 1.6, "w": 7.2, "h": 4.7,
  "fit": "contain",
  "alt_text": "Source Fig. 3b under the conditions stated in its caption",
  "caption": "Source: paper Fig. 3b"
}
```

`source_id` and `locator` must exactly match one evidence entry on the same slide. `fit: contain` retains the entire image and aspect ratio; `fit: cover` fills the box through deliberate symmetric cropping. Pillow decodes the image before insertion. Alt text is stored in PPTX metadata. `caption` is retained in the build report; add a visible textbox when it must appear on the slide. Retain crop sidecars produced by `crop_image.py` as transformation evidence.

## Creation, adaptation, and targeted removal

For `create`, select layouts from the actual `template`. Example slides are removed through presentation relationships; masters, layouts, and theme remain. For `adapt`, each plan entry addresses the slide at the same one-based position in `source_deck`; output count must match. Existing non-targeted objects remain in place.

`remove_shapes` is available only in adapt mode. Each request must match exactly one existing slide shape by exact name or integer shape ID. The builder fails on absent/ambiguous targets and records every removal. Removing an old picture and adding a source-linked replacement is preferable to covering it with an unreported new object.

## Commands and artifacts

```bash
python "$SKILL_DIR/scripts/init_result.py" --case /input/case.json --output /app/output/result.json
python "$SKILL_DIR/scripts/inspect_workorder.py" --case /input/case.json --material /input/material.json --workorder /input/artifacts/slide-workorder.json --out /app/work/workorder-inventory.json
python "$SKILL_DIR/scripts/extract_pdf.py" --input /input/paper.pdf --out /app/work/paper-extract --dpi 140
python "$SKILL_DIR/scripts/inspect_template.py" --input "$TEMPLATE_OR_DECK" --out /app/work/template-inventory.json
python "$SKILL_DIR/scripts/build_deck.py" --plan /app/work/deck-plan.json --output /app/output/presentation.pptx --report /app/output/build-report.json
python "$SKILL_DIR/scripts/render_deck.py" --input /app/output/presentation.pptx --out /app/output/rendered --dpi 150
python "$SKILL_DIR/scripts/make_contact_sheet.py" --render-report /app/output/rendered/render-report.json --out /app/output/rendered/contact-sheet.png --report /app/output/rendered/contact-sheet.json
python "$SKILL_DIR/scripts/audit_deck.py" --deck /app/output/presentation.pptx --plan /app/work/deck-plan.json --render-report /app/output/rendered/render-report.json --require-render --out /app/output/deck-audit.json
python "$SKILL_DIR/scripts/diff_decks.py" --before "$BEFORE_DECK" --after /app/output/presentation.pptx --plan /app/work/deck-plan.json --out /app/output/version-diff.json
python "$SKILL_DIR/scripts/review_deck.py" --deck /app/output/presentation.pptx --plan /app/work/deck-plan.json --render-report /app/output/rendered/render-report.json --reviews /app/work/reviews.json --out /app/output/review-report.json
python "$SKILL_DIR/scripts/finalize_result.py" --case /input/case.json --result /app/output/result.json --plan /app/work/deck-plan.json --workorder-report /app/work/workorder-inventory.json --build-report /app/output/build-report.json --render-report /app/output/rendered/render-report.json --diff-report /app/output/version-diff.json --audit /app/output/deck-audit.json --review-report /app/output/review-report.json
```

`build-report.json` records input/output/source hashes, actual layouts, title fallbacks, removed shapes, placeholders, textboxes, image fitting/source mappings, notes, timings, warnings, and dependency versions. `render-report.json` records real PDF/PNG exports, tool commands/versions, fonts when available, and artifact hashes. `version-diff.json` records before/after deck hashes and per-slide metadata and object changes. `deck-audit.json` normalizes `pass`, `warn`, and `fail`; `--require-render` makes a missing or incomplete render a failure. Existing build outputs require deliberate `--force`; the initializer, workorder inventory, and diff writer never overwrite existing outputs.

## Version diff

`diff_decks.py` compares decks by slide position and compares shapes by shape ID plus object identity. This handles `python-pptx` reusing an ID after targeted deletion: a differently named replacement is reported as removed plus added rather than as a modified old object. Placeholder identity may also match on placeholder type/index. The report includes titles, layouts, notes, text, geometry, alt text, image hashes, and crop changes; `--plan` adds current slide IDs and evidence to the corresponding after-deck positions.

Use the original starting deck for adapt mode and the retained previous version for revisions. A template can be the first create-mode positional baseline, but the resulting example-slide changes are structural, not evidence of scientific improvement. `status: complete` means the diff was generated, not that all changes are desirable.

## Per-slide review input

`assets/example_reviews.json` is synthetic and pending. Replace its case ID, deck hash, slide IDs, statuses, and notes after actual source/render inspection. The root requires `schema_version: "1.0"`, `case_id`, the exact `deck_sha256`, and one `reviews` entry per slide.

Each slide entry contains `slide_id` and three groups. Every group has `status` (`pass`, `warn`, `fail`, or `pending`), the exact boolean checks below, and `notes`:

- `scientific`: `source_locators_checked`, `values_units_checked`, `figure_identity_checked`, `attribution_checked`, `claim_strength_checked`, `limitations_checked`;
- `visual`: `whole_slide_viewed`, `overflow_clipping_checked`, `legibility_contrast_checked`, `figure_labels_checked`, `template_consistency_checked`;
- `speaker_notes`: `transition_checked`, `not_duplicate_checked`.

A `pass` requires every boolean in that group to be true. `warn`/`fail` requires a specific note. Optional `changes` and `uncertainty` document corrections and remaining limitations. `review_deck.py` verifies exact deck/render agreement and complete review coverage; it validates review records, not scientific truth or aesthetics by itself.

## Result contract and completion

Start with `init_result.py`, then preserve every original `output_contract` field and its supplied status vocabulary. For declared string/array/object fields without defaults, the initializer uses empty values of the same type; numeric, boolean, and unconstrained values remain `null` until real work supplies them. The finalizer maintains `case_id`, `status`, `artifacts`, `sources`, `evidence`, `slides`, `template`, `speaker_notes`, `render`, `version`, `change_records`, `checks`, and `uncertainty`. It populates the standard aliases `editable_deck`, `evidence_map`, `render_record`, `pdf`/`pdf_path`, and `png_previews` when those fields occur in the actual contract. For this task's public root fields, it supplies:

- `editable_source`: verified existing PPTX path, or an empty string when unavailable;
- `export_artifact`: verified existing PDF path, or an empty string when unavailable;
- `content_map`: ordered per-slide title, role, claim, timing, notes, layout, evidence, uncertainty, and review;
- `compliance_checks`: separate workorder, scientific, visual, notes, structural, version-diff, and original-contract records;
- `exceptions`: deduplicated unresolved stages, integrity/report errors, and contract errors.

Case-specific fields must be filled from real work before finalization. Contract validation supports JSON-Schema `type`, `enum`, `const`, `required`, `properties`, `additionalProperties: false`, `items`, `anyOf`/`oneOf`, string length/pattern, array minimum length, and numeric bounds. Unsupported semantics must not be inferred. Types are never coerced. A contract error is reported by path and makes the result partial.

`complete` requires a readable workorder inventory, successful editable build and real render, no failed structural checks, a matching version diff, passing per-slide scientific/visual/note reviews, substantive notes, and a valid original contract. `partial` means useful artifacts may exist but a required item or review remains unresolved. Distinguish missing input, unreadable evidence, failed build, failed export, failed scientific interpretation, unrun visual review, missing diff, and invalid contract.

Without `--allow-partial`, all plan/workorder/build/render/diff/audit/review report arguments are required. Incomplete reports still produce a partial result. With `--allow-partial`, omitted or unreadable stage reports are recorded in `exceptions`, available artifacts are retained, and the command returns nonzero after writing the partial JSON. An empty artifact string denotes an unavailable output and must not be interpreted as a delivered file.

For local regression testing, run `python "$SKILL_DIR/scripts/self_test.py"`. The suite uses temporary synthetic fixtures and explicit test doubles; it does not run official cases or certify scientific/visual quality. For package validation only, run `python "$SKILL_DIR/scripts/check_submission.py" --root <submission-directory>`. `--require-github` additionally requires a real GitHub URL file; its presence does not prove public accessibility.
