# Source-bound scientific figures

Reusable agent Skill for turning real research material into traceable, editable
scientific schematics and data figures. The package targets Playground
`challenge-98e5a474`; it does not include prepared answers for the evaluator's
fixed cases.

## What it covers

- New relationship diagrams rendered as layered, editable SVG with PNG/PDF
  previews.
- Targeted edits to existing SVG elements by stable ID, with the original kept
  intact and per-edit before/after records.
- Scatter, line, and categorical bar plots driven directly from source CSV, with
  no imputation or aggregation and a row-level data-to-mark mapping.
- Existing SVG export to real PNG/PDF, with optional EPS/TIFF where the required
  renderer is installed.
- Contract, provenance, editable-vector, preview-file, and package-limit checks.

Scientific decisions remain evidence-bound: scripts check structure and files;
they cannot decide whether a biological mechanism or interpretation is true.

## Package contents

```text
SKILL.md
SUBMISSION.md
GITHUB_URL.txt
requirements.txt
scripts/render_diagram.py
scripts/edit_svg.py
scripts/render_chart.py
scripts/export_svg.py
scripts/validate_outputs.py
scripts/validate_skill_package.py
references/diagram-spec-schema.md
references/editing-and-result.md
references/export-checklist.md
references/relationship-semantics.md
examples/example_spec.json
examples/example_edits.json
```

The examples use synthetic labels and are interface demonstrations only.

## Requirements and setup

- Python 3.10 or newer.
- Install required plotting dependency: `python3 -m pip install -r requirements.txt`.
- `render_diagram.py` and `render_chart.py` need Matplotlib for image/PDF
  previews. SVG schematic generation itself uses the Python standard library.
- `export_svg.py` uses CairoSVG, `rsvg-convert`, or Inkscape for PNG/PDF. Install
  optional Python backends with `python3 -m pip install 'CairoSVG>=2.7,<3'
  'Pillow>=10,<13'`; EPS requires the Inkscape CLI. Each output is recorded.
- `pdftotext` and `pdffonts` (Poppler) improve PDF text/font inspection. When
  absent, validation marks those checks unverified instead of claiming success.

## Minimal synthetic example

```bash
python3 scripts/render_diagram.py \
  --spec examples/example_spec.json --check
python3 scripts/render_diagram.py \
  --spec examples/example_spec.json --out /tmp/sci-example
python3 scripts/edit_svg.py \
  --input /tmp/sci-example/diagram.svg \
  --edits examples/example_edits.json \
  --output /tmp/sci-example/edited.svg
python3 scripts/export_svg.py \
  --input /tmp/sci-example/edited.svg --out /tmp/sci-example/edited --dpi 300
```

For source data, use `render_chart.py --help` for its required CSV column and
label arguments. Line series are ordered by x for plotting; CSV line numbers are
retained in the mapping. Bar plots reject repeated category/series pairs because
overlapping bars would hide observations. Use a source-authorized summary table
or a point plot for replicates; the Skill never computes a summary statistic.

## Full case workflow

Read `SKILL.md` and its referenced checklists first. The agent must inspect the
actual case contract and materials, build an evidence manifest, generate or edit
the figure, inspect real rendered previews, preserve all original contract
fields in `result.json`, then run `validate_outputs.py`. Run
`validate_skill_package.py .` before packaging. A successful structural check is
not a scientific correctness certification.

## Limits

- The tools do not infer scientific truth, choose statistical tests, compute
  summaries, or invent missing values.
- Renderer support depends on installed programs. Unsupported formats fail
  explicitly and are recorded; SVG alone is not described as a successful PDF or
  raster export.
- Color-space conversion to CMYK is not automatic. Follow the target journal's
  specification and record any conversion tool and settings.
- A human or domain-aware reviewer must inspect relationships, clipping,
  collisions, labels, legend mapping, and source evidence.
