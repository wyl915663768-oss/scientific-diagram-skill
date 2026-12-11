# Synthetic minimum invocation

`assets/example_plan.json`, `assets/example_case.json`, and `assets/example_result.json` are explicitly synthetic interface examples. They are not organizer cases, prepared answers, executed results, or scores. The referenced `template.pptx`, `paper.pdf`, and `figures/example-fig1.png` are intentionally not bundled because the submission accepts text resources only.

To run the example interface, create a working directory containing:

```text
deck-plan.json       # copy example_plan.json and replace its synthetic content
example-case.json    # copy example_case.json only for testing the initializer
template.pptx        # your actual template with Title Slide and Title Only layouts
paper.pdf            # your actual research source
figures/example-fig1.png
```

Replace every synthetic title, claim, locator, note, and figure with source-faithful content. Retain `schema_version` and the structural fields, but remove `example_only` flags from actual case outputs. Then execute:

```bash
python "$SKILL_DIR/scripts/init_result.py" \
  --case example-case.json --output output/result.json

python "$SKILL_DIR/scripts/build_deck.py" \
  --plan deck-plan.json --output output/presentation.pptx \
  --report output/build-report.json

python "$SKILL_DIR/scripts/render_deck.py" \
  --input output/presentation.pptx --out output/rendered --dpi 150

python "$SKILL_DIR/scripts/audit_deck.py" \
  --deck output/presentation.pptx --plan deck-plan.json \
  --render-report output/rendered/render-report.json \
  --out output/deck-audit.json
```

The expected artifacts are an editable `presentation.pptx`, `rendered/presentation.pdf`, one verified PNG per slide under `rendered/slides/`, build/render/audit reports, and a result JSON whose contract-specific fields are preserved. Inspect every PNG and compare every scientific statement with the actual source before changing the result status to `complete`.

`example_result.json` shows only one possible result shape. Its `illustrative_not_executed: true` and `status: partial` deliberately prevent it from being mistaken for a real run. Actual case fields and status vocabulary come from `/input/case.json` and the case instructions, not from this synthetic illustration.
