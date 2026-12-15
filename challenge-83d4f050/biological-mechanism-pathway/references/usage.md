# Independent use, synthetic invocation, and maintenance

## Purpose and non-trigger

Use this Skill when supplied biological material must become an editable mechanism/pathway diagram, a source-preserving SVG edit, or a source-data chart with real PNG/PDF exports and evidence records. Typical inputs contain genes, proteins, complexes, cell types, membranes, compartments, regulatory relations or expression/significance mappings. It is not a statistical-analysis, experimental-design, manuscript-writing, journal-formatting, poster/cover, artistic-illustration, or apparatus-only tool.

## Input and output convention

Official input is `/input/case.json`, `/input/task.md`, and the actual referenced files. Use `/app/work` for evidence, specifications, edit operations, and rejected candidates. Final editable sources, specifications, evidence/mapping records, manifests, audits, PNG/PDF exports, and `result.json` belong under `/app/output`.

Required inputs for deterministic construction are:

1. actual source documents/data/artwork;
2. an evidence ledger with source locators and stable element IDs;
3. a JSON specification following `specification.md`; ordinary acyclic routes may omit geometry and use the layout resolver;
4. the requested output contract and visual/export constraints.

The core scripts use Python 3's standard library. Charts additionally require preinstalled Matplotlib and NumPy. PNG/PDF export requires a working CairoSVG, Inkscape, `rsvg-convert`, or LibreOffice; `SVG_LIBREOFFICE` can locate LibreOffice when it is not on `PATH`. No network installation or personal file is required. Runtime versions are detected and written to manifests rather than hardcoded.

## Minimal synthetic biological pathway example

The bundled files `example_pathway_case.json`, `example_pathway_source.md`, `example_pathway_evidence.json` and `example_pathway_spec.json` are **synthetic interface documentation only**. They demonstrate the public field list `case_id`, `status`, `editable_source`, `export_artifact`, `content_map`, `compliance_checks`, `exceptions`, not an official case or answer.

```bash
SKILL_DIR=/skills/weekly-skill
mkdir -p /app/work /app/output

python3 "$SKILL_DIR/scripts/init_result.py" \
  --case "$SKILL_DIR/assets/example_pathway_case.json" \
  --output /app/output/result.json

python3 "$SKILL_DIR/scripts/audit_evidence.py" \
  --evidence "$SKILL_DIR/assets/example_pathway_evidence.json" \
  --spec "$SKILL_DIR/assets/example_pathway_spec.json" \
  --output /app/output/evidence-audit.json

python3 "$SKILL_DIR/scripts/build_schematic.py" \
  --spec "$SKILL_DIR/assets/example_pathway_spec.json" \
  --output /app/output/figure.svg \
  --manifest /app/output/build-manifest.json

python3 "$SKILL_DIR/scripts/audit_schematic.py" \
  --spec "$SKILL_DIR/assets/example_pathway_spec.json" \
  --svg /app/output/figure.svg \
  --manifest /app/output/build-manifest.json \
  --output /app/output/schematic-audit.json

python3 "$SKILL_DIR/scripts/export_svg.py" \
  --input /app/output/figure.svg --output-dir /app/output --basename figure \
  --png --pdf --dpi 300 --report /app/output/export-report.json
```

Expected illustrative artifacts are an editable `figure.svg`, build/evidence/topology reports, and—when a real renderer is available—`figure.png`, `figure.pdf` and `export-report.json`. The SVG contains source-bound compartments, a transmembrane receptor, explicit binding/activation/phosphorylation/transport endpoints, editable labels and an abundance legend. No scientific or visual pass is predeclared. Complete hash-bound reviews, then finalize and audit as below; without exports/reviews the honest status is `partial`.

## Minimal synthetic route example

The bundled example is **synthetic interface documentation only**. Its entities and citations are not scientific evidence, an official case, or a prepared answer.

```bash
SKILL_DIR=/skills/weekly-skill
mkdir -p /app/work /app/output

python3 "$SKILL_DIR/scripts/init_result.py" \
  --case "$SKILL_DIR/assets/example_case.json" \
  --output /app/output/result.json

python3 "$SKILL_DIR/scripts/audit_evidence.py" \
  --evidence "$SKILL_DIR/assets/example_evidence.json" \
  --spec "$SKILL_DIR/assets/example_route_spec.json" \
  --output /app/output/evidence-audit.json

python3 "$SKILL_DIR/scripts/build_route.py" \
  --spec "$SKILL_DIR/assets/example_route_spec.json" \
  --output /app/output/example-route.svg \
  --manifest /app/output/example-route-manifest.json

python3 "$SKILL_DIR/scripts/audit_route.py" \
  --spec "$SKILL_DIR/assets/example_route_spec.json" \
  --svg /app/output/example-route.svg \
  --manifest /app/output/example-route-manifest.json \
  --output /app/output/example-route-audit.json

python3 "$SKILL_DIR/scripts/export_svg.py" \
  --input /app/output/example-route.svg --output-dir /app/output \
  --basename example-route --png --pdf --dpi 300 \
  --report /app/output/example-route-export.json
```

Expected illustrative outputs are `example-route.svg`, its build manifest, evidence/topology audits, and—when a renderer is available—`example-route.png`, `example-route.pdf`, and an export report. The SVG contains editable text, lanes, node groups, port circles, separate connectors, step badges, source metadata, and named layers. A build pass is not a scientific or visual pass.

## Geometry-free synthetic apparatus example

`example_layout_spec.json` declares the same synthetic science without node coordinates or recycle waypoints. It also demonstrates source-supported reservoir, pump, sensor, reactor, and collector symbols.

```bash
python3 "$SKILL_DIR/scripts/layout_route.py" \
  --spec "$SKILL_DIR/assets/example_layout_spec.json" \
  --output /app/work/resolved-route.json \
  --report /app/output/layout-report.json

python3 "$SKILL_DIR/scripts/audit_evidence.py" \
  --evidence "$SKILL_DIR/assets/example_evidence.json" \
  --spec /app/work/resolved-route.json \
  --output /app/output/evidence-audit.json

python3 "$SKILL_DIR/scripts/build_route.py" \
  --spec /app/work/resolved-route.json \
  --output /app/output/apparatus.svg \
  --manifest /app/output/route-manifest.json

python3 "$SKILL_DIR/scripts/audit_route.py" \
  --spec /app/work/resolved-route.json \
  --svg /app/output/apparatus.svg \
  --manifest /app/output/route-manifest.json \
  --output /app/output/route-audit.json

python3 "$SKILL_DIR/scripts/export_svg.py" \
  --input /app/output/apparatus.svg --output-dir /app/output \
  --basename apparatus --png --pdf --dpi 300 \
  --report /app/output/export-report.json
```

The resolved specification and report preserve every generated coordinate and return waypoint. Inspect the final render for symbol recognition, port attachment, label fit, and return-path clarity.

## Synthetic source-preserving edit

```bash
python3 "$SKILL_DIR/scripts/audit_evidence.py" \
  --evidence "$SKILL_DIR/assets/example_schematic_evidence.json" \
  --spec "$SKILL_DIR/assets/example_spec.json" \
  --output /app/work/example-schematic-evidence-audit.json

python3 "$SKILL_DIR/scripts/build_schematic.py" \
  --spec "$SKILL_DIR/assets/example_spec.json" \
  --output /app/work/example.svg \
  --manifest /app/work/example-build-manifest.json

python3 "$SKILL_DIR/scripts/audit_schematic.py" \
  --spec "$SKILL_DIR/assets/example_spec.json" \
  --svg /app/work/example.svg \
  --manifest /app/work/example-build-manifest.json \
  --output /app/work/example-schematic-audit.json

python3 "$SKILL_DIR/scripts/edit_svg.py" \
  --source /app/work/example.svg \
  --operations "$SKILL_DIR/assets/example_edits.json" \
  --output /app/output/example.edited.svg \
  --manifest /app/output/example-edit-manifest.json
```

Expected illustrative results are a new editable `example.edited.svg` and an edit manifest. The original `example.svg` hash and all element IDs remain unchanged. Render and compare both original and edited figures before claiming scientific preservation.

## Synthetic data-chart example

```bash
python3 "$SKILL_DIR/scripts/audit_evidence.py" \
  --evidence "$SKILL_DIR/assets/example_chart_evidence.json" \
  --spec "$SKILL_DIR/assets/example_chart_spec.json" \
  --output /app/output/example-chart-evidence-audit.json

python3 "$SKILL_DIR/scripts/plot_chart.py" \
  --spec "$SKILL_DIR/assets/example_chart_spec.json" \
  --output /app/output/example-chart.svg \
  --manifest /app/output/example-chart-manifest.json
```

The bundled CSV contains synthetic rows solely to demonstrate column/category/color mapping. Expected output is an editable SVG and a manifest recording exact row count, source hash, and mapping. No statistic is computed.

## Final result and delivery audit

Perform the source comparison and latest PNG/PDF inspection, then create the hash-bound `scientific-review.json` and `visual-review.json` described in `contracts.md`. Synchronize the result and run the independent delivery audit:

```bash
python3 "$SKILL_DIR/scripts/finalize_result.py" \
  --case /input/case.json --result /app/output/result.json \
  --evidence /app/work/evidence.json --spec /app/work/resolved-route.json \
  --editable-source /app/output/apparatus.svg \
  --export-report /app/output/export-report.json \
  --evidence-audit /app/output/evidence-audit.json \
  --topology-audit /app/output/route-audit.json \
  --manifest /app/output/route-manifest.json \
  --scientific-review /app/work/scientific-review.json \
  --visual-review /app/work/visual-review.json

python3 "$SKILL_DIR/scripts/audit_delivery.py" \
  --case /input/case.json \
  --result /app/output/result.json \
  --output /app/output/delivery-audit.json --downgrade-on-error
```

For the synthetic apparatus example, substitute `$SKILL_DIR/assets/example_case.json` as `--case`; for the biological pathway, use `example_pathway_case.json`, its pathway evidence/specification and `schematic-audit.json`. The finalizer preserves and validates the contract, populates `editable_source`, `export_artifact`, `content_map`, `compliance_checks` and `exceptions` when declared, stages and transactionally commits final records, rejects stale manifests/exports, downgrades stale review/audit bindings, and leaves the result `partial` until all completion conditions hold. Repeated execution is idempotent. Required export formats are read only from explicit `evidence.constraints.formats`; SVG-only delivery uses a visual `svg_sha256` and does not require an export report. For SVG edits, add `--extra-artifact edit_operations=/app/work/edits.json` so the edit manifest's operations hash is independently bound to the declared artifact and scientific review. The synthetic package does not predeclare scientific or visual passes. A failed independent audit with `--downgrade-on-error` also prevents a stale `complete` claim from surviving.

## Failure handling and expected nonzero exits

- Missing source file, hash mismatch, undeclared source ID, required ledger element omitted, entity/membrane metadata mismatch, or missing encoding data mapping: evidence audit fails. Restore evidence or exclude the unsupported element.
- Transmembrane node not centered across its declared membrane, unknown encoding category, out-of-domain linear value, conflicting node style, unused encoding, or mismatched relation legend: biological builder fails. Correct the declaration; do not relax scientific or geometry checks.
- Changed explicit arrowhead/bar geometry, reversed relation endpoint, altered node encoding style, or tampered encoding legend: schematic audit fails even when the manifest hash is refreshed. Rebuild from the specification.
- Cyclic main graph, insufficient automatic-layout space, or no safe return route: layout resolution fails. Supply explicit coordinates/waypoints; do not relax node-crossing checks.
- Duplicate ID/step number, invalid port, unknown apparatus symbol, unknown endpoint, assembly arrow, recycle without waypoints, or legend mismatch: route builder fails before producing a scientific figure.
- Stale manifest, reversed/tampered SVG endpoints, changed label, missing marker, or extra edge: route audit fails. Rebuild from the specification rather than patching the report.
- Source/output same path or hardlink alias, changed source hash, unknown SVG ID, malformed serialized XML, unsafe attribute, mixed direct/tspan replacement, unequal multiline replacement lines, or lost element ID: editor fails without replacing the prior output pair. Select the correct copy/operation; never modify the original.
- Missing/non-numeric data, category mismatch, repeated bar rows, or unavailable plotting dependency: chart driver fails. Do not impute or aggregate silently.
- Renderer unavailable or output invalid: exporter writes a failure/partial report and exits nonzero. Retain the editable SVG and mark the case partial.
- Stale build/export hash or a candidate contract type error during finalization: finalizer exits nonzero without replacing the prior generation. Regenerate the dependent reports. Unverified elements or stale/missing scientific/visual reviews produce an honest `partial` result; a manual noncomplete outcome requires a specific `--summary` and actionable uncertainty.
- Missing contract field/artifact, hash mismatch, role-swapped scientific/visual hashes, invalid PNG/PDF, absent required PDF readback, stale JSON report binding, audit-output alias of a source/artifact, absent visual/scientific pass, or unresolved uncertainty for a claimed complete result: delivery audit fails. Correct the artifact or downgrade status honestly. `--downgrade-on-error` performs the latter atomically and records why.
- No usable figure because material is missing or production failed: retain an initialized contract-preserving `blocked`/`failed` result with no figure artifacts and actual uncertainty; the delivery audit accepts this honest noncomplete state.
- Crowded canvas: revise explicit geometry or split source-supported panels; never drop required science merely to fit.

## Self-check and maintenance

Before distributing a revised Skill:

1. Read every changed file and verify Skill-relative references.
2. Check frontmatter contains only `name` and `description`; check UTF-8, no symlinks, at most 50 files/500 KB each/2 MB total.
3. Run the explicit and automatic-layout routes, apparatus-symbol checks, source-preserving edit, chart, export, finalizer, and delivery workflows.
4. Exercise at least one meaningful failure for each modified validator.
5. Inspect the actual rendered PNG and a rasterized PDF, including arrowheads, ports, labels, Chinese glyphs when relevant, and legend placement.
6. Keep verification artifacts outside the Skill; do not add formal-case answers or benchmark claims.
7. Update this usage note and `specification.md` whenever an interface changes. Preserve backward compatibility or explicitly migrate the synthetic examples.

Run the portable suite from any working directory:

```bash
python3 "$SKILL_DIR/scripts/self_test.py" -v
```

The suite creates only temporary synthetic fixtures. It includes positive/negative tests for inhibition contact, curved feedback, transmembrane span, Unicode/space-containing identifiers, visible-label/font/canvas tampering, third-node crossings, qualifier disposition, membrane type, encoding provenance and exact size swatches, malformed XML/mixed text, PNG zlib/scanlines, SVG-only completion, role-specific hash bindings, source/output hardlink aliases, stale manifests, invalid ports/steps, multiline edits, missing data, renderer failure, containment/parallel semantics, original biological contract fields, and blocked/failed states. Synthetic pass records exercise the completion interface only; they are not scientific evidence, actual visual review, or a benchmark result.

Local synthetic verification demonstrates interface behavior only. It does not establish official three-case performance, comparative quality/efficiency gains, or a particular score.
