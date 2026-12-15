#!/usr/bin/env python3
"""Generate a hash-anchored, position- and shape-level diff between two PPTX files."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
from typing import Any, Iterator

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE


EMU_PER_INCH = 914400


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def inches(value: Any) -> float | None:
    return round(int(value) / EMU_PER_INCH, 6) if value is not None else None


def shape_text(shape: Any) -> str | None:
    if getattr(shape, "has_text_frame", False):
        return shape.text_frame.text
    if getattr(shape, "has_table", False):
        return "\n".join(
            "\t".join(cell.text for cell in row.cells)
            for row in shape.table.rows
        )
    return None


def alt_text(shape: Any) -> str | None:
    try:
        nodes = shape._element.xpath(".//p:cNvPr")
        values = [node.get("descr") for node in nodes if node.get("descr")]
        return values[0] if values else None
    except (AttributeError, ValueError):
        return None


def walk_shapes(shapes: Any, prefix: str = "") -> Iterator[tuple[str, Any]]:
    for index, shape in enumerate(shapes):
        path = f"{prefix}{index}"
        yield path, shape
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from walk_shapes(shape.shapes, prefix=f"{path}.")


def shape_record(shape: Any, path: str) -> dict[str, Any]:
    record: dict[str, Any] = {
        "shape_path": path,
        "shape_id": shape.shape_id,
        "name": shape.name,
        "shape_type": str(shape.shape_type),
        "geometry_inches": {
            key: inches(getattr(shape, key, None)) for key in ("left", "top", "width", "height")
        },
        "text": shape_text(shape),
        "alt_text": alt_text(shape),
        "is_placeholder": getattr(shape, "is_placeholder", False),
    }
    if record["is_placeholder"]:
        record["placeholder"] = {
            "idx": shape.placeholder_format.idx,
            "type": str(shape.placeholder_format.type),
        }
    if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
        try:
            record["image_sha256"] = sha256_bytes(shape.image.blob)
            record["crop"] = {
                side: getattr(shape, f"crop_{side}") for side in ("left", "top", "right", "bottom")
            }
        except (AttributeError, ValueError, KeyError) as exc:
            record["image_read_error"] = str(exc)
    return record


def title_text(slide: Any) -> str | None:
    title = slide.shapes.title
    if title is not None and getattr(title, "has_text_frame", False):
        return title.text_frame.text
    for shape in slide.shapes:
        if getattr(shape, "has_text_frame", False) and shape.name.casefold() in {"title", "slide title"}:
            return shape.text_frame.text
    return None


def notes_text(slide: Any) -> str | None:
    if not slide.has_notes_slide:
        return None
    frame = slide.notes_slide.notes_text_frame
    return frame.text if frame is not None else None


def slide_record(slide: Any, position: int) -> dict[str, Any]:
    layout = slide.slide_layout
    return {
        "position": position,
        "slide_part": str(slide.part.partname),
        "title": title_text(slide),
        "layout": {
            "name": layout.name,
            "part": str(layout.part.partname),
            "master_part": str(layout.slide_master.part.partname),
        },
        "notes": notes_text(slide),
        "shapes": [shape_record(shape, path) for path, shape in walk_shapes(slide.shapes)],
    }


def changed_fields(before: dict[str, Any], after: dict[str, Any], fields: list[str]) -> dict[str, Any]:
    return {
        field: {"before": before.get(field), "after": after.get(field)}
        for field in fields if before.get(field) != after.get(field)
    }


def compare_slide(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {
        "position": after["position"],
        "slide_id": None,
        "status": "modified",
        "before_slide_part": before["slide_part"],
        "after_slide_part": after["slide_part"],
        "title": after["title"],
        "layout": after["layout"],
        "changed_fields": changed_fields(before, after, ["title", "layout", "notes"]),
        "added_shapes": [],
        "removed_shapes": [],
        "modified_shapes": [],
    }
    before_shapes = {shape["shape_id"]: shape for shape in before["shapes"]}
    after_shapes = {shape["shape_id"]: shape for shape in after["shapes"]}
    paired_ids = {
        shape_id for shape_id in set(before_shapes) & set(after_shapes)
        if (
            before_shapes[shape_id]["name"] == after_shapes[shape_id]["name"]
            or (
                before_shapes[shape_id].get("is_placeholder")
                and after_shapes[shape_id].get("is_placeholder")
                and before_shapes[shape_id].get("placeholder") == after_shapes[shape_id].get("placeholder")
            )
        )
    }
    result["added_shapes"] = [shape for key, shape in after_shapes.items() if key not in paired_ids]
    result["removed_shapes"] = [shape for key, shape in before_shapes.items() if key not in paired_ids]
    fields = ["name", "shape_type", "geometry_inches", "text", "alt_text", "placeholder", "image_sha256", "crop"]
    for shape_id in sorted(paired_ids):
        old = before_shapes[shape_id]
        new = after_shapes[shape_id]
        differences = changed_fields(old, new, fields)
        if differences:
            result["modified_shapes"].append({
                "shape_id": shape_id,
                "before_shape_path": old["shape_path"],
                "after_shape_path": new["shape_path"],
                "name": new["name"],
                "changed_fields": differences,
            })
    if not result["changed_fields"] and not any(result[key] for key in ("added_shapes", "removed_shapes", "modified_shapes")):
        result["status"] = "unchanged"
    result["change_counts"] = {
        "added_shapes": len(result["added_shapes"]),
        "removed_shapes": len(result["removed_shapes"]),
        "modified_shapes": len(result["modified_shapes"]),
        "slide_metadata_fields": len(result["changed_fields"]),
    }
    return result


def write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.stem}.", suffix=".json", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
        os.replace(temporary_name, path)
    finally:
        if os.path.exists(temporary_name):
            os.unlink(temporary_name)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", required=True, help="Original deck or retained previous version")
    parser.add_argument("--after", required=True, help="Current editable deck")
    parser.add_argument("--plan", help="Optional current build plan for slide IDs")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    output = Path(args.out).expanduser().resolve(strict=False)
    report: dict[str, Any] = {
        "schema_version": "1.0",
        "status": "failed",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "before": {},
        "after": {},
        "slides": [],
        "summary": {},
        "errors": [],
        "scope": (
            "Position/shape/metadata diff only. It does not establish scientific correctness, "
            "visual quality, or whether a requested edit was justified."
        ),
    }
    try:
        before = Path(args.before).expanduser().resolve(strict=True)
        after = Path(args.after).expanduser().resolve(strict=True)
        protected = {before, after}
        if args.plan:
            protected.add(Path(args.plan).expanduser().resolve(strict=True))
        if output in protected:
            raise ValueError("diff output must not overwrite an input")
        if output.exists():
            raise ValueError("diff output already exists; choose a fresh versioned path")
        old_prs = Presentation(before)
        new_prs = Presentation(after)
        old_slides = [slide_record(slide, index) for index, slide in enumerate(old_prs.slides, 1)]
        new_slides = [slide_record(slide, index) for index, slide in enumerate(new_prs.slides, 1)]
        report["before"] = {"path": str(before), "sha256": sha256_file(before), "slide_count": len(old_slides)}
        report["after"] = {"path": str(after), "sha256": sha256_file(after), "slide_count": len(new_slides)}
        report["slide_dimensions"] = {
            "before_inches": [inches(old_prs.slide_width), inches(old_prs.slide_height)],
            "after_inches": [inches(new_prs.slide_width), inches(new_prs.slide_height)],
        }
        common = min(len(old_slides), len(new_slides))
        comparisons = [compare_slide(old_slides[index], new_slides[index]) for index in range(common)]
        for index in range(common, len(new_slides)):
            record = new_slides[index]
            comparisons.append({
                "position": record["position"], "slide_id": None, "status": "added",
                "before_slide_part": None, "after_slide_part": record["slide_part"],
                "title": record["title"], "layout": record["layout"],
                "added_shapes": record["shapes"], "removed_shapes": [], "modified_shapes": [],
                "changed_fields": {}, "change_counts": {"added_shapes": len(record["shapes"])},
            })
        for index in range(common, len(old_slides)):
            record = old_slides[index]
            comparisons.append({
                "position": record["position"], "slide_id": None, "status": "removed",
                "before_slide_part": record["slide_part"], "after_slide_part": None,
                "title": record["title"], "layout": record["layout"],
                "added_shapes": [], "removed_shapes": record["shapes"], "modified_shapes": [],
                "changed_fields": {}, "change_counts": {"removed_shapes": len(record["shapes"])},
            })
        if args.plan:
            plan = json.loads(Path(args.plan).expanduser().resolve(strict=True).read_text(encoding="utf-8"))
            planned = plan.get("slides", []) if isinstance(plan, dict) else []
            if isinstance(planned, list) and len(planned) == len(new_slides):
                for comparison, spec in zip(comparisons[:len(new_slides)], planned, strict=True):
                    comparison["slide_id"] = spec.get("id") if isinstance(spec, dict) else None
                    if isinstance(spec, dict):
                        comparison["evidence"] = spec.get("evidence", [])
        report["slides"] = comparisons
        report["summary"] = {
            status: sum(item["status"] == status for item in comparisons)
            for status in ("unchanged", "modified", "added", "removed")
        }
        report["summary"].update({
            "added_shapes": sum(len(item["added_shapes"]) for item in comparisons),
            "removed_shapes": sum(len(item["removed_shapes"]) for item in comparisons),
            "modified_shapes": sum(len(item["modified_shapes"]) for item in comparisons),
        })
        report["status"] = "complete"
    except Exception as exc:
        report["errors"].append({"code": "diff_failed", "message": str(exc), "type": type(exc).__name__})
    try:
        write_json(output, report)
    except OSError as exc:
        print(json.dumps({"status": "failed", "errors": [{"code": "report_write_failed", "message": str(exc)}]}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps({
        "status": report["status"], "output": str(output), "summary": report["summary"], "errors": report["errors"],
    }, ensure_ascii=False), file=sys.stdout if report["status"] == "complete" else sys.stderr)
    return 0 if report["status"] == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
