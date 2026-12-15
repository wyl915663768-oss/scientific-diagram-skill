#!/usr/bin/env python3
"""Build or adapt an evidence-annotated PPTX from a declarative JSON plan."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import re
import sys
import tempfile
from typing import Any

import PIL
from PIL import Image, UnidentifiedImageError
import pptx
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import PP_PLACEHOLDER
from pptx.enum.text import MSO_AUTO_SIZE
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.util import Inches, Pt

EMU_PER_INCH = 914400
SCOPE = (
    "Structural build audit only; not certification of scientific content, "
    "conclusions, evidence quality, visual appearance, or rendered output."
)


class DeckError(Exception):
    """A planned, structured build failure."""

    def __init__(self, code: str, message: str, **details: Any) -> None:
        super().__init__(message)
        self.record = {"code": code, "message": message, **details}


class CliParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise DeckError("CLI_ERROR", message)


def require(condition: bool, code: str, message: str, **details: Any) -> None:
    if not condition:
        raise DeckError(code, message, **details)


def absolute_path(value: str | os.PathLike[str], base: Path | None = None) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute() and base is not None:
        path = base / path
    return path.resolve(strict=False)


def plan_path(value: Any, base: Path, field: str) -> Path:
    require(isinstance(value, str) and bool(value.strip()), "INVALID_PATH", f"{field} must be a non-empty path")
    return absolute_path(value, base)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def require_string(value: Any, field: str, *, empty: bool = False) -> str:
    require(isinstance(value, str) and (empty or bool(value.strip())), "INVALID_TEXT", f"{field} must be a string" + ("" if empty else " with content"))
    return value


def validate_color(value: Any, field: str) -> None:
    if value is not None:
        require(isinstance(value, str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", value) is not None,
                "INVALID_COLOR", f"{field} must be #RRGGBB")


def validate_paragraphs(block: dict[str, Any], where: str) -> None:
    paragraphs = block.get("paragraphs")
    require(isinstance(paragraphs, list), "INVALID_PARAGRAPHS", f"{where}.paragraphs must be an array")
    for index, paragraph in enumerate(paragraphs):
        require(isinstance(paragraph, dict), "INVALID_PARAGRAPH", f"{where}.paragraphs[{index}] must be an object")
        require_string(paragraph.get("text"), f"{where}.paragraphs[{index}].text", empty=True)
        if "level" in paragraph:
            require(isinstance(paragraph["level"], int) and not isinstance(paragraph["level"], bool)
                    and 0 <= paragraph["level"] <= 8, "INVALID_LEVEL", f"{where} paragraph level must be 0..8")
        for key in ("bold", "italic"):
            if key in paragraph:
                require(isinstance(paragraph[key], bool), "INVALID_FORMAT", f"{where} {key} must be boolean")
        if "font_size" in paragraph:
            require(is_number(paragraph["font_size"]) and paragraph["font_size"] > 0,
                    "INVALID_FONT_SIZE", f"{where} font_size must be positive")
        if "font_family" in paragraph:
            require_string(paragraph["font_family"], f"{where}.font_family")
        validate_color(paragraph.get("color"), f"{where}.color")


def validate_box(item: dict[str, Any], where: str) -> None:
    for key in ("x", "y", "w", "h"):
        require(is_number(item.get(key)), "INVALID_COORDINATE", f"{where}.{key} must be a finite number")
    require(item["x"] >= 0 and item["y"] >= 0 and item["w"] > 0 and item["h"] > 0,
            "INVALID_COORDINATE", f"{where} must have non-negative x/y and positive w/h")


def inspect_image(path: Path) -> tuple[int, int, str | None]:
    require(path.is_file(), "MISSING_IMAGE", "Image file does not exist", path=str(path))
    try:
        with Image.open(path) as image:
            image.load()
            width, height = image.size
            image_format = image.format
    except (OSError, ValueError, UnidentifiedImageError) as exc:
        raise DeckError("INVALID_IMAGE", "Pillow could not decode image", path=str(path), reason=str(exc)) from exc
    require(width > 0 and height > 0, "INVALID_IMAGE", "Image has invalid dimensions", path=str(path))
    return width, height, image_format


def collect_input_paths(data: dict[str, Any], base: Path) -> set[Path]:
    paths: set[Path] = set()
    for key in ("template", "source_deck"):
        if isinstance(data.get(key), str) and data[key].strip():
            paths.add(absolute_path(data[key], base))
    sources = data.get("sources", [])
    if isinstance(sources, list):
        for source in sources:
            if isinstance(source, dict) and isinstance(source.get("path"), str) and source["path"].strip():
                paths.add(absolute_path(source["path"], base))
    slides = data.get("slides", [])
    if isinstance(slides, list):
        for slide in slides:
            if not isinstance(slide, dict):
                continue
            images = slide.get("images", [])
            if isinstance(images, list):
                for image in images:
                    if isinstance(image, dict) and isinstance(image.get("path"), str) and image["path"].strip():
                        paths.add(absolute_path(image["path"], base))
    return paths


def validate_plan(data: Any, base: Path) -> tuple[dict[str, Any], dict[str, Path], float]:
    require(isinstance(data, dict), "INVALID_PLAN", "Plan root must be a JSON object")
    require(data.get("schema_version") == "1.0", "INVALID_SCHEMA", "schema_version must be '1.0'")
    require_string(data.get("case_id"), "case_id")
    require(data.get("mode") in ("create", "adapt"), "INVALID_MODE", "mode must be create or adapt")
    audit = data.get("audit", {})
    require(isinstance(audit, dict), "INVALID_AUDIT", "audit must be an object")
    min_font = audit.get("min_font_pt", 12)
    require(is_number(min_font) and min_font > 0, "INVALID_MIN_FONT", "audit.min_font_pt must be positive")
    constraints = data.get("constraints", {})
    require(isinstance(constraints, dict), "INVALID_CONSTRAINTS", "constraints must be an object")
    for key in ("audience", "language"):
        if key in constraints:
            require_string(constraints[key], f"constraints.{key}")
    if "duration_seconds" in constraints:
        require(is_number(constraints["duration_seconds"]) and constraints["duration_seconds"] > 0,
                "INVALID_CONSTRAINTS", "constraints.duration_seconds must be positive")
    if "slide_count" in constraints:
        require(isinstance(constraints["slide_count"], int) and not isinstance(constraints["slide_count"], bool)
                and constraints["slide_count"] > 0, "INVALID_CONSTRAINTS", "constraints.slide_count must be a positive integer")
    sources: dict[str, Path] = {}
    require(isinstance(data.get("sources"), list), "INVALID_SOURCES", "sources must be an array")
    for index, source in enumerate(data["sources"]):
        require(isinstance(source, dict), "INVALID_SOURCE", f"sources[{index}] must be an object")
        source_id = require_string(source.get("id"), f"sources[{index}].id")
        require(source_id not in sources, "DUPLICATE_SOURCE_ID", "Duplicate source ID", source_id=source_id)
        sources[source_id] = plan_path(source.get("path"), base, f"sources[{index}].path")
    slides = data.get("slides")
    require(isinstance(slides, list) and bool(slides), "INVALID_SLIDES", "slides must be a non-empty array")
    if "slide_count" in constraints:
        require(constraints["slide_count"] == len(slides), "SLIDE_COUNT_MISMATCH",
                "constraints.slide_count differs from the plan", expected=constraints["slide_count"], actual=len(slides))
    slide_ids: set[str] = set()
    planned_seconds = 0.0
    for position, slide in enumerate(slides, 1):
        where = f"slides[{position - 1}]"
        require(isinstance(slide, dict), "INVALID_SLIDE", f"{where} must be an object")
        slide_id = require_string(slide.get("id"), f"{where}.id")
        require(slide_id not in slide_ids, "DUPLICATE_SLIDE_ID", "Duplicate slide ID", slide_id=slide_id)
        slide_ids.add(slide_id)
        require_string(slide.get("title"), f"{where}.title")
        require_string(slide.get("narrative_role"), f"{where}.narrative_role")
        require_string(slide.get("claim"), f"{where}.claim")
        require_string(slide.get("speaker_notes"), f"{where}.speaker_notes")
        require(is_number(slide.get("planned_seconds")) and slide["planned_seconds"] > 0,
                "INVALID_TIMING", f"{where}.planned_seconds must be positive", slide_id=slide_id)
        planned_seconds += float(slide["planned_seconds"])
        layout = slide.get("layout")
        if data["mode"] == "create":
            require((isinstance(layout, str) and bool(layout.strip())) or
                    (isinstance(layout, int) and not isinstance(layout, bool) and layout >= 0),
                    "INVALID_LAYOUT", f"{where}.layout must be a layout name or zero-based index")
        elif layout is not None:
            require((isinstance(layout, str) and bool(layout.strip())) or
                    (isinstance(layout, int) and not isinstance(layout, bool) and layout >= 0),
                    "INVALID_LAYOUT", f"{where}.layout must be a layout name or zero-based index")
        evidence = slide.get("evidence")
        require(isinstance(evidence, list) and bool(evidence), "INCOMPLETE_EVIDENCE",
                "Every slide requires at least one evidence entry", slide_id=slide_id)
        for ei, entry in enumerate(evidence):
            require(isinstance(entry, dict), "INCOMPLETE_EVIDENCE", f"{where}.evidence[{ei}] must be an object")
            source_id = require_string(entry.get("source_id"), f"{where}.evidence[{ei}].source_id")
            require(source_id in sources, "UNKNOWN_EVIDENCE_SOURCE", "Evidence references an unknown source",
                    slide_id=slide_id, source_id=source_id)
            require_string(entry.get("locator"), f"{where}.evidence[{ei}].locator")
            require_string(entry.get("supports"), f"{where}.evidence[{ei}].supports")
            require(entry.get("evidence_type") in {"figure", "table", "equation", "section", "data", "supplement", "other"},
                    "INVALID_EVIDENCE_TYPE", f"{where}.evidence[{ei}].evidence_type is invalid")
            require(entry.get("attribution") in {"current_work", "prior_work", "external_context", "computed_from_source", "unclear"},
                    "INVALID_ATTRIBUTION", f"{where}.evidence[{ei}].attribution is invalid")
            if "source_excerpt" in entry:
                require_string(entry["source_excerpt"], f"{where}.evidence[{ei}].source_excerpt")
        if "title_fallback" in slide:
            fallback = slide["title_fallback"]
            require(isinstance(fallback, dict), "INVALID_TITLE_FALLBACK", f"{where}.title_fallback must be an object")
            validate_box(fallback, f"{where}.title_fallback")
            require(is_number(fallback.get("font_size")) and fallback["font_size"] >= min_font,
                    "FONT_BELOW_MINIMUM", "Title fallback font is missing or below the minimum", slide_id=slide_id)
            require_string(fallback.get("font_family"), f"{where}.title_fallback.font_family")
            validate_color(fallback.get("color"), f"{where}.title_fallback.color")
        remove_shapes = slide.get("remove_shapes", [])
        require(isinstance(remove_shapes, list), "INVALID_SHAPE_REMOVAL", f"{where}.remove_shapes must be an array")
        if remove_shapes:
            require(data["mode"] == "adapt", "INVALID_SHAPE_REMOVAL", "Targeted shape removal is available only in adapt mode")
        for ri, request in enumerate(remove_shapes):
            require((isinstance(request, int) and not isinstance(request, bool)) or
                    (isinstance(request, str) and bool(request.strip())),
                    "INVALID_SHAPE_REMOVAL", f"{where}.remove_shapes[{ri}] must be a shape name or integer shape ID")
        for key in ("claim", "speaker_notes", "uncertainty"):
            if key in slide:
                require_string(slide[key], f"{where}.{key}", empty=True)
        for kind in ("blocks", "textboxes", "images"):
            require(isinstance(slide.get(kind, []), list), "INVALID_SLIDE", f"{where}.{kind} must be an array")
        for bi, block in enumerate(slide.get("blocks", [])):
            require(isinstance(block, dict), "INVALID_BLOCK", f"{where}.blocks[{bi}] must be an object")
            placeholder = block.get("placeholder", "body")
            require((isinstance(placeholder, int) and not isinstance(placeholder, bool)) or
                    (isinstance(placeholder, str) and bool(placeholder.strip())),
                    "INVALID_PLACEHOLDER", f"{where}.blocks[{bi}].placeholder must be a name or integer idx")
            if "optional" in block:
                require(isinstance(block["optional"], bool), "INVALID_BLOCK", "block.optional must be boolean")
            validate_paragraphs(block, f"{where}.blocks[{bi}]")
            for paragraph in block["paragraphs"]:
                if "font_size" in paragraph:
                    require(paragraph["font_size"] >= min_font, "FONT_BELOW_MINIMUM",
                            "Explicit font size is below audit minimum", slide_id=slide_id,
                            font_size=paragraph["font_size"], min_font_pt=min_font)
        for ti, textbox in enumerate(slide.get("textboxes", [])):
            where_box = f"{where}.textboxes[{ti}]"
            require(isinstance(textbox, dict), "INVALID_TEXTBOX", f"{where_box} must be an object")
            require_string(textbox.get("id"), f"{where_box}.id")
            require_string(textbox.get("text"), f"{where_box}.text", empty=True)
            validate_box(textbox, where_box)
            require(is_number(textbox.get("font_size")) and textbox["font_size"] > 0,
                    "MISSING_FONT_METADATA", f"{where_box}.font_size is required and must be positive")
            require(textbox["font_size"] >= min_font, "FONT_BELOW_MINIMUM", "Textbox font is below audit minimum",
                    slide_id=slide_id, font_size=textbox["font_size"], min_font_pt=min_font)
            require_string(textbox.get("font_family"), f"{where_box}.font_family")
            for key in ("bold", "italic"):
                if key in textbox:
                    require(isinstance(textbox[key], bool), "INVALID_FORMAT", f"{where_box}.{key} must be boolean")
            validate_color(textbox.get("color"), f"{where_box}.color")
        for ii, image in enumerate(slide.get("images", [])):
            where_image = f"{where}.images[{ii}]"
            require(isinstance(image, dict), "INVALID_IMAGE", f"{where_image} must be an object")
            require_string(image.get("id"), f"{where_image}.id")
            plan_path(image.get("path"), base, f"{where_image}.path")
            validate_box(image, where_image)
            require(image.get("fit") in ("contain", "cover"), "INVALID_IMAGE_FIT", f"{where_image}.fit must be contain or cover")
            image_source = require_string(image.get("source_id"), f"{where_image}.source_id")
            require(image_source in sources, "UNKNOWN_IMAGE_SOURCE", "Image references an undeclared source", slide_id=slide_id, source_id=image_source)
            image_locator = require_string(image.get("locator"), f"{where_image}.locator")
            require(any(entry["source_id"] == image_source and entry["locator"] == image_locator for entry in evidence),
                    "IMAGE_EVIDENCE_MISMATCH", "Image source_id/locator must exactly match one slide evidence entry",
                    slide_id=slide_id, source_id=image_source, locator=image_locator)
            for key in ("alt_text", "caption"):
                if key in image:
                    require_string(image[key], f"{where_image}.{key}", empty=True)
    if "duration_seconds" in constraints:
        require(planned_seconds <= constraints["duration_seconds"] + 1e-7, "TIME_BUDGET_EXCEEDED",
                "Planned slide timings exceed the available presentation duration",
                planned_seconds=planned_seconds, duration_seconds=constraints["duration_seconds"])
    return data, sources, float(min_font)


def resolve_layout(prs: Presentation, requested: str | int) -> Any:
    layouts = prs.slide_layouts
    if isinstance(requested, int):
        require(requested < len(layouts), "MISSING_LAYOUT", "Layout index is out of range", layout=requested)
        return layouts[requested]
    for layout in layouts:
        if layout.name == requested:
            return layout
    raise DeckError("MISSING_LAYOUT", "Requested layout does not exist", layout=requested,
                    available_layouts=[layout.name for layout in layouts])


def check_adapt_layout(prs: Presentation, slide: Any, requested: str | int) -> None:
    actual = slide.slide_layout
    if isinstance(requested, int):
        require(requested < len(prs.slide_layouts), "MISSING_LAYOUT", "Layout index is out of range", layout=requested)
        expected = prs.slide_layouts[requested]
        require(expected.part == actual.part, "LAYOUT_MISMATCH", "Adaptive slide layout index differs from expected",
                expected=expected.name, actual=actual.name)
    else:
        require(actual.name == requested, "LAYOUT_MISMATCH", "Adaptive slide layout name differs from expected",
                expected=requested, actual=actual.name)


def placeholder_by_request(slide: Any, request: str | int) -> Any | None:
    placeholders = list(slide.placeholders)
    if isinstance(request, int):
        return next((shape for shape in placeholders if shape.placeholder_format.idx == request), None)
    exact = next((shape for shape in placeholders if shape.name == request), None)
    if exact is not None:
        return exact
    special = request.casefold()
    if special == "title":
        return title_placeholder(slide)
    if special == "subtitle":
        return next((shape for shape in placeholders
                     if shape.placeholder_format.type == PP_PLACEHOLDER.SUBTITLE), None)
    if special == "body":
        return next((shape for shape in placeholders
                     if shape.placeholder_format.type in (PP_PLACEHOLDER.BODY, PP_PLACEHOLDER.OBJECT)
                     and shape.placeholder_format.type not in
                     (PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE, PP_PLACEHOLDER.SUBTITLE)), None)
    return None


def title_placeholder(slide: Any) -> Any | None:
    if slide.shapes.title is not None:
        return slide.shapes.title
    placeholders = list(slide.placeholders)
    return (next((shape for shape in placeholders
                  if shape.placeholder_format.type in (PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE)), None)
            or next((shape for shape in placeholders if shape.name.casefold() in {"title", "slide title"}), None))


def prepare_text_frame(shape: Any) -> Any:
    require(shape.has_text_frame, "PLACEHOLDER_HAS_NO_TEXT_FRAME", "Selected shape has no text frame", shape=shape.name)
    frame = shape.text_frame
    frame.clear()  # Keep one real paragraph and remove template/example text.
    frame.word_wrap = True
    frame.auto_size = MSO_AUTO_SIZE.NONE
    return frame


def set_title(slide: Any, spec: dict[str, Any], prs: Presentation) -> tuple[Any, dict[str, Any]]:
    shape = title_placeholder(slide)
    if shape is None:
        fallback = spec.get("title_fallback")
        require(fallback is not None, "MISSING_TITLE_PLACEHOLDER",
                "Slide has no title placeholder; provide an explicit title_fallback", slide_id=spec["id"])
        add_textbox(slide, prs, dict(fallback, id="title-fallback", text=spec["title"]))
        shape = slide.shapes[-1]
        shape.name = "Title"
        return shape, {"used": True, "font_size": fallback["font_size"], "font_family": fallback["font_family"],
                       "inheritance_loss": "Title is a named textbox, not a title placeholder"}
    prepare_text_frame(shape).text = spec["title"]
    return shape, {"used": False}


def actual_title_shape(slide: Any) -> Any | None:
    placeholder = title_placeholder(slide)
    if placeholder is not None:
        return placeholder
    return next((shape for shape in slide.shapes if getattr(shape, "has_text_frame", False)
                 and shape.name.casefold() in {"title", "slide title"}), None)


def remove_targeted_shapes(slide: Any, requests: list[Any], slide_id: str) -> list[dict[str, Any]]:
    removed: list[dict[str, Any]] = []
    for request in requests:
        matches = [shape for shape in slide.shapes
                   if (shape.shape_id == request if isinstance(request, int) else shape.name == request)]
        require(len(matches) == 1, "SHAPE_REMOVAL_NOT_UNIQUE",
                "Each removal target must match exactly one existing shape by name or shape ID",
                slide_id=slide_id, request=request, matches=len(matches))
        shape = matches[0]
        removed.append({"request": request, "shape_id": shape.shape_id, "name": shape.name})
        element = shape._element
        element.getparent().remove(element)
    return removed


def apply_run_format(run: Any, spec: dict[str, Any]) -> None:
    font = run.font
    if "bold" in spec:
        font.bold = spec["bold"]
    if "italic" in spec:
        font.italic = spec["italic"]
    if "font_size" in spec:
        font.size = Pt(spec["font_size"])
    if "font_family" in spec:
        font.name = spec["font_family"]
    if spec.get("color") is not None:
        font.color.rgb = RGBColor.from_string(spec["color"][1:])


def apply_block(slide: Any, block: dict[str, Any], slide_id: str, block_index: int,
                warnings: list[dict[str, Any]]) -> dict[str, Any] | None:
    request = block.get("placeholder", "body")
    shape = placeholder_by_request(slide, request)
    if shape is None:
        details = {"slide_id": slide_id, "block_index": block_index, "placeholder": request}
        if block.get("optional", False):
            warnings.append({"code": "MISSING_PLACEHOLDER", **details,
                             "message": "Optional placeholder absent; block skipped without content substitution",
                             "action": "skipped"})
            return None
        raise DeckError("MISSING_PLACEHOLDER", "Requested placeholder does not exist", **details)
    frame = prepare_text_frame(shape)
    for index, spec in enumerate(block["paragraphs"]):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        if "level" in spec:
            paragraph.level = spec["level"]
        run = paragraph.add_run()
        run.text = spec["text"]
        apply_run_format(run, spec)
    return {"kind": "title" if shape == title_placeholder(slide) else "placeholder",
            "requested": request, "name": shape.name, "idx": shape.placeholder_format.idx,
            "type": str(shape.placeholder_format.type), "block_index": block_index}


def check_in_slide(box: dict[str, Any], prs: Presentation, where: str) -> None:
    width = prs.slide_width / EMU_PER_INCH
    height = prs.slide_height / EMU_PER_INCH
    require(box["x"] + box["w"] <= width + 1e-7 and box["y"] + box["h"] <= height + 1e-7,
            "OUT_OF_SLIDE", f"{where} extends beyond slide bounds",
            bounds_inches={"width": width, "height": height}, box={key: box[key] for key in ("x", "y", "w", "h")})


def add_textbox(slide: Any, prs: Presentation, spec: dict[str, Any]) -> dict[str, Any]:
    check_in_slide(spec, prs, f"textbox {spec['id']}")
    shape = slide.shapes.add_textbox(Inches(spec["x"]), Inches(spec["y"]), Inches(spec["w"]), Inches(spec["h"]))
    frame = prepare_text_frame(shape)
    lines = spec["text"].split("\n")
    for index, line in enumerate(lines):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        run = paragraph.add_run()
        run.text = line
        apply_run_format(run, spec)
    return {"id": spec["id"], "box_inches": {key: spec[key] for key in ("x", "y", "w", "h")},
            "font_size": spec["font_size"], "font_family": spec["font_family"]}


def add_image(slide: Any, prs: Presentation, spec: dict[str, Any], path: Path,
              dimensions: tuple[int, int, str | None]) -> dict[str, Any]:
    check_in_slide(spec, prs, f"image {spec['id']}")
    pixel_width, pixel_height, image_format = dimensions
    x, y, w, h = (spec[key] for key in ("x", "y", "w", "h"))
    crop: dict[str, float] = {}
    if spec["fit"] == "contain":
        scale = min(w / pixel_width, h / pixel_height)
        out_w, out_h = pixel_width * scale, pixel_height * scale
        out_x, out_y = x + (w - out_w) / 2, y + (h - out_h) / 2
    else:
        out_x, out_y, out_w, out_h = x, y, w, h
        image_ratio = pixel_width / pixel_height
        box_ratio = w / h
        if image_ratio > box_ratio:
            amount = (1 - box_ratio / image_ratio) / 2
            crop = {"left": amount, "right": amount}
        elif image_ratio < box_ratio:
            amount = (1 - image_ratio / box_ratio) / 2
            crop = {"top": amount, "bottom": amount}
    picture = slide.shapes.add_picture(str(path), Inches(out_x), Inches(out_y), Inches(out_w), Inches(out_h))
    for side, amount in crop.items():
        setattr(picture, f"crop_{side}", amount)
    if spec.get("alt_text") is not None:
        nodes = picture._element.xpath("./p:nvPicPr/p:cNvPr")
        require(len(nodes) == 1, "ALT_TEXT_ERROR", "Could not locate picture cNvPr")
        nodes[0].set("descr", spec["alt_text"])
    return {"id": spec["id"], "path": str(path), "source_id": spec["source_id"], "locator": spec["locator"],
            "fit": spec["fit"], "pixel_size": [pixel_width, pixel_height],
            "format": image_format, "requested_box_inches": {key: spec[key] for key in ("x", "y", "w", "h")},
            "placed_box_inches": {"x": out_x, "y": out_y, "w": out_w, "h": out_h},
            "symmetric_crop": crop, "alt_text": spec.get("alt_text"), "caption": spec.get("caption")}


def notes_text(slide: dict[str, Any]) -> str:
    lines = [f"Slide-ID: {slide['id']}", f"Narrative-Role: {slide['narrative_role']}",
             f"Planned-Seconds: {slide['planned_seconds']}"]
    if "claim" in slide:
        lines.append(f"Claim: {slide['claim']}")
    if "speaker_notes" in slide:
        lines.append(f"Speaker notes: {slide['speaker_notes']}")
    for evidence in slide["evidence"]:
        lines.append(f"Evidence: {evidence['source_id']} | {evidence['locator']} | {evidence['supports']}")
        lines.append(f"Evidence-Type: {evidence['evidence_type']} | Attribution: {evidence['attribution']}")
        if evidence.get("source_excerpt"):
            lines.append(f"Source-Excerpt: {evidence['source_excerpt']}")
    if "uncertainty" in slide:
        lines.append(f"Uncertainty: {slide['uncertainty']}")
    return "\n".join(lines)


def layout_record(slide: Any) -> dict[str, str]:
    layout = slide.slide_layout
    return {"name": layout.name, "part": str(layout.part.partname),
            "master_part": str(layout.slide_master.part.partname)}


def remove_example_slides(prs: Presentation) -> None:
    # Required python-pptx private API: remove slide IDs and their relationships only.
    for slide_id in list(prs.slides._sldIdLst):
        prs.part.drop_rel(slide_id.rId)
        prs.slides._sldIdLst.remove(slide_id)


def verify_deck(path: Path, plan: dict[str, Any], expected_layouts: list[dict[str, str]]) -> None:
    reopened = Presentation(path)
    require(len(reopened.slides) == len(plan["slides"]), "VERIFY_SLIDE_COUNT", "Reopened slide count differs")
    for index, (slide, spec) in enumerate(zip(reopened.slides, plan["slides"], strict=True)):
        expected_notes = notes_text(spec)
        require(slide.has_notes_slide and slide.notes_slide.notes_text_frame.text == expected_notes,
                "VERIFY_NOTES", "Notes missing or changed after save", slide_id=spec["id"])
        title = actual_title_shape(slide)
        require(title is not None and title.text_frame.text == spec["title"], "VERIFY_TITLE",
                "Title missing or changed after save", slide_id=spec["id"])
        actual_layout = layout_record(slide)
        require(actual_layout == expected_layouts[index], "VERIFY_LAYOUT", "Layout changed after save",
                slide_id=spec["id"], expected=expected_layouts[index], actual=actual_layout)
        related_layout = slide.part.part_related_by(RT.SLIDE_LAYOUT)
        require(related_layout == slide.slide_layout.part and slide.slide_layout.slide_master is not None,
                "VERIFY_RELATIONSHIPS", "Slide lacks real layout/master relationships", slide_id=spec["id"])


def save_and_verify(prs: Presentation, output: Path, plan: dict[str, Any],
                    layouts: list[dict[str, str]]) -> str:
    output.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{output.stem}.", suffix=".pptx", dir=output.parent)
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        prs.save(temporary)
        verify_deck(temporary, plan, layouts)
        digest = sha256_file(temporary)
        os.replace(temporary, output)
        return digest
    finally:
        if temporary.exists():
            temporary.unlink()


def hash_sources(data: dict[str, Any], sources: dict[str, Path], report: dict[str, Any]) -> None:
    records = []
    report["sources"] = records
    for spec in data["sources"]:
        path = sources[spec["id"]]
        record: dict[str, Any] = {"id": spec["id"], "path": str(path), "exists": path.is_file(),
                                  "requested_sha256": spec.get("sha256")}
        records.append(record)
        require(path.is_file(), "MISSING_SOURCE", "Declared evidence source does not exist", source_id=spec["id"], path=str(path))
        record["sha256"] = sha256_file(path)
        if spec.get("sha256") is not None:
            expected = require_string(spec["sha256"], f"source {spec['id']} sha256")
            require(re.fullmatch(r"[0-9A-Fa-f]{64}", expected) is not None,
                    "INVALID_SOURCE_HASH", "Source sha256 must contain 64 hexadecimal characters", source_id=spec["id"])
            require(record["sha256"].lower() == expected.lower(), "SOURCE_HASH_MISMATCH",
                    "Declared evidence source hash does not match", source_id=spec["id"])
            record["sha256_verified"] = True


def build(data: dict[str, Any], plan_file: Path, output: Path, report: dict[str, Any]) -> None:
    base = plan_file.parent
    data, source_paths, min_font = validate_plan(data, base)
    report.update({"case_id": data["case_id"], "mode": data["mode"], "audit": {"min_font_pt": min_font},
                   "constraints": data.get("constraints", {}),
                   "planned_seconds": sum(slide["planned_seconds"] for slide in data["slides"])})
    input_key = "template" if data["mode"] == "create" else "source_deck"
    input_deck = plan_path(data.get(input_key), base, input_key)
    require(input_deck.is_file(), "MISSING_TEMPLATE" if input_key == "template" else "MISSING_SOURCE_DECK",
            f"{input_key} file does not exist", path=str(input_deck))
    report["input"] = {input_key: {"path": str(input_deck), "sha256": sha256_file(input_deck)}}
    hash_sources(data, source_paths, report)
    image_info: dict[tuple[int, int], tuple[Path, tuple[int, int, str | None]]] = {}
    for si, slide in enumerate(data["slides"]):
        for ii, image in enumerate(slide.get("images", [])):
            path = plan_path(image["path"], base, "image path")
            image_info[(si, ii)] = (path, inspect_image(path))
    try:
        prs = Presentation(input_deck)
    except Exception as exc:
        raise DeckError("INVALID_DECK", "python-pptx could not open the input deck", path=str(input_deck), reason=str(exc)) from exc
    if data["mode"] == "adapt":
        require(len(prs.slides) == len(data["slides"]), "SLIDE_COUNT_MISMATCH",
                "Adaptive plan slide count must match source deck", source_count=len(prs.slides), plan_count=len(data["slides"]))
        for slide, spec in zip(prs.slides, data["slides"], strict=True):
            if spec.get("layout") is not None:
                check_adapt_layout(prs, slide, spec["layout"])
    else:
        requested_layouts = [resolve_layout(prs, slide["layout"]) for slide in data["slides"]]
        remove_example_slides(prs)
    slide_records: list[dict[str, Any]] = []
    layouts: list[dict[str, str]] = []
    for si, spec in enumerate(data["slides"]):
        slide = prs.slides[si] if data["mode"] == "adapt" else prs.slides.add_slide(requested_layouts[si])
        removed = remove_targeted_shapes(slide, spec.get("remove_shapes", []), spec["id"])
        title, title_fallback = set_title(slide, spec, prs)
        record: dict[str, Any] = {"position": si + 1, "id": spec["id"], "title_shape": title.name,
                                  "title_fallback": title_fallback, "removed_shapes": removed,
                                  "layout": layout_record(slide), "placeholders_used": [],
                                  "explicit_textboxes": [], "images": []}
        layouts.append(record["layout"])
        for bi, block in enumerate(spec.get("blocks", [])):
            used = apply_block(slide, block, spec["id"], bi, report["warnings"])
            if used is not None:
                record["placeholders_used"].append(used)
        for textbox in spec.get("textboxes", []):
            record["explicit_textboxes"].append(add_textbox(slide, prs, textbox))
        for ii, image in enumerate(spec.get("images", [])):
            path, dimensions = image_info[(si, ii)]
            record["images"].append(add_image(slide, prs, image, path, dimensions))
        expected_notes = notes_text(spec)
        slide.notes_slide.notes_text_frame.text = expected_notes
        record["notes_present"] = bool(slide.notes_slide.notes_text_frame.text)
        slide_records.append(record)
    report["slide_count"] = len(prs.slides)
    report["slides"] = slide_records
    report["layouts"] = layouts
    report["placeholders_used"] = [dict(item, slide_id=record["id"]) for record in slide_records
                                    for item in record["placeholders_used"]]
    report["explicit_textboxes"] = [dict(item, slide_id=record["id"]) for record in slide_records
                                    for item in record["explicit_textboxes"]]
    report["images"] = [dict(item, slide_id=record["id"]) for record in slide_records for item in record["images"]]
    digest = save_and_verify(prs, output, data, layouts)
    report["output"] = {"path": str(output), "sha256": digest}
    report["verification"] = {"reopened": True, "slide_count": len(data["slides"]),
                              "titles_layouts_notes_and_relations_verified": True}
    report["status"] = "complete"


def write_json_atomic(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.stem}.", suffix=".json", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        os.replace(temporary_name, path)
    finally:
        if os.path.exists(temporary_name):
            os.unlink(temporary_name)


def new_report() -> dict[str, Any]:
    return {"status": "failed", "case_id": None, "mode": None, "scope": SCOPE,
            "dependencies": {"python": platform.python_version(), "python-pptx": pptx.__version__,
                             "Pillow": PIL.__version__}, "warnings": [], "errors": []}


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = CliParser(description=__doc__)
    parser.add_argument("--plan", required=True, help="UTF-8 build plan JSON")
    parser.add_argument("--output", required=True, help="Destination PPTX")
    parser.add_argument("--report", help="Build report JSON (default: OUTPUT.build-report.json)")
    parser.add_argument("--force", action="store_true", help="Permit replacing output and report, never inputs")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    report = new_report()
    state = {"report_safe": False}
    report_file: Path | None = None
    try:
        args = parse_args(argv)
        plan_file = absolute_path(args.plan)
        output = absolute_path(args.output)
        report_file = absolute_path(args.report) if args.report else Path(f"{output}.build-report.json")
        require(report_file not in (plan_file, output), "PROTECTED_INPUT",
                "Report must be distinct from plan and output paths")
        require(args.force or not report_file.exists(), "REPORT_EXISTS", "Report exists; use --force or another path",
                path=str(report_file))
        try:
            with plan_file.open("r", encoding="utf-8") as stream:
                data = json.load(stream)
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise DeckError("INVALID_PLAN_JSON", "Could not read UTF-8 plan JSON", path=str(plan_file), reason=str(exc)) from exc
        if isinstance(data, dict):
            protected = collect_input_paths(data, plan_file.parent) | {plan_file}
            require(report_file not in protected, "PROTECTED_INPUT",
                    "Report must never overwrite plan, template, source deck, sources, or source images")
            if isinstance(data.get("case_id"), str):
                report["case_id"] = data["case_id"]
            if data.get("mode") in ("create", "adapt"):
                report["mode"] = data["mode"]
        state["report_safe"] = True
        if isinstance(data, dict):
            require(output not in protected, "PROTECTED_INPUT",
                    "Output must never overwrite plan, template, source deck, sources, or source images")
        require(output != plan_file, "PROTECTED_INPUT", "Output must not overwrite the plan")
        require(output != report_file, "INVALID_OUTPUT", "Output and report paths must differ")
        require(args.force or not output.exists(), "OUTPUT_EXISTS", "Output exists; use --force or another path", path=str(output))
        require(not output.is_dir() and not report_file.is_dir(), "INVALID_OUTPUT", "Output/report cannot be directories")
        report["output"] = {"path": str(output)}
        build(data, plan_file, output, report)
    except DeckError as exc:
        report["errors"].append(exc.record)
    except Exception as exc:  # Keep unexpected failures structured and retain the report when safe.
        report["errors"].append({"code": "INTERNAL_ERROR", "message": str(exc), "exception": type(exc).__name__})
    report["status"] = "failed" if report["errors"] else report["status"]
    if report_file is not None and state["report_safe"]:
        try:
            write_json_atomic(report_file, report)
        except OSError as exc:
            print(json.dumps({"status": "failed", "code": "REPORT_WRITE_ERROR", "message": str(exc)}), file=sys.stderr)
            return 1
    result = {"status": report["status"], "case_id": report.get("case_id"), "errors": report["errors"],
              "warnings": report["warnings"], "report": str(report_file) if report_file else None}
    success = report["status"] == "complete" and not report["errors"]
    print(json.dumps(result, ensure_ascii=False), file=sys.stdout if success else sys.stderr)
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
