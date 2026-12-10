#!/usr/bin/env python3
"""Independently verify that an SVG edit changed only authorized targets.

Compares original and edited XML structurally (expanded names, sorted attributes,
non-whitespace text and children), not by byte identity. Removed elements must be
inside explicitly removed target subtrees; changed IDs are limited to targets and
their ancestors; added IDs are limited to relationship markers created by the
editor. The report proves ID-addressed preservation, not scientific correctness.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def signature(element: ET.Element):
    text = element.text if element.text and element.text.strip() else None
    return (element.tag, tuple(sorted(element.attrib.items())), text,
            tuple(signature(child) for child in list(element)))


def digest(element: ET.Element) -> str:
    return hashlib.sha256(repr(signature(element)).encode("utf-8")).hexdigest()


def indexed(root: ET.Element) -> dict[str, ET.Element]:
    result = {}
    for element in root.iter():
        eid = element.get("id")
        if eid:
            if eid in result:
                raise ValueError(f"Duplicate SVG id {eid!r}")
            result[eid] = element
    return result


def descendants(element: ET.Element) -> set[str]:
    return {e.get("id") for e in element.iter() if e.get("id")}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--original", required=True, type=Path)
    parser.add_argument("--edited", required=True, type=Path)
    parser.add_argument("--edits", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    original = ET.parse(args.original).getroot()
    edited = ET.parse(args.edited).getroot()
    operations = json.loads(args.edits.read_text(encoding="utf-8"))["edits"]
    before, after = indexed(original), indexed(edited)
    target_ids = {str(op["id"]) for op in operations}
    missing_targets = sorted(target_ids - set(before))
    if missing_targets:
        raise ValueError(f"Edit targets absent from original: {missing_targets}")

    parents = {child: parent for parent in original.iter() for child in list(parent)}
    allowed_changed = set(target_ids)
    for target_id in target_ids:
        current = before[target_id]
        while current in parents:
            current = parents[current]
            if current.get("id"):
                allowed_changed.add(current.get("id"))
    allowed_removed: set[str] = set()
    for op in operations:
        if op.get("action") == "remove":
            allowed_removed |= descendants(before[str(op["id"])])

    removed = set(before) - set(after)
    added = set(after) - set(before)
    unexpected_removed = sorted(removed - allowed_removed)
    unexpected_added = sorted(eid for eid in added if not eid.startswith("sf-"))
    changed = sorted(eid for eid in set(before) & set(after)
                     if digest(before[eid]) != digest(after[eid]))
    unexpected_changed = sorted(set(changed) - allowed_changed)
    errors = []
    if unexpected_removed:
        errors.append(f"Unauthorized removed IDs: {unexpected_removed}")
    if unexpected_added:
        errors.append(f"Unexpected added IDs: {unexpected_added}")
    if unexpected_changed:
        errors.append(f"Unauthorized changed IDs: {unexpected_changed}")
    no_op_targets = []
    for op in operations:
        eid = str(op["id"])
        if op.get("action") != "remove" and eid in before and eid in after:
            if digest(before[eid]) == digest(after[eid]):
                # An explicit no-op is valid but must be visible for review.
                no_op_targets.append(eid)

    report = {
        "schema": "svg-edit-preservation/v1", "ok": not errors,
        "original": str(args.original.resolve()), "edited": str(args.edited.resolve()),
        "target_ids": sorted(target_ids), "changed_ids": changed,
        "no_op_targets": no_op_targets,
        "removed_ids": sorted(removed), "added_marker_ids": sorted(added),
        "errors": errors,
        "scope": "Structural preservation of ID-addressed elements; visual and scientific review still required",
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, KeyError, ET.ParseError, json.JSONDecodeError) as exc:
        print(f"verify_edit: {exc}", file=sys.stderr)
        raise SystemExit(2)
