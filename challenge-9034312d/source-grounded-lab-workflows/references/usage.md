# Independent use, synthetic invocation, and maintenance

## Purpose and non-trigger

Use this Skill when supplied scientific material must become an editable single-page problem–method–results–conclusion graphical abstract, apparatus diagram, numbered process flow, material/energy/information routing, technical roadmap, mechanism schematic, source-data chart, or source-preserving SVG edit. The composed-abstract route is optional and must match the actual workorder; do not add panels to a single-figure edit task. This is not a statistical-analysis, manuscript-writing, journal-formatting, poster/cover, or artistic-illustration tool.

## Input and output convention

Official input is `/input/case.json`, `/input/task.md`, and the actual referenced files. Use `/app/work` for evidence, specifications, edit operations, and rejected candidates. Final editable sources, specifications, evidence/mapping records, manifests, audits, PNG/PDF exports, and `result.json` belong under `/app/output`.

Required inputs for deterministic construction are:

1. actual source documents/data/artwork;
2. an evidence ledger with source locators and stable element IDs;
3. a JSON specification following `specification.md`; ordinary acyclic routes may omit geometry and use the layout resolver;
4. the requested output contract and visual/export constraints;
5. for a composed abstract, four panel/claim mappings plus each child's current specification, evidence ledger, SVG, build manifest, and passed audits.

The core scripts use Python 3's standard library. Charts additionally require preinstalled Matplotlib and NumPy. PNG/PDF export requires a working CairoSVG, Inkscape, or `rsvg-convert`. No network installation or personal file is required. Runtime versions are detected and written to manifests rather than hardcoded.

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

python3 "$SKILL_DIR/scripts/audit_chart.py" \
  --evidence "$SKILL_DIR/assets/example_chart_evidence.json" \
  --spec "$SKILL_DIR/assets/example_chart_spec.json" \
  --svg /app/output/example-chart.svg \
  --manifest /app/output/example-chart-manifest.json \
  --output /app/output/example-chart-audit.json
```

The bundled CSV contains synthetic rows solely to demonstrate column/category/color/noncolor mapping. Expected output is an editable SVG, manifest, and independent chart audit recording exact row count, source hash, fields, units, visual channels, and final SVG bindings. No statistic is computed. See `specification.md` for optional scatter brightness/area encodings; use actual numeric fields and reviewed domains rather than deriving them from marker appearance.

## Synthetic composed graphical-abstract example

This example combines the preceding synthetic route and chart into four panels. Every source and output is an interface fixture, not an official case or a real scientific claim. Copy the text assets to a writable work directory so inputs remain immutable:

```bash
ABSTRACT_WORK=/app/work/abstract-example
mkdir -p "$ABSTRACT_WORK" /app/output
cp "$SKILL_DIR/assets/"* "$ABSTRACT_WORK/"

python3 "$SKILL_DIR/scripts/build_route.py" \
  --spec "$ABSTRACT_WORK/example_route_spec.json" \
  --output "$ABSTRACT_WORK/method.svg" --manifest "$ABSTRACT_WORK/method-manifest.json"
python3 "$SKILL_DIR/scripts/audit_evidence.py" \
  --evidence "$ABSTRACT_WORK/example_evidence.json" --spec "$ABSTRACT_WORK/example_route_spec.json" \
  --output "$ABSTRACT_WORK/method-evidence-audit.json"
python3 "$SKILL_DIR/scripts/audit_route.py" \
  --spec "$ABSTRACT_WORK/example_route_spec.json" --svg "$ABSTRACT_WORK/method.svg" \
  --manifest "$ABSTRACT_WORK/method-manifest.json" --output "$ABSTRACT_WORK/method-route-audit.json"

python3 "$SKILL_DIR/scripts/plot_chart.py" \
  --spec "$ABSTRACT_WORK/example_chart_spec.json" \
  --output "$ABSTRACT_WORK/results.svg" --manifest "$ABSTRACT_WORK/results-manifest.json"
python3 "$SKILL_DIR/scripts/audit_evidence.py" \
  --evidence "$ABSTRACT_WORK/example_chart_evidence.json" --spec "$ABSTRACT_WORK/example_chart_spec.json" \
  --output "$ABSTRACT_WORK/results-evidence-audit.json"
python3 "$SKILL_DIR/scripts/audit_chart.py" \
  --evidence "$ABSTRACT_WORK/example_chart_evidence.json" --spec "$ABSTRACT_WORK/example_chart_spec.json" \
  --svg "$ABSTRACT_WORK/results.svg" --manifest "$ABSTRACT_WORK/results-manifest.json" \
  --output "$ABSTRACT_WORK/results-chart-audit.json"

python3 "$SKILL_DIR/scripts/audit_evidence.py" \
  --evidence "$ABSTRACT_WORK/example_abstract_evidence.json" --spec "$ABSTRACT_WORK/example_abstract_spec.json" \
  --output /app/output/abstract-evidence-audit.json
python3 "$SKILL_DIR/scripts/compose_abstract.py" \
  --spec "$ABSTRACT_WORK/example_abstract_spec.json" \
  --output /app/output/abstract.svg --manifest /app/output/abstract-manifest.json
python3 "$SKILL_DIR/scripts/audit_abstract.py" \
  --spec "$ABSTRACT_WORK/example_abstract_spec.json" --evidence "$ABSTRACT_WORK/example_abstract_evidence.json" \
  --svg /app/output/abstract.svg --manifest /app/output/abstract-manifest.json \
  --output /app/output/abstract-audit.json
python3 "$SKILL_DIR/scripts/export_svg.py" \
  --input /app/output/abstract.svg --output-dir /app/output --basename abstract \
  --png --pdf --dpi 300 --report /app/output/export-report.json
```

Expected illustrative outputs are a deterministic `abstract.svg`, `abstract.png`, `abstract.pdf`, composition manifest, root evidence audit, and abstract audit. Repeating composition with unchanged inputs produces identical SVG bytes. The example has four reading-order badges, source-bound claims, a vector method route, and a vector bar chart with distinct category hatches. Build/audit success does not manufacture scientific or visual passes; inspect the actual latest PNG and PDF before finalization.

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

For the synthetic example, substitute `$SKILL_DIR/assets/example_case.json` as `--case`. For a composed abstract, use `--spec "$ABSTRACT_WORK/example_abstract_spec.json" --evidence "$ABSTRACT_WORK/example_abstract_evidence.json" --editable-source /app/output/abstract.svg --manifest /app/output/abstract-manifest.json --topology-audit /app/output/abstract-audit.json --evidence-audit /app/output/abstract-evidence-audit.json`. The finalizer registers child scientific elements from the abstract manifest; review every one and retain child records as extra artifacts where permitted.

The finalizer preserves the contract, copies final records into the output directory, rejects stale manifests/exports, downgrades stale review/audit bindings, and leaves the result `partial` until all completion conditions hold. Repeated execution is idempotent. Required export formats are read from `evidence.constraints.formats`; when only SVG is required, omit `--export-report`, leave exports empty, and bind the visual review with the current `svg_sha256`. For SVG edits, add `--extra-artifact edit_operations=/app/work/edits.json` so the edit manifest's operations hash is independently bound to a declared artifact. The synthetic package does not predeclare scientific or visual passes. A failed independent audit with `--downgrade-on-error` also prevents a stale `complete` claim from surviving.

## Failure handling and expected nonzero exits

- Missing source file, hash mismatch, undeclared source ID, or required ledger element omitted: evidence audit fails. Restore evidence or exclude the unsupported element.
- Cyclic main graph, insufficient automatic-layout space, or no safe return route: layout resolution fails. Supply explicit coordinates/waypoints; do not relax node-crossing checks.
- Duplicate ID/step number, invalid port, unknown apparatus symbol, unknown endpoint, assembly arrow, recycle without waypoints, or legend mismatch: route builder fails before producing a scientific figure.
- Stale manifest, reversed/tampered SVG endpoints, changed label, missing marker, or extra edge: route audit fails. Rebuild from the specification rather than patching the report.
- Source/output same path or hardlink alias, changed source hash, unknown SVG ID, unsafe attribute, unequal multiline replacement lines, or lost element ID: editor fails. Select the correct copy/operation; never modify the original.
- Missing/non-numeric data, category mismatch, repeated bar rows, requested transformation, invalid continuous domain, out-of-domain values, or unavailable plotting dependency: chart driver fails. Do not impute, aggregate, normalize, or extend a scale silently.
- Chart row-count/field/unit/transform/visual-channel drift, missing legend labels, stale source/data/SVG hashes, or an omitted standalone/composed chart audit: `audit_chart.py` or abstract audit fails. Regenerate and re-audit the actual chart.
- Renderer unavailable or output invalid: exporter writes a failure/partial report and exits nonzero. Retain the editable SVG and mark the case partial.
- Requested canvas/font mismatch, unverified DPI/page size/font embedding/color space, or unaccepted font substitution: evidence/export/finalization prevents `complete`. Record actual measurements and fallback review or correct the export; unrequested optional properties remain `not_checked` without blocking.
- Stale build/export hash during finalization: finalizer exits nonzero without replacing the prior result. Regenerate the dependent reports. Unverified elements or stale/missing scientific/visual reviews produce an honest `partial` result.
- Missing contract field/artifact, hash mismatch, invalid PNG/PDF, stale JSON report binding, absent visual/scientific pass, or unresolved uncertainty for a claimed complete result: delivery audit fails. Correct the artifact or downgrade status honestly. `--downgrade-on-error` performs the latter atomically and records why.
- No usable figure because material is missing or production failed: retain an initialized contract-preserving `blocked`/`failed` result with no figure artifacts and actual uncertainty; the delivery audit accepts this honest noncomplete state.
- Missing scale value/unit/target/`geometry_mapping`, or changed scale-bar geometry/metadata: schematic build/audit fails. Draw only source-calibrated scales; schematic dimensions alone do not justify a scale bar.
- Missing/duplicated abstract role or claim, invalid reading order, panel overlap, stale child/audit hash, absent child audit, chart field/unit mismatch, repeated noncolor category encoding, unresolved/nonfinite font or CSS size, title/claim overflow, or excessive child shrinkage: abstract evidence/composition/audit fails. Correct the story evidence, child artifact, mapping, or layout; never bypass a child audit or reduce scientific content merely to fit.
- Crowded canvas: revise explicit geometry or split source-supported panels; never drop required science merely to fit.

## Self-check and maintenance

Before distributing a revised Skill:

1. Read every changed file and verify Skill-relative references.
2. Check frontmatter contains only `name` and `description`; check UTF-8, no symlinks, at most 50 files/500 KB each/2 MB total.
3. Run the explicit and automatic-layout routes, apparatus-symbol checks, source-preserving edit, chart, composed-abstract, export, finalizer, and delivery workflows; verify identical SVG hashes on a repeated composed build.
4. Exercise at least one meaningful failure for each modified validator.
5. Inspect the actual rendered PNG and a rasterized PDF, including arrowheads, ports, labels, Chinese glyphs when relevant, and legend placement.
6. Keep verification artifacts outside the Skill; do not add formal-case answers or benchmark claims.
7. Update this usage note and `specification.md` whenever an interface changes. Preserve backward compatibility or explicitly migrate the synthetic examples.

Run the portable suite from any working directory:

```bash
python3 "$SKILL_DIR/scripts/self_test.py" -v
```

The suite creates only temporary synthetic fixtures. It includes composed-abstract determinism, child-element registration, effective-font/data/story gates, and negative tests for stale/tampered bindings, invalid ports/steps, hardlink aliases, multiline edits, malformed PNG, missing data, renderer failure, containment/parallel semantics, and blocked/failed states. It does not manufacture a successful renderer or scientific/visual review.

Local synthetic verification demonstrates interface behavior only. It does not establish official three-case performance, comparative quality/efficiency gains, or a particular score.
