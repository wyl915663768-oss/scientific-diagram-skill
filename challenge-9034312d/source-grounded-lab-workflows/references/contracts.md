# Runtime contract, result fields, and failure handling

## Official paths and limits

The evaluator installs this Skill at `/skills/weekly-skill`, supplies `/input/case.json`, `/input/task.md`, and actual source materials, and expects final artifacts under `/app/output`. Use `/app/work` for intermediate evidence, specifications, original-preview renders, and rejected candidates. Keep `/input` unchanged.

Do not package official answers, hidden tests, whiteboards, or generated formal-case outputs. Skill resources must be UTF-8 text without symlinks: at most 50 files, 500 KB per file, and 2 MB total. Runtime SVG/PNG/PDF and other binary artifacts are retained independently under the output directory.

The runtime budget is 64 model requests, 900 seconds, and 16384 tokens per response including reasoning. Create `result.json` and a valid editable source early. Save a usable partial result before attempting optional refinements. Platform-recorded model, runtime, source versions, traces, and scores must not be invented.

## Capability discovery

Use actual installed capabilities; do not install dependencies during normal case execution.

```bash
python3 --version
command -v inkscape || true
command -v rsvg-convert || true
command -v pdftotext || true
command -v pdftoppm || true
command -v pdfinfo || true
command -v pdffonts || true
command -v fc-list || true
python3 -c 'import importlib.util; print({m: importlib.util.find_spec(m) is not None for m in ["cairosvg", "matplotlib", "numpy", "PIL"]})'
```

Core evidence, SVG construction/editing, and audits use Python's standard library. PNG/PDF export requires an actually working CairoSVG, Inkscape, or `rsvg-convert`. Chart generation requires existing Matplotlib and NumPy. Record observed versions and command outcomes in manifests.

For fonts, inspect the installed requested family. If absent, choose a readable installed fallback and record requested and actual families. `pdffonts` can inspect the produced PDF; if it is unavailable, embedding is `not_checked`, not passed. Chinese text requires an actual glyph/readability inspection, not only a font-family declaration.

## Initialize and update `result.json`

The initializer recognizes JSON Schema `properties`/`required`, a `fields` list or mapping, a list of names/objects with `name`, and a plain field mapping. Inspect unrecognized contracts manually. Required nested objects are initialized recursively and arrays begin as empty arrays; remaining placeholder nulls are not evidence of completion. Existing results are never overwritten by initialization. The delivery audit recursively checks contract `type`, `required`, `properties`, array `items`, and `enum`; in-progress/partial placeholders remain distinguishable from a complete typed result.

Merge the original contract with this common shape rather than replacing it:

```json
{
  "case_id": "exact input case ID",
  "status": "in_progress | complete | partial | blocked | failed",
  "summary": "what actually exists and what was checked",
  "artifacts": {
    "editable_source": "figure.svg",
    "preview_png": "figure.png",
    "preview_pdf": "figure.pdf",
    "specification": "figure.spec.json",
    "evidence_ledger": "evidence.json",
    "manifests": ["route-manifest.json", "export-report.json"],
    "audits": ["evidence-audit.json", "route-audit.json", "delivery-audit.json"]
  },
  "sources": [
    {
      "source_id": "S1",
      "path": "/input/paper.pdf",
      "version": null,
      "sha256": "actual hash",
      "locator": "p. 4, Fig. 3 and caption",
      "used_for": ["E1", "R1"]
    }
  ],
  "evidence": [
    {
      "element_id": "R1",
      "source_ids": ["S1"],
      "locator": "caption sentence 2",
      "verification": "endpoints, direction, and marker compared with source and final render",
      "status": "verified"
    }
  ],
  "data_mappings": [],
  "change_records": [
    {
      "element_ids": ["node-pump-label"],
      "before": "original text or source hash",
      "after": "corrected text or output hash",
      "reason": "source terminology",
      "source_ids": ["S1"],
      "human_confirmation": "not_requested"
    }
  ],
  "checks": {
    "scientific": {"status": "passed", "method": "element-level source comparison"},
    "visual": {"status": "passed", "preview": "figure.png", "pdf_preview": "pdf-check.png"},
    "evidence": {"status": "passed", "report": "evidence-audit.json"},
    "topology": {"status": "passed", "report": "route-audit.json"},
    "structural": {"status": "external", "report": "delivery-audit.json"},
    "export": {"status": "passed", "report": "export-report.json", "required_formats": ["png", "pdf"]},
    "font": {"status": "not_checked", "detail": "pdffonts unavailable"},
    "color_space": {"status": "not_checked"}
  },
  "uncertainty": []
}
```

When `own16rubric` is supplied, preserve it exactly in the result and never use it to fabricate a score. Preserve required nesting, status vocabulary, and field types from the case contract even when they differ from the common example.

Use null only when the contract permits and the field genuinely does not apply. Keep failed checks and the outcome of later retries; do not erase a useful failure record. Artifact records may be paths or objects with `path` and `sha256`. Hashes must refer to the final file, not an earlier candidate.

## Uncertainty objects

Each limitation must be machine-readable and actionable:

```json
{
  "kind": "missing_material | ambiguous_source | capability_failure | visual_check | scientific_conflict | other",
  "element_ids": ["R2"],
  "detail": "what is missing, ambiguous, or failed",
  "impact": "which required output or claim is limited",
  "resolution": "source, decision, tool, or confirmation needed",
  "resolved": false
}
```

- **Missing material:** identify the file/page/column and affected elements. Do not substitute domain memory.
- **Ambiguous source:** locate competing interpretations and explain the partial treatment. Request confirmation when scientific meaning changes.
- **Scientific conflict:** retain both positions; do not average or silently prioritize them.
- **Capability failure:** include the failed operation and actual error; retain unrelated usable artifacts.
- **Visual check unavailable:** distinguish structural success from uninspected readability, glyph coverage, and overlap.

## Completion gate

`complete` requires all of the following:

1. exact case ID and every original output-contract field;
2. genuine editable source in the claimed format;
3. every requested export, read back successfully;
4. all required entities, interfaces, relations, steps, values, units, groups, legends, labels, calibrated scales, and requested abstract panels/claims checked against evidence;
5. a visual check of the latest rendered output unless explicitly excused;
6. source, change, mapping, and check records matching final artifact hashes;
7. the independent delivery audit reports `status: "passed"` and `delivery_complete: true`;
8. no unresolved material limitation.

Otherwise use `partial`, `blocked`, or `failed` and explain the precise limit. Structural audits may pass for a partial result; this does not upgrade its status.

## Automatic finalization and hash-bound reviews

`finalize_result.py` derives artifact paths/hashes, sources, element mappings, data mappings, edit changes, and check states from actual files. It copies external specifications/evidence/reviews into the result directory, preserves the case contract and `own16rubric`, rejects stale manifests or export hashes, and is idempotent. Required PNG/PDF formats are derived from `evidence.constraints.formats` and recorded in `checks.export.required_formats`; missing or failed required exports retain successful files but force a noncomplete status. With only `formats: ["svg"]`, the export check is `not_applicable`, the exports array may be empty, and the visual review must contain the current `svg_sha256`. Standalone and composed charts use `audit_chart.py` as the chart/topology audit. Use `--topology-not-applicable` only for source-preserving edit deliveries that have no route/schematic/chart topology audit. For an edit manifest containing `operations_sha256`, include the actual operations file with `--extra-artifact edit_operations=/app/work/edits.json`; the complete delivery audit requires that hash to resolve to a declared current artifact. The script never performs scientific or visual judgment.

Explicit `constraints.width/height/font` are checked against the resolved specification by `audit_evidence.py`. `constraints.dpi` additionally requires matching PNG export dimensions; `constraints.font` requires actual exported/resolved font names and PDF embedding when PDF is required; `constraints.color_space` requires a current passed inspection. Font-family comparison is exact after removing PDF subset prefixes and standard weight suffixes, not substring matching. If the requested font is unavailable, the visual review must record actual fallback fonts and set `font_substitution_accepted: true`; fallback PDF fonts must be embedded. Unverified explicit constraints create actionable uncertainty and prevent `complete`. Unrequested optional properties are explicitly `not_applicable` and do not create new requirements. The delivery audit rereads string or object-form evidence-ledger artifacts, rederives required checks, verifies font names/DPI dimensions/color-space values, and permits fallback status only for a visually accepted font substitution.

A scientific review binds its result to the exact resolved specification and editable SVG, and lists every verified entity, interface, relation, data mapping, lane/group, and scientific annotation:

```json
{
  "status": "passed",
  "method": "element-level comparison with cited source locations",
  "spec_sha256": "actual resolved specification hash",
  "svg_sha256": "actual final editable SVG hash",
  "verified_elements": ["feed", "feed.outlet", "flow-1", "chart-series"]
}
```

A visual review binds inspection to both final export hashes:

```json
{
  "status": "passed",
  "detail": "labels, ports, arrows, recycle path, legend and PDF raster inspected",
  "svg_sha256": "required for SVG-only delivery; optional additional binding otherwise",
  "png_sha256": "actual final PNG hash",
  "pdf_sha256": "actual final PDF hash",
  "font": {"requested": "Arial", "actual": ["LiberationSans"], "embedded": true},
  "font_substitution_accepted": true,
  "color_space": {"status": "passed", "actual": "RGB"}
}
```

Include font-substitution acceptance only after inspecting the actual fallback; include color-space status only after a real check. These optional example fields do not justify assuming an inspection occurred.

Missing reviews, unverified elements/data mappings, unresolved evidence-ledger issues, stale review/audit hashes, failed audits, missing exports, and unresolved manual uncertainty produce `partial` with actionable entries. A report's machine status is not a substitute for these reviews. For a composed graphical abstract, the finalizer includes root panels/claims and every child element registered by the abstract manifest in this verification gate; the topology report is `abstract-audit.json`, and the visual review binds the latest composed PNG/PDF rather than child previews. `checks.structural` remains `external` with a `delivery-audit.json` pointer because the independent structural verdict is produced after finalization; it is not represented as passed before that audit exists. Run `audit_delivery.py` after every finalization and rerun finalization after any artifact or specification change.

The delivery audit validates strict PNG chunk CRC/IEND structure and uses `pdftoppm` to render the first PDF page when available; unavailable inspection tools are reported as `not_checked`, never as passes. It also requires complete sources/evidence to have actual locators and hashes, checks SVG semantic IDs against evidence records, and verifies that specification/SVG/export/review hashes inside JSON reports resolve to current declared artifacts. `blocked` and `failed` results may have no figure artifacts. Use `--downgrade-on-error` to atomically replace a rejected `complete` status with `partial` if a parseable SVG remains or `failed` otherwise; the audit writes an actionable uncertainty and still exits nonzero. After corrections, rerun finalization to clear generated audit uncertainty and produce fresh review bindings.

## GitHub metadata

A public repository link is an optional scoring addition, not a runtime input. Put a real anonymously accessible URL on the first line of `GITHUB_URL.txt` at the submission root and an optional relative deliverable path on line two. The linked content must match the submitted version. Never invent a URL or claim public accessibility without checking it.
