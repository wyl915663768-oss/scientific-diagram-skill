#!/usr/bin/env python3
"""Audit PPTX structure, plan consistency, notes, geometry, and render evidence.

This is a structural/render audit only.  It does not certify scientific
correctness, the truth of claims, or the adequacy of cited evidence.

Example:
    python audit_deck.py --deck lecture.pptx --plan plan.json \
        --render-report rendered/render-report.json --out audit.json
"""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import math
import os
from pathlib import Path
import posixpath
import re
import sys
import tempfile
from datetime import datetime, timezone
from typing import Any, Iterable, Iterator, NoReturn, Sequence
import xml.etree.ElementTree as ET
import zipfile

import pptx
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE


EMU_PER_INCH = 914_400
BOUNDS_TOLERANCE_INCHES = 0.02
BOUNDS_TOLERANCE_EMU = int(BOUNDS_TOLERANCE_INCHES * EMU_PER_INCH)
DEFAULT_MIN_FONT_PT = 12.0
SHA256_PATTERN = re.compile(r"^[0-9a-fA-F]{64}$")
PML_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
DML_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
OD_REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
NS = {"p": PML_NS, "a": DML_NS, "r": OD_REL_NS, "pr": PKG_REL_NS}
SLIDE_LAYOUT_REL = f"{OD_REL_NS}/slideLayout"
SLIDE_MASTER_REL = f"{OD_REL_NS}/slideMaster"
OFFICE_DOCUMENT_REL = f"{OD_REL_NS}/officeDocument"


class CLIError(Exception):
    """An invalid command line that should be reported as JSON."""


class JSONArgumentParser(argparse.ArgumentParser):
    """Argument parser that delegates usage errors to the JSON CLI handler."""

    def error(self, message: str) -> NoReturn:
        raise CLIError(message)


def utc_now() -> str:
    """Return an ISO-8601 UTC timestamp."""

    return datetime.now(timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    """Hash a file incrementally with SHA-256."""

    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def reject_json_constant(value: str) -> NoReturn:
    """Reject NaN and infinities so audit reports remain strict JSON."""

    raise ValueError(f"non-finite JSON number is not allowed: {value}")


def load_json(path: Path) -> Any:
    """Load strict UTF-8 JSON from disk."""

    with path.open("r", encoding="utf-8") as stream:
        return json.load(stream, parse_constant=reject_json_constant)


class AuditChecks:
    """Collect normalized checks and derive summary errors and warnings."""

    def __init__(self) -> None:
        self.checks: list[dict[str, Any]] = []

    def add(
        self,
        check_id: str,
        status: str,
        message: str,
        evidence: dict[str, Any] | list[Any] | None = None,
    ) -> None:
        """Add one check; status is deliberately limited to pass/warn/fail."""

        if status not in {"pass", "warn", "fail"}:
            raise ValueError(f"invalid check status: {status}")
        self.checks.append(
            {
                "id": check_id,
                "status": status,
                "message": message,
                "evidence": evidence if evidence is not None else {},
            }
        )

    def extend_report(self, report: dict[str, Any]) -> None:
        """Attach checks, summary counts, and top-level errors/warnings."""

        counts = Counter(check["status"] for check in self.checks)
        report["checks"] = self.checks
        report["summary"] = {
            "total": len(self.checks),
            "pass": counts["pass"],
            "warn": counts["warn"],
            "fail": counts["fail"],
        }
        report["errors"] = [
            {"check_id": check["id"], "message": check["message"]}
            for check in self.checks
            if check["status"] == "fail"
        ]
        report["warnings"] = [
            {"check_id": check["id"], "message": check["message"]}
            for check in self.checks
            if check["status"] == "warn"
        ]
        if counts["fail"]:
            report["status"] = "fail"
        elif counts["warn"]:
            report["status"] = "warn"
        else:
            report["status"] = "pass"


def normalized_lines(text: str) -> list[str]:
    """Normalize line endings and surrounding whitespace for notes comparisons."""

    return [
        line.strip()
        for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        if line.strip()
    ]


def resolve_part(source_part: str, target: str) -> str:
    """Resolve an internal OPC relationship target to a normalized ZIP member."""

    if not target or "\\" in target:
        raise ValueError(f"invalid internal relationship target: {target!r}")
    if target.startswith("/"):
        resolved = posixpath.normpath(target.lstrip("/"))
    else:
        resolved = posixpath.normpath(
            posixpath.join(posixpath.dirname(source_part), target)
        )
    if resolved in {"", ".", ".."} or resolved.startswith("../") or resolved.startswith("/"):
        raise ValueError(f"relationship target escapes the package: {target!r}")
    return resolved


def relationship_part(source_part: str) -> str:
    """Return the OPC .rels member associated with a source part."""

    return posixpath.join(
        posixpath.dirname(source_part),
        "_rels",
        posixpath.basename(source_part) + ".rels",
    )


def read_xml(package: zipfile.ZipFile, member: str) -> ET.Element:
    """Read and parse one XML package member with useful errors."""

    try:
        data = package.read(member)
    except KeyError as exc:
        raise ValueError(f"required package member is missing: {member}") from exc
    try:
        return ET.fromstring(data)
    except ET.ParseError as exc:
        raise ValueError(f"malformed XML in {member}: {exc}") from exc


def relationships(
    package: zipfile.ZipFile, source_part: str
) -> list[dict[str, str]]:
    """Read direct relationships for a package part from its actual .rels XML."""

    root = read_xml(package, relationship_part(source_part))
    if root.tag != f"{{{PKG_REL_NS}}}Relationships":
        raise ValueError(f"unexpected relationships root for {source_part}: {root.tag}")
    result: list[dict[str, str]] = []
    for relation in root.findall("pr:Relationship", NS):
        result.append(
            {
                "id": relation.attrib.get("Id", ""),
                "type": relation.attrib.get("Type", ""),
                "target": relation.attrib.get("Target", ""),
                "target_mode": relation.attrib.get("TargetMode", "Internal"),
            }
        )
    return result


def ordered_slide_parts(package: zipfile.ZipFile) -> tuple[str, list[str]]:
    """Read presentation order through presentation.xml relationships, not filenames."""

    presentation_part = "ppt/presentation.xml"
    office_document_rels = [
        relation
        for relation in relationships(package, "")
        if relation["type"] == OFFICE_DOCUMENT_REL
    ]
    if len(office_document_rels) != 1:
        raise ValueError(
            f"expected one package officeDocument relationship, found {len(office_document_rels)}"
        )
    office_document_rel = office_document_rels[0]
    if office_document_rel["target_mode"].lower() == "external":
        raise ValueError("package officeDocument relationship must be internal")
    if resolve_part("", office_document_rel["target"]) != presentation_part:
        raise ValueError("package officeDocument relationship does not target ppt/presentation.xml")
    root = read_xml(package, presentation_part)
    if root.tag != f"{{{PML_NS}}}presentation":
        raise ValueError("ppt/presentation.xml is not a PresentationML presentation")
    relation_map = {
        relation["id"]: relation
        for relation in relationships(package, presentation_part)
    }
    parts: list[str] = []
    for slide_id in root.findall("p:sldIdLst/p:sldId", NS):
        relation_id = slide_id.attrib.get(f"{{{OD_REL_NS}}}id", "")
        relation = relation_map.get(relation_id)
        if relation is None:
            raise ValueError(f"slide {relation_id!r} has no presentation relationship")
        if relation["type"] != f"{OD_REL_NS}/slide":
            raise ValueError(f"slide {relation_id!r} has the wrong relationship type")
        if relation["target_mode"].lower() == "external":
            raise ValueError(f"slide {relation_id!r} incorrectly uses an external target")
        part = resolve_part(presentation_part, relation["target"])
        slide_root = read_xml(package, part)
        if slide_root.tag != f"{{{PML_NS}}}sld":
            raise ValueError(f"slide relationship target is not a slide: {part}")
        parts.append(part)
    if len(parts) != len(set(parts)):
        raise ValueError("presentation.xml references the same slide part more than once")
    return presentation_part, parts


def plan_schema_issues(plan: Any) -> list[dict[str, Any]]:
    """Validate the portions of the builder plan schema needed by this audit."""

    if not isinstance(plan, dict):
        return [{"path": "$", "message": "plan root must be an object"}]
    issues: list[dict[str, Any]] = []

    for key in ("schema_version", "case_id"):
        if not isinstance(plan.get(key), str) or not plan.get(key, "").strip():
            issues.append({"path": key, "message": "must be a nonempty string"})
    mode = plan.get("mode")
    if mode not in {"create", "adapt"}:
        issues.append({"path": "mode", "message": "must be 'create' or 'adapt'"})
    required_deck_key = "template" if mode == "create" else "source_deck"
    if mode in {"create", "adapt"} and (
        not isinstance(plan.get(required_deck_key), str)
        or not plan.get(required_deck_key, "").strip()
    ):
        issues.append(
            {"path": required_deck_key, "message": f"must be a nonempty string for {mode} mode"}
        )

    sources = plan.get("sources")
    if not isinstance(sources, list):
        issues.append({"path": "sources", "message": "must be an array"})
    else:
        seen_source_ids: set[str] = set()
        for index, source in enumerate(sources):
            path = f"sources[{index}]"
            if not isinstance(source, dict):
                issues.append({"path": path, "message": "must be an object"})
                continue
            source_id = source.get("id")
            if not isinstance(source_id, str) or not source_id.strip():
                issues.append({"path": f"{path}.id", "message": "must be a nonempty string"})
            elif source_id in seen_source_ids:
                issues.append({"path": f"{path}.id", "message": "duplicate source id"})
            else:
                seen_source_ids.add(source_id)
            if not isinstance(source.get("path"), str) or not source.get("path", "").strip():
                issues.append({"path": f"{path}.path", "message": "must be a nonempty string"})
            if "sha256" in source and source["sha256"] is not None and not isinstance(
                source["sha256"], str
            ):
                issues.append({"path": f"{path}.sha256", "message": "must be a string when supplied"})

    audit_options = plan.get("audit", {})
    if not isinstance(audit_options, dict):
        issues.append({"path": "audit", "message": "must be an object when supplied"})
    elif "min_font_pt" in audit_options:
        value = audit_options["min_font_pt"]
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(float(value))
            or float(value) <= 0
        ):
            issues.append({"path": "audit.min_font_pt", "message": "must be a positive finite number"})

    slides = plan.get("slides")
    if not isinstance(slides, list):
        issues.append({"path": "slides", "message": "must be an array"})
    else:
        seen_slide_ids: set[str] = set()
        for index, slide in enumerate(slides):
            path = f"slides[{index}]"
            if not isinstance(slide, dict):
                issues.append({"path": path, "message": "must be an object"})
                continue
            slide_id = slide.get("id")
            if not isinstance(slide_id, str) or not slide_id.strip():
                issues.append({"path": f"{path}.id", "message": "must be a nonempty string"})
            elif slide_id in seen_slide_ids:
                issues.append({"path": f"{path}.id", "message": "duplicate slide id"})
            else:
                seen_slide_ids.add(slide_id)
            for required_text in ("title", "narrative_role", "claim", "speaker_notes"):
                if not isinstance(slide.get(required_text), str) or not slide.get(required_text, "").strip():
                    issues.append({"path": f"{path}.{required_text}", "message": "must be a nonempty string"})
            timing = slide.get("planned_seconds")
            if (isinstance(timing, bool) or not isinstance(timing, (int, float))
                    or not math.isfinite(float(timing)) or float(timing) <= 0):
                issues.append({"path": f"{path}.planned_seconds", "message": "must be a positive finite number"})
            layout = slide.get("layout")
            if mode == "create" and (
                isinstance(layout, bool) or not isinstance(layout, (str, int))
            ):
                issues.append(
                    {"path": f"{path}.layout", "message": "create mode requires a layout name or integer index"}
                )
            if layout is not None and (
                isinstance(layout, bool) or not isinstance(layout, (str, int))
            ):
                issues.append({"path": f"{path}.layout", "message": "must be a name or integer index"})
            evidence = slide.get("evidence")
            if not isinstance(evidence, list):
                issues.append({"path": f"{path}.evidence", "message": "must be an array"})
                continue
            for evidence_index, entry in enumerate(evidence):
                evidence_path = f"{path}.evidence[{evidence_index}]"
                if not isinstance(entry, dict):
                    issues.append({"path": evidence_path, "message": "must be an object"})
                    continue
                for key in ("source_id", "locator", "supports"):
                    if not isinstance(entry.get(key), str) or not entry.get(key, "").strip():
                        issues.append(
                            {"path": f"{evidence_path}.{key}", "message": "must be a nonempty string"}
                        )
                if entry.get("evidence_type") not in {"figure", "table", "equation", "section", "data", "supplement", "other"}:
                    issues.append({"path": f"{evidence_path}.evidence_type", "message": "invalid evidence type"})
                if entry.get("attribution") not in {"current_work", "prior_work", "external_context", "computed_from_source", "unclear"}:
                    issues.append({"path": f"{evidence_path}.attribution", "message": "invalid attribution"})
            images = slide.get("images", [])
            if isinstance(images, list):
                for image_index, image in enumerate(images):
                    image_path = f"{path}.images[{image_index}]"
                    if not isinstance(image, dict):
                        issues.append({"path": image_path, "message": "must be an object"})
                        continue
                    source_id = image.get("source_id")
                    locator = image.get("locator")
                    if not isinstance(source_id, str) or not source_id.strip() or not isinstance(locator, str) or not locator.strip():
                        issues.append({"path": image_path, "message": "source_id and locator are required"})
                    elif not any(isinstance(entry, dict) and entry.get("source_id") == source_id and entry.get("locator") == locator for entry in evidence):
                        issues.append({"path": image_path, "message": "image source/locator does not match a slide evidence entry"})
    constraints = plan.get("constraints", {})
    if isinstance(constraints, dict) and isinstance(slides, list):
        if "slide_count" in constraints and constraints["slide_count"] != len(slides):
            issues.append({"path": "constraints.slide_count", "message": "differs from actual plan slide count"})
        duration = constraints.get("duration_seconds")
        if isinstance(duration, (int, float)) and not isinstance(duration, bool):
            total = sum(float(slide.get("planned_seconds", 0)) for slide in slides if isinstance(slide, dict)
                        and isinstance(slide.get("planned_seconds"), (int, float)) and not isinstance(slide.get("planned_seconds"), bool))
            if total > float(duration) + 1e-7:
                issues.append({"path": "slides.planned_seconds", "message": "total planned time exceeds constraints.duration_seconds"})
    return issues


def audit_layout_relationships(
    checks: AuditChecks,
    package: zipfile.ZipFile,
    slide_part: str,
    slide: Any,
    slide_number: int,
) -> None:
    """Verify real slide-to-layout and layout-to-master OPC relationships."""

    relationship_evidence: dict[str, Any] = {
        "slide_part": slide_part,
        "relationships_part": relationship_part(slide_part),
        "layout_part": None,
        "layout_relationship_id": None,
    }
    layout_part: str | None = None
    errors: list[str] = []
    try:
        matches = [
            relation
            for relation in relationships(package, slide_part)
            if relation["type"] == SLIDE_LAYOUT_REL
        ]
        if len(matches) != 1:
            errors.append(f"expected exactly one slideLayout relationship, found {len(matches)}")
        else:
            relation = matches[0]
            relationship_evidence["layout_relationship_id"] = relation["id"]
            if relation["target_mode"].lower() == "external":
                errors.append("slideLayout relationship is external")
            else:
                layout_part = resolve_part(slide_part, relation["target"])
                relationship_evidence["layout_part"] = layout_part
                layout_root = read_xml(package, layout_part)
                if layout_root.tag != f"{{{PML_NS}}}sldLayout":
                    errors.append("slideLayout target does not contain a sldLayout root")
                actual_api_part = str(slide.slide_layout.part.partname).lstrip("/")
                relationship_evidence["python_pptx_layout_part"] = actual_api_part
                if actual_api_part != layout_part:
                    errors.append("slideLayout relationship and python-pptx layout part disagree")
    except (KeyError, ValueError, AttributeError) as exc:
        errors.append(str(exc))
    checks.add(
        f"slide.{slide_number}.layout_relationship",
        "fail" if errors or layout_part is None else "pass",
        "Slide has a valid internal slideLayout relationship."
        if not errors and layout_part
        else "Slide layout relationship validation failed.",
        {**relationship_evidence, "errors": errors},
    )

    master_evidence: dict[str, Any] = {
        "layout_part": layout_part,
        "master_part": None,
        "master_relationship_id": None,
    }
    master_errors: list[str] = []
    if layout_part is None:
        master_errors.append("not inspected because the slide layout is unresolved")
    else:
        try:
            matches = [
                relation
                for relation in relationships(package, layout_part)
                if relation["type"] == SLIDE_MASTER_REL
            ]
            if len(matches) != 1:
                master_errors.append(
                    f"expected exactly one slideMaster relationship, found {len(matches)}"
                )
            else:
                relation = matches[0]
                master_evidence["master_relationship_id"] = relation["id"]
                if relation["target_mode"].lower() == "external":
                    master_errors.append("slideMaster relationship is external")
                else:
                    master_part = resolve_part(layout_part, relation["target"])
                    master_evidence["master_part"] = master_part
                    master_root = read_xml(package, master_part)
                    if master_root.tag != f"{{{PML_NS}}}sldMaster":
                        master_errors.append("slideMaster target does not contain a sldMaster root")
        except (KeyError, ValueError) as exc:
            master_errors.append(str(exc))
    checks.add(
        f"slide.{slide_number}.layout_master_relationship",
        "fail" if master_errors or not master_evidence["master_part"] else "pass",
        "Slide layout has a valid internal slideMaster relationship."
        if not master_errors and master_evidence["master_part"]
        else "Slide layout-to-master relationship validation failed.",
        {**master_evidence, "errors": master_errors},
    )


def extract_title(slide: Any) -> tuple[str | None, str | None]:
    """Read a real title placeholder, with a deliberately narrow named-shape fallback."""

    try:
        title_shape = slide.shapes.title
        if title_shape is not None:
            return title_shape.text_frame.text.strip(), "title_placeholder"
    except (AttributeError, ValueError):
        pass
    for shape in slide.shapes:
        if (
            getattr(shape, "has_text_frame", False)
            and shape.name.strip().casefold() in {"title", "slide title"}
        ):
            return shape.text_frame.text.strip(), "named_title_shape"
    return None, None


def audit_title(
    checks: AuditChecks, slide: Any, planned: dict[str, Any], number: int
) -> None:
    """Require exact title equality after trimming surrounding whitespace."""

    actual, source = extract_title(slide)
    expected = planned.get("title") if isinstance(planned.get("title"), str) else None
    passed = actual is not None and expected is not None and actual == expected.strip()
    checks.add(
        f"slide.{number}.title",
        "pass" if passed else "fail",
        "Slide title matches the plan." if passed else "Slide title does not match the plan.",
        {"expected": expected, "actual": actual, "source": source},
    )


def audit_notes(
    checks: AuditChecks, slide: Any, planned: dict[str, Any], number: int
) -> None:
    """Check notes and exact builder evidence lines for every evidence entry."""

    notes_text: str | None = None
    retrieval_error: str | None = None
    try:
        if slide.has_notes_slide:
            frame = slide.notes_slide.notes_text_frame
            if frame is not None:
                notes_text = frame.text
    except (AttributeError, ValueError, KeyError) as exc:
        retrieval_error = str(exc)

    lines = normalized_lines(notes_text or "")
    expected_lines: list[dict[str, str]] = []
    slide_id = planned.get("id")
    if isinstance(slide_id, str):
        expected_lines.append({"kind": "slide_id", "line": f"Slide-ID: {slide_id}"})
    if isinstance(planned.get("claim"), str):
        expected_lines.append({"kind": "claim", "line": f"Claim: {planned['claim']}"})
    if isinstance(planned.get("speaker_notes"), str):
        expected_lines.append(
            {"kind": "speaker_notes", "line": f"Speaker notes: {planned['speaker_notes']}"}
        )
    evidence = planned.get("evidence")
    if isinstance(evidence, list):
        for index, entry in enumerate(evidence):
            if not isinstance(entry, dict):
                continue
            source_id, locator, supports = (entry.get(key) for key in ("source_id", "locator", "supports"))
            if all(isinstance(value, str) and value.strip() for value in (source_id, locator, supports)):
                expected_lines.append(
                    {
                        "kind": f"evidence[{index}]",
                        "line": f"Evidence: {source_id} | {locator} | {supports}",
                    }
                )
    missing: list[dict[str, str]] = []
    for entry in expected_lines:
        required = normalized_lines(entry["line"])
        # A subsequence comparison also supports multiline claims/speaker notes.
        if not required or not any(
            lines[index : index + len(required)] == required
            for index in range(0, len(lines) - len(required) + 1)
        ):
            missing.append(entry)
    passed = bool(notes_text and notes_text.strip()) and not missing and retrieval_error is None
    checks.add(
        f"slide.{number}.notes_evidence",
        "pass" if passed else "fail",
        "Notes contain the slide identity and all required evidence references."
        if passed
        else "Notes are absent or omit required metadata/evidence references.",
        {
            "notes_present": bool(notes_text and notes_text.strip()),
            "notes_character_count": len(notes_text or ""),
            "retrieval_error": retrieval_error,
            "required_lines": expected_lines,
            "missing_lines": missing,
        },
    )


def audit_evidence(
    checks: AuditChecks,
    planned: dict[str, Any],
    source_ids: set[str],
    number: int,
) -> None:
    """Validate evidence fields and references to declared plan sources."""

    evidence = planned.get("evidence")
    if not isinstance(evidence, list):
        checks.add(
            f"slide.{number}.evidence",
            "fail",
            "Slide evidence is not an array.",
            {"expected_type": "array", "actual_type": type(evidence).__name__},
        )
        return
    results: list[dict[str, Any]] = []
    for index, entry in enumerate(evidence):
        if not isinstance(entry, dict):
            results.append({"index": index, "valid": False, "errors": ["entry is not an object"]})
            continue
        errors: list[str] = []
        values: dict[str, Any] = {}
        for key in ("source_id", "locator", "supports"):
            value = entry.get(key)
            values[key] = value if isinstance(value, str) else None
            if not isinstance(value, str) or not value.strip():
                errors.append(f"{key} is empty or not a string")
        source_id = entry.get("source_id")
        if isinstance(source_id, str) and source_id and source_id not in source_ids:
            errors.append("source_id is not declared in plan.sources")
        results.append({"index": index, **values, "valid": not errors, "errors": errors})
    passed = bool(results) and all(entry["valid"] for entry in results)
    checks.add(
        f"slide.{number}.evidence",
        "pass" if passed else "fail",
        "All evidence entries have content and declared sources."
        if passed
        else "Slide has no evidence, or one or more entries are incomplete or reference unknown sources.",
        {"entry_count": len(results), "declared_source_count": len(source_ids), "entries": results},
    )


def requested_layout_match(
    presentation: Any, slide: Any, requested: Any
) -> tuple[bool | None, dict[str, Any]]:
    """Resolve a requested layout name/index against the actual layout part."""

    actual_layout = slide.slide_layout
    actual_part = str(actual_layout.part.partname).lstrip("/")
    evidence: dict[str, Any] = {
        "requested": requested,
        "actual_name": actual_layout.name,
        "actual_part": actual_part,
        "resolution": None,
        "expected_part": None,
    }
    if isinstance(requested, bool) or requested is None:
        return None, evidence
    if isinstance(requested, int):
        layouts = list(presentation.slide_layouts)
        evidence["resolution"] = "integer_index"
        evidence["layout_count"] = len(layouts)
        if 0 <= requested < len(layouts):
            expected_part = str(layouts[requested].part.partname).lstrip("/")
            evidence["expected_part"] = expected_part
            evidence["expected_name"] = layouts[requested].name
            return actual_part == expected_part, evidence
        return False, evidence
    if isinstance(requested, str):
        evidence["resolution"] = "layout_name"
        return actual_layout.name == requested, evidence
    return None, evidence


def audit_layout_name(
    checks: AuditChecks,
    presentation: Any,
    slide: Any,
    planned: dict[str, Any],
    mode: Any,
    number: int,
) -> None:
    """Enforce requested layouts for create; report informational layouts for adapt."""

    requested = planned.get("layout")
    try:
        matches, evidence = requested_layout_match(presentation, slide, requested)
    except (AttributeError, ValueError, IndexError) as exc:
        checks.add(
            f"slide.{number}.layout",
            "fail",
            "The actual layout could not be inspected.",
            {"requested": requested, "error": str(exc)},
        )
        return
    evidence["mode"] = mode
    if mode == "create":
        status = "pass" if matches is True else "fail"
        message = "Actual layout matches the create-mode request." if matches is True else "Actual layout does not match the create-mode request."
    elif requested is None:
        status = "pass"
        message = "Actual adapt-mode layout recorded; no informational layout was supplied."
    elif matches is False:
        status = "warn"
        message = "Actual adapt-mode layout differs from the informational plan layout."
    elif matches is None:
        status = "warn"
        message = "The informational adapt-mode layout could not be resolved."
    else:
        status = "pass"
        message = "Actual adapt-mode layout agrees with the informational plan layout."
    checks.add(f"slide.{number}.layout", status, message, evidence)


def walk_shapes(shapes: Iterable[Any], prefix: str = "") -> Iterator[tuple[str, Any]]:
    """Yield top-level and grouped shapes with stable audit paths."""

    for index, shape in enumerate(shapes):
        path = f"{prefix}{index}"
        yield path, shape
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from walk_shapes(shape.shapes, prefix=f"{path}.")


def shape_identity(shape: Any, path: str | None = None) -> dict[str, Any]:
    """Return JSON-safe identifying information for a shape."""

    result: dict[str, Any] = {
        "shape_id": getattr(shape, "shape_id", None),
        "name": getattr(shape, "name", None),
        "shape_type": str(getattr(shape, "shape_type", None)),
    }
    if path is not None:
        result["shape_path"] = path
    return result


def audit_bounds(
    checks: AuditChecks,
    slide: Any,
    slide_width: int,
    slide_height: int,
    number: int,
) -> None:
    """Check every top-level shape's slide-coordinate extents with a 0.02-inch tolerance."""

    violations: list[dict[str, Any]] = []
    indeterminate: list[dict[str, Any]] = []
    shape_count = 0
    for shape in slide.shapes:
        shape_count += 1
        identity = shape_identity(shape)
        try:
            left, top, width, height = shape.left, shape.top, shape.width, shape.height
            if any(value is None for value in (left, top, width, height)):
                indeterminate.append({**identity, "reason": "shape extents are inherited or unavailable"})
                continue
            left, top, width, height = int(left), int(top), int(width), int(height)
            problems: list[str] = []
            if width < 0 or height < 0:
                problems.append("negative extent")
            if left < -BOUNDS_TOLERANCE_EMU:
                problems.append("left beyond tolerance")
            if top < -BOUNDS_TOLERANCE_EMU:
                problems.append("top beyond tolerance")
            if left + width > slide_width + BOUNDS_TOLERANCE_EMU:
                problems.append("right beyond tolerance")
            if top + height > slide_height + BOUNDS_TOLERANCE_EMU:
                problems.append("bottom beyond tolerance")
            if problems:
                violations.append(
                    {
                        **identity,
                        "problems": problems,
                        "bounds_inches": {
                            "left": left / EMU_PER_INCH,
                            "top": top / EMU_PER_INCH,
                            "width": width / EMU_PER_INCH,
                            "height": height / EMU_PER_INCH,
                            "right": (left + width) / EMU_PER_INCH,
                            "bottom": (top + height) / EMU_PER_INCH,
                        },
                    }
                )
        except (AttributeError, TypeError, ValueError) as exc:
            indeterminate.append({**identity, "reason": str(exc)})
    status = "fail" if violations else "warn" if indeterminate else "pass"
    message = (
        "One or more shapes exceed slide bounds beyond tolerance."
        if violations
        else "All measurable shape bounds are within tolerance; some extents were indeterminate."
        if indeterminate
        else "All top-level shapes are within slide bounds."
    )
    checks.add(
        f"slide.{number}.shape_bounds",
        status,
        message,
        {
            "slide_dimensions_inches": [slide_width / EMU_PER_INCH, slide_height / EMU_PER_INCH],
            "tolerance_inches": BOUNDS_TOLERANCE_INCHES,
            "top_level_shape_count": shape_count,
            "group_children_covered_by_group_bounds": True,
            "violations": violations,
            "indeterminate": indeterminate,
        },
    )


def audit_picture_sizes(checks: AuditChecks, slide: Any, number: int) -> None:
    """Reject zero/negative picture extents, including pictures inside groups."""

    pictures = [
        (path, shape)
        for path, shape in walk_shapes(slide.shapes)
        if shape.shape_type == MSO_SHAPE_TYPE.PICTURE
    ]
    zero_sized: list[dict[str, Any]] = []
    indeterminate: list[dict[str, Any]] = []
    for path, shape in pictures:
        identity = shape_identity(shape, path)
        try:
            if shape.width is None or shape.height is None:
                indeterminate.append(identity)
            elif int(shape.width) <= 0 or int(shape.height) <= 0:
                zero_sized.append(
                    {
                        **identity,
                        "width_emu": int(shape.width),
                        "height_emu": int(shape.height),
                    }
                )
        except (AttributeError, TypeError, ValueError) as exc:
            indeterminate.append({**identity, "error": str(exc)})
    status = "fail" if zero_sized else "warn" if indeterminate else "pass"
    checks.add(
        f"slide.{number}.picture_sizes",
        status,
        "One or more pictures have zero or negative size."
        if zero_sized
        else "Picture sizes are valid; some sizes could not be determined."
        if indeterminate
        else "No zero-sized pictures were found.",
        {
            "picture_count": len(pictures),
            "zero_or_negative_sized": zero_sized,
            "indeterminate": indeterminate,
        },
    )


def iter_text_frames(shape: Any) -> Iterator[tuple[Any, str, Any]]:
    """Yield regular, grouped, and table-cell text frames with location labels."""

    if getattr(shape, "has_text_frame", False):
        yield shape, "shape", shape.text_frame
    if getattr(shape, "has_table", False):
        for row_index, row in enumerate(shape.table.rows):
            for column_index, cell in enumerate(row.cells):
                yield shape, f"table[{row_index},{column_index}]", cell.text_frame
    if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
        for child in shape.shapes:
            yield from iter_text_frames(child)


def audit_font_sizes(
    checks: AuditChecks, slide: Any, minimum: float, number: int
) -> None:
    """Check explicit run/paragraph sizes and separately record inherited sizes."""

    explicit: list[dict[str, Any]] = []
    inherited: list[dict[str, Any]] = []
    below_minimum: list[dict[str, Any]] = []
    errors: list[str] = []

    for shape in slide.shapes:
        for text_shape, location, frame in iter_text_frames(shape):
            identity = shape_identity(text_shape)
            identity["text_location"] = location
            for paragraph_index, paragraph in enumerate(frame.paragraphs):
                try:
                    paragraph_size = paragraph.font.size
                    paragraph_size_pt = paragraph_size.pt if paragraph_size is not None else None
                    runs = list(paragraph.runs)
                    if not runs and paragraph.text.strip():
                        runs = []
                        if paragraph_size_pt is None:
                            inherited.append(
                                {
                                    **identity,
                                    "paragraph_index": paragraph_index,
                                    "run_index": None,
                                    "text_excerpt": paragraph.text[:200],
                                    "reason": "no explicit run or paragraph size",
                                }
                            )
                    for run_index, run in enumerate(runs):
                        if not run.text:
                            continue
                        run_size = run.font.size
                        source = "run"
                        size = run_size
                        if size is None and paragraph_size is not None:
                            size = paragraph_size
                            source = "paragraph_default"
                        base = {
                            **identity,
                            "paragraph_index": paragraph_index,
                            "run_index": run_index,
                            "text_excerpt": run.text[:200],
                        }
                        if size is None:
                            inherited.append({**base, "reason": "size inherited from placeholder/theme or unknown"})
                            continue
                        size_pt = size.pt
                        record = {**base, "size_pt": size_pt, "explicit_source": source}
                        explicit.append(record)
                        if size_pt < minimum:
                            below_minimum.append(record)
                except (AttributeError, TypeError, ValueError) as exc:
                    errors.append(
                        f"{identity.get('name')!r} paragraph {paragraph_index}: {exc}"
                    )
    status = "fail" if below_minimum or errors else "pass"
    message = (
        "Explicit text is below the minimum font size or could not be evaluated."
        if below_minimum or errors
        else "All explicit font sizes meet the minimum; inherited sizes were recorded separately."
    )
    checks.add(
        f"slide.{number}.font_sizes",
        status,
        message,
        {
            "minimum_font_pt": minimum,
            "explicit_size_count": len(explicit),
            "inherited_or_unknown_size_count": len(inherited),
            "explicit_sizes": explicit,
            "inherited_or_unknown_sizes": inherited,
            "below_minimum": below_minimum,
            "evaluation_errors": errors,
            "inherited_sizes_are_failures": False,
        },
    )


def audit_sources(
    checks: AuditChecks, plan: dict[str, Any], plan_path: Path
) -> None:
    """Verify supplied source hashes when local files are available, else mark unchecked."""

    sources = plan.get("sources")
    if not isinstance(sources, list):
        checks.add(
            "sources.hashes",
            "fail",
            "Source hashes could not be evaluated because plan.sources is not an array.",
        )
        return
    results: list[dict[str, Any]] = []
    for index, source in enumerate(sources):
        if not isinstance(source, dict):
            results.append({"index": index, "result": "fail", "checked": False, "reason": "source is not an object"})
            continue
        source_id = source.get("id") if isinstance(source.get("id"), str) else None
        raw_path = source.get("path") if isinstance(source.get("path"), str) else None
        expected = source.get("sha256")
        result: dict[str, Any] = {
            "index": index,
            "source_id": source_id,
            "declared_path": raw_path,
            "expected_sha256": expected,
            "checked": False,
            "result": "unchecked",
            "resolved_path": None,
            "actual_sha256": None,
            "reason": None,
        }
        results.append(result)
        if expected is None:
            result["reason"] = "no expected SHA-256 was supplied; integrity check not applicable"
            continue
        if not isinstance(expected, str) or not SHA256_PATTERN.fullmatch(expected):
            result.update({"result": "fail", "reason": "expected SHA-256 is not 64 hexadecimal characters"})
            continue
        if not raw_path:
            result.update({"result": "warn", "reason": "expected hash exists but no usable source path was supplied"})
            continue
        candidate = Path(raw_path).expanduser()
        if not candidate.is_absolute():
            candidate = plan_path.parent / candidate
        candidate = candidate.resolve(strict=False)
        result["resolved_path"] = str(candidate)
        if not candidate.is_file():
            result.update({"result": "warn", "reason": "source file is absent or not a regular file; hash left unchecked"})
            continue
        try:
            actual = sha256_file(candidate)
        except OSError as exc:
            result.update({"result": "warn", "reason": f"source file could not be read; hash left unchecked: {exc}"})
            continue
        result.update({"checked": True, "actual_sha256": actual})
        if actual.lower() == expected.lower():
            result.update({"result": "pass", "reason": "actual and expected SHA-256 match"})
        else:
            result.update({"result": "fail", "reason": "actual and expected SHA-256 differ"})
    statuses = {item["result"] for item in results}
    overall = "fail" if "fail" in statuses else "warn" if "warn" in statuses else "pass"
    checks.add(
        "sources.hashes",
        overall,
        "One or more available source files failed hash verification."
        if overall == "fail"
        else "Some expected source hashes could not be checked; they are explicitly marked unchecked."
        if overall == "warn"
        else "Available requested source hashes match; unrequested hashes are marked unchecked.",
        {
            "source_count": len(results),
            "checked_count": sum(1 for item in results if item.get("checked")),
            "unchecked_count": sum(1 for item in results if not item.get("checked")),
            "sources": results,
        },
    )


def audit_render_report(
    checks: AuditChecks,
    render_path: Path | None,
    deck_sha256: str | None,
    expected_png_count: int | None,
    required: bool = False,
) -> None:
    """Require a supplied render report to prove a complete matching deck render."""

    if render_path is None:
        checks.add(
            "render.report",
            "fail" if required else "pass",
            "A real render report is required but was not supplied."
            if required else "No render report was supplied; render verification was not requested.",
            {"checked": False, "reason": "required report missing" if required else "optional report not supplied"},
        )
        return
    evidence: dict[str, Any] = {
        "checked": False,
        "path": str(render_path),
        "expected_deck_sha256": deck_sha256,
        "expected_png_count": expected_png_count,
    }
    if not render_path.is_file():
        checks.add(
            "render.report",
            "fail",
            "The supplied render report does not exist or is not a regular file.",
            evidence,
        )
        return
    try:
        render = load_json(render_path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        checks.add(
            "render.report",
            "fail",
            "The supplied render report is unreadable or invalid JSON.",
            {**evidence, "error": str(exc)},
        )
        return
    if not isinstance(render, dict):
        checks.add(
            "render.report",
            "fail",
            "The supplied render report root is not an object.",
            evidence,
        )
        return

    evidence.update(
        {
            "checked": True,
            "status": render.get("status"),
            "reported_deck_sha256": render.get("deck_sha256"),
            "reported_png_count": render.get("png_count"),
            "reported_deck_slide_count": render.get("deck_slide_count"),
            "error_count": len(render.get("errors", [])) if isinstance(render.get("errors", []), list) else None,
        }
    )
    issues: list[str] = []
    if render.get("status") != "complete":
        issues.append("render status is not 'complete'")
    reported_hash = render.get("deck_sha256")
    if not isinstance(reported_hash, str) or deck_sha256 is None or reported_hash.lower() != deck_sha256.lower():
        issues.append("render deck SHA-256 is missing or does not match the audited deck")
    expected = expected_png_count
    png_count = render.get("png_count")
    if (
        expected is None
        or isinstance(png_count, bool)
        or not isinstance(png_count, int)
        or png_count != expected
    ):
        issues.append("render PNG count is missing or differs from the audited deck slide count")
    for key in ("deck_slide_count", "expected_png_count"):
        if key in render and render[key] != expected:
            issues.append(f"render {key} differs from the audited deck slide count")
    errors = render.get("errors")
    if not isinstance(errors, list):
        issues.append("render errors field is missing or is not an array")
    elif errors:
        issues.append(f"render report contains {len(errors)} error(s)")
    pdf_record = render.get("pdf")
    pdf_path = Path(pdf_record.get("path", "")) if isinstance(pdf_record, dict) else None
    if pdf_path is None or not pdf_path.is_file():
        issues.append("rendered PDF is missing or is not a regular file")
    else:
        try:
            with pdf_path.open("rb") as stream:
                if stream.read(5) != b"%PDF-":
                    issues.append("rendered PDF lacks a valid PDF signature")
            actual_pdf_hash = sha256_file(pdf_path)
            if not isinstance(render.get("pdf_sha256"), str) or actual_pdf_hash.lower() != render["pdf_sha256"].lower():
                issues.append("rendered PDF SHA-256 is missing or does not match the actual file")
        except OSError as exc:
            issues.append(f"rendered PDF could not be read: {exc}")
    pngs = render.get("pngs")
    if not isinstance(pngs, list):
        issues.append("render PNG records are missing or are not an array")
    elif expected is not None and len(pngs) != expected:
        issues.append("render PNG record count differs from the audited deck slide count")
    if isinstance(pngs, list):
        seen_page_numbers: set[int] = set()
        for index, png_record in enumerate(pngs):
            if not isinstance(png_record, dict) or not isinstance(png_record.get("path"), str):
                issues.append(f"render PNG record {index} lacks a path")
                continue
            page_number = png_record.get("page_number")
            if isinstance(page_number, bool) or not isinstance(page_number, int) or page_number < 1:
                issues.append(f"render PNG {index} has an invalid page number")
            elif page_number in seen_page_numbers:
                issues.append(f"render PNG page {page_number} is duplicated")
            else:
                seen_page_numbers.add(page_number)
            if png_record.get("valid") is not True:
                issues.append(f"render PNG {index} is not marked valid")
            png_path = Path(png_record["path"])
            if not png_path.is_file():
                issues.append(f"render PNG {index} is missing: {png_path}")
                continue
            try:
                with png_path.open("rb") as stream:
                    if stream.read(8) != b"\x89PNG\r\n\x1a\n":
                        issues.append(f"render PNG {index} lacks a valid PNG signature")
                actual_png_hash = sha256_file(png_path)
                if not isinstance(png_record.get("sha256"), str) or actual_png_hash.lower() != png_record["sha256"].lower():
                    issues.append(f"render PNG {index} SHA-256 is missing or does not match the actual file")
            except OSError as exc:
                issues.append(f"render PNG {index} could not be read: {exc}")
        if expected is not None and seen_page_numbers != set(range(1, expected + 1)):
            issues.append("render PNG page numbers do not cover the audited slide sequence exactly")
    checks.add(
        "render.report",
        "fail" if issues else "pass",
        "Render report validation failed." if issues else "Render report is complete and matches this deck.",
        {**evidence, "issues": issues, "render_errors": errors if isinstance(errors, list) else None},
    )
    render_warnings = render.get("warnings", [])
    if not isinstance(render_warnings, list):
        checks.add(
            "render.warnings",
            "warn",
            "The render warnings field is malformed; inspect the render report directly.",
            {"actual_type": type(render_warnings).__name__},
        )
    elif render_warnings:
        checks.add(
            "render.warnings",
            "warn",
            f"The complete render report contains {len(render_warnings)} warning(s).",
            {"render_warnings": render_warnings},
        )


def new_report(args: argparse.Namespace) -> dict[str, Any]:
    """Create the base audit report, including an explicit scope limitation."""

    return {
        "schema_version": "1.0",
        "status": "fail",
        "started_at": utc_now(),
        "finished_at": None,
        "deck_path": str(Path(args.deck).expanduser().resolve(strict=False)),
        "plan_path": str(Path(args.plan).expanduser().resolve(strict=False)),
        "render_report_path": str(Path(args.render_report).expanduser().resolve(strict=False))
        if args.render_report
        else None,
        "deck_sha256": None,
        "actual_slide_count": None,
        "case_id": None,
        "mode": None,
        "minimum_font_pt": DEFAULT_MIN_FONT_PT,
        "bounds_tolerance_inches": BOUNDS_TOLERANCE_INCHES,
        "tool_versions": {"python": sys.version, "python-pptx": pptx.__version__},
        "audit_scope": "Structural and render-evidence audit only; not a scientific correctness certification.",
        "scientific_validation": {"performed": False, "certified": False},
        "checks": [],
        "summary": {"total": 0, "pass": 0, "warn": 0, "fail": 0},
        "errors": [],
        "warnings": [],
    }


def audit_slide(
    checks: AuditChecks,
    package: zipfile.ZipFile,
    presentation: Any,
    slide: Any,
    slide_part: str,
    planned: dict[str, Any],
    source_ids: set[str],
    mode: Any,
    minimum_font: float,
    number: int,
) -> None:
    """Run all per-slide audits independently enough to preserve useful evidence."""

    audit_layout_relationships(checks, package, slide_part, slide, number)
    audit_title(checks, slide, planned, number)
    audit_evidence(checks, planned, source_ids, number)
    audit_notes(checks, slide, planned, number)
    audit_layout_name(checks, presentation, slide, planned, mode, number)
    audit_bounds(checks, slide, int(presentation.slide_width), int(presentation.slide_height), number)
    audit_picture_sizes(checks, slide, number)
    audit_font_sizes(checks, slide, minimum_font, number)


def execute_audit(args: argparse.Namespace, report: dict[str, Any], checks: AuditChecks) -> None:
    """Load inputs and execute deck, plan, source, and optional render checks."""

    deck_path = Path(args.deck).expanduser().resolve(strict=False)
    plan_path = Path(args.plan).expanduser().resolve(strict=False)
    render_path = (
        Path(args.render_report).expanduser().resolve(strict=False)
        if args.render_report
        else None
    )

    if deck_path.is_file():
        checks.add("deck.exists", "pass", "Deck is a regular file.", {"path": str(deck_path)})
        try:
            report["deck_sha256"] = sha256_file(deck_path)
        except OSError as exc:
            checks.add(
                "deck.readable",
                "fail",
                "Deck could not be read for SHA-256.",
                {"error": str(exc)},
            )
    else:
        checks.add(
            "deck.exists",
            "fail",
            "Deck does not exist or is not a regular file.",
            {"path": str(deck_path)},
        )

    try:
        plan = load_json(plan_path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        plan = {}
        checks.add(
            "plan.valid",
            "fail",
            "Plan is unreadable or invalid JSON.",
            {"path": str(plan_path), "error": str(exc)},
        )
    else:
        checks.add("plan.valid", "pass", "Plan is valid strict JSON.", {"path": str(plan_path)})
    if not isinstance(plan, dict):
        plan = {}

    schema_issues = plan_schema_issues(plan)
    checks.add(
        "plan.schema",
        "fail" if schema_issues else "pass",
        "Plan schema validation found problems." if schema_issues else "Plan fields required by the audit are valid.",
        {"issues": schema_issues},
    )
    report["case_id"] = plan.get("case_id") if isinstance(plan.get("case_id"), str) else None
    report["mode"] = plan.get("mode") if plan.get("mode") in {"create", "adapt"} else None
    mode = plan.get("mode")
    audit_options = plan.get("audit", {})
    minimum_font = DEFAULT_MIN_FONT_PT
    if isinstance(audit_options, dict):
        requested_minimum = audit_options.get("min_font_pt", DEFAULT_MIN_FONT_PT)
        if (
            not isinstance(requested_minimum, bool)
            and isinstance(requested_minimum, (int, float))
            and math.isfinite(float(requested_minimum))
            and float(requested_minimum) > 0
        ):
            minimum_font = float(requested_minimum)
    report["minimum_font_pt"] = minimum_font

    plan_slides = plan.get("slides")
    sources = plan.get("sources")
    source_ids = (
        {
            source["id"]
            for source in sources
            if isinstance(source, dict) and isinstance(source.get("id"), str)
        }
        if isinstance(sources, list)
        else set()
    )

    presentation: Any | None = None
    if deck_path.is_file():
        try:
            with zipfile.ZipFile(deck_path, "r") as package:
                bad_member = package.testzip()
                if bad_member is not None:
                    raise ValueError(f"corrupt ZIP member: {bad_member}")
                required_members = {
                    "[Content_Types].xml",
                    "_rels/.rels",
                    "ppt/presentation.xml",
                    "ppt/_rels/presentation.xml.rels",
                }
                missing = sorted(required_members - set(package.namelist()))
                if missing:
                    raise ValueError(f"missing PPTX package members: {missing}")
                presentation_part, slide_parts = ordered_slide_parts(package)
                presentation = Presentation(str(deck_path))
                actual_count = len(presentation.slides)
                if actual_count != len(slide_parts):
                    raise ValueError(
                        f"python-pptx sees {actual_count} slides but presentation XML lists {len(slide_parts)}"
                    )
                mismatched_parts = []
                for index, (slide, slide_part) in enumerate(zip(presentation.slides, slide_parts), start=1):
                    api_part = str(slide.part.partname).lstrip("/")
                    if api_part != slide_part:
                        mismatched_parts.append(
                            {"slide_number": index, "api_part": api_part, "relationship_part": slide_part}
                        )
                if mismatched_parts:
                    raise ValueError(f"slide relationship order disagrees with python-pptx: {mismatched_parts}")
                report["actual_slide_count"] = actual_count
                checks.add(
                    "deck.valid_pptx",
                    "pass",
                    "Deck is a valid PPTX/ZIP with readable presentation relationships.",
                    {
                        "presentation_part": presentation_part,
                        "package_member_count": len(package.namelist()),
                        "slide_count": actual_count,
                        "slide_parts": slide_parts,
                    },
                )

                if isinstance(plan_slides, list):
                    count_matches = actual_count == len(plan_slides)
                    checks.add(
                        "slides.count",
                        "pass" if count_matches else "fail",
                        "Actual slide count equals the plan slide count."
                        if count_matches
                        else "Actual slide count differs from the plan slide count.",
                        {"actual": actual_count, "planned": len(plan_slides)},
                    )
                    for number, slide in enumerate(presentation.slides, start=1):
                        if number > len(plan_slides):
                            checks.add(
                                f"slide.{number}.plan_entry",
                                "fail",
                                "Deck slide has no corresponding plan entry.",
                                {"slide_part": slide_parts[number - 1]},
                            )
                            continue
                        planned = plan_slides[number - 1]
                        if not isinstance(planned, dict):
                            checks.add(
                                f"slide.{number}.plan_entry",
                                "fail",
                                "The corresponding plan slide is not an object.",
                            )
                            continue
                        try:
                            audit_slide(
                                checks,
                                package,
                                presentation,
                                slide,
                                slide_parts[number - 1],
                                planned,
                                source_ids,
                                mode,
                                minimum_font,
                                number,
                            )
                        except Exception as exc:  # Keep later slides auditable after malformed content.
                            checks.add(
                                f"slide.{number}.audit",
                                "fail",
                                "An unexpected error interrupted this slide's audit.",
                                {"type": type(exc).__name__, "error": str(exc)},
                            )
                    if len(plan_slides) > actual_count:
                        for number in range(actual_count + 1, len(plan_slides) + 1):
                            checks.add(
                                f"slide.{number}.plan_entry",
                                "fail",
                                "Planned slide has no corresponding deck slide.",
                            )
                else:
                    checks.add(
                        "slides.count",
                        "fail",
                        "Slide count and slide-level audits cannot be compared because plan.slides is not an array.",
                        {"actual": actual_count, "planned": None},
                    )
        except Exception as exc:  # Package parsers expose several format-specific exception types.
            presentation = None
            checks.add(
                "deck.valid_pptx",
                "fail",
                "Deck failed PPTX/ZIP/XML validation.",
                {
                    "path": str(deck_path),
                    "type": type(exc).__name__,
                    "error": str(exc),
                },
            )
    if presentation is None:
        if not any(check["id"] == "deck.valid_pptx" for check in checks.checks):
            checks.add(
                "deck.valid_pptx",
                "fail",
                "Deck could not be opened for PPTX validation.",
            )
        if not any(check["id"] == "slides.count" for check in checks.checks):
            checks.add(
                "slides.count",
                "fail",
                "Actual slide count and slide-level checks are unavailable because the deck is invalid.",
                {"actual": None, "planned": len(plan_slides) if isinstance(plan_slides, list) else None},
            )

    audit_sources(checks, plan, plan_path)
    audit_render_report(
        checks,
        render_path,
        report["deck_sha256"],
        report["actual_slide_count"],
        required=args.require_render,
    )


def build_parser() -> JSONArgumentParser:
    """Construct the explicit command-line interface."""

    parser = JSONArgumentParser(
        description="Audit PPTX structure and plan/render consistency (not scientific correctness).",
        allow_abbrev=False,
    )
    parser.add_argument("--deck", required=True, help="PPTX deck to audit")
    parser.add_argument("--plan", required=True, help="Builder plan JSON")
    parser.add_argument("--render-report", help="Optional render-report.json from render_deck.py")
    parser.add_argument("--require-render", action="store_true", help="Fail when no real matching render report is supplied")
    parser.add_argument("--out", required=True, help="Output audit JSON path")
    return parser


def write_audit(path: Path, report: dict[str, Any]) -> None:
    """Atomically write strict JSON without overwriting through an output symlink."""

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as stream:
            temporary = stream.name
            json.dump(report, stream, indent=2, ensure_ascii=False, allow_nan=False)
            stream.write("\n")
        os.replace(temporary, path)
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the audit; return zero when there are no failed checks, even with warnings."""

    try:
        args = build_parser().parse_args(argv)
    except CLIError as exc:
        print(
            json.dumps(
                {
                    "status": "fail",
                    "errors": [{"code": "invalid_arguments", "message": str(exc)}],
                },
                ensure_ascii=False,
            ),
            file=sys.stderr,
        )
        return 2

    out_path = Path(args.out).expanduser().resolve(strict=False)
    protected_paths = [
        Path(args.deck).expanduser().resolve(strict=False),
        Path(args.plan).expanduser().resolve(strict=False),
    ]
    if args.render_report:
        protected_paths.append(Path(args.render_report).expanduser().resolve(strict=False))
    if out_path in protected_paths:
        error = {
            "code": "unsafe_output",
            "message": "Audit output must not overwrite the deck, plan, or render report.",
            "details": {"out": str(out_path)},
        }
        print(json.dumps({"status": "fail", "errors": [error]}, ensure_ascii=False), file=sys.stderr)
        return 2
    if out_path.exists() and not out_path.is_file():
        error = {
            "code": "invalid_output",
            "message": "Audit output exists but is not a regular file or symlink to one.",
            "details": {"out": str(out_path)},
        }
        print(json.dumps({"status": "fail", "errors": [error]}, ensure_ascii=False), file=sys.stderr)
        return 2

    report = new_report(args)
    checks = AuditChecks()
    try:
        execute_audit(args, report, checks)
    except Exception as exc:  # Last-resort guard: an audit failure must still be structured.
        checks.add(
            "audit.internal",
            "fail",
            "An unexpected error interrupted the audit.",
            {"type": type(exc).__name__, "error": str(exc)},
        )
    checks.extend_report(report)
    report["finished_at"] = utc_now()
    try:
        write_audit(out_path, report)
    except (OSError, ValueError) as exc:
        error = {
            "code": "audit_write_failed",
            "message": "The audit report could not be written.",
            "details": {"path": str(out_path), "error": str(exc)},
        }
        print(json.dumps({"status": "fail", "errors": [error]}, ensure_ascii=False), file=sys.stderr)
        return 1

    result = {
        "status": report["status"],
        "audit": str(out_path),
        "summary": report["summary"],
        "errors": report["errors"],
        "warnings": report["warnings"],
        "scope": report["audit_scope"],
    }
    print(
        json.dumps(result, ensure_ascii=False),
        file=sys.stderr if report["summary"]["fail"] else sys.stdout,
    )
    return 1 if report["summary"]["fail"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
