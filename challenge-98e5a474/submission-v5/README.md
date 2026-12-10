# Source-bound scientific figures — challenge-98e5a474

This package contains an Agent Skill for evidence-traceable scientific diagrams,
editable SVG edits, source-data charts, and publication export checks.

## Use

The platform loads `SKILL.md` for each official case under `/skills/weekly-skill`.
Set `SKILL_DIR=/skills/weekly-skill` when running bundled scripts. At runtime, read the actual
`/input/case.json`, `/input/task.md`, source materials, and
`environment/resources.yaml`; do not use filenames as evidence. Follow the workflow
in `SKILL.md`, write drafts to `/app/work`, and put only real final files and reports
under `/app/output`.

The package examples are synthetic interface examples only. They are not official
cases, a whiteboard, or prepared answers. The official three cases are supplied by
the platform at runtime.

## Scripts and dependencies

- `scripts/scaffold_case.py`: preserve the case contract and hash the real inputs.
- `scripts/verify_provenance.py`: check quoted text and source hashes against readable
  text/CSV files; it does not judge scientific meaning.
- `scripts/auto_layout.py`: create a deterministic first layout from an entity/edge
  manifest; review the result manually.
- `scripts/render_diagram.py`: produce editable SVG and, when Matplotlib is available,
  PNG/PDF previews. Default rendering reports `partial` with exit code 1 if previews
  fail; `--svg-only` explicitly requests only an SVG and is not full export completion.
- `scripts/edit_svg.py` and `scripts/verify_edit.py`: make ID-addressed changes while
  recording and checking structural preservation.
- `scripts/render_chart.py`: generate multi-series charts and source-row mappings from
  actual data.
- `scripts/export_svg.py` and `scripts/validate_outputs.py`: export/inspect formats and
  validate the result contract and files.
- `scripts/validate_skill_package.py`: check the Playground package resource limits.

Python scripts use the standard library except for Matplotlib-based diagram and
data-chart PNG/PDF rendering and optional format backends. Check the active case's
`environment/resources.yaml` before relying on a renderer. `requirements.txt` records
the declared Matplotlib requirement. If the runtime does not provide it, do not claim
PNG/PDF export succeeded; preserve the SVG, report the error, and use an available
approved backend only if it is actually present.

## Example commands

The bundled source, edit file, and chart CSV are synthetic interface examples only.
They are not biological evidence or official test data. Demonstrate the full
source-edit and data-chart interfaces with:

```bash
SKILL_DIR="/skills/weekly-skill"
python3 "$SKILL_DIR/scripts/verify_provenance.py" \
  --manifest "$SKILL_DIR/examples/example_manifest.json" \
  --source-root "$SKILL_DIR/examples" \
  --out /app/work/example_provenance.json
python3 "$SKILL_DIR/scripts/auto_layout.py" \
  --manifest "$SKILL_DIR/examples/example_manifest.json" \
  --out /app/work/example_layout.json
python3 "$SKILL_DIR/scripts/render_diagram.py" \
  --spec "$SKILL_DIR/examples/example_spec.json" \
  --out /app/work/example-diagram
python3 "$SKILL_DIR/scripts/edit_svg.py" \
  --input "$SKILL_DIR/examples/example_edit_source.svg" \
  --edits "$SKILL_DIR/examples/example_edits.json" \
  --output /app/work/example-edited.svg
python3 "$SKILL_DIR/scripts/verify_edit.py" \
  --original "$SKILL_DIR/examples/example_edit_source.svg" \
  --edited /app/work/example-edited.svg \
  --edits "$SKILL_DIR/examples/example_edits.json" \
  --out /app/work/example-edit-preservation.json
python3 "$SKILL_DIR/scripts/render_chart.py" \
  --csv "$SKILL_DIR/examples/example_chart_synthetic.csv" \
  --x time_h --y signal_au --series condition --kind line \
  --title "Synthetic chart example" --xlabel "Time (h)" \
  --ylabel "Signal (a.u.)" --source "synthetic CSV, all rows" \
  --out /app/work/example-chart
```

On successful preview rendering, expected outputs include `diagram.svg`,
`diagram.png`, `diagram.pdf`, and `render_report.json`. The edit example also returns a
preservation report; the chart example returns a CSV-row mapping. If a required
renderer is unavailable, keep a truthful partial result; a deliberate SVG-only run
reports `status=svg_only` and is not full export completion.

## Review limits

Text matching establishes only that a quoted string occurs in a source file. Structural
SVG verification establishes only ID-addressed change boundaries. Neither proves
biological correctness, complete interpretation, legibility, or journal compliance.
The Skill does not calculate inferential statistics or invent missing data. Official
quality and efficiency comparisons are produced by the platform, not by this package.

See `SUBMISSION.md` for the submission summary and
`references/rubric-coverage.md` for how the workflow leaves evidence for each public
rubric dimension.
