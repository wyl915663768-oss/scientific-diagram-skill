# Independent use, synthetic invocation, and maintenance

## Purpose and non-trigger

Use this Skill when supplied scientific material must become an editable apparatus diagram, numbered process flow, material/energy/information routing, technical roadmap, mechanism schematic, source-data chart, or source-preserving SVG edit. It is not a statistical-analysis, manuscript-writing, journal-formatting, poster/cover, or artistic-illustration tool.

## Input and output convention

Official input is `/input/case.json`, `/input/task.md`, and the actual referenced files. Use `/app/work` for evidence, specifications, edit operations, and rejected candidates. Final editable sources, specifications, evidence/mapping records, manifests, audits, PNG/PDF exports, and `result.json` belong under `/app/output`.

Required inputs for deterministic construction are:

1. actual source documents/data/artwork;
2. an evidence ledger with source locators and stable element IDs;
3. an explicit JSON specification following `specification.md`;
4. the requested output contract and visual/export constraints.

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

Update `/app/output/result.json` with the exact case contract, final artifact paths, sources, evidence mappings, data mappings, changes, checks, and uncertainty. Include only real files and observed outcomes. Then run:

```bash
python3 "$SKILL_DIR/scripts/audit_delivery.py" \
  --case /input/case.json \
  --result /app/output/result.json \
  --output /app/output/delivery-audit.json
```

For the synthetic example, substitute `$SKILL_DIR/assets/example_case.json` as `--case`. A complete result also needs an actual element-level source comparison and visual inspection of the latest PNG/PDF; the synthetic package does not predeclare those checks.

## Failure handling and expected nonzero exits

- Missing source file, hash mismatch, undeclared source ID, or required ledger element omitted: evidence audit fails. Restore evidence or exclude the unsupported element.
- Duplicate ID/step number, invalid port, unknown endpoint, assembly arrow, recycle without waypoints, or legend mismatch: route builder fails before producing a scientific figure.
- Stale manifest, reversed/tampered SVG endpoints, changed label, missing marker, or extra edge: route audit fails. Rebuild from the specification rather than patching the report.
- Source/output same path, changed source hash, unknown SVG ID, unsafe attribute, or lost element ID: editor fails. Select the correct copy/operation; never modify the original.
- Missing/non-numeric data, category mismatch, repeated bar rows, or unavailable plotting dependency: chart driver fails. Do not impute or aggregate silently.
- Renderer unavailable or output invalid: exporter writes a failure/partial report and exits nonzero. Retain the editable SVG and mark the case partial.
- Missing contract field/artifact, hash mismatch, invalid PNG/PDF, absent visual/scientific pass for a claimed complete result: delivery audit fails. Correct the artifact or downgrade status honestly.
- Crowded canvas: revise explicit geometry or split source-supported panels; never drop required science merely to fit.

## Self-check and maintenance

Before distributing a revised Skill:

1. Read every changed file and verify Skill-relative references.
2. Check frontmatter contains only `name` and `description`; check UTF-8, no symlinks, at most 50 files/500 KB each/2 MB total.
3. Run the synthetic route, source-preserving edit, chart, export, and delivery workflows.
4. Exercise at least one meaningful failure for each modified validator.
5. Inspect the actual rendered PNG and a rasterized PDF, including arrowheads, ports, labels, Chinese glyphs when relevant, and legend placement.
6. Keep verification artifacts outside the Skill; do not add formal-case answers or benchmark claims.
7. Update this usage note and `specification.md` whenever an interface changes. Preserve backward compatibility or explicitly migrate the synthetic examples.

Local synthetic verification demonstrates interface behavior only. It does not establish official three-case performance, comparative quality/efficiency gains, or a particular score.
