# Scientific diagrams and source-preserving edits, v6

Target challenge: challenge-98e5a474. This is a text-only Agent Skill for actual runtime cases, not a prepared figure answer. Read SKILL.md for the operation-dependent workflow.

## Substantive changes from v5

1. Corrected the SVG unit system. A millimetre viewBox previously contained point-unit font/stroke lengths, making actual SVG exports roughly 3.78 times too large in those dimensions. Physical font/stroke settings now convert to mm user units. The old independent Matplotlib redraw could conceal this problem.
2. Removed that second renderer. Actual PNG/PDF now come from the final editable SVG; orthogonal paths, node shapes, layers, legends and uncertainty styles share one source. T ends have a visible gap from target borders.
3. Added an actually tested LibreOffice+Poppler route when CairoSVG/rsvg-convert/Inkscape are absent. It uses actual SVG-to-ODG import, normalizes Draw's automatic page/frame expansion, exports real PDF, checks physical page size and produces real PNG. Every backend attempt/command/version/hash is recorded; no mock files or automatic installations.
4. Source-data charts generate native SVG with standard Python, then use the same exporter. Line/scatter/grouped bar retain exact source values, optional supplied error magnitudes, series styles and CSV physical-line/data-record mapping. Replotting updated data refreshes the source hash and marks. Matplotlib is not required.
5. Added manifest-to-drawing semantic auditing and node-obstacle routing; automatic layout separates explicit nested compartments instead of silently dropping containment. These do not judge scientific source interpretation.
6. Fixed common JSON Schema contract handling, source CSV exact-cell verification (12 cannot match 112), CSS marker overrides during edits, and complete-tree edit verification including anonymous elements/root/markers. Verification replays the authorized operations and shares operation semantics with the editor; it is not a separate science check.

## Tools and dependencies

Python 3.9+ standard library for all included scripts and native SVG generation. Actual export requires installed CairoSVG, rsvg-convert, Inkscape, or LibreOffice with Poppler pdfinfo/pdftoppm. Optional Pillow enables TIFF, Inkscape enables EPS, and pdftotext/pdffonts enable PDF content/font inspection. Read environment/resources.yaml for actual tools/versions/fonts. No personal filesystem paths are used by the Skill. Runtime data/artifacts may be binary; the submitted Skill is UTF-8 text only.

Key entrypoints: scaffold_case.py, verify_provenance.py, auto_layout.py, route_edges.py, audit_semantics.py, render_diagram.py, edit_svg.py, verify_edit.py, render_chart.py, export_svg.py, validate_outputs.py, validate_skill_package.py. contracts.py is the shared contract helper. Read only the branch-specific references you need.

## Observed local behavior

Separate synthetic checks exercised actual default diagrams, SVG-only output, source matching, layout, semantic consistency/rejection, obstacle routing, nested compartments, line/bar/scatter charts, a source-data update, SVG editing/export, CSS markers, exact CSV evidence, JSON Schema scaffold/final validation, and failure paths. Actual SVG/PDF/PNG outputs were generated with system Python 3.9.6 without Matplotlib. The available renderer was LibreOfficeDev 26.8.0.0.alpha0 plus Poppler. Previews were viewed, and an independent preinstalled pypdf read actual PDF pages/text/physical dimensions. The 140x80 mm diagram PDF had a 396.8504x226.7717 pt page and extractable labels. This is synthetic interface evidence only.

Detailed local commands/logs/artifacts remain outside this Skill under sibling verification-v6/. No official three-case test, hidden verifier, primary biological case judgment or baseline quality/efficiency comparison was run. A specific final score or gain is not promised.

## Remaining limits

Fontconfig emitted configuration warnings. Exact font substitution/embedding, CJK coverage, CMYK/ICC/journal profiles and EPS/TIFF were not independently certified. CairoSVG/rsvg-convert/Inkscape backend parity was not tested locally. The routing helper does not prevent all edge crossings or group-label intersections. Dense plots/complex compartment geometry need case-specific visual repair. The exporter's LibreOffice normalization depends on actual Draw ODG output and fails honestly if size checks do not pass. Unsupported SVG features and linked assets require actual backend inspection. None of the scripts proves scientific meaning.

## Public work

GITHUB_URL.txt points to the intended challenge-98e5a474/submission-v6 repository folder. This exact version must be published there and visible without login before the optional GitHub credit is claimed. The authoring work has not automatically published it.
