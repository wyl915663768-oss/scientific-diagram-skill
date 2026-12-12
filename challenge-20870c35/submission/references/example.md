# Synthetic minimum invocation and maintenance example

## Scope and non-trigger

The files in `assets/` are explicitly synthetic interface examples. They are not organizer cases, prepared answers, executed scientific reviews, rendered outputs, benchmark baselines, or scores. They demonstrate how to invoke the workflow and what a structured result can contain.

Representative trigger: “Use this paper and the supplied university template to make an eight-slide, ten-minute defense talk for a mixed panel, with notes and source mappings.”

Nearby non-trigger: “Design a standalone conference logo” or “write a research paper from a hypothesis without source material.” These do not require evidence-bound academic slide organization.

## Placeholder inputs

To run the interface locally, create a disposable working directory containing:

```text
deck-plan.json       # copy example_plan.json; synthetic content is for interface testing only
example-case.json    # copy example_case.json only for initializer testing
template.pptx        # actual template with Title Slide, Title Only, and Title and Content layouts
paper.pdf            # actual readable file; synthetic locators still assert no science
figures/example-fig1.png
result.json          # initialized at runtime, not copied as a completed answer
scientific-review.json
visual-review.json
```

`template.pptx`, `paper.pdf`, and the figure are intentionally not bundled because the submission accepts text resources only and must not contain prepared case answers. Replace every synthetic title, claim, locator, note, answer, and figure with source-faithful content for a real presentation. Retain schema fields but remove `example_only`, `not_an_official_case`, and `illustrative_not_executed` flags from actual case outputs.

## Dependencies

Use Python 3 with `python-pptx` and Pillow. Development verification used `python-pptx 1.0.2` and Pillow `13.0.0`. Real export requires LibreOffice `soffice` and Poppler `pdftoppm`; optional `pdfinfo` and `fc-list` improve export records. See `contracts.md` for installation and path rules. Do not install packages solely to validate YAML or JSON syntax.

## Commands

```bash
export SKILL_DIR=/skills/weekly-skill   # Harbor; elsewhere use the actual loaded Skill directory

python "$SKILL_DIR/scripts/init_result.py" \
  --case example-case.json --output output/result.json

python "$SKILL_DIR/scripts/inspect_template.py" \
  --input template.pptx --out output/template-inventory.json

python "$SKILL_DIR/scripts/audit_plan.py" \
  --plan deck-plan.json --report output/plan-audit.json \
  --evidence-out output/evidence-map.json --qa-out output/qa-brief.json

python "$SKILL_DIR/scripts/build_deck.py" \
  --plan deck-plan.json --output output/presentation.pptx \
  --report output/build-report.json

python "$SKILL_DIR/scripts/render_deck.py" \
  --input output/presentation.pptx --out output/rendered --dpi 150

python "$SKILL_DIR/scripts/make_contact_sheet.py" \
  --render-report output/rendered/render-report.json \
  --out-dir output/rendered/contact-sheets --columns 3 --rows 2

python "$SKILL_DIR/scripts/audit_deck.py" \
  --deck output/presentation.pptx --plan deck-plan.json \
  --render-report output/rendered/render-report.json \
  --out output/deck-audit.json
```

Copy the two review examples only as schemas. After inspecting actual sources and every actual PNG, remove example flags and record real hashes, paths, per-slide checks, issues, and uncertainty. Populate `editable_deck`, `evidence_map`, `render_record`, and every other original case contract field in the initialized `output/result.json`, then run:

```bash
python "$SKILL_DIR/scripts/finalize_result.py" \
  --case example-case.json --plan deck-plan.json --result output/result.json \
  --plan-audit output/plan-audit.json \
  --evidence-map output/evidence-map.json --qa-brief output/qa-brief.json \
  --template-inventory output/template-inventory.json \
  --build-report output/build-report.json \
  --render-report output/rendered/render-report.json \
  --deck-audit output/deck-audit.json \
  --scientific-review output/scientific-review.json \
  --visual-review output/visual-review.json
```

For deliberate local iteration, `audit_plan.py`, `inspect_template.py`, and `build_deck.py` accept `--force`; never use it to overwrite original inputs. Audit/finalizer paths alias-check protected inputs even with `--force`. `render_deck.py` stages and validates new PDF/PNG files before replacing its own prior artifacts; a failed new render leaves the previous export in place. `init_result.py` never overwrites an existing result.

## Expected artifacts and completion criteria

A successful run produces an editable `presentation.pptx`, `rendered/presentation.pdf`, one verified PNG per slide under `rendered/slides/`, labeled contact sheets under `rendered/contact-sheets/`, plan/build/render/deck-audit reports, `evidence-map.json`, `qa-brief.json`, both review records, and a result JSON whose original contract fields are preserved. When source PDF figures are extracted, their hash/page/crop reports are retained under `source-assets/`.

`example_result.json` shows only one possible output shape. Its `illustrative_not_executed: true` and `status: partial` deliberately prevent it from being mistaken for a real run. Actual case fields and status vocabulary come from `/input/case.json` and the case instructions.

A result may be marked `complete` only after the exact final deck passes narrative/plan, build, render, structural, scientific, and full-slide visual checks. Missing software or unperformed inspection yields an honest partial result, not a simulated success.

## Maintenance and self-check

For changes, run a disposable synthetic fixture through plan rejection, plan acceptance, per-visible-element evidence binding, PPTX build/reopen, explicit adapt-mode shape removal, layout/notes audit, PDF page/crop provenance, contact-sheet generation, renderer behavior, and finalizer refusal with unexecuted reviews. Add stale-plan, corrupted-export, input-alias, and contract type/status attacks; each must prevent `complete` without damaging protected inputs. Record actual tested dependency versions only. To assess quality or efficiency separately, use identical inputs and constraints for baseline and assisted runs and retain native records; this synthetic interface test is not evidence of benchmark improvement.
