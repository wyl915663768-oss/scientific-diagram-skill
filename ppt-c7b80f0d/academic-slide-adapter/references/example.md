# Synthetic minimum invocation

`assets/example_plan.json`, `assets/example_case.json`, `assets/example_reviews.json`, and `assets/example_result.json` are explicitly synthetic interface examples. They are not organizer cases, prepared answers, executed results, benchmark evidence, or scores. The referenced `template.pptx`, `paper.pdf`, and `figures/example-fig1.png` are intentionally not bundled because the submission accepts text resources only.

To exercise the interface, create a working directory containing:

```text
deck-plan.json       # copy example_plan.json and replace every synthetic value
example-case.json    # copy example_case.json only for initializer testing
template.pptx        # actual template with Title Slide and Title Only layouts
paper.pdf            # actual research source
figures/example-fig1.png
reviews.json         # copy example_reviews.json after rendering
```

Replace every synthetic title, claim, locator, note, excerpt, attribution, and figure with source-faithful content. Retain the schema fields, but remove `example_only` flags from actual case outputs. Set actual source hashes and time constraints. Then execute stages in order:

```bash
python "$SKILL_DIR/scripts/init_result.py" \
  --case example-case.json --output output/result.json

python "$SKILL_DIR/scripts/extract_pdf.py" \
  --input paper.pdf --out work/paper-extract --dpi 140

python "$SKILL_DIR/scripts/inspect_template.py" \
  --input template.pptx --out work/template-inventory.json

python "$SKILL_DIR/scripts/build_deck.py" \
  --plan deck-plan.json --output output/presentation.pptx \
  --report output/build-report.json

python "$SKILL_DIR/scripts/render_deck.py" \
  --input output/presentation.pptx --out output/rendered --dpi 150

python "$SKILL_DIR/scripts/make_contact_sheet.py" \
  --render-report output/rendered/render-report.json \
  --out output/rendered/contact-sheet.png \
  --report output/rendered/contact-sheet.json

python "$SKILL_DIR/scripts/audit_deck.py" \
  --deck output/presentation.pptx --plan deck-plan.json \
  --render-report output/rendered/render-report.json --require-render \
  --out output/deck-audit.json
```

Inspect the contact sheet for sequence and every full-resolution PNG for page quality. Compare every scientific statement, figure, value, unit, and attribution with the actual source. In `reviews.json`, replace the synthetic case/slide values and deck hash, perform every listed check, and set honest statuses. Then run:

```bash
python "$SKILL_DIR/scripts/review_deck.py" \
  --deck output/presentation.pptx --plan deck-plan.json \
  --render-report output/rendered/render-report.json \
  --reviews reviews.json --out output/review-report.json

python "$SKILL_DIR/scripts/finalize_result.py" \
  --case example-case.json --result output/result.json \
  --plan deck-plan.json --build-report output/build-report.json \
  --render-report output/rendered/render-report.json \
  --audit output/deck-audit.json --review-report output/review-report.json
```

Expected artifacts are an editable `presentation.pptx`, `rendered/presentation.pdf`, one verified PNG per slide under `rendered/slides/`, extraction/template/build/render/audit/review reports, and a result JSON whose contract-specific fields are preserved. The pending synthetic reviews deliberately fail until replaced by real inspection. Do not change the result to `complete` before all stages pass.

`example_result.json` shows only one possible result shape. Its `illustrative_not_executed: true` and `status: partial` prevent it from being mistaken for a real run. Actual fields and status vocabulary come from `/input/case.json` and the case instructions, not from this illustration.
