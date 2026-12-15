#!/usr/bin/env python3
"""Validate complete, deck-anchored scientific, visual, and speaker-note review records.

The checklist records source and render inspection performed by the Agent. This
script validates its completeness and consistency; it does not independently
certify scientific truth or aesthetic quality.
"""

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

from PIL import Image
from pptx import Presentation


GROUP_FLAGS = {
    "scientific": [
        "source_locators_checked", "values_units_checked", "figure_identity_checked",
        "attribution_checked", "claim_strength_checked", "limitations_checked",
    ],
    "visual": [
        "whole_slide_viewed", "overflow_clipping_checked", "legibility_contrast_checked",
        "figure_labels_checked", "template_consistency_checked",
    ],
    "speaker_notes": ["transition_checked", "not_duplicate_checked"],
}
STATUSES = {"pass", "warn", "fail", "pending"}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def group_status(groups: list[str]) -> str:
    if any(status in {"fail", "pending"} for status in groups):
        return "fail"
    return "warn" if "warn" in groups else "pass"


def execute(args: argparse.Namespace, report: dict[str, Any]) -> None:
    deck_path = Path(args.deck).expanduser().resolve(strict=True)
    plan_path = Path(args.plan).expanduser().resolve(strict=True)
    render_path = Path(args.render_report).expanduser().resolve(strict=True)
    reviews_path = Path(args.reviews).expanduser().resolve(strict=True)
    plan = load_json(plan_path)
    render = load_json(render_path)
    supplied = load_json(reviews_path)
    if not isinstance(plan, dict) or not isinstance(render, dict) or not isinstance(supplied, dict):
        raise ValueError("plan, render report, and reviews must be JSON objects")
    deck_hash = sha256_file(deck_path)
    presentation = Presentation(deck_path)
    slides = plan.get("slides")
    if not isinstance(slides, list) or len(slides) != len(presentation.slides):
        raise ValueError("plan slide count does not match the actual deck")
    if render.get("status") != "complete" or render.get("deck_sha256", "").lower() != deck_hash.lower():
        raise ValueError("render report is incomplete or does not match the actual deck hash")
    if supplied.get("schema_version") != "1.0" or supplied.get("deck_sha256", "").lower() != deck_hash.lower():
        raise ValueError("review schema/version or deck_sha256 does not match the actual deck")
    if supplied.get("case_id") != plan.get("case_id"):
        raise ValueError("review case_id differs from the plan")
    review_entries = supplied.get("reviews")
    if not isinstance(review_entries, list):
        raise ValueError("reviews must be an array")
    by_id: dict[str, dict[str, Any]] = {}
    for entry in review_entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("slide_id"), str) or entry["slide_id"] in by_id:
            raise ValueError("each review requires a unique slide_id")
        by_id[entry["slide_id"]] = entry
    expected_ids = [slide.get("id") for slide in slides if isinstance(slide, dict)]
    if set(by_id) != set(expected_ids) or len(by_id) != len(slides):
        raise ValueError("reviews must cover every planned slide exactly once")
    pngs = render.get("pngs")
    if not isinstance(pngs, list) or len(pngs) != len(slides):
        raise ValueError("render report must contain one PNG record per slide")
    pngs = sorted(pngs, key=lambda item: item["page_number"])

    report.update({"case_id": plan.get("case_id"), "deck_path": str(deck_path), "deck_sha256": deck_hash,
                   "reviews_path": str(reviews_path), "render_report_path": str(render_path)})
    for position, (slide, png_record) in enumerate(zip(slides, pngs, strict=True), 1):
        slide_id = slide["id"]
        entry = by_id[slide_id]
        issues: list[str] = []
        statuses: list[str] = []
        group_records: dict[str, Any] = {}
        for group, flags in GROUP_FLAGS.items():
            value = entry.get(group)
            if not isinstance(value, dict):
                issues.append(f"{group} review is missing")
                statuses.append("fail")
                group_records[group] = {
                    "status": "fail", "checks": {flag: False for flag in flags}, "notes": "Review group missing",
                }
                continue
            status = value.get("status")
            if status not in STATUSES:
                issues.append(f"{group}.status is invalid")
                status = "fail"
            flag_records = {flag: value.get(flag) is True for flag in flags}
            if status == "pass" and not all(flag_records.values()):
                issues.append(f"{group} is marked pass but one or more required checks are not true")
                status = "fail"
            if status in {"warn", "fail"} and not str(value.get("notes", "")).strip():
                issues.append(f"{group} warn/fail requires a specific note")
                status = "fail"
            statuses.append(status)
            group_records[group] = {
                "status": status, "checks": flag_records, "notes": value.get("notes", ""),
            }
        png_path = Path(png_record.get("path", "")).expanduser().resolve(strict=False)
        if not png_path.is_file():
            issues.append("rendered slide PNG is missing")
            png_hash = None
        else:
            with Image.open(png_path) as image:
                image.verify()
            png_hash = sha256_file(png_path)
        if not slide.get("speaker_notes", "").strip():
            issues.append("plan has no substantive speaker notes")
        slide_status = group_status(statuses)
        if issues:
            slide_status = "fail"
        report["slide_reviews"].append({
            "position": position, "slide_id": slide_id, "status": slide_status,
            "png": str(png_path), "png_sha256": png_hash,
            **group_records, "changes": entry.get("changes", []),
            "uncertainty": entry.get("uncertainty", ""), "issues": issues,
        })
        report["checks"].append({
            "id": f"slide.{position}.review",
            "status": slide_status,
            "message": "Review record is complete." if not issues and slide_status == "pass" else "Review has warnings or unresolved checks.",
            "issues": issues,
        })
    for group in GROUP_FLAGS:
        report["review_dimensions"][group] = {"status": group_status([item[group]["status"] for item in report["slide_reviews"]])}
    report["status"] = group_status([item["status"] for item in report["slide_reviews"]])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deck", required=True)
    parser.add_argument("--plan", required=True)
    parser.add_argument("--render-report", required=True)
    parser.add_argument("--reviews", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    out = Path(args.out).expanduser().resolve(strict=False)
    protected = [Path(value).expanduser().resolve(strict=False) for value in (args.deck, args.plan, args.render_report, args.reviews)]
    report: dict[str, Any] = {
        "schema_version": "1.0", "status": "fail", "started_at": datetime.now(timezone.utc).isoformat(),
        "case_id": None, "deck_sha256": None, "slide_reviews": [], "review_dimensions": {}, "checks": [], "errors": [],
        "scope": "Validates deck-anchored review records, not scientific correctness or visual quality by itself.",
    }
    try:
        if out in protected:
            raise ValueError("review output must not overwrite an input")
        execute(args, report)
    except Exception as exc:
        report["errors"].append({"code": "review_failed", "message": str(exc), "type": type(exc).__name__})
        report["status"] = "fail"
    report["finished_at"] = datetime.now(timezone.utc).isoformat()
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_name = tempfile.mkstemp(prefix=f".{out.stem}.", suffix=".json", dir=out.parent)
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
        os.replace(temporary_name, out)
    except OSError as exc:
        print(json.dumps({"status": "fail", "errors": [{"code": "report_write_failed", "message": str(exc)}]}), file=sys.stderr)
        return 1
    finally:
        if 'temporary_name' in locals() and os.path.exists(temporary_name):
            os.unlink(temporary_name)
    summary = {"status": report["status"], "review_report": str(out), "dimensions": report["review_dimensions"],
               "errors": report["errors"], "failed_slides": [item["slide_id"] for item in report["slide_reviews"] if item["status"] == "fail"]}
    print(json.dumps(summary, ensure_ascii=False), file=sys.stdout if report["status"] != "fail" else sys.stderr)
    return 1 if report["status"] == "fail" else 0


if __name__ == "__main__":
    raise SystemExit(main())
