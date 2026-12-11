# Interfaces and data contracts

## Dependencies

Building and auditing require Python 3, `python-pptx`, and Pillow. The verified development versions are `python-pptx 1.0.2` and Pillow `13.0.0`; these are recorded as tested versions, not fabricated runtime guarantees. Install them only through the environment’s authorized package mechanism, for example:

```bash
python -m pip install --user python-pptx Pillow
```

Real export additionally requires a LibreOffice-compatible `soffice` executable and Poppler’s `pdftoppm`. `pdfinfo` improves PDF page-count reporting; `fc-list` enables a fontconfig inventory. The scripts locate executables on `PATH` or accept explicit `--soffice` and `--pdftoppm` paths. A missing optional inventory tool is a warning; a failed required render is an error.

The Skill contains text resources only. Do not put a generated PPTX, PDF, PNG, font binary, or test-case answer in the submission resource directory. Runtime artifacts belong in `/app/output`.

## Build-plan root

Paths may be absolute or relative to the plan file. The builder never modifies a declared template, starting deck, source file, or source image.

| Field | Type | Meaning |
|---|---|---|
| `schema_version` | string | Currently exactly `1.0`. |
| `case_id` | string | Actual input case identifier. |
| `mode` | string | `create` or `adapt`. |
| `template` | path | Required for `create`; real target PPTX template. |
| `source_deck` | path | Required for `adapt`; original deck, preserved unchanged. |
| `sources` | array | Evidence files with stable IDs and paths. |
| `audit.min_font_pt` | number | Minimum explicit font size; default `12`, override when the task/template requires more. |
| `slides` | nonempty array | Ordered slide specifications; count must match the desired output. |

Each source has `id`, `path`, and optional `sha256`. A supplied hash must contain 64 hexadecimal characters and match the actual file. Every slide needs:

| Field | Type | Meaning |
|---|---|---|
| `id` | string | Stable unique slide ID. |
| `layout` | string or integer | Required for `create`: actual layout name or zero-based index. Optional expectation for `adapt`. |
| `title` | string | Visible slide title placed in a real title placeholder. |
| `claim` | string | Optional concise page claim, retained in notes. |
| `speaker_notes` | string | Optional spoken explanation and transition, retained in notes. |
| `uncertainty` | string | Optional material limitation or unresolved interpretation. |
| `evidence` | nonempty array | Source mappings described below. |
| `blocks` | array | Placeholder text content. |
| `textboxes` | array | Explicitly formatted bounded fallback text. |
| `images` | array | Bounded source images with controlled fitting. |

Evidence entries have this exact shape:

```json
{
  "source_id": "paper",
  "locator": "v2, p. 7, Fig. 3b",
  "supports": "The displayed direction and conditions of the reported comparison"
}
```

`source_id` must reference a declared source. `locator` and `supports` must be nonempty. Fill these from the actual material; the example values illustrate syntax only.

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

`placeholder` accepts an integer placeholder `idx`, an exact shape name, or `title`, `subtitle`, and `body`. A body request selects the first body/object placeholder other than title/subtitle. The builder fails if a required placeholder is missing. `optional: true` allows a nonessential block to be skipped with a warning, not silently replaced.

Paragraphs accept `text`, `level` from 0–8, `bold`, `italic`, `font_size`, `font_family`, and `color` as `#RRGGBB`. Unset run properties remain inherited through the placeholder/layout/theme chain. Automatic shrinking is disabled.

## Explicit textboxes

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

Coordinates and dimensions are inches in slide coordinates. `font_size` and `font_family` are required because a textbox fallback does not inherit a layout body style. All boxes must stay inside the slide. Use visible textboxes for figure captions or explicit source notes when the selected layout does not provide suitable placeholders.

## Images

```json
{
  "id": "main-result",
  "path": "figures/paper-fig3b.png",
  "x": 0.8, "y": 1.6, "w": 7.2, "h": 4.7,
  "fit": "contain",
  "alt_text": "Source Fig. 3b; comparison under the conditions stated in the caption",
  "caption": "Source: paper Fig. 3b"
}
```

`fit: contain` retains the entire image and aspect ratio, centered inside the requested box. `fit: cover` fills the box with symmetric cropping. Pillow decodes the image before insertion; broken and zero-sized images fail. Alt text is stored in the PPTX picture metadata. `caption` is retained in the build report; add a separate visible textbox when the caption must appear on the slide.

## Creation and adaptation

For `create`, select layouts from the actual `template`. Example slides are removed using their presentation relationships; masters, layouts, and theme remain in the package. For `adapt`, each plan entry addresses the slide at the same one-based position in `source_deck`. The output count must match, and an optional layout expectation is checked before editing. Existing non-targeted objects remain in place.

The builder writes notes as plain text using these exact prefixes:

```text
Slide-ID: <id>
Claim: <claim>
Speaker notes: <speaker_notes>
Evidence: <source_id> | <locator> | <supports>
Uncertainty: <uncertainty>
```

Only populated optional fields appear. Evidence lines repeat for multiple entries. The notes are editable speaker notes, not an attached answer key.

## Commands and artifacts

First record the actual template or starting deck. Its zero-based layout indices match the builder, and the inventory distinguishes placeholder `idx` from shape name:

```bash
python "$SKILL_DIR/scripts/inspect_template.py" \
  --input "$TEMPLATE_OR_DECK" --out /app/work/template-inventory.json
```

Then build, render, and audit:

```bash
python "$SKILL_DIR/scripts/build_deck.py" \
  --plan /app/work/deck-plan.json \
  --output /app/output/presentation.pptx \
  --report /app/output/build-report.json

python "$SKILL_DIR/scripts/render_deck.py" \
  --input /app/output/presentation.pptx \
  --out /app/output/rendered --dpi 150

python "$SKILL_DIR/scripts/audit_deck.py" \
  --deck /app/output/presentation.pptx \
  --plan /app/work/deck-plan.json \
  --render-report /app/output/rendered/render-report.json \
  --out /app/output/deck-audit.json
```

`build-report.json` records actual input/output hashes, layouts, placeholders, textboxes, image fitting, notes, warnings, and dependency versions. `render-report.json` records real PDF/PNG export and checks. `deck-audit.json` normalizes `pass`, `warn`, and `fail` checks. Their status vocabularies are specific to each tool; do not copy them blindly into a case contract with a different required vocabulary.

The scripts return zero only for their declared success condition. CLI validation and execution failures are nonzero and produce structured errors whenever an output report can safely be written. Existing build outputs require deliberate `--force`; the result initializer never overwrites an existing result.

## Result contract

Start with `init_result.py`, then preserve every original `output_contract` field and the supplied status vocabulary. Link final artifacts and page-level evidence records, identify the template and rendering versions, record checks separately, and keep uncertainties visible. At minimum maintain `case_id`, `status`, `artifacts`, `sources`, `evidence`, `slides`, `template`, `speaker_notes`, `render`, `change_records`, `checks`, and `uncertainty` in addition to contract-specific fields.

`complete` means all required work and inspections passed. `partial` means useful artifacts exist but an explicit required item remains unresolved. Do not convert an unrun visual review, unavailable renderer, or missing source into a generic success warning.
