#!/usr/bin/env python3
"""Apply ID-addressed edits to a copy of an SVG while preserving the source."""

import argparse
from collections import Counter
import hashlib
from io import BytesIO
import json
import math
import platform
import re
import sys
from pathlib import Path
import xml.etree.ElementTree as ET

SVG = "http://www.w3.org/2000/svg"


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def local_name(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def parse_svg(raw):
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise ValueError("DTD/entity declarations are not accepted")
    namespaces = {}
    try:
        for event, item in ET.iterparse(BytesIO(raw), events=("start-ns",)):
            prefix, uri = item
            namespaces[prefix or ""] = uri
        for prefix, uri in namespaces.items():
            if not re.fullmatch(r"ns\d+", prefix or ""):
                ET.register_namespace(prefix, uri)
        parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
        return ET.fromstring(raw, parser=parser), namespaces
    except ET.ParseError as exc:
        raise ValueError(f"invalid SVG XML: {exc}") from exc


def expand_attribute(name, namespaces):
    if not isinstance(name, str) or not name or name.lower().startswith("on"):
        raise ValueError(f"unsafe or invalid attribute name {name!r}")
    if ":" in name:
        prefix, local = name.split(":", 1)
        if prefix not in namespaces:
            raise ValueError(f"undeclared namespace prefix {prefix!r}")
        return f"{{{namespaces[prefix]}}}{local}"
    return name


def safe_value(name, value):
    if not isinstance(value, (str, int, float)) or isinstance(value, bool):
        raise ValueError(f"attribute {name} requires a string or finite number")
    if isinstance(value, (int, float)) and not math.isfinite(value):
        raise ValueError(f"attribute {name} requires a finite number")
    text = str(value)
    lowered = text.strip().lower()
    if "url(" in lowered:
        for match in re.finditer(r"url\(\s*['\"]?([^)'\"]+)", lowered):
            if not match.group(1).startswith("#"):
                raise ValueError("external URL references are not accepted")
    if local_name(name) in {"href", "src"} and not lowered.startswith("#"):
        raise ValueError("external href/src references are not accepted")
    if "<script" in lowered or "javascript:" in lowered:
        raise ValueError("script content is not accepted")
    return text


def text_content(element):
    return "".join(element.itertext())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True)
    parser.add_argument("--operations", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--manifest", required=True)
    args = parser.parse_args()
    try:
        source_path = Path(args.source).resolve()
        output_path = Path(args.output).resolve()
        if source_path == output_path:
            raise ValueError("output must differ from source; original inputs are immutable")
        original = source_path.read_bytes()
        original_hash = sha256(original)
        operations_raw = Path(args.operations).read_bytes()
        payload = json.loads(operations_raw.decode("utf-8"))
        operations = payload.get("operations") if isinstance(payload, dict) else None
        if not isinstance(operations, list) or not operations:
            raise ValueError("operations must be a nonempty array")
        root, namespaces = parse_svg(original)
        if local_name(root.tag) != "svg":
            raise ValueError("input root is not SVG")
        elements = {}
        original_tag_counts = Counter()
        for element in root.iter():
            original_tag_counts[local_name(element.tag)] += 1
            element_id = element.get("id")
            if element_id:
                if element_id in elements:
                    raise ValueError(f"duplicate source element ID {element_id}")
                elements[element_id] = element
        original_ids = set(elements)
        records = []
        for index, operation in enumerate(operations):
            if not isinstance(operation, dict):
                raise ValueError(f"operation {index} is not an object")
            op = operation.get("op")
            if not isinstance(operation.get("reason"), str) or not operation["reason"].strip():
                raise ValueError(f"operation {index}: a nonempty reason is required")
            element_id = operation.get("id")
            if element_id not in elements:
                raise ValueError(f"operation {index}: unknown element ID {element_id!r}")
            element = elements[element_id]
            record = {
                "index": index, "op": op, "element_id": element_id,
                "reason": operation.get("reason"),
                "source_ids": operation.get("source_ids", [])
            }
            if op == "set_text":
                if local_name(element.tag) not in {"text", "tspan"}:
                    raise ValueError(f"operation {index}: set_text target is not SVG text")
                new_text = operation.get("text")
                if not isinstance(new_text, str):
                    raise ValueError(f"operation {index}: text must be a string")
                record["before"] = text_content(element)
                for child in list(element):
                    element.remove(child)
                element.text = new_text
                record["after"] = new_text
            elif op in {"set_attribute", "remove_attribute"}:
                raw_name = operation.get("name")
                name = expand_attribute(raw_name, namespaces)
                if name == "id":
                    raise ValueError("element IDs cannot be changed")
                record["attribute"] = raw_name
                record["before"] = element.get(name)
                if op == "set_attribute":
                    if "value" not in operation:
                        raise ValueError(f"operation {index}: set_attribute requires value")
                    value = safe_value(name, operation["value"])
                    element.set(name, value)
                    record["after"] = value
                else:
                    if name in element.attrib:
                        del element.attrib[name]
                    record["after"] = None
            else:
                raise ValueError(f"operation {index}: unsupported op {op!r}")
            if "source_ids" in operation:
                source_ids = operation["source_ids"]
                if (not isinstance(source_ids, list) or not source_ids or
                        any(not isinstance(item, str) or not item for item in source_ids)):
                    raise ValueError(f"operation {index}: source_ids must be a nonempty string array")
                element.set("data-source-ids", " ".join(source_ids))
            records.append(record)
        remaining_ids = {element.get("id") for element in root.iter() if element.get("id")}
        if remaining_ids != original_ids:
            raise ValueError("edit changed the set of element IDs; structural preservation check failed")
        ET.indent(root, space="  ")
        edited = ET.tostring(root, encoding="utf-8", xml_declaration=True)
        if sha256(source_path.read_bytes()) != original_hash:
            raise RuntimeError("source file changed during editing; refusing success")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(edited)
        manifest_path = Path(args.manifest)
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        new_tag_counts = Counter(local_name(element.tag) for element in root.iter())
        manifest = {
            "status": "complete",
            "source": str(source_path),
            "source_sha256_before": original_hash,
            "source_sha256_after": sha256(source_path.read_bytes()),
            "output": str(output_path),
            "output_sha256": sha256(edited),
            "operations_sha256": sha256(operations_raw),
            "runtime": {"python": platform.python_version()},
            "changes": records,
            "preservation": {
                "element_ids_preserved": True,
                "original_element_count": sum(original_tag_counts.values()),
                "output_element_count": sum(new_tag_counts.values()),
                "original_tag_counts": dict(original_tag_counts),
                "output_tag_counts": dict(new_tag_counts)
            },
            "visual_check": "required; not performed by editor"
        }
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"status": "complete", "output": str(output_path), "changes": len(records), "manifest": str(manifest_path)}))
        return 0
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError, UnicodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
