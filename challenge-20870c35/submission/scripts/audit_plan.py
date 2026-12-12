#!/usr/bin/env python3
"""Audit narrative, timing, evidence, visuals, and Q&A in a schema-1.2 plan."""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sys
import tempfile
from typing import Any


CLAIM_TYPES = {"reported_finding", "computed_result", "interpretation", "context", "limitation"}
STRENGTHS = {"direct", "derived", "interpretive", "contextual", "unsupported"}
CONCERNS = {"method", "data", "control", "mechanism", "limitation", "scope", "other"}


class CLIError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise CLIError(message)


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


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def normalized(value: Any) -> str:
    return re.sub(r"\s+", " ", value.strip()).casefold() if isinstance(value, str) else ""


class PlanAudit:
    def __init__(self, plan_path: Path) -> None:
        self.plan_path = plan_path
        self.errors: list[dict[str, str]] = []
        self.warnings: list[dict[str, str]] = []

    def issue(self, check: str, path: str, message: str) -> None:
        self.errors.append({"check": check, "path": path, "message": message})

    def warn(self, check: str, path: str, message: str) -> None:
        self.warnings.append({"check": check, "path": path, "message": message})

    def text(self, obj: dict[str, Any], key: str, path: str, check: str = "schema", *, empty: bool = False) -> str:
        value = obj.get(key)
        if not isinstance(value, str) or (not empty and not value.strip()):
            self.issue(check, f"{path}.{key}", "must be a string" + ("" if empty else " with content"))
            return ""
        return value

    def string_array(self, obj: dict[str, Any], key: str, path: str, check: str = "schema", *, nonempty: bool = True) -> list[str]:
        value = obj.get(key)
        if not isinstance(value, list) or (nonempty and not value):
            self.issue(check, f"{path}.{key}", "must be " + ("a nonempty" if nonempty else "an") + " array")
            return []
        result = []
        for index, item in enumerate(value):
            if not isinstance(item, str) or not item.strip():
                self.issue(check, f"{path}.{key}[{index}]", "must be a nonempty string")
            else:
                result.append(item)
        return result

    def evidence_indices(self, obj: dict[str, Any], key: str, path: str, evidence_count: int) -> None:
        indices = obj.get(key)
        if not isinstance(indices, list) or not indices:
            self.issue("evidence", f"{path}.{key}", "must be a nonempty array of zero-based evidence indices")
            return
        for index in indices:
            if not is_int(index) or index < 0 or index >= evidence_count:
                self.issue("evidence", f"{path}.{key}", f"invalid evidence index: {index}")

    def run(self, plan: Any) -> tuple[dict[str, Any], dict[str, Any] | None, dict[str, Any] | None]:
        if not isinstance(plan, dict):
            self.issue("schema", "$", "plan root must be an object")
            return self.report(None), None, None
        case_id = self.text(plan, "case_id", "$")
        if plan.get("schema_version") != "1.2":
            self.issue("schema", "schema_version", "must be exactly '1.2'")
        if plan.get("mode") not in {"create", "adapt"}:
            self.issue("schema", "mode", "must be create or adapt")
        deck_key = "template" if plan.get("mode") == "create" else "source_deck"
        deck_value = self.text(plan, deck_key, "$")
        deck_path = self.resolve(deck_value) if deck_value else None
        if deck_path is not None and not deck_path.is_file():
            self.issue("sources", deck_key, f"input deck is not a regular file: {deck_path}")

        source_ids = self.validate_sources(plan)
        presentation = self.validate_presentation(plan)
        self.validate_research_thread(plan, source_ids)
        slides = self.validate_slides(plan, source_ids)
        self.validate_counts_and_time(presentation, slides)
        self.validate_qa(plan, slides, source_ids)
        report = self.report(case_id)
        if self.errors:
            return report, None, None
        plan_hash = sha256_file(self.plan_path)
        evidence_map = {
            "schema_version": "1.0",
            "case_id": case_id,
            "plan_path": str(self.plan_path),
            "plan_sha256": plan_hash,
            "presentation": presentation,
            "research_thread": plan["research_thread"],
            "slides": [{
                key: slide.get(key)
                for key in (
                    "id", "role", "title", "title_evidence_indices", "purpose", "claim", "claim_type",
                    "evidence_strength", "strength_basis", "audience_relevance", "time_seconds",
                    "transition", "uncertainty", "evidence", "blocks", "textboxes", "images"
                )
                if key in slide
            } for slide in slides],
            "scope": "Plan-derived provenance map; scientific correctness requires source review.",
        }
        qa_brief = {
            "schema_version": "1.0",
            "case_id": case_id,
            "plan_path": str(self.plan_path),
            "plan_sha256": plan_hash,
            "language": presentation.get("language"),
            "questions": plan["qa_plan"],
            "scope": "Plan-derived Q&A brief; answer support requires scientific review.",
        }
        return report, evidence_map, qa_brief

    def resolve(self, value: str) -> Path:
        path = Path(value).expanduser()
        if not path.is_absolute():
            path = self.plan_path.parent / path
        return path.resolve(strict=False)

    def validate_sources(self, plan: dict[str, Any]) -> set[str]:
        sources = plan.get("sources")
        if not isinstance(sources, list) or not sources:
            self.issue("sources", "sources", "must be a nonempty array")
            return set()
        ids: set[str] = set()
        for index, source in enumerate(sources):
            path = f"sources[{index}]"
            if not isinstance(source, dict):
                self.issue("sources", path, "must be an object")
                continue
            source_id = self.text(source, "id", path, "sources")
            if source_id in ids:
                self.issue("sources", f"{path}.id", "duplicate source ID")
            ids.add(source_id)
            raw_path = self.text(source, "path", path, "sources")
            if raw_path:
                resolved = self.resolve(raw_path)
                if not resolved.is_file():
                    self.issue("sources", f"{path}.path", f"source is not a regular file: {resolved}")
            if "sha256" in source:
                digest = source["sha256"]
                if not isinstance(digest, str) or not re.fullmatch(r"[0-9A-Fa-f]{64}", digest):
                    self.issue("sources", f"{path}.sha256", "must contain 64 hexadecimal characters")
        return ids

    def validate_presentation(self, plan: dict[str, Any]) -> dict[str, Any]:
        value = plan.get("presentation")
        if not isinstance(value, dict):
            self.issue("audience_goal", "presentation", "must be an object")
            return {}
        for key in ("goal", "success_criterion", "audience", "audience_prior_knowledge", "language", "narrative_rationale"):
            self.text(value, key, "presentation", "audience_goal")
        self.string_array(value, "audience_priorities", "presentation", "audience_goal")
        for key in ("duration_minutes", "reserved_qa_minutes"):
            number = value.get(key)
            if not is_number(number) or number < 0 or (key == "duration_minutes" and number <= 0):
                self.issue("time_count", f"presentation.{key}", "must be a finite number with a valid positive/nonnegative value")
        if not isinstance(value.get("duration_includes_qa"), bool):
            self.issue("time_count", "presentation.duration_includes_qa", "must be boolean")
        for key in ("main_slide_count", "total_slide_count"):
            number = value.get(key)
            if not is_int(number) or number <= 0:
                self.issue("time_count", f"presentation.{key}", "must be a positive integer")
        if is_int(value.get("main_slide_count")) and is_int(value.get("total_slide_count")) and value["total_slide_count"] < value["main_slide_count"]:
            self.issue("time_count", "presentation.total_slide_count", "must be >= main_slide_count")
        duration = value.get("duration_minutes")
        reserve = value.get("reserved_qa_minutes")
        if is_number(duration) and is_number(reserve):
            if value.get("duration_includes_qa") is False and reserve != 0:
                self.issue("time_count", "presentation.reserved_qa_minutes", "must be zero when duration excludes Q&A")
            if value.get("duration_includes_qa") is True and reserve >= duration:
                self.issue("time_count", "presentation.reserved_qa_minutes", "must be smaller than total duration")
        return value

    def validate_research_thread(self, plan: dict[str, Any], source_ids: set[str]) -> None:
        thread = plan.get("research_thread")
        if not isinstance(thread, dict):
            self.issue("research_thread", "research_thread", "must be an object")
            return
        for key in ("question", "methods", "selection_rationale"):
            self.text(thread, key, "research_thread", "research_thread")
        for key in ("principal_results", "limitations"):
            self.string_array(thread, key, "research_thread", "research_thread")
        self.string_array(thread, "conflicting_findings", "research_thread", "research_thread", nonempty=False)
        exclusions = thread.get("exclusions")
        if not isinstance(exclusions, list):
            self.issue("research_thread", "research_thread.exclusions", "must be an array")
            return
        for index, item in enumerate(exclusions):
            path = f"research_thread.exclusions[{index}]"
            if not isinstance(item, dict):
                self.issue("research_thread", path, "must be an object")
                continue
            for key in ("topic", "reason", "source_id", "locator"):
                self.text(item, key, path, "research_thread")
            if item.get("source_id") not in source_ids:
                self.issue("research_thread", f"{path}.source_id", "unknown source ID")

    def validate_slides(self, plan: dict[str, Any], source_ids: set[str]) -> list[dict[str, Any]]:
        slides = plan.get("slides")
        if not isinstance(slides, list) or not slides:
            self.issue("slides", "slides", "must be a nonempty array")
            return []
        ids: set[str] = set()
        valid: list[dict[str, Any]] = []
        for index, slide in enumerate(slides):
            path = f"slides[{index}]"
            if not isinstance(slide, dict):
                self.issue("slides", path, "must be an object")
                continue
            valid.append(slide)
            slide_id = self.text(slide, "id", path, "slides")
            if slide_id in ids:
                self.issue("slides", f"{path}.id", "duplicate slide ID")
            ids.add(slide_id)
            if slide.get("role") not in {"main", "backup"}:
                self.issue("time_count", f"{path}.role", "must be main or backup")
            for key in ("title", "purpose", "claim", "strength_basis", "audience_relevance", "speaker_notes", "transition"):
                self.text(slide, key, path, "slides")
            if slide.get("claim_type") not in CLAIM_TYPES:
                self.issue("evidence", f"{path}.claim_type", "invalid claim type")
            if slide.get("evidence_strength") not in STRENGTHS:
                self.issue("evidence", f"{path}.evidence_strength", "invalid evidence strength")
            if slide.get("evidence_strength") == "unsupported" and normalized(slide.get("claim")):
                self.issue("evidence", f"{path}.claim", "unsupported cannot remain as an affirmative slide claim")
            seconds = slide.get("time_seconds")
            if not is_number(seconds) or seconds < 0:
                self.issue("time_count", f"{path}.time_seconds", "must be a finite nonnegative number")
            elif slide.get("role") == "main" and seconds <= 0:
                self.issue("time_count", f"{path}.time_seconds", "main slides require positive time")
            elif slide.get("role") == "backup" and seconds != 0:
                self.issue("time_count", f"{path}.time_seconds", "backup slides require zero time")
            evidence = slide.get("evidence")
            if not isinstance(evidence, list) or not evidence:
                self.issue("evidence", f"{path}.evidence", "must be a nonempty array")
                evidence = []
            for ei, entry in enumerate(evidence):
                epath = f"{path}.evidence[{ei}]"
                if not isinstance(entry, dict):
                    self.issue("evidence", epath, "must be an object")
                    continue
                for key in ("source_id", "locator", "supports"):
                    self.text(entry, key, epath, "evidence")
                if entry.get("source_id") not in source_ids:
                    self.issue("evidence", f"{epath}.source_id", "unknown source ID")
            blocks = slide.get("blocks", [])
            textboxes = slide.get("textboxes", [])
            if not isinstance(blocks, list):
                self.issue("evidence", f"{path}.blocks", "must be an array")
                blocks = []
            if not isinstance(textboxes, list):
                self.issue("evidence", f"{path}.textboxes", "must be an array")
                textboxes = []
            visible_parts: list[str] = []
            for bi, block in enumerate(blocks):
                if not isinstance(block, dict):
                    continue
                paragraphs = block.get("paragraphs", [])
                if not isinstance(paragraphs, list):
                    continue
                for pi, paragraph in enumerate(paragraphs):
                    if not isinstance(paragraph, dict):
                        continue
                    text = paragraph.get("text", "")
                    if isinstance(text, str):
                        visible_parts.append(text)
                    if isinstance(text, str) and text.strip():
                        self.evidence_indices(paragraph, "evidence_indices", f"{path}.blocks[{bi}].paragraphs[{pi}]", len(evidence))
            for ti, textbox in enumerate(textboxes):
                if isinstance(textbox, dict) and isinstance(textbox.get("text"), str) and textbox["text"].strip():
                    visible_parts.append(textbox["text"])
                    self.evidence_indices(textbox, "evidence_indices", f"{path}.textboxes[{ti}]", len(evidence))
            visible = " ".join(visible_parts)
            self.evidence_indices(slide, "title_evidence_indices", path, len(evidence))
            if normalized(slide.get("speaker_notes")) in {normalized(slide.get("claim")), normalized(visible)}:
                self.issue("notes", f"{path}.speaker_notes", "must add explanation beyond the claim and visible text")
            removals = slide.get("remove_shapes", [])
            if not isinstance(removals, list):
                self.issue("slides", f"{path}.remove_shapes", "must be an array of top-level shape IDs or exact names")
            else:
                if plan.get("mode") == "create" and removals:
                    self.issue("slides", f"{path}.remove_shapes", "is only meaningful in adapt mode")
                for request in removals:
                    if not ((is_int(request) and request >= 0) or isinstance(request, str) and request.strip()):
                        self.issue("slides", f"{path}.remove_shapes", f"invalid shape request: {request}")
            images = slide.get("images", [])
            if not isinstance(images, list):
                self.issue("visual_binding", f"{path}.images", "must be an array")
                continue
            for ii, image in enumerate(images):
                ipath = f"{path}.images[{ii}]"
                if not isinstance(image, dict):
                    self.issue("visual_binding", ipath, "must be an object")
                    continue
                self.text(image, "id", ipath, "visual_binding")
                self.text(image, "alt_text", ipath, "visual_binding")
                self.text(image, "caption", ipath, "visual_binding")
                indices = image.get("evidence_indices")
                if not isinstance(indices, list) or not indices:
                    self.issue("visual_binding", f"{ipath}.evidence_indices", "must be a nonempty integer array")
                else:
                    for evidence_index in indices:
                        if not is_int(evidence_index) or evidence_index < 0 or evidence_index >= len(evidence):
                            self.issue("visual_binding", f"{ipath}.evidence_indices", f"invalid evidence index: {evidence_index}")
                if image.get("fit") == "cover":
                    self.text(image, "crop_rationale", ipath, "visual_binding")
        return valid

    def validate_counts_and_time(self, presentation: dict[str, Any], slides: list[dict[str, Any]]) -> None:
        if not presentation or not slides:
            return
        main = [slide for slide in slides if slide.get("role") == "main"]
        if len(main) != presentation.get("main_slide_count"):
            self.issue("time_count", "slides", f"main slide count {len(main)} differs from presentation.main_slide_count")
        if len(slides) != presentation.get("total_slide_count"):
            self.issue("time_count", "slides", f"total slide count {len(slides)} differs from presentation.total_slide_count")
        duration = presentation.get("duration_minutes")
        reserve = presentation.get("reserved_qa_minutes", 0)
        if is_number(duration) and is_number(reserve):
            talk_minutes = duration - reserve if presentation.get("duration_includes_qa") is True else duration
            expected = 60 * talk_minutes
            actual = sum(slide.get("time_seconds", 0) for slide in main if is_number(slide.get("time_seconds")))
            if abs(actual - expected) > 1:
                self.issue("time_count", "slides.time_seconds", f"main-slide total {actual} differs from available talk seconds {expected}")

    def validate_qa(self, plan: dict[str, Any], slides: list[dict[str, Any]], source_ids: set[str]) -> None:
        questions = plan.get("qa_plan")
        if not isinstance(questions, list) or len(questions) < 3:
            self.issue("qa", "qa_plan", "must contain at least three source-bound questions")
            return
        slide_roles = {slide.get("id"): slide.get("role") for slide in slides}
        ids: set[str] = set()
        concerns: set[str] = set()
        for index, question in enumerate(questions):
            path = f"qa_plan[{index}]"
            if not isinstance(question, dict):
                self.issue("qa", path, "must be an object")
                continue
            qid = self.text(question, "id", path, "qa")
            if qid in ids:
                self.issue("qa", f"{path}.id", "duplicate Q&A ID")
            ids.add(qid)
            concern = question.get("concern")
            if concern not in CONCERNS:
                self.issue("qa", f"{path}.concern", "invalid concern category")
            else:
                concerns.add(concern)
            self.text(question, "question", path, "qa")
            self.text(question, "boundary", path, "qa")
            answers = question.get("answer_points")
            if not isinstance(answers, list) or not answers:
                self.issue("qa", f"{path}.answer_points", "must be a nonempty array")
                answers = []
            for ai, answer in enumerate(answers):
                apath = f"{path}.answer_points[{ai}]"
                if not isinstance(answer, dict):
                    self.issue("qa", apath, "must be an object")
                    continue
                for key in ("text", "source_id", "locator"):
                    self.text(answer, key, apath, "qa")
                if answer.get("source_id") not in source_ids:
                    self.issue("qa", f"{apath}.source_id", "unknown source ID")
            linked = question.get("linked_slide_ids")
            if not isinstance(linked, list) or not linked:
                self.issue("qa", f"{path}.linked_slide_ids", "must link at least one existing slide")
                linked = []
            for slide_id in linked:
                if slide_id not in slide_roles:
                    self.issue("qa", f"{path}.linked_slide_ids", f"unknown slide ID: {slide_id}")
            backups = question.get("backup_slide_ids")
            if not isinstance(backups, list):
                self.issue("qa", f"{path}.backup_slide_ids", "must be an array")
                backups = []
            for slide_id in backups:
                if slide_roles.get(slide_id) != "backup":
                    self.issue("qa", f"{path}.backup_slide_ids", f"not a backup slide ID: {slide_id}")
        if "method" not in concerns or "data" not in concerns or not concerns.intersection({"limitation", "scope"}):
            self.issue("qa", "qa_plan", "must cover method, data, and limitation/scope concerns")

    def report(self, case_id: str | None) -> dict[str, Any]:
        grouped: dict[str, list[dict[str, str]]] = {}
        for error in self.errors:
            grouped.setdefault(error["check"], []).append(error)
        checks = [
            {"id": check, "status": "fail", "messages": items}
            for check, items in sorted(grouped.items())
        ]
        for check in ("schema", "sources", "audience_goal", "research_thread", "slides", "time_count", "notes", "evidence", "visual_binding", "qa"):
            if check not in grouped:
                checks.append({"id": check, "status": "pass", "messages": []})
        counts = Counter(check["status"] for check in checks)
        return {
            "schema_version": "1.0",
            "case_id": case_id,
            "plan_path": str(self.plan_path),
            "status": "fail" if self.errors else "pass",
            "checks": sorted(checks, key=lambda item: item["id"]),
            "summary": {"pass": counts["pass"], "fail": counts["fail"], "warning_count": len(self.warnings)},
            "errors": self.errors,
            "warnings": self.warnings,
            "scope": "Narrative and interface consistency only; not scientific source validation.",
        }


def main() -> int:
    parser = Parser(description=__doc__)
    parser.add_argument("--plan", required=True)
    parser.add_argument("--report", required=True)
    parser.add_argument("--evidence-out", required=True)
    parser.add_argument("--qa-out", required=True)
    parser.add_argument("--force", action="store_true")
    try:
        args = parser.parse_args()
        plan_path = Path(args.plan).expanduser().resolve(strict=True)
        report_path = Path(args.report).expanduser().resolve(strict=False)
        evidence_path = Path(args.evidence_out).expanduser().resolve(strict=False)
        qa_path = Path(args.qa_out).expanduser().resolve(strict=False)
        outputs = [report_path, evidence_path, qa_path]
        if plan_path in outputs or len(set(outputs)) != len(outputs):
            raise ValueError("plan and three output paths must be distinct")
        if not args.force:
            existing = [str(path) for path in outputs if path.exists()]
            if existing:
                raise ValueError(f"outputs exist; use --force deliberately: {existing}")
        with plan_path.open("r", encoding="utf-8") as stream:
            plan = json.load(stream)
        audit = PlanAudit(plan_path)
        protected_inputs = {plan_path}
        for key in ("template", "source_deck"):
            value = plan.get(key) if isinstance(plan, dict) else None
            if isinstance(value, str) and value.strip():
                protected_inputs.add(audit.resolve(value))
        if isinstance(plan, dict):
            for source in plan.get("sources", []) if isinstance(plan.get("sources"), list) else []:
                if isinstance(source, dict) and isinstance(source.get("path"), str) and source["path"].strip():
                    protected_inputs.add(audit.resolve(source["path"]))
            for slide in plan.get("slides", []) if isinstance(plan.get("slides"), list) else []:
                if isinstance(slide, dict):
                    for image in slide.get("images", []) if isinstance(slide.get("images"), list) else []:
                        if isinstance(image, dict) and isinstance(image.get("path"), str) and image["path"].strip():
                            protected_inputs.add(audit.resolve(image["path"]))
        collisions = sorted(str(path) for path in outputs if path in protected_inputs)
        if collisions:
            raise ValueError(f"audit outputs must never overwrite plan inputs, even with --force: {collisions}")
        report, evidence_map, qa_brief = audit.run(plan)
        atomic_write(report_path, report)
        if evidence_map is not None and qa_brief is not None:
            atomic_write(evidence_path, evidence_map)
            atomic_write(qa_path, qa_brief)
        print(json.dumps({"status": report["status"], "report": str(report_path), "errors": report["errors"]}, ensure_ascii=False),
              file=sys.stdout if report["status"] == "pass" else sys.stderr)
        return 0 if report["status"] == "pass" else 1
    except (CLIError, OSError, ValueError, json.JSONDecodeError, UnicodeError) as exc:
        print(json.dumps({"status": "fail", "errors": [{"check": "runtime", "message": str(exc)}]}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
