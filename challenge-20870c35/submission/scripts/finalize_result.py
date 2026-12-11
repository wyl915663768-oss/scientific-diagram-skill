#!/usr/bin/env python3
"""Finalize result.json only after synchronized artifacts and honest reviews."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
from typing import Any

from init_result import contract_fields


class CLIError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise CLIError(message)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_write(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def nullable(schema: Any) -> bool:
    if not isinstance(schema, dict):
        return False
    kind = schema.get("type")
    if kind == "null" or isinstance(kind, list) and "null" in kind:
        return True
    return any(nullable(schema.get(key)) for key in ("anyOf", "oneOf")) or any(
        nullable(item) for key in ("anyOf", "oneOf") for item in schema.get(key, []) if isinstance(item, dict)
    )


def allowed_status(case: dict[str, Any], internal: str) -> str:
    _, schemas = contract_fields(case)
    schema = schemas.get("status", {})
    allowed = schema.get("enum", []) if isinstance(schema, dict) else []
    if not isinstance(allowed, list) or not allowed:
        return internal
    candidates = {
        "complete": ["complete", "completed", "success", "done"],
        "partial": ["partial", "incomplete", "failed", "failure", "error"],
        "blocked": ["blocked", "failed", "failure", "error", "partial"],
    }[internal]
    return next((item for item in candidates if item in allowed), internal)


def main() -> int:
    parser = Parser(description=__doc__)
    for name in ("case", "plan", "result", "plan-audit", "evidence-map", "qa-brief", "template-inventory",
                 "build-report", "render-report", "deck-audit", "scientific-review", "visual-review"):
        parser.add_argument(f"--{name}", required=True)
    try:
        args = parser.parse_args()
        paths = {name: Path(getattr(args, name.replace("-", "_"))).expanduser().resolve(strict=False)
                 for name in ("case", "plan", "result", "plan_audit", "evidence_map", "qa_brief", "template_inventory",
                              "build_report", "render_report", "deck_audit", "scientific_review", "visual_review")}
        with paths["case"].open("r", encoding="utf-8") as stream:
            case = json.load(stream)
        with paths["result"].open("r", encoding="utf-8") as stream:
            result = json.load(stream)
        if not isinstance(result, dict) or not isinstance(case, dict):
            raise ValueError("case and existing result must be JSON objects")

        documents: dict[str, Any] = {}
        load_errors: list[dict[str, str]] = []
        for name in ("plan", "plan_audit", "evidence_map", "qa_brief", "template_inventory", "build_report",
                     "render_report", "deck_audit", "scientific_review", "visual_review"):
            try:
                with paths[name].open("r", encoding="utf-8") as stream:
                    documents[name] = json.load(stream)
                if not isinstance(documents[name], dict):
                    raise ValueError("JSON root must be an object")
            except (OSError, ValueError, json.JSONDecodeError, UnicodeError) as exc:
                documents[name] = {}
                load_errors.append({"check": name, "message": str(exc)})

        plan = documents["plan"]
        plan_audit = documents["plan_audit"]
        evidence_map = documents["evidence_map"]
        qa_brief = documents["qa_brief"]
        build = documents["build_report"]
        render = documents["render_report"]
        deck_audit = documents["deck_audit"]
        scientific = documents["scientific_review"]
        visual = documents["visual_review"]
        failures = list(load_errors)

        def require(condition: bool, check: str, message: str) -> None:
            if not condition:
                failures.append({"check": check, "message": message})

        case_id = case.get("case_id", case.get("id"))
        require(bool(case_id), "case", "case_id or id is missing")
        require(result.get("case_id") == case_id, "case", "result case_id differs from input case")
        require(plan.get("case_id") == case_id, "case", "plan case_id differs from input case")
        plan_hash = sha256_file(paths["plan"]) if paths["plan"].is_file() else None
        require(plan_audit.get("status") == "pass", "plan", "plan audit did not pass")
        require(evidence_map.get("plan_sha256") == plan_hash, "plan", "evidence map is stale or plan hash is missing")
        require(qa_brief.get("plan_sha256") == plan_hash, "plan", "Q&A brief is stale or plan hash is missing")

        require(build.get("status") == "complete", "build", "PPTX build did not complete")
        output = build.get("output", {}) if isinstance(build.get("output"), dict) else {}
        deck_path = Path(output.get("path", paths["result"].parent / "presentation.pptx")).expanduser().resolve(strict=False)
        deck_hash = output.get("sha256")
        require(deck_path.is_file(), "build", "editable PPTX is missing")
        if deck_path.is_file():
            actual_deck_hash = sha256_file(deck_path)
            require(deck_hash == actual_deck_hash, "build", "build-report deck hash differs from actual PPTX")
            deck_hash = actual_deck_hash
        require(render.get("status") == "complete", "render", "real PDF/PNG rendering did not complete")
        require(render.get("deck_sha256") == deck_hash, "render", "render was not produced from the current deck")
        require(deck_audit.get("status") in {"pass", "warn"}, "structural", "structural audit has failed checks or is unavailable")
        require(deck_audit.get("deck_sha256") == deck_hash, "structural", "structural audit does not match the current deck")
        if isinstance(deck_audit.get("summary"), dict):
            require(deck_audit["summary"].get("fail") == 0, "structural", "structural audit reports failed checks")

        pdf = render.get("pdf", {}) if isinstance(render.get("pdf"), dict) else {}
        pdf_path = Path(pdf.get("path", paths["result"].parent / "rendered" / "presentation.pdf")).expanduser().resolve(strict=False)
        require(pdf_path.is_file(), "render", "rendered PDF is missing")
        require(bool(render.get("pngs")) and all(item.get("valid") and Path(item.get("path", "")).is_file()
                for item in render.get("pngs", []) if isinstance(item, dict)), "render", "valid PNG previews are missing")

        slides = plan.get("slides", []) if isinstance(plan.get("slides"), list) else []
        slide_ids = [slide.get("id") for slide in slides if isinstance(slide, dict)]
        require(len(slide_ids) == len(set(slide_ids)) and all(slide_ids), "plan", "slide IDs are missing or duplicated")
        build_slides = build.get("slides", []) if isinstance(build.get("slides"), list) else []
        build_by_id = {item.get("id"): item for item in build_slides if isinstance(item, dict)}
        require(len(build_by_id) == len(slide_ids) and all(item.get("notes_present") for item in build_by_id.values()),
                "notes", "editable speaker notes are missing or slide records do not match")

        def review_common(review: dict[str, Any], name: str) -> dict[str, dict[str, Any]]:
            require(review.get("status") == "pass", name, f"{name} review did not pass")
            require(review.get("case_id") == case_id, name, f"{name} review case_id differs")
            require(review.get("deck_sha256") == deck_hash, name, f"{name} review is stale or deck hash differs")
            records = review.get("slides", []) if isinstance(review.get("slides"), list) else []
            by_id = {item.get("id"): item for item in records if isinstance(item, dict)}
            require(len(records) == len(slide_ids) and set(by_id) == set(slide_ids), name,
                    f"{name} review must cover every planned slide exactly once")
            require(not review.get("issues"), name, f"{name} review has unresolved global issues")
            return by_id

        scientific_by_id = review_common(scientific, "scientific")
        visual_by_id = review_common(visual, "visual")
        scientific_flags = ("claim_supported", "locators_checked", "figures_tables_checked", "notes_aligned", "strength_appropriate")
        visual_flags = ("legible", "no_clipping_or_overflow", "template_conformance", "figure_labels_intact")
        for slide_id in slide_ids:
            sreview = scientific_by_id.get(slide_id, {})
            vreview = visual_by_id.get(slide_id, {})
            require(sreview.get("status") == "pass" and all(sreview.get(key) is True for key in scientific_flags)
                    and not sreview.get("issues"), "scientific", f"scientific review failed or is incomplete for {slide_id}")
            require(vreview.get("status") == "pass" and all(vreview.get(key) is True for key in visual_flags)
                    and not vreview.get("issues"), "visual", f"visual review failed or is incomplete for {slide_id}")
        require(scientific.get("qa_checked") is True and scientific.get("selection_and_exclusions_checked") is True,
                "scientific", "Q&A and selection/exclusion review are incomplete")
        require(visual.get("full_sequence_and_timing_checked") is True, "visual", "full sequence/timing review is incomplete")
        require(visual.get("render_pdf_sha256") == pdf.get("sha256"), "visual", "visual review does not match the current rendered PDF")
        for index, slide_id in enumerate(slide_ids):
            if index < len(render.get("pngs", [])):
                expected_png = render["pngs"][index].get("path")
                require(visual_by_id.get(slide_id, {}).get("rendered_png") == expected_png,
                        "visual", f"visual review PNG path differs for {slide_id}")

        fields, schemas = contract_fields(case)
        missing_fields = []
        for field in fields:
            if field not in result or result[field] is None and not nullable(schemas.get(field)):
                missing_fields.append(field)
        require(not missing_fields, "output_contract", f"original fields missing or null: {missing_fields}")

        internal_status = "complete" if not failures else "partial" if deck_path.is_file() else "blocked"
        result["status"] = allowed_status(case, internal_status)
        result["internal_status"] = internal_status
        result["summary"] = ("All narrative, source, structure, export, and visual checks passed."
                             if internal_status == "complete" else
                             f"Finalization retained honest {internal_status} artifacts with {len(failures)} unresolved check(s).")
        result["artifacts"] = {
            "editable_pptx": str(deck_path),
            "pdf": str(pdf_path) if pdf_path.is_file() else None,
            "png_previews": [item.get("path") for item in render.get("pngs", []) if isinstance(item, dict)],
            "deck_plan": str(paths["plan"]),
            "evidence_map": str(paths["evidence_map"]),
            "qa_brief": str(paths["qa_brief"]),
            "template_inventory": str(paths["template_inventory"]),
            "plan_audit": str(paths["plan_audit"]),
            "build_report": str(paths["build_report"]),
            "render_report": str(paths["render_report"]),
            "deck_audit": str(paths["deck_audit"]),
            "scientific_review": str(paths["scientific_review"]),
            "visual_review": str(paths["visual_review"]),
        }
        result["presentation"] = plan.get("presentation", {})
        result["sources"] = build.get("sources", plan.get("sources", []))
        result["evidence"] = [dict(entry, slide_id=slide.get("id")) for slide in slides if isinstance(slide, dict)
                              for entry in slide.get("evidence", []) if isinstance(entry, dict)]
        result["slides"] = [{
            "id": slide.get("id"), "role": slide.get("role"), "title": slide.get("title"),
            "claim": slide.get("claim"), "claim_type": slide.get("claim_type"),
            "evidence_strength": slide.get("evidence_strength"), "strength_basis": slide.get("strength_basis"),
            "time_seconds": slide.get("time_seconds"), "evidence": slide.get("evidence", []),
            "layout": build_by_id.get(slide.get("id"), {}).get("layout"),
            "notes_present": build_by_id.get(slide.get("id"), {}).get("notes_present", False),
            "rendered_png": visual_by_id.get(slide.get("id"), {}).get("rendered_png"),
            "scientific_review": scientific_by_id.get(slide.get("id"), {}).get("status", "missing"),
            "visual_review": visual_by_id.get(slide.get("id"), {}).get("status", "missing"),
            "uncertainty": slide.get("uncertainty"),
        } for slide in slides if isinstance(slide, dict)]
        result["template"] = {"status": "complete" if build.get("status") == "complete" else "partial",
                              "inventory": str(paths["template_inventory"]), "input": build.get("input")}
        result["speaker_notes"] = {"status": "complete" if len(build_by_id) == len(slide_ids) and
                                   all(item.get("notes_present") for item in build_by_id.values()) else "partial",
                                   "slide_count": len(build_by_id)}
        result["qa"] = {"status": "complete" if plan_audit.get("status") == "pass" else "partial",
                        "path": str(paths["qa_brief"]), "question_count": len(qa_brief.get("questions", []))}
        result["render"] = {"status": render.get("status", "failed"), "deck_sha256": deck_hash,
                            "pdf_sha256": pdf.get("sha256"), "pdf_page_count": render.get("pdf_page_count"),
                            "png_count": render.get("png_count"), "warnings": render.get("warnings", []),
                            "errors": render.get("errors", [])}
        result["checks"] = {
            "plan": {"status": plan_audit.get("status", "failed"), "path": str(paths["plan_audit"])},
            "build": {"status": build.get("status", "failed"), "path": str(paths["build_report"])},
            "structural": {"status": deck_audit.get("status", "fail"), "path": str(paths["deck_audit"])},
            "render": {"status": render.get("status", "failed"), "path": str(paths["render_report"])},
            "scientific": {"status": scientific.get("status", "fail"), "path": str(paths["scientific_review"])},
            "visual": {"status": visual.get("status", "fail"), "path": str(paths["visual_review"])},
            "output_contract": {"status": "pass" if not missing_fields else "fail", "fields": fields,
                                "missing_or_null": missing_fields},
            "finalization": {"status": "pass" if not failures else "fail", "failures": failures},
        }
        result["reviews"] = {"scientific": scientific, "visual": visual}
        uncertainties = result.get("uncertainty", []) if isinstance(result.get("uncertainty"), list) else []
        for slide in slides:
            value = slide.get("uncertainty") if isinstance(slide, dict) else None
            if isinstance(value, str) and value.strip():
                uncertainties.append(f"{slide.get('id')}: {value.strip()}")
        for failure in failures:
            uncertainties.append(f"{failure['check']}: {failure['message']}")
        result["uncertainty"] = list(dict.fromkeys(str(item) for item in uncertainties if str(item).strip()))
        changes = result.get("change_records", []) if isinstance(result.get("change_records"), list) else []
        changes.append({"timestamp": utc_now(), "action": "finalized_result", "internal_status": internal_status,
                        "deck_sha256": deck_hash, "plan_sha256": plan_hash, "unresolved_checks": failures})
        result["change_records"] = changes
        atomic_write(paths["result"], result)
        print(json.dumps({"status": result["status"], "internal_status": internal_status, "result": str(paths["result"]),
                          "failures": failures}, ensure_ascii=False), file=sys.stdout if internal_status == "complete" else sys.stderr)
        return 0 if internal_status == "complete" else 1
    except (CLIError, OSError, ValueError, json.JSONDecodeError, UnicodeError) as exc:
        print(json.dumps({"status": "failed", "errors": [{"check": "runtime", "message": str(exc)}]}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
