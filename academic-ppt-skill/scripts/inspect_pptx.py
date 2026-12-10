#!/usr/bin/env python3
"""Inspect PPTX master/layout inheritance and placeholders using only stdlib.

The report is derived from OOXML relationships, not from filenames alone. It
records slide -> layout -> master chains, placeholder ids and geometry, theme
fonts/colours, notes relationships, and missing relationship targets.

Usage: python3 inspect_pptx.py --input template-or-deck.pptx --out report.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import posixpath
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

P = "http://schemas.openxmlformats.org/presentationml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PR = "http://schemas.openxmlformats.org/package/2006/relationships"
NS = {"p": P, "a": A, "r": R, "pr": PR}
EMU_PER_INCH = 914400


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def parse(zf: zipfile.ZipFile, path: str) -> ET.Element:
    return ET.fromstring(zf.read(path))


def rels_path(part: str) -> str:
    return posixpath.join(posixpath.dirname(part), "_rels", posixpath.basename(part) + ".rels")


def relationships(zf: zipfile.ZipFile, part: str) -> dict[str, dict]:
    path = rels_path(part)
    if path not in zf.namelist():
        return {}
    result = {}
    for rel in parse(zf, path).findall("pr:Relationship", NS):
        target = rel.get("Target", "")
        if rel.get("TargetMode") != "External":
            target = posixpath.normpath(posixpath.join(posixpath.dirname(part), target))
        result[rel.get("Id")] = {"type": rel.get("Type"), "target": target,
                                 "external": rel.get("TargetMode") == "External"}
    return result


def relationship_of(rels: dict, suffix: str) -> dict | None:
    return next((rel for rel in rels.values() if (rel.get("type") or "").endswith(suffix)), None)


def geometry(shape: ET.Element) -> dict | None:
    xfrm = shape.find("p:spPr/a:xfrm", NS)
    if xfrm is None:
        return None
    off, ext = xfrm.find("a:off", NS), xfrm.find("a:ext", NS)
    if off is None or ext is None:
        return None
    return {key: round(int(value) / EMU_PER_INCH, 4) for key, value in {
        "x": off.get("x"), "y": off.get("y"), "w": ext.get("cx"), "h": ext.get("cy")}.items()}


def placeholders(root: ET.Element) -> list[dict]:
    result = []
    for shape in root.findall(".//p:sp", NS):
        ph = shape.find("p:nvSpPr/p:nvPr/p:ph", NS)
        if ph is None:
            continue
        name_node = shape.find("p:nvSpPr/p:cNvPr", NS)
        result.append({
            "shape_name": name_node.get("name") if name_node is not None else None,
            "type": ph.get("type", "body"), "idx": int(ph.get("idx", "0")),
            "orientation": ph.get("orient"), "size": ph.get("sz"),
            "geometry_inches": geometry(shape),
        })
    return result


def theme_info(zf: zipfile.ZipFile, path: str) -> dict:
    root = parse(zf, path)
    result = {"path": path, "fonts": {}, "colors": {}}
    for level in ("majorFont", "minorFont"):
        node = root.find(f".//a:fontScheme/a:{level}", NS)
        if node is not None:
            result["fonts"][level] = {
                "latin": (node.find("a:latin", NS).get("typeface") if node.find("a:latin", NS) is not None else None),
                "east_asian": (node.find("a:ea", NS).get("typeface") if node.find("a:ea", NS) is not None else None),
            }
    scheme = root.find(".//a:clrScheme", NS)
    if scheme is not None:
        for child in scheme:
            name = child.tag.rsplit("}", 1)[-1]
            color = child.find("a:srgbClr", NS)
            system = child.find("a:sysClr", NS)
            result["colors"][name] = color.get("val") if color is not None else (
                system.get("lastClr") if system is not None else None)
    return result


def inspect(path: Path) -> dict:
    errors: list[str] = []
    with zipfile.ZipFile(path) as zf:
        corrupt = zf.testzip()
        if corrupt:
            errors.append(f"Corrupt ZIP member: {corrupt}")
        names = set(zf.namelist())
        presentation = "ppt/presentation.xml"
        if presentation not in names:
            raise ValueError("Not a PPTX: ppt/presentation.xml is absent")
        root = parse(zf, presentation)
        rels = relationships(zf, presentation)
        size = root.find("p:sldSz", NS)
        report = {
            "schema": "pptx-inheritance-inspection/v1", "file": str(path.resolve()),
            "sha256": sha256(path), "slide_size_inches": {
                "width": round(int(size.get("cx")) / EMU_PER_INCH, 4),
                "height": round(int(size.get("cy")) / EMU_PER_INCH, 4),
            } if size is not None else None,
            "masters": [], "layouts": [], "slides": [], "themes": [], "errors": errors,
        }
        master_by_part: dict[str, dict] = {}
        for node in root.findall("p:sldMasterIdLst/p:sldMasterId", NS):
            rel = rels.get(node.get(f"{{{R}}}id"))
            if not rel or rel["target"] not in names:
                errors.append(f"Missing slide master target for {node.get(f'{{{R}}}id')}")
                continue
            master = {"part": rel["target"], "id": node.get("id"), "layouts": []}
            report["masters"].append(master)
            master_by_part[rel["target"]] = master

        for part in sorted(n for n in names if n.startswith("ppt/slideLayouts/") and n.endswith(".xml")):
            layout_root = parse(zf, part)
            layout_rels = relationships(zf, part)
            master_rel = relationship_of(layout_rels, "/slideMaster")
            master_part = master_rel["target"] if master_rel else None
            if not master_part or master_part not in names:
                errors.append(f"Layout {part} has no valid master relationship")
            csld = layout_root.find("p:cSld", NS)
            layout = {"part": part, "name": csld.get("name") if csld is not None else None,
                      "type": layout_root.get("type"), "master_part": master_part,
                      "placeholders": placeholders(layout_root)}
            report["layouts"].append(layout)
            if master_part in master_by_part:
                master_by_part[master_part]["layouts"].append(part)

        for index, node in enumerate(root.findall("p:sldIdLst/p:sldId", NS), 1):
            rel = rels.get(node.get(f"{{{R}}}id"))
            if not rel or rel["target"] not in names:
                errors.append(f"Slide {index} has no valid slide target")
                continue
            part = rel["target"]
            slide_root = parse(zf, part)
            slide_rels = relationships(zf, part)
            layout_rel = relationship_of(slide_rels, "/slideLayout")
            notes_rel = relationship_of(slide_rels, "/notesSlide")
            if not layout_rel or layout_rel["target"] not in names:
                errors.append(f"Slide {index} lacks a valid layout relationship")
            texts = [node.text or "" for node in slide_root.findall(".//a:t", NS)]
            report["slides"].append({
                "number": index, "part": part, "layout_part": layout_rel["target"] if layout_rel else None,
                "layout_name": next((l["name"] for l in report["layouts"]
                                     if layout_rel and l["part"] == layout_rel["target"]), None),
                "notes_part": notes_rel["target"] if notes_rel else None,
                "shape_count": len(slide_root.findall(".//p:sp", NS)),
                "picture_count": len(slide_root.findall(".//p:pic", NS)),
                "text": "\n".join(texts),
            })

        theme_parts = sorted(n for n in names if n.startswith("ppt/theme/") and n.endswith(".xml"))
        for part in theme_parts:
            report["themes"].append(theme_info(zf, part))
        report["layout_count"] = len(report["layouts"])
        report["slide_count"] = len(report["slides"])
        report["ok"] = not errors
        return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    report = inspect(args.input)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if report["errors"] else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, KeyError, ET.ParseError, zipfile.BadZipFile) as exc:
        print(f"inspect_pptx: {exc}", file=sys.stderr)
        raise SystemExit(2)
