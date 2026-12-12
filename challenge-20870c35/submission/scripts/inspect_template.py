#!/usr/bin/env python3
"""Inventory actual PPTX masters, layouts, placeholders, theme, and slides."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
import zipfile
from typing import Any
import xml.etree.ElementTree as ET

from pptx import Presentation


A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
NS = {"a": A_NS}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def inches(value: Any) -> float | None:
    return round(int(value) / 914400, 6) if value is not None else None


def geometry(shape: Any) -> dict[str, float | None]:
    return {key: inches(getattr(shape, key)) for key in ("left", "top", "width", "height")}


def placeholder_record(shape: Any) -> dict[str, Any]:
    return {
        "idx": shape.placeholder_format.idx,
        "name": shape.name,
        "type": str(shape.placeholder_format.type),
        "has_text_frame": shape.has_text_frame,
        "geometry_inches": geometry(shape),
        "template_example_text": shape.text_frame.text[:500] if shape.has_text_frame else None,
    }


def slide_shape_record(shape: Any) -> dict[str, Any]:
    placeholder = None
    if shape.is_placeholder:
        placeholder = {"idx": shape.placeholder_format.idx, "type": str(shape.placeholder_format.type)}
    return {
        "shape_id": shape.shape_id,
        "name": shape.name,
        "shape_type": str(shape.shape_type),
        "placeholder": placeholder,
        "geometry_inches": geometry(shape),
        "text_excerpt": shape.text_frame.text[:500] if getattr(shape, "has_text_frame", False) else None,
    }


def layout_record(layout: Any, index: int | None = None) -> dict[str, Any]:
    return {
        "index": index,
        "name": layout.name,
        "part": str(layout.part.partname),
        "master_part": str(layout.slide_master.part.partname),
        "placeholders": [placeholder_record(shape) for shape in layout.placeholders],
    }


def theme_inventory(deck: Path) -> list[dict[str, Any]]:
    themes: list[dict[str, Any]] = []
    with zipfile.ZipFile(deck) as package:
        for member in sorted(name for name in package.namelist() if name.startswith("ppt/theme/") and name.endswith(".xml")):
            root = ET.fromstring(package.read(member))
            theme: dict[str, Any] = {"part": f"/{member}", "name": root.attrib.get("name"), "fonts": {}, "colors": {}}
            for kind in ("majorFont", "minorFont"):
                node = root.find(f".//a:{kind}", NS)
                if node is not None:
                    theme["fonts"][kind] = {
                        "latin": node.find("a:latin", NS).attrib.get("typeface") if node.find("a:latin", NS) is not None else None,
                        "east_asian": node.find("a:ea", NS).attrib.get("typeface") if node.find("a:ea", NS) is not None else None,
                        "complex_script": node.find("a:cs", NS).attrib.get("typeface") if node.find("a:cs", NS) is not None else None,
                    }
            scheme = root.find(".//a:clrScheme", NS)
            if scheme is not None:
                for child in scheme:
                    color = next(iter(child), None)
                    if color is not None:
                        theme["colors"][child.tag.rsplit("}", 1)[-1]] = {
                            "kind": color.tag.rsplit("}", 1)[-1],
                            "value": color.attrib.get("val", color.attrib.get("lastClr")),
                        }
            themes.append(theme)
    return themes


def inspect(deck: Path) -> dict[str, Any]:
    prs = Presentation(deck)
    layouts = list(prs.slide_layouts)
    slides = []
    for index, slide in enumerate(prs.slides, 1):
        title = slide.shapes.title.text_frame.text if slide.shapes.title is not None and slide.shapes.title.has_text_frame else None
        slides.append({
            "position": index,
            "slide_id": slide.slide_id,
            "part": str(slide.part.partname),
            "layout_name": slide.slide_layout.name,
            "layout_part": str(slide.slide_layout.part.partname),
            "title": title,
            "shape_count": len(slide.shapes),
            "shapes": [slide_shape_record(shape) for shape in slide.shapes],
            "has_notes": slide.has_notes_slide,
        })
    return {
        "schema_version": "1.0",
        "status": "complete",
        "input": {"path": str(deck), "sha256": sha256_file(deck)},
        "slide_dimensions_inches": {"width": inches(prs.slide_width), "height": inches(prs.slide_height)},
        "layout_index_scope": "Zero-based indices match python-pptx Presentation.slide_layouts and build_deck.py.",
        "masters": [{
            "part": str(master.part.partname),
            "layout_parts": [str(layout.part.partname) for layout in master.slide_layouts],
        } for master in prs.slide_masters],
        "layouts": [layout_record(layout, index) for index, layout in enumerate(layouts)],
        "slides": slides,
        "themes": theme_inventory(deck),
        "scope": "Template structure inventory only; example text and colors are not scientific evidence or a visual-quality judgment.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--force", action="store_true", help="Replace an existing inventory deliberately")
    args = parser.parse_args()
    deck = Path(args.input).expanduser().resolve(strict=False)
    output = Path(args.out).expanduser().resolve(strict=False)
    try:
        if output == deck:
            raise ValueError("inventory output must not overwrite the input deck")
        if output.exists() and not args.force:
            raise ValueError("inventory output exists; use --force deliberately")
        if not deck.is_file():
            raise ValueError(f"input deck is not a regular file: {deck}")
        report = inspect(deck)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"status": "complete", "output": str(output), "layouts": len(report["layouts"]), "slides": len(report["slides"])}, ensure_ascii=False))
        return 0
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, ET.ParseError) as exc:
        print(json.dumps({"status": "failed", "errors": [{"code": "inspect_failed", "message": str(exc)}]}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
