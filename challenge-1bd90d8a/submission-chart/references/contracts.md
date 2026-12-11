# Runtime contract, result fields, and failure handling

## Official paths and resource limits

The official evaluator installs this Skill at `/skills/weekly-skill`, supplies `/input/case.json`, `/input/task.md`, and the actual source materials, and expects final artifacts under `/app/output`. Use `/app/work` for intermediate evidence and specifications. Do not package official answers, hidden tests, whiteboards, or pre-generated formal case outputs in the Skill.

Skill resources are UTF-8 text only, with no symlinks. Keep the submission within the stated limits: at most 50 files, 500 KB per file, and 2 MB total. Runtime images, PDFs, and other binary artifacts belong in the output directory and are not Skill resources.

## Capability discovery

Run only read-only checks and use what is actually present:

```bash
python3 --version
command -v inkscape || true
command -v rsvg-convert || true
command -v pdftotext || true
command -v pdftoppm || true
command -v pdfinfo || true
command -v pdffonts || true
command -v fc-list || true
python3 -c 'import importlib.util; print({m: importlib.util.find_spec(m) is not None for m in ["cairosvg", "matplotlib", "PIL"]})'
```

Core SVG creation/editing and auditing use the Python standard library. PNG/PDF export requires one supported renderer: CairoSVG, Inkscape, or `rsvg-convert`. Chart generation additionally requires existing Matplotlib and NumPy. No network installation is part of normal execution. Record actual runtime versions in reports; do not hardcode a version claim.

For fonts, inspect the installed family with the platform font discovery tool. If the requested family is absent, choose a readable installed fallback and record both requested and actual families. Use `pdffonts` when available to inspect the produced PDF; absence of `pdffonts` means font embedding is `not_checked`, not passed.

## Initialize and update `result.json`

The initializer supports common `output_contract` representations: JSON Schema `properties`/`required`, a `fields` list or mapping, a list of field names or objects with `name`, and a plain field mapping. Always inspect unrecognized contracts manually. The initializer creates missing contract fields with null/empty values as placeholders; those placeholders are not evidence of completion.

Common result shape (merge with, never replace, the original contract):

```json
{
  "case_id": "exact input case ID",
  "status": "complete | partial | blocked | failed | in_progress",
  "summary": "concise statement of what was actually produced",
  "artifacts": {
    "editable_source": "figure.svg",
    "preview_png": "figure.png",
    "preview_pdf": "figure.pdf",
    "specification": "figure.spec.json",
    "manifests": ["build-manifest.json", "export-report.json"],
    "audit": "delivery-audit.json"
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
      "verification": "subject/object and inhibition marker compared with source"
    }
  ],
  "data_mappings": [],
  "change_records": [
    {
      "element_id": "label-E1",
      "before": "original text",
      "after": "corrected text",
      "reason": "source spelling",
      "source_ids": ["S1"],
      "human_confirmation": "not_requested"
    }
  ],
  "checks": {
    "scientific": {"status": "passed", "method": "element-level source comparison"},
    "visual": {"status": "passed", "preview": "figure.png"},
    "structural": {"status": "passed", "report": "delivery-audit.json"},
    "font": {"status": "not_checked", "detail": "pdffonts unavailable"}
  },
  "uncertainty": []
}
```

Use null for fields that do not apply only when the contract permits. Keep successful and failed checks; do not erase an earlier export failure, but record whether a later retry resolved it.

## Uncertainty objects

Each limitation should be actionable:

```json
{
  "kind": "missing_material | ambiguous_source | capability_failure | visual_check | scientific_conflict | other",
  "element_ids": ["R2"],
  "detail": "what is missing, ambiguous, or failed",
  "impact": "which required output or claim is limited",
  "resolution": "what source, decision, tool, or confirmation would resolve it"
}
```

- **Missing material:** identify the requested file/page/column and mark affected elements missing. Do not replace it with domain memory.
- **Ambiguous source:** quote or precisely locate the competing interpretations and explain the chosen partial treatment. Request human confirmation when it changes scientific meaning.
- **Capability failure:** include the failed operation and actual error. Keep other usable artifacts and mark partial where appropriate.
- **Visual check unavailable:** distinguish structural/export success from uninspected readability and overlap.
- **Scientific conflict:** retain both source positions; do not average or silently prioritize them.

## Completion gate

A result can be `complete` only if:

1. the case ID and all original output-contract fields are present;
2. the requested editable source is genuine and opens as the claimed format;
3. all required preview/export formats exist and were read back;
4. all required entities, relations, values, units, groupings, legends, and labels are present and checked against evidence;
5. the latest rendered output received a visual check, or the contract explicitly excuses it;
6. source, change, mapping, and check records match the final artifact hashes;
7. no unresolved limitation materially affects a required result.

Otherwise choose `partial`, `blocked`, or `failed` and explain why. Partial artifacts should be saved early and improved within the available budget.

## GitHub metadata

A public repository link is an optional scoring addition, not a runtime input. When the author supplies a real public URL, put it on the first line of `GITHUB_URL.txt` at the submission root; optionally put a relative deliverable path on line two. Do not invent a repository or claim anonymous accessibility without checking it in a logged-out browser.
