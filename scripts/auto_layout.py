#!/usr/bin/env python3
"""Create a deterministic first-layout diagram spec from an evidence manifest.

Directed causal/activation/inhibition/conversion/flow edges determine left-to-
right ranks. Association/binding edges do not change ranks. Cycles and
containment without an explicit group are reported for agent resolution. This
is a layout draft, not a scientific correctness or final visual-quality proof.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import deque
from pathlib import Path

DIRECTED = {"activation", "inhibition", "causal", "conversion", "flow"}
EDGE_STYLE = {
    "activation": ("vee", "#0072B2", "solid"),
    "inhibition": ("bar", "#D55E00", "solid"),
    "causal": ("vee", "#333333", "solid"),
    "conversion": ("vee", "#009E73", "solid"),
    "flow": ("vee", "#009E73", "solid"),
    "binding": ("none", "#555555", "dashed"),
    "generic": ("none", "#555555", "dashed"),
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--width-mm", type=float)
    parser.add_argument("--height-mm", type=float)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    entities = manifest.get("entities") or []
    relationships = manifest.get("relationships") or []
    if not entities:
        raise ValueError("Manifest contains no entities")
    ids = [str(entity["id"]) for entity in entities]
    if len(ids) != len(set(ids)):
        raise ValueError("Manifest entity ids are not unique")
    known = set(ids)
    for edge in relationships:
        if edge.get("from") not in known or edge.get("to") not in known:
            raise ValueError(f"Relationship references unknown entity: {edge}")

    warnings: list[str] = []
    order = {eid: index for index, eid in enumerate(ids)}
    adjacency = {eid: [] for eid in ids}
    indegree = {eid: 0 for eid in ids}
    for edge in relationships:
        if edge.get("type") in DIRECTED and edge.get("from") != edge.get("to"):
            source, target = str(edge["from"]), str(edge["to"])
            adjacency[source].append(target)
            indegree[target] += 1
    ranks = {eid: 0 for eid in ids}
    queue = deque(eid for eid in ids if indegree[eid] == 0)
    visited = []
    while queue:
        source = queue.popleft()
        visited.append(source)
        for target in adjacency[source]:
            ranks[target] = max(ranks[target], ranks[source] + 1)
            indegree[target] -= 1
            if indegree[target] == 0:
                queue.append(target)
    if len(visited) != len(ids):
        cyclic = [eid for eid in ids if eid not in visited]
        next_rank = max(ranks.values(), default=0) + 1
        for eid in cyclic:
            ranks[eid] = next_rank
        warnings.append(f"Directed cycle or unresolved rank among {cyclic}; inspect causal interpretation and layout manually")

    groups_by_rank: dict[int, list[str]] = {}
    for eid in ids:
        groups_by_rank.setdefault(ranks[eid], []).append(eid)
    for members in groups_by_rank.values():
        members.sort(key=lambda eid: (str(next(e for e in entities if str(e["id"]) == eid).get("group", "")), order[eid]))
    max_rank = max(groups_by_rank)
    constraints = manifest.get("constraints", {}).get("size_mm", {})
    width = args.width_mm or constraints.get("width") or max(150, 35 + 48 * (max_rank + 1))
    height = args.height_mm or constraints.get("height") or max(95, 25 + 23 * max(len(v) for v in groups_by_rank.values()))
    if width < 100 or height < 70:
        raise ValueError("Canvas is too small for a readable schematic")

    output_entities = []
    positions = {}
    for rank, members in sorted(groups_by_rank.items()):
        x = width / 2 if max_rank == 0 else 22 + rank * (width - 44) / max_rank
        for index, eid in enumerate(members):
            entity = next(e for e in entities if str(e["id"]) == eid)
            label = str(entity.get("label", eid))
            weighted_length = sum(1.0 if ord(c) > 255 else 0.6 for c in label)
            node_width = min(44, max(24, 13 + weighted_length * 1.5))
            y = 20 + (index + 1) * (height - 40) / (len(members) + 1)
            positions[eid] = (x, y, node_width, 14)
            entity_type = str(entity.get("type", "")).lower()
            shape = "ellipse" if any(word in entity_type for word in ("kinase", "enzyme")) else "rounded_rect"
            fill = "#e8f0fe" if shape == "ellipse" else "#e6f4ea"
            stroke = "#0072B2" if shape == "ellipse" else "#009E73"
            output_entities.append({
                "id": eid, "label": label, "type": entity.get("type"),
                "shape": shape, "group": entity.get("group"),
                "x": x, "y": y, "width": node_width, "height": 14,
                "fill": fill, "stroke": stroke, "font_size": 8,
                "dashed": entity.get("certainty") in {"low", "unresolved"},
                "source": entity.get("source"),
            })

    output_groups = []
    defined_groups = manifest.get("groups") or []
    group_labels = {str(group.get("id")): group for group in defined_groups}
    group_ids = {str(entity.get("group")) for entity in entities if entity.get("group")}
    for group_id in sorted(group_ids):
        members = [eid for eid in ids if str(next(e for e in entities if str(e["id"]) == eid).get("group")) == group_id]
        boxes = [positions[eid] for eid in members]
        x0 = min(x - w / 2 for x, y, w, h in boxes) - 5
        x1 = max(x + w / 2 for x, y, w, h in boxes) + 5
        y0 = min(y - h / 2 for x, y, w, h in boxes) - 8
        y1 = max(y + h / 2 for x, y, w, h in boxes) + 5
        group = group_labels.get(group_id, {})
        output_groups.append({"id": group_id, "label": group.get("label", group_id),
                              "x": x0, "y": y0, "width": x1 - x0, "height": y1 - y0,
                              "fill": "#f4f7fb", "stroke": "#68788b", "dashed": True,
                              "source": group.get("source")})

    output_edges = []
    for index, edge in enumerate(relationships, 1):
        relation = str(edge.get("type", "generic"))
        if relation == "containment":
            warnings.append(f"Relationship {edge.get('id', index)} is containment; define an explicit group instead of an edge")
            continue
        head, color, style = EDGE_STYLE.get(relation, EDGE_STYLE["generic"])
        output_edges.append({
            "id": str(edge.get("id", f"r{index}")), "from": edge["from"], "to": edge["to"],
            "type": relation, "arrow_head": head, "color": color, "style": style,
            "label": edge.get("label", ""), "source": edge.get("source"),
        })
    legend = []
    for relation in sorted({edge["type"] for edge in output_edges}):
        head, color, style = EDGE_STYLE.get(relation, EDGE_STYLE["generic"])
        legend.append({"kind": "edge", "label": relation, "color": color, "arrow_head": head})
    node_symbols = {(entity["fill"], entity["shape"]) for entity in output_entities}
    if len(node_symbols) > 1:
        for fill, shape in sorted(node_symbols):
            label = next(str(entity.get("type") or shape) for entity in output_entities
                         if entity["fill"] == fill and entity["shape"] == shape)
            legend.append({"kind": "node", "label": label, "color": fill, "shape": shape})
    spec = {
        "schema": "sci-diagram/v1", "title": manifest.get("title", manifest.get("case_id", "Source-bound schematic")),
        "size_mm": {"width": width, "height": height},
        "entities": output_entities, "relationships": output_edges,
        "groups": output_groups, "legend": legend,
        "notes": {"legend": {"x": width - 30, "y": height - 4 * max(1, len(legend)) - 4},
                  "uncertainty": manifest.get("uncertainty", [])},
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.out), "entities": len(output_entities),
                      "relationships": len(output_edges), "groups": len(output_groups),
                      "warnings": warnings,
                      "required_next_step": "Validate, render, inspect the PNG and refine layout without changing evidence"},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, KeyError, json.JSONDecodeError) as exc:
        print(f"auto_layout: {exc}", file=sys.stderr)
        raise SystemExit(2)
