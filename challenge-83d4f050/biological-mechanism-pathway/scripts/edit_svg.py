#!/usr/bin/env python3
"""Apply ID-addressed edits to a copy of an SVG while preserving the source."""

import argparse
import base64
from collections import Counter
import hashlib
from io import BytesIO
import json
import math
import mimetypes
import os
import platform
import re
import sys
import tempfile
from pathlib import Path
import xml.etree.ElementTree as ET

SVG = "http://www.w3.org/2000/svg"


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def local_name(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def assert_distinct_paths(named_paths):
    resolved = [(name, Path(path).resolve()) for name, path in named_paths]
    for index, (first_name, first_path) in enumerate(resolved):
        for second_name, second_path in resolved[index + 1:]:
            if first_path == second_path:
                raise ValueError(f"{first_name} and {second_name} must be distinct paths")
            if first_path.exists() and second_path.exists() and os.path.samefile(first_path, second_path):
                raise ValueError(f"{first_name} and {second_name} refer to the same file")


def write_atomic(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(prefix=path.name + "-", dir=path.parent, delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(data)
        os.replace(temporary, path)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def validate_safety(root):
    for element in root.iter():
        if local_name(element.tag).lower() in {"script", "foreignobject"}:
            raise ValueError("script and foreignObject elements are not accepted")
        for name, value in element.attrib.items():
            attribute = local_name(name).lower()
            lowered = str(value).strip().lower()
            if attribute.startswith("on") or "javascript:" in lowered or "<script" in lowered:
                raise ValueError("active SVG content is not accepted")
            if "url(" in lowered:
                for match in re.finditer(r"url\(\s*['\"]?([^)'\"]+)", lowered):
                    if not match.group(1).startswith("#"):
                        raise ValueError("external URL references are not accepted")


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
        root = ET.fromstring(raw, parser=parser)
        validate_safety(root)
        return root, namespaces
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


def embed_linked_resources(root, source_path):
    """Embed local linked artwork so relocation cannot silently lose it."""
    records = []
    for element in root.iter():
        if local_name(element.tag) not in {"image", "use", "feimage"}:
            continue
        for attribute, value in list(element.attrib.items()):
            if local_name(attribute) not in {"href", "src"} or not value:
                continue
            if value.startswith("#") or value.startswith("data:"):
                continue
            if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", value):
                raise ValueError(f"remote linked resource {value!r} is not accepted; provide a verified local copy")
            if "#" in value:
                raise ValueError(f"external fragment reference {value!r} cannot be safely embedded; inline the referenced element")
            resource = Path(value)
            if not resource.is_absolute():
                resource = source_path.parent / resource
            resource = resource.resolve()
            if not resource.is_file():
                raise ValueError(f"linked resource for {element.get('id', local_name(element.tag))} is missing: {resource}")
            if resource.stat().st_size > 50 * 1024 * 1024:
                raise ValueError(f"linked resource exceeds 50 MB embedding limit: {resource}")
            data = resource.read_bytes()
            mime_type = mimetypes.guess_type(resource.name)[0] or "application/octet-stream"
            encoded = base64.b64encode(data).decode("ascii")
            element.set(attribute, f"data:{mime_type};base64,{encoded}")
            records.append({"element_id": element.get("id"), "attribute": attribute,
                            "original_reference": value, "resolved_path": str(resource),
                            "sha256": sha256(data), "mime_type": mime_type, "bytes": len(data),
                            "disposition": "embedded_as_data_uri"})
    return records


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
        operations_path = Path(args.operations).resolve()
        manifest_path = Path(args.manifest).resolve()
        assert_distinct_paths((("source", source_path), ("operations", operations_path),
                               ("output", output_path), ("manifest", manifest_path)))
        original = source_path.read_bytes()
        original_hash = sha256(original)
        operations_raw = operations_path.read_bytes()
        payload = json.loads(operations_raw.decode("utf-8"))
        operations = payload.get("operations") if isinstance(payload, dict) else None
        if not isinstance(operations, list) or not operations:
            raise ValueError("operations must be a nonempty array")
        expected_source_hash = payload.get("source_sha256")
        if expected_source_hash and expected_source_hash != original_hash:
            raise ValueError("operations source_sha256 does not match the actual source SVG")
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
            evidence_role = operation.get("evidence_role", "scientific")
            if evidence_role not in {"scientific", "layout_only"}:
                raise ValueError(f"operation {index}: evidence_role must be scientific or layout_only")
            if evidence_role == "scientific" and not operation.get("source_ids"):
                raise ValueError(f"operation {index}: scientific edits require nonempty source_ids")
            record = {
                "index": index, "op": op, "element_id": element_id,
                "reason": operation.get("reason"), "evidence_role": evidence_role,
                "source_ids": operation.get("source_ids", [])
            }
            if op == "set_text":
                if local_name(element.tag) not in {"text", "tspan"}:
                    raise ValueError(f"operation {index}: set_text target is not SVG text")
                new_text = operation.get("text")
                if not isinstance(new_text, str):
                    raise ValueError(f"operation {index}: text must be a string")
                record["before"] = text_content(element)
                new_lines = new_text.split("\n")
                direct_runs = [child for child in list(element) if local_name(child.tag) == "tspan"]
                other_children = [child for child in list(element) if local_name(child.tag) != "tspan"]
                if other_children:
                    raise ValueError(f"operation {index}: text target has non-tspan children; choose a precise run")
                if direct_runs:
                    if ((element.text and element.text.strip())
                            or any(run.tail and run.tail.strip() for run in direct_runs)):
                        raise ValueError(f"operation {index}: mixed direct text/tspan content requires run-specific edits")
                    if len(direct_runs) != len(new_lines):
                        raise ValueError(
                            f"operation {index}: source has {len(direct_runs)} tspans but replacement has "
                            f"{len(new_lines)} lines; edit each tspan separately to preserve the original structure"
                        )
                    for run, line in zip(direct_runs, new_lines):
                        if list(run):
                            raise ValueError(f"operation {index}: nested formatted tspans require ID-addressed child edits")
                        run.text = line
                    record["text_run_strategy"] = "tspans_preserved"
                else:
                    element.text = new_text
                    record["text_run_strategy"] = "direct_text_replacement"
                if "".join(text_content(element).split()) != "".join(new_text.split()):
                    raise ValueError(f"operation {index}: actual whole-element text differs from requested replacement")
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
        embedded_resources = embed_linked_resources(root, source_path)
        ET.indent(root, space="  ")
        edited = ET.tostring(root, encoding="utf-8", xml_declaration=True)
        # Reparse exactly the bytes that will be published, rejecting malformed
        # attribute names, control characters, and unsafe active content.
        parse_svg(edited)
        if sha256(source_path.read_bytes()) != original_hash:
            raise RuntimeError("source file changed during editing; refusing success")
        new_tag_counts = Counter(local_name(element.tag) for element in root.iter())
        manifest = {
            "status": "complete",
            "source": str(source_path),
            "source_sha256_before": original_hash,
            "source_sha256_after": sha256(source_path.read_bytes()),
            "output": str(output_path),
            "output_sha256": sha256(edited),
            "operations_sha256": sha256(operations_raw),
            "embedded_resources": embedded_resources,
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
        previous_output = output_path.read_bytes() if output_path.exists() else None
        previous_manifest = manifest_path.read_bytes() if manifest_path.exists() else None
        try:
            write_atomic(output_path, edited)
            write_atomic(manifest_path, (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
            if sha256(source_path.read_bytes()) != original_hash:
                raise RuntimeError("source file changed while writing outputs; refusing success")
        except Exception:
            if previous_output is None:
                output_path.unlink(missing_ok=True)
            else:
                write_atomic(output_path, previous_output)
            if previous_manifest is None:
                manifest_path.unlink(missing_ok=True)
            else:
                write_atomic(manifest_path, previous_manifest)
            raise
        print(json.dumps({"status": "complete", "output": str(output_path), "changes": len(records), "manifest": str(manifest_path)}))
        return 0
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError, UnicodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
