#!/usr/bin/env python3
"""Build or edit an academic PPTX using real template layouts and masters.

Requires python-pptx. New/adapted slides are created with the selected template
layout, so PowerPoint master/layout inheritance is retained. Edit mode opens
the actual starting deck and changes only slides listed in the plan. Adapt mode
uses the target template as the package base and requires source_slide mappings;
it records that content is reflowed rather than claiming byte-level preservation.

Usage:
  python3 build_deck.py --plan deck_plan.json --output /app/output/deck.pptx
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

try:
    import pptx
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import PP_PLACEHOLDER
    from pptx.util import Inches, Pt
    from PIL import Image
except ImportError as exc:
    print("build_deck: python-pptx>=1.0 and Pillow are required", file=sys.stderr)
    raise SystemExit(2) from exc


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def resolve(path_value: str, base: Path) -> Path:
    path = Path(path_value)
    return (base / path).resolve() if not path.is_absolute() else path.resolve()


def remove_all_slides(prs) -> None:
    # Used only for create/adapt modes, where template sample slides must not leak
    # into the deliverable. Layout and master parts remain intact.
    for slide_id in list(prs.slides._sldIdLst):
        prs.part.drop_rel(slide_id.rId)
        prs.slides._sldIdLst.remove(slide_id)


def select_layout(prs, spec: dict, slide_index: int):
    layouts = list(prs.slide_layouts)
    if "layout_index" in spec:
        index = int(spec["layout_index"])
        if not 0 <= index < len(layouts):
            raise ValueError(f"Slide {slide_index}: layout_index {index} outside 0..{len(layouts)-1}")
        return layouts[index]
    if spec.get("layout"):
        wanted = str(spec["layout"]).casefold()
        matches = [layout for layout in layouts if (layout.name or "").casefold() == wanted]
        if not matches:
            raise ValueError(f"Slide {slide_index}: layout {spec['layout']!r} not found; inspect actual layout names")
        return matches[0]
    preferred = ["Title Slide"] if slide_index == 1 else ["Title and Content", "Title, Content"]
    for name in preferred:
        match = next((layout for layout in layouts if (layout.name or "").casefold() == name.casefold()), None)
        if match is not None:
            return match
    if not layouts:
        raise ValueError("Template contains no slide layouts")
    return layouts[min(1, len(layouts) - 1)]


def placeholders(slide) -> list:
    return list(slide.placeholders)


def placeholder_by_idx(slide, idx: int):
    return next((shape for shape in placeholders(slide) if shape.placeholder_format.idx == idx), None)


def text_placeholder(slide, kinds: tuple) -> object | None:
    return next((shape for shape in placeholders(slide)
                 if shape.has_text_frame and shape.placeholder_format.type in kinds), None)


def set_text(shape, text: str | list[str]) -> None:
    frame = shape.text_frame
    frame.clear()
    lines = text if isinstance(text, list) else str(text).split("\n")
    if not lines:
        lines = [""]
    frame.paragraphs[0].text = str(lines[0])
    for line in lines[1:]:
        paragraph = frame.add_paragraph()
        paragraph.text = str(line)
        paragraph.level = 0


def add_textbox(slide, text, box: dict, font_size: float, bold=False, color=None):
    shape = slide.shapes.add_textbox(Inches(box["x"]), Inches(box["y"]),
                                     Inches(box["w"]), Inches(box["h"]))
    set_text(shape, text)
    for paragraph in shape.text_frame.paragraphs:
        for run in paragraph.runs:
            run.font.size = Pt(font_size)
            run.font.bold = bold
            if color:
                run.font.color.rgb = RGBColor.from_string(color)
    return shape


def estimate_text_risk(text: str, box: dict, font_size: float = 18) -> bool:
    """Conservative screening only; rendered inspection remains authoritative."""
    capacity = max(4, box["w"] * 72 / (font_size * 0.52))
    lines = 0
    for paragraph in str(text).split("\n"):
        weighted = sum(1.0 if ord(c) > 255 else 0.58 for c in paragraph)
        lines += max(1, math.ceil(weighted / capacity))
    available = max(1, math.floor(box["h"] * 72 / (font_size * 1.2)))
    return lines > available


def fill_slide(slide, spec: dict, prs, base: Path, warnings: list[str], number: int) -> dict:
    record = {"slide": number, "source_slide": spec.get("source_slide"),
              "layout": slide.slide_layout.name,
              "layout_part": str(slide.slide_layout.part.partname),
              "master_part": str(slide.slide_layout.slide_master.part.partname),
              "title": spec.get("title"), "evidence": spec.get("evidence", []),
              "figures": [], "fallbacks": []}
    title = spec.get("title")
    if title is not None:
        shape = slide.shapes.title or text_placeholder(
            slide, (PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE))
        if shape is None:
            box = {"x": 0.55, "y": 0.25, "w": prs.slide_width / 914400 - 1.1, "h": 0.6}
            add_textbox(slide, title, box, 26, bold=True)
            record["fallbacks"].append("No title placeholder; added a text box without changing the layout")
        else:
            set_text(shape, title)

    if spec.get("subtitle") is not None:
        shape = text_placeholder(slide, (PP_PLACEHOLDER.SUBTITLE,))
        if shape is None:
            record["fallbacks"].append("Subtitle placeholder absent; subtitle was not inserted")
            warnings.append(f"Slide {number}: requested subtitle has no subtitle placeholder")
        else:
            set_text(shape, spec["subtitle"])

    if spec.get("body") is not None:
        body = spec["body"]
        shape = text_placeholder(slide, (PP_PLACEHOLDER.BODY, PP_PLACEHOLDER.OBJECT))
        if shape is None:
            width = prs.slide_width / 914400
            box = {"x": 0.7, "y": 1.35, "w": width - 1.4, "h": prs.slide_height / 914400 - 2.2}
            shape = add_textbox(slide, body, box, 18)
            record["fallbacks"].append("No body/object placeholder; added a bounded 18 pt text box")
        else:
            set_text(shape, body)
        text = "\n".join(body) if isinstance(body, list) else str(body)
        box = {"w": shape.width / 914400, "h": shape.height / 914400}
        if estimate_text_risk(text, box):
            warnings.append(f"Slide {number}: possible body overflow at inherited/18 pt size; shorten or restructure, then inspect render")

    for idx_text, value in (spec.get("placeholder_text") or {}).items():
        shape = placeholder_by_idx(slide, int(idx_text))
        if shape is None or not shape.has_text_frame:
            raise ValueError(f"Slide {number}: placeholder idx {idx_text} does not exist or is not textual")
        set_text(shape, value)

    for figure_index, figure in enumerate(spec.get("figures", []), 1):
        image_path = resolve(figure["path"], base)
        if not image_path.is_file():
            raise ValueError(f"Slide {number}: figure source does not exist: {image_path}")
        box = figure.get("box_inches")
        if figure.get("placeholder_idx") is not None:
            placeholder = placeholder_by_idx(slide, int(figure["placeholder_idx"]))
            if placeholder is None:
                raise ValueError(f"Slide {number}: figure placeholder {figure['placeholder_idx']} is absent")
            box = {"x": placeholder.left / 914400, "y": placeholder.top / 914400,
                   "w": placeholder.width / 914400, "h": placeholder.height / 914400}
        if not box:
            raise ValueError(f"Slide {number}: figure needs box_inches or placeholder_idx")
        with Image.open(image_path) as image:
            iw, ih = image.size
        if iw <= 0 or ih <= 0:
            raise ValueError(f"Invalid image dimensions: {image_path}")
        fit = figure.get("fit", "contain")
        image_aspect, box_aspect = iw / ih, box["w"] / box["h"]
        if fit == "contain":
            if image_aspect > box_aspect:
                w, h = box["w"], box["w"] / image_aspect
            else:
                h, w = box["h"], box["h"] * image_aspect
            x, y = box["x"] + (box["w"] - w) / 2, box["y"] + (box["h"] - h) / 2
            picture = slide.shapes.add_picture(str(image_path), Inches(x), Inches(y), Inches(w), Inches(h))
            crop = [0, 0, 0, 0]
        elif fit == "cover":
            picture = slide.shapes.add_picture(str(image_path), Inches(box["x"]), Inches(box["y"]),
                                               Inches(box["w"]), Inches(box["h"]))
            if image_aspect > box_aspect:
                crop = (1 - box_aspect / image_aspect) / 2
                picture.crop_left = picture.crop_right = crop
                crop_record = [crop, 0, crop, 0]
            else:
                crop = (1 - image_aspect / box_aspect) / 2
                picture.crop_top = picture.crop_bottom = crop
                crop_record = [0, crop, 0, crop]
            crop = crop_record
        else:
            raise ValueError("Figure fit must be contain or cover")
        figure_record = {"path": str(image_path), "sha256": sha256(image_path),
                         "fit": fit, "box_inches": box, "native_pixels": [iw, ih],
                         "crop_ltrb": crop, "source": figure.get("source"),
                         "caption": figure.get("caption")}
        record["figures"].append(figure_record)
        if figure.get("caption"):
            caption_box = {"x": box["x"], "y": box["y"] + box["h"] + 0.03,
                           "w": box["w"], "h": 0.25}
            add_textbox(slide, figure["caption"], caption_box, 9)

    notes = spec.get("notes")
    evidence = spec.get("evidence", [])
    if notes or evidence:
        evidence_note = "\n".join(
            f"Evidence: {item.get('ref')}" + (f", p. {item['page']}" if item.get("page") else "")
            for item in evidence)
        notes_text = "\n".join(part for part in [str(notes or ""), evidence_note] if part)
        slide.notes_slide.notes_text_frame.text = notes_text
    if evidence and spec.get("show_evidence_on_slide", True):
        refs = "; ".join(str(item.get("ref")) + (f" p.{item['page']}" if item.get("page") else "")
                         for item in evidence)
        width = prs.slide_width / 914400
        height = prs.slide_height / 914400
        add_textbox(slide, "Sources: " + refs, {"x": 0.55, "y": height - 0.32,
                                               "w": width - 1.1, "h": 0.2}, 8)
    return record


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--evidence-out", type=Path)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    if plan.get("schema") != "academic-deck/v1":
        raise ValueError("Plan schema must be academic-deck/v1")
    mode = plan.get("mode", "create")
    if mode not in {"create", "edit", "adapt"}:
        raise ValueError("mode must be create, edit, or adapt")
    base = args.plan.parent
    template = resolve(plan["template"], base) if plan.get("template") else None
    source = resolve(plan["source_deck"], base) if plan.get("source_deck") else None
    if mode in {"create", "adapt"} and not template:
        raise ValueError(f"{mode} mode requires template")
    if mode in {"edit", "adapt"} and not source:
        raise ValueError(f"{mode} mode requires the actual source_deck")
    for path in [template, source]:
        if path and not path.is_file():
            raise ValueError(f"Input PPTX does not exist: {path}")

    prs = Presentation(str(source if mode == "edit" else template))
    if mode != "edit" and plan.get("remove_template_slides", True):
        remove_all_slides(prs)
    slides = plan.get("slides") or []
    if not slides:
        raise ValueError("Plan contains no slides")
    if mode == "edit" and len(slides) > len(prs.slides):
        raise ValueError("Edit plan addresses more slides than the starting deck contains")

    warnings: list[str] = []
    records: list[dict] = []
    for index, spec in enumerate(slides, 1):
        if mode == "edit":
            source_number = int(spec.get("source_slide", index))
            if not 1 <= source_number <= len(prs.slides):
                raise ValueError(f"Edit slide {index}: invalid source_slide {source_number}")
            slide = prs.slides[source_number - 1]
            record = fill_slide(slide, spec, prs, base, warnings, source_number)
        else:
            layout = select_layout(prs, spec, index)
            slide = prs.slides.add_slide(layout)
            record = fill_slide(slide, spec, prs, base, warnings, index)
            record["layout_requested"] = spec.get("layout", spec.get("layout_index", layout.name))
        records.append(record)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    prs.save(args.output)
    evidence_report = {
        "schema": "academic-deck-build/v1", "mode": mode,
        "template": str(template) if template else None,
        "template_sha256": sha256(template) if template else None,
        "source_deck": str(source) if source else None,
        "source_deck_sha256": sha256(source) if source else None,
        "output": str(args.output.resolve()), "output_sha256": sha256(args.output),
        "python_pptx_version": pptx.__version__, "slide_count": len(prs.slides),
        "planned_slide_count": len(slides), "unchanged_slide_numbers": [
            i for i in range(1, len(prs.slides) + 1)
            if i not in {record["slide"] for record in records}],
        "slides": records, "warnings": warnings,
        "limitations": ["Text overflow estimates are screening only; inspect actual PDF/PNG renders",
                        "Adapt mode reflows planned content into target layouts and does not claim byte-identical source preservation"],
    }
    evidence_path = args.evidence_out or args.output.with_suffix(".evidence.json")
    evidence_path.write_text(json.dumps(evidence_report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in evidence_report.items() if key != "slides"},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, KeyError, json.JSONDecodeError) as exc:
        print(f"build_deck: {exc}", file=sys.stderr)
        raise SystemExit(2)
