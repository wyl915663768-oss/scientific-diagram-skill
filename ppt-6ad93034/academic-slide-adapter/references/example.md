# Synthetic minimum invocation

`assets/example_case.json`, `example_material.json`, `example_workorder.json`, `example_plan.json`, `example_reviews.json`, and `example_result.json` are explicitly synthetic interface examples. They are not organizer cases, prepared answers, executed results, benchmark evidence, or scores. The referenced `template.pptx`, `paper.pdf`, and `figures/example-fig1.png` are intentionally not bundled because the submission accepts text resources only.

To exercise the interface, create a working directory containing:

```text
example-case.json       # copy example_case.json only for initializer/finalizer testing
example-material.json   # copy example_material.json
slide-workorder.json    # copy example_workorder.json
deck-plan.json          # copy example_plan.json and replace every synthetic value
template.pptx           # actual template with Title Slide, Title Only, and other required layouts
paper.pdf               # actual research source
figures/example-fig1.png
reviews.json            # copy example_reviews.json only after actual rendering/review
```

Replace every synthetic title, claim, locator, note, excerpt, attribution, and figure with source-faithful content. Retain the schema fields, but remove `example_only` flags from actual case outputs. Set actual source hashes and time constraints. The workorder inspector may warn about unresolved paths until the real files exist; those warnings must be resolved rather than ignored. Then execute stages in order:

```bash
python "$SKILL_DIR/scripts/init_result.py" \
  --case example-case.json --output output/result.json

python "$SKILL_DIR/scripts/inspect_workorder.py" \
  --case example-case.json --material example-material.json \
  --workorder slide-workorder.json --out work/workorder-inventory.json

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

python "$SKILL_DIR/scripts/diff_decks.py" \
  --before template.pptx --after output/presentation.pptx \
  --plan deck-plan.json --out output/version-diff.json
```

The template is only the first create-mode positional diff baseline. For adapt mode, use the original starting deck; for a later revision, archive the prior run and use its deck as `--before`.

Inspect the contact sheet for sequence and every full-resolution PNG for page quality. Compare every scientific statement, figure, value, unit, and attribution with the actual source. In `reviews.json`, replace the synthetic case/slide values and deck hash, perform every listed check, and set honest statuses. Then run:

```bash
python "$SKILL_DIR/scripts/review_deck.py" \
  --deck output/presentation.pptx --plan deck-plan.json \
  --render-report output/rendered/render-report.json \
  --reviews reviews.json --out output/review-report.json

python "$SKILL_DIR/scripts/finalize_result.py" \
  --case example-case.json --result output/result.json \
  --plan deck-plan.json --workorder-report work/workorder-inventory.json \
  --build-report output/build-report.json \
  --render-report output/rendered/render-report.json \
  --diff-report output/version-diff.json \
  --audit output/deck-audit.json --review-report output/review-report.json
```

Expected runtime artifacts are an editable `presentation.pptx`, `rendered/presentation.pdf`, one verified PNG per slide under `rendered/slides/`, extraction/template/workorder/build/render/diff/audit/review reports, and a result JSON whose contract-specific fields are preserved. The pending synthetic reviews deliberately fail until replaced by real inspection. Do not change the result to `complete` before all stages pass.

If a stage cannot run, retain its failed report where available and finalize with `--allow-partial`, omitting unavailable report arguments. The finalizer writes available artifacts and explicit exceptions, then exits nonzero. An empty `editable_source` or `export_artifact` in this state means unavailable.

`example_result.json` shows only one possible result shape. Its `illustrative_not_executed: true` and `status: partial` prevent it from being mistaken for a real run. Actual fields and status vocabulary come from `/input/case.json` and the case instructions, not from this illustration.

For a self-contained software regression check without official materials, run:

```bash
python "$SKILL_DIR/scripts/self_test.py"
```

The tests create temporary PPTX/PNG fixtures and use clearly identified test doubles for finalization branches. They do not provide a real LibreOffice render unless separately executed in an environment with LibreOffice, do not perform scientific review, and do not estimate benchmark improvement.
