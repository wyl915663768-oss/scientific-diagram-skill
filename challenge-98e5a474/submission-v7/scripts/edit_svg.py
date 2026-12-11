#!/usr/bin/env python3
"""Apply auditable, source-preserving edits to an existing SVG.

The original file is never overwritten. Operations address stable SVG element
IDs; every operation is recorded with its evidence reference. Untouched XML
subtrees, element IDs, layers and metadata are retained. XML serialization may
normalize formatting, so preservation is structural rather than byte-identical.

Usage:
  python3 edit_svg.py --input original.svg --edits edits.json --output edited.svg
  python3 edit_svg.py --input original.svg --edits edits.json --check

Edit document schema: {"edits": [{"id":"node-a", "action":"set_text",
"value":"New label", "source":"paper.pdf, p. 3"}, ...]}

Actions:
  set_text    value: replacement visible text
  set_attr    name/value: SVG attribute (id is deliberately immutable)
  move        dx/dy, space: parent (default) or local translation with existing transforms
  set_relation relation: activation|inhibition|binding|causal|association
               direction: forward|reverse|none (default forward, except binding)
  remove      remove only the addressed element from the edited copy
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import platform
import json
import math
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

SVG = "http://www.w3.org/2000/svg"
KNOWN_NS = {
    "svg": SVG,
    "xlink": "http://www.w3.org/1999/xlink",
    "inkscape": "http://www.inkscape.org/namespaces/inkscape",
    "sodipodi": "http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd",
}
RELATIONS = {"activation", "inhibition", "binding", "causal", "association"}
ACTIONS = {"set_text", "set_attr", "move", "set_relation", "remove"}


def local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def qname(name: str) -> str:
    if ":" not in name:
        return name
    prefix, value = name.split(":", 1)
    if prefix not in KNOWN_NS:
        raise ValueError(f"Unknown namespace prefix in attribute {name!r}")
    return f"{{{KNOWN_NS[prefix]}}}{value}"


def index_ids(root: ET.Element) -> dict[str, ET.Element]:
    result: dict[str, ET.Element] = {}
    for element in root.iter():
        eid = element.get("id")
        if eid:
            if eid in result:
                raise ValueError(f"Input SVG has duplicate id {eid!r}; edit targets must be unique")
            result[eid] = element
    return result


def drawable(target: ET.Element) -> ET.Element:
    if local(target.tag) in {"path", "line", "polyline", "polygon"}:
        return target
    candidates=[element for element in target.iter() if local(element.tag) in {"path", "line", "polyline", "polygon"}]
    if len(candidates)!=1:
        raise ValueError('set_relation group must contain exactly one drawable path/line/polyline/polygon; select a specific edge ID')
    return candidates[0]


def ensure_marker(root: ET.Element, relation: str, color: str) -> str:
    defs = root.find(f"{{{SVG}}}defs")
    if defs is None:
        defs = ET.Element(f"{{{SVG}}}defs")
        root.insert(0, defs)
    color_key = "".join(c for c in color if c.isalnum())[:24] or "333333"
    marker_id = f"sf-{relation}-{color_key}-end"
    marker = ET.Element(f"{{{SVG}}}marker", {
        "id": marker_id, "viewBox": "0 0 10 10", "refX": "9", "refY": "5",
        "markerWidth": "8", "markerHeight": "8", "orient": "auto-start-reverse",
        "markerUnits": "strokeWidth",
    })
    if relation == "inhibition":
        ET.SubElement(marker, f"{{{SVG}}}path", {
            "d": "M 9 0 L 9 10", "fill": "none", "stroke": color,
            "stroke-width": "1.8",
        })
    else:
        ET.SubElement(marker, f"{{{SVG}}}path", {
            "d": "M 0 0 L 10 5 L 0 10 Z", "fill": color,
        })
    lookup=index_ids(root)
    base=marker_id; counter=1
    while marker_id in lookup:
        existing=lookup[marker_id]
        if (existing.tag==marker.tag and existing.attrib==marker.attrib and
            [(e.tag,e.attrib) for e in existing]==[(e.tag,e.attrib) for e in marker]):
            return marker_id
        counter+=1; marker_id=f"{base}-{counter}"; marker.set('id',marker_id)
    defs.append(marker)
    return marker_id


def set_text(target: ET.Element, value: str) -> list[str]:
    if local(target.tag) in {'text','tspan'}:
        text_target=target
    else:
        candidates=[e for e in target.iter() if local(e.tag)=='text']
        if len(candidates)!=1:
            raise ValueError('set_text group must contain exactly one text element; address individual text/tspan IDs')
        text_target=candidates[0]
    if any(local(e.tag) not in {'text','tspan'} for e in text_target.iter()):
        raise ValueError('complex textPath/linked text requires an actual format-aware editor')
    # Place the replacement where the first visible run lived. Inkscape often
    # positions text only on a child tspan; moving it to root.text loses x/y/style.
    slots=[]
    def collect(element):
        slots.append((element,'text'))
        for child in element:
            collect(child); slots.append((child,'tail'))
    collect(text_target)
    first=next(((e,field) for e,field in slots if (getattr(e,field) or '').strip()),(text_target,'text'))
    for element,field in slots: setattr(element,field,None)
    setattr(first[0],first[1],value)
    warnings: list[str] = []
    descendants=list(text_target.iter())[1:]
    if descendants:
        warnings.append('Replaced entire text including descendant tails at first visible run; retained tspan IDs/styles. Inspect line layout or edit individual tspan IDs for typography-preserving changes.')
    return warnings


def snapshot(target: ET.Element) -> dict[str, Any]:
    """Capture the fields an edit can change for a useful before/after record."""
    texts = [e.text or "" for e in target.iter() if local(e.tag) in {"text", "tspan"}]
    attrs = dict(target.attrib)
    return {"tag": local(target.tag), "text": texts, "attributes": attrs}


def apply_operation(root: ET.Element, target: ET.Element, op: dict[str, Any]) -> list[str]:
    action = op.get("action")
    if action == "set_text":
        if "value" not in op:
            raise ValueError("set_text requires value")
        return set_text(target, str(op["value"]))
    if action == "set_attr":
        name = op.get("name")
        if not name or "value" not in op:
            raise ValueError("set_attr requires name and value")
        if name == "id":
            raise ValueError("Changing element ids is refused; stable ids are required for auditing")
        target.set(qname(str(name)), str(op["value"]))
        return []
    if action == "move":
        dx, dy = float(op.get("dx", 0)), float(op.get("dy", 0))
        if not math.isfinite(dx) or not math.isfinite(dy): raise ValueError('move coordinates must be finite')
        space=op.get('space','parent')
        if space not in ('parent','local'): raise ValueError('move space must be parent or local')
        previous = target.get("transform", "").strip()
        translation=f'translate({dx:g} {dy:g})'
        target.set("transform", (f'{translation} {previous}' if space=='parent' else f'{previous} {translation}').strip())
        return []
    if action == "set_relation":
        relation = str(op.get("relation", ""))
        if relation not in RELATIONS:
            raise ValueError(f"relation must be one of {sorted(RELATIONS)}")
        shape = drawable(target)
        direction = str(op.get("direction", "none" if relation in {"binding", "association"} else "forward"))
        if direction not in {"forward", "reverse", "none"}:
            raise ValueError("direction must be forward, reverse, or none")
        styles = dict(x.split(":", 1) for x in shape.get("style", "").split(";") if ":" in x)
        styles = {k.strip():v.strip() for k,v in styles.items()}
        if 'color' not in op and any('stroke' in ''.join(e.itertext()) for e in root.iter() if local(e.tag)=='style'):
            raise ValueError('stylesheet stroke requires explicit set_relation color from inspected source styling')
        color = str(op.get('color', styles.get("stroke", shape.get("stroke", "#333333")))).replace('!important','').strip()
        if not color: raise ValueError('relation color must be non-empty')
        styles.pop("marker-start", None); styles.pop("marker-end", None)
        shape.attrib.pop("marker-start", None)
        shape.attrib.pop("marker-end", None)
        styles['marker-start']='none !important'; styles['marker-end']='none !important'
        if relation not in {"binding", "association"} and direction != "none":
            marker_id = ensure_marker(root, relation, color)
            key="marker-start" if direction == "reverse" else "marker-end"
            shape.set(key, f"url(#{marker_id})")
            styles[key]=f'url(#{marker_id}) !important'
        if 'color' in op:
            styles['stroke']=color+' !important'; shape.set('stroke',color)
        shape.set('style',';'.join(k+':'+v for k,v in styles.items()))
        shape.set("data-relation", relation)
        shape.set("data-direction", direction)
        return []
    if action == "remove":
        parent = next((p for p in root.iter() if target in list(p)), None)
        if parent is None:
            raise ValueError("Cannot remove the SVG root")
        parent.remove(target)
        return []
    raise ValueError(f"Unsupported action {action!r}; expected one of {sorted(ACTIONS)}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--edits", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--check", action="store_true", help="Resolve and validate every edit without writing SVG")
    args = parser.parse_args()

    source = args.input.resolve()
    if not source.is_file():
        raise ValueError(f"Input SVG does not exist: {source}")
    document = json.loads(args.edits.read_text(encoding="utf-8"))
    operations = document.get("edits") if isinstance(document, dict) else None
    if not isinstance(operations, list) or not operations:
        raise ValueError("Edit JSON must contain a non-empty edits array")
    if args.output and source == args.output.resolve():
        raise ValueError("Refusing to overwrite the original SVG; choose a separate --output")

    # Preserve original prefixes where ElementTree can do so.
    with source.open("r", encoding="utf-8") as stream:
        for event, value in ET.iterparse(stream, events=("start-ns",)):
            prefix, uri = value
            try:
                ET.register_namespace(prefix, uri)
            except ValueError:
                pass
    tree = ET.parse(source)
    root = tree.getroot()
    if local(root.tag) != "svg":
        raise ValueError("Input is not an SVG document")
    lookup = index_ids(root)

    # Resolve every target before changing anything: a bad later edit cannot leave
    # an apparently successful but incomplete edit file.
    resolved: list[tuple[dict[str, Any], ET.Element]] = []
    trial_root = copy.deepcopy(root)
    for index, op in enumerate(operations):
        if not isinstance(op, dict):
            raise ValueError(f"edits[{index}] must be an object")
        if op.get("action") not in ACTIONS:
            raise ValueError(f"edits[{index}] has unsupported action {op.get('action')!r}")
        target = lookup.get(str(op.get("id", "")))
        if target is None:
            raise ValueError(f"edits[{index}] target id {op.get('id')!r} does not exist")
        if not str(op.get("source", "")).strip() or not str(op.get("reason", "")).strip():
            raise ValueError(f"edits[{index}] must include non-empty source and reason")
        # Validate on a detached tree as well, so --check exercises action fields
        # without mutating the document that will be written.
        trial_lookup=index_ids(trial_root)
        if str(op['id']) not in trial_lookup:
            raise ValueError(f"edits[{index}] target was removed by an earlier operation")
        apply_operation(trial_root, trial_lookup[str(op["id"])], op)
        resolved.append((op, target))

    if args.check:
        print(json.dumps({"ok": True, "input": str(source), "edit_count": len(resolved),
                          "original_preserved": True}, indent=2))
        return 0
    if not args.output:
        raise ValueError("--output is required unless --check is used")

    records: list[dict[str, Any]] = []
    warnings: list[str] = []
    for op, target in resolved:
        before = snapshot(target)
        warnings.extend(f"{op.get('id')}: {message}" for message in apply_operation(root, target, op))
        after = {"removed": True} if op.get("action") == "remove" else snapshot(target)
        records.append({
            "id": op.get("id"), "action": op.get("action"),
            "source": op.get("source"), "reason": op.get("reason"),
            "before": before, "after": after, "status": "applied",
        })
    args.output.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(root).write(args.output, encoding="utf-8", xml_declaration=True)
    report = {
        "schema": "source-preserving-svg-edit/v1",
        "input": str(source), "input_sha256": sha256(source),
        "output": str(args.output.resolve()), "output_sha256": sha256(args.output),
        "python_version": platform.python_version(),
        "original_overwritten": False, "preservation": "structural; XML formatting may be normalized",
        "edits": records, "warnings": warnings,
        "required_next_step": "Render and visually inspect the edited SVG before delivery",
    }
    report_path = args.report or args.output.with_suffix(".changes.json")
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, ET.ParseError, OSError, json.JSONDecodeError) as exc:
        print(f"edit_svg: {exc}", file=sys.stderr)
        raise SystemExit(2)
