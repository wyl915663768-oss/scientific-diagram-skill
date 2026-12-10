# Submission notes

This package contains the reusable Skill, supporting text resources, synthetic
interface examples, and deterministic drawing/editing/validation scripts. It
contains no prepared answers for the organizer's fixed cases and claims no
benchmark score or measured speed-up.

## Review-driven changes in this revision

- Relationship validation now rejects containment-as-edge and incompatible
  explicit arrowheads for activation/inhibition semantics; out-of-canvas content
  is reported before rendering.
- SVG edits require both source and reason and write per-operation before/after
  snapshots alongside the original hash.
- Chart generation rejects negative error magnitudes and repeated bar
  category/series pairs that would overlap; line observations are plotted in x
  order while preserving original CSV line references.
- Final validation checks required source/uncertainty/change-record fields,
  editable SVG structure, image/PDF/EPS/TIFF signatures, extractable PDF text,
  and PDF font embedding when Poppler tools are available.
- Package validation checks UTF-8 resources, symlinks, frontmatter, file count,
  and byte limits. Export-format limits and optional dependencies are documented.

## Evidence and limits

The package has 17 files totaling 114,289 bytes and contains no symlinks at the
time of this revision. These counts are below the stated Playground package
limits. Structural checks do not establish scientific correctness; fixed-case
execution and visual review must be performed by the official evaluator or in a
runtime with the actual case materials and rendering tools.

`edit_svg.py`, `render_chart.py`, `export_svg.py`, and `validate_outputs.py` were
reviewed against the public task requirements for provenance, source retention,
mapping, export honesty, and result-contract validation. This revision has not
been run against the organizer's hidden fixed cases. No unavailable renderer,
font state, EPS/TIFF export, or score improvement is claimed.

## Public repository

`GITHUB_URL.txt` points to:

https://github.com/wyl915663768-oss/scientific-diagram-skill

The repository must contain this package before the public-link bonus can be
confirmed. After pushing, open the repository in a signed-out browser and verify
that `SKILL.md`, `scripts/`, `references/`, and the examples are visible.
