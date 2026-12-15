#!/usr/bin/env python3
"""Resolve deterministic geometry for ordinary route specifications with declared topology."""

import argparse
import copy
import hashlib
import json
import math
import sys
from collections import defaultdict, deque
from pathlib import Path

from build_route import assert_distinct_paths, center, resolve_port, segment_enters_node


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def finite(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{label} must be a finite number")
    return float(value)


def overlaps(a, b, gap=24):
    return not (a["x"] + a["width"] + gap <= b["x"] or b["x"] + b["width"] + gap <= a["x"] or
                a["y"] + a["height"] + gap <= b["y"] or b["y"] + b["height"] + gap <= a["y"])


def ranks_for(nodes, edges):
    ids = [node["id"] for node in nodes]
    adjacency = {node_id: [] for node_id in ids}
    indegree = {node_id: 0 for node_id in ids}
    for edge in edges:
        source, target = edge.get("from"), edge.get("to")
        if source == target or edge.get("kind") in {"recycle", "assembly"}:
            continue
        if target not in adjacency[source]:
            adjacency[source].append(target)
            indegree[target] += 1
    ranks = {node_id: 0 for node_id in ids}
    queue = deque(sorted(node_id for node_id in ids if indegree[node_id] == 0))
    visited = 0
    while queue:
        source = queue.popleft()
        visited += 1
        for target in sorted(adjacency[source]):
            ranks[target] = max(ranks[target], ranks[source] + 1)
            indegree[target] -= 1
            if indegree[target] == 0:
                queue.append(target)
    if visited != len(ids):
        cyclic = sorted(node_id for node_id in ids if indegree[node_id] > 0)
        raise ValueError(f"automatic layout supports an acyclic main graph; explicit geometry is required for cyclic nodes: {cyclic}")
    return ranks


def geometry_valid(points, nodes, canvas):
    if any(x < 0 or y < 0 or x > canvas["width"] or y > canvas["height"] for x, y in points):
        return False
    if any(math.dist(points[index], points[index + 1]) < 1e-6 for index in range(len(points) - 1)):
        return False
    for index in range(len(points) - 1):
        for node in nodes:
            if segment_enters_node(points[index], points[index + 1], node):
                return False
    return True


def edge_points(edge, nodes_by_id, waypoints):
    source, target = nodes_by_id[edge["from"]], nodes_by_id[edge["to"]]
    source_toward = waypoints[0] if waypoints else center(target)
    target_toward = waypoints[-1] if waypoints else center(source)
    start, _, _ = resolve_port(source, edge.get("from_port"), source_toward)
    end, _, _ = resolve_port(target, edge.get("to_port"), target_toward)
    return [start] + waypoints + [end]


def route_edge(edge, nodes, nodes_by_id, canvas):
    explicit = [(finite(point[0], "waypoint x"), finite(point[1], "waypoint y")) for point in edge.get("waypoints", [])]
    if explicit:
        if not geometry_valid(edge_points(edge, nodes_by_id, explicit), nodes, canvas):
            raise ValueError(f"edge {edge['id']} explicit waypoints cross a node or leave the canvas")
        return explicit, False
    if not geometry_valid(edge_points(edge, nodes_by_id, []), nodes, canvas):
        direct_valid = False
    else:
        direct_valid = True
    if direct_valid and edge.get("kind") != "recycle" and edge.get("from") != edge.get("to"):
        return [], False
    source, target = nodes_by_id[edge["from"]], nodes_by_id[edge["to"]]
    sc, tc = center(source), center(target)
    bottom = max(node["y"] + node["height"] for node in nodes) + 48
    top = min(node["y"] for node in nodes) - 48
    right = max(node["x"] + node["width"] for node in nodes) + 48
    left = min(node["x"] for node in nodes) - 48
    candidates = []
    if source == target:
        for y in (bottom, top):
            candidates.append([(sc[0] + source["width"] / 2 + 42, sc[1]),
                               (sc[0] + source["width"] / 2 + 42, y), (sc[0], y)])
        for x in (right, left):
            candidates.append([(x, sc[1]), (x, sc[1] + source["height"] / 2 + 42), (sc[0], sc[1] + source["height"] / 2 + 42)])
    elif edge.get("kind") == "recycle":
        candidates.extend([[(sc[0], bottom), (tc[0], bottom)], [(sc[0], top), (tc[0], top)]])
        for y in (bottom, top):
            candidates.extend([
                [(sc[0], y), (target["x"] - 42, y), (target["x"] - 42, tc[1])],
                [(sc[0], y), (target["x"] + target["width"] + 42, y),
                 (target["x"] + target["width"] + 42, tc[1])]
            ])
    else:
        start = edge_points(edge, nodes_by_id, [])[0]
        end = edge_points(edge, nodes_by_id, [])[-1]
        mid_x, mid_y = (start[0] + end[0]) / 2, (start[1] + end[1]) / 2
        candidates.extend([
            [(mid_x, start[1]), (mid_x, end[1])],
            [(start[0], mid_y), (end[0], mid_y)],
            [(sc[0], bottom), (tc[0], bottom)],
            [(sc[0], top), (tc[0], top)],
            [(right, sc[1]), (right, tc[1])],
            [(left, sc[1]), (left, tc[1])]
        ])
    valid = []
    for waypoints in candidates:
        points = edge_points(edge, nodes_by_id, waypoints)
        if geometry_valid(points, nodes, canvas):
            length = sum(math.dist(points[index], points[index + 1]) for index in range(len(points) - 1))
            valid.append((length + 0.1 * len(waypoints), waypoints))
    if not valid:
        raise ValueError(f"edge {edge['id']} needs explicit obstacle-avoiding waypoints")
    valid.sort(key=lambda item: (item[0], [(point[0], point[1]) for point in item[1]]))
    return valid[0][1], True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--report", required=True)
    args = parser.parse_args()
    try:
        source_path = Path(args.spec).resolve()
        output = Path(args.output).resolve()
        report_path = Path(args.report).resolve()
        assert_distinct_paths((("specification", source_path), ("output", output), ("report", report_path)))
        raw = source_path.read_bytes()
        original = json.loads(raw.decode("utf-8"))
        spec = copy.deepcopy(original)
        canvas = spec.get("canvas", {})
        canvas["width"] = finite(canvas.get("width"), "canvas.width")
        canvas["height"] = finite(canvas.get("height"), "canvas.height")
        nodes = spec.get("nodes", [])
        edges = spec.get("edges", [])
        if not nodes:
            raise ValueError("automatic layout requires at least one node")
        nodes_by_id = {node["id"]: node for node in nodes}
        if len(nodes_by_id) != len(nodes):
            raise ValueError("node IDs must be unique")
        ranks = ranks_for(nodes, edges)
        assignments = []
        for node in nodes:
            kind = node.get("kind", "equipment")
            node["kind"] = kind
            default_width = 190 if kind in {"equipment", "decision"} else 175
            default_height = 130 if kind == "equipment" and node.get("symbol") else (145 if kind == "decision" else (90 if kind in {"input", "output", "terminal"} else 105))
            node["width"] = finite(node.get("width", default_width), f"node {node['id']}.width")
            node["height"] = finite(node.get("height", default_height), f"node {node['id']}.height")
        lanes = spec.get("lanes", [])
        lane_by_id = {lane["id"]: lane for lane in lanes}
        regions = {}
        for lane in lanes:
            for key in ("x", "y", "width", "height"):
                if key not in lane:
                    raise ValueError("automatic layout currently requires explicit lane geometry")
                lane[key] = finite(lane[key], f"lane {lane['id']}.{key}")
            regions[lane["id"]] = lane
        if not regions:
            regions["__default__"] = {"x": 35.0, "y": 70.0, "width": canvas["width"] - 70, "height": canvas["height"] - 165}
        occupied = []
        pending = []
        for node in nodes:
            has_x, has_y = "x" in node, "y" in node
            if has_x != has_y:
                raise ValueError(f"node {node['id']} must provide both x and y or neither")
            if has_x:
                node["x"] = finite(node["x"], f"node {node['id']}.x")
                node["y"] = finite(node["y"], f"node {node['id']}.y")
                occupied.append(node)
            else:
                pending.append(node)
            lane_id = node.get("lane")
            if lane_id and lane_id not in lane_by_id:
                raise ValueError(f"node {node['id']} refers to an unknown lane")
        by_region = defaultdict(list)
        for node in pending:
            by_region[node.get("lane", "__default__")].append(node)
        for region_id, region_nodes in by_region.items():
            if region_id not in regions:
                raise ValueError(f"no automatic layout region for lane {region_id}")
            region = regions[region_id]
            region_ranks = sorted({ranks[node["id"]] for node in region_nodes})
            columns = {rank: index for index, rank in enumerate(region_ranks)}
            count = max(1, len(columns))
            available = region["width"] - 90
            spacing = min(235, available / count)
            for rank, column in columns.items():
                column_nodes = [node for node in region_nodes if ranks[node["id"]] == rank]
                next_y = region["y"] + 42
                for node in column_nodes:
                    x = region["x"] + 45 + column * spacing
                    y = next_y
                    while any(overlaps(node | {"x": x, "y": y}, other) for other in occupied):
                        y += 24
                    if x + node["width"] > region["x"] + region["width"] - 12 or y + node["height"] > region["y"] + region["height"] - 12:
                        raise ValueError(f"automatic layout has insufficient space for node {node['id']}; provide coordinates or enlarge the canvas/lane")
                    node["x"], node["y"] = x, y
                    assignments.append({"node_id": node["id"], "rank": rank, "x": x, "y": y,
                                        "width": node["width"], "height": node["height"]})
                    occupied.append(node)
                    next_y = y + node["height"] + 34
        edge_records = []
        for edge in edges:
            waypoints, generated = route_edge(edge, nodes, nodes_by_id, canvas)
            if generated:
                edge["waypoints"] = [[round(x, 3), round(y, 3)] for x, y in waypoints]
            edge_records.append({"edge_id": edge["id"], "generated_waypoints": edge.get("waypoints", []) if generated else []})
        if sha256_bytes(source_path.read_bytes()) != sha256_bytes(raw):
            raise ValueError("input specification changed during layout; refusing success")
        output.parent.mkdir(parents=True, exist_ok=True)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        serialized = (json.dumps(spec, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        output.write_bytes(serialized)
        report = {"status": "complete", "input": str(source_path), "input_sha256": sha256_bytes(raw),
                  "output": str(output), "output_sha256": sha256_bytes(serialized),
                  "resolved_nodes": assignments, "edge_routes": edge_records,
                  "scope": "Deterministic geometry only; scientific topology comes exclusively from the declared specification."}
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"status": "complete", "output": str(output), "positioned_nodes": len(assignments),
                          "routed_edges": sum(bool(item["generated_waypoints"]) for item in edge_records)}))
        return 0
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
