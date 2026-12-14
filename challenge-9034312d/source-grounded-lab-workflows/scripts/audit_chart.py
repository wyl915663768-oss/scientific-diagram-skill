#!/usr/bin/env python3
"""Independently audit a standalone chart specification, ledger, manifest, data, and SVG."""

import argparse
import json
import os
from pathlib import Path
import sys

from chart_audit import audit_chart, sha256


def load_json(path):
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON root must be an object: {path}")
    return value


def indexed(items, key, label, errors):
    result = {}
    for item in items if isinstance(items, list) else []:
        value = item.get(key) if isinstance(item, dict) else None
        if not isinstance(value, str) or not value:
            errors.append(f"{label} contains an item without {key}")
            continue
        if value in result:
            errors.append(f"duplicate {label} ID {value}")
        result[value] = item
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", required=True)
    parser.add_argument("--evidence", required=True)
    parser.add_argument("--svg", required=True)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    output = Path(args.output).resolve()
    for name, raw_path in (("specification", args.spec), ("evidence", args.evidence),
                           ("SVG", args.svg), ("manifest", args.manifest)):
        source = Path(raw_path).resolve()
        if output == source or (output.exists() and source.exists() and os.path.samefile(output, source)):
            print(f"error: audit output must differ from {name}", file=sys.stderr)
            return 2
    errors, warnings = [], []
    try:
        spec_path = Path(args.spec).resolve()
        evidence_path = Path(args.evidence).resolve()
        svg_path = Path(args.svg).resolve()
        manifest_path = Path(args.manifest).resolve()
        spec = load_json(spec_path)
        evidence = load_json(evidence_path)
        manifest = load_json(manifest_path)
        if not spec.get("chart_type"):
            raise ValueError("specification is not a source-data chart")
        if manifest.get("spec_sha256") != sha256(spec_path):
            errors.append("chart manifest is stale for the specification")
        if manifest.get("output_sha256") != sha256(svg_path):
            errors.append("chart manifest is stale for the SVG")
        mappings = indexed(evidence.get("data_mappings"), "element_id", "data mappings", errors)
        sources = indexed(evidence.get("sources"), "source_id", "sources", errors)
        mapping_id, mapping = select_for_report(spec, mappings, errors)
        if mapping is not None:
            panel = {"id": mapping_id, "data_element_id": mapping_id}
            audit_chart(panel, spec, manifest, mappings, sources, evidence_path.parent, errors, svg_path=svg_path)
        report = {
            "status": "passed" if not errors else "failed",
            "audit_type": "chart",
            "errors": errors,
            "warnings": warnings,
            "specification": str(spec_path), "spec_sha256": sha256(spec_path),
            "evidence": str(evidence_path), "evidence_sha256": sha256(evidence_path),
            "editable_source": str(svg_path), "svg_sha256": sha256(svg_path),
            "manifest": str(manifest_path), "manifest_sha256": sha256(manifest_path),
            "details": {"data_element_id": mapping_id, "row_count": manifest.get("row_count")},
            "scope": "Checks chart fields, units, transforms, row counts, source/data hashes, visual channels, legend labels, and SVG bindings; scientific meaning and final-size readability require separate review."
        }
    except Exception as exc:
        report = {"status": "failed", "audit_type": "chart",
                  "errors": [f"chart audit could not read inputs: {exc}"], "warnings": warnings}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "errors": len(report["errors"]),
                      "warnings": len(report["warnings"]), "report": str(output)}))
    return 0 if report["status"] == "passed" else 1


def select_for_report(spec, mappings, errors):
    requested = spec.get("data_element_id")
    if requested:
        mapping = mappings.get(requested)
        if mapping is None:
            errors.append(f"chart data_element_id {requested} is absent from evidence")
        return requested, mapping
    if len(mappings) == 1:
        return next(iter(mappings.items()))
    expected = {("color" if key == "color_field" else "size" if key == "size_field" else key): spec.get(key)
                for key in ("x", "y", "category", "color_field", "size_field") if spec.get(key)}
    matches = [(key, value) for key, value in mappings.items() if value.get("fields") == expected]
    if len(matches) == 1:
        return matches[0]
    errors.append("standalone chart requires one unambiguous evidence data_mapping")
    return None, None


if __name__ == "__main__":
    sys.exit(main())
