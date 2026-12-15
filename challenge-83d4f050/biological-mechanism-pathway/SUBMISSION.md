# Submission note: biological-mechanism-pathway

## Scope

This revision strengthens source-grounded biological mechanism/pathway construction and its delivery loop. It keeps the public output contract and synthetic examples while connecting evidence extraction, declarative specification, editable SVG, real export, independent structural checks, scientific/visual review, and `result.json` finalization.

## Material improvements

- Biological semantics: explicit activation/inhibition/modification/transport endpoints, source-preserving condition/qualifier dispositions, membrane entity typing, and transmembrane midline/span validation.
- Visual integrity: canvas, node-overlap, third-node-crossing, visible-label/font, marker-stroke, and exact encoding-swatch checks; inhibition shafts meet their target bars.
- Evidence coverage: required source locators, inferred-interface issues, and encoding locator/unit/transform provenance.
- Editing/export reliability: serialized XML reparsing, mixed-content rejection, paired-write recovery, quoted multiline CSV/TSV parsing, PNG zlib/scanline validation, and operational renderer fallback including LibreOffice with an explicit DPI limitation.
- Delivery integrity: transactional finalization, original-contract type validation, actionable noncomplete outcomes, role-specific scientific/visual/audit hashes, exact verified-element coverage, SVG-only handling, and audit-output alias protection.

## Reproducible validation

Run from the Skill root:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 scripts/self_test.py -v
```

The suite contains 29 synthetic regression tests covering positive and negative paths. The synthetic SVG-only case exercises the complete delivery interface without claiming real scientific or visual verification.

Real export validation is environment-dependent. Use an actually working renderer and inspect its outputs:

```bash
python3 scripts/export_svg.py \
  --input /path/to/figure.svg --output-dir /path/to/output --basename figure \
  --png --pdf --dpi 300 --report /path/to/output/export-report.json
```

LibreOffice can be selected with `SVG_RENDERER=libreoffice` or located through `SVG_LIBREOFFICE`. Its report records actual pixel dimensions and `dpi_applied: false`; it does not establish exact requested-DPI compliance. Required PDF delivery also needs successful `pdftoppm` readback.

## Evidence boundary

All bundled biological records and pass records are synthetic interface fixtures, not official cases or prepared answers. Regression and renderer checks demonstrate implementation behavior only. They do not establish official three-case performance, comparative gains, or a benchmark score; those require the official evaluator. `own16rubric` is preserved verbatim and is not self-scored.
