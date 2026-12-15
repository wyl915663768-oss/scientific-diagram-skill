#!/usr/bin/env python3
"""Portable synthetic regression tests; no official cases or prepared formal outputs."""

import copy
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zlib

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
ASSETS = SKILL_DIR / "assets"
sys.path.insert(0, str(SCRIPT_DIR))
from audit_delivery import check_png  # noqa: E402


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def png_chunk(kind, payload):
    return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF)


def synthetic_png():
    """A valid 1x1 RGBA PNG for parser/status tests, not a figure rendering."""
    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", ihdr) +
            png_chunk(b"IDAT", zlib.compress(b"\x00\x00\x00\x00\xff")) + png_chunk(b"IEND", b""))


class SkillRegressionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="source-grounded-self-test-")
        self.work = Path(self.temporary.name)
        self.env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")

    def tearDown(self):
        self.temporary.cleanup()

    def run_script(self, name, *arguments, env=None):
        return subprocess.run([sys.executable, str(SCRIPT_DIR / name), *map(str, arguments)],
                              capture_output=True, text=True, check=False, timeout=180,
                              env=self.env if env is None else env)

    def load_json(self, path):
        return json.loads(Path(path).read_text(encoding="utf-8"))

    def write_json(self, path, payload):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def build_generic(self, spec, stem="figure"):
        output = self.work / f"{stem}.svg"
        manifest = self.work / f"{stem}-manifest.json"
        completed = self.run_script("build_schematic.py", "--spec", spec, "--output", output, "--manifest", manifest)
        return completed, output, manifest

    def build_route(self, spec, stem="route"):
        output = self.work / f"{stem}.svg"
        manifest = self.work / f"{stem}-manifest.json"
        completed = self.run_script("build_route.py", "--spec", spec, "--output", output, "--manifest", manifest)
        return completed, output, manifest

    def test_explicit_route_build_audit_and_determinism(self):
        first, original, manifest = self.build_route(ASSETS / "example_route_spec.json", "first")
        self.assertEqual(first.returncode, 0, first.stderr)
        second, duplicate, _ = self.build_route(ASSETS / "example_route_spec.json", "second")
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(sha256(original), sha256(duplicate))
        audit = self.work / "route-audit.json"
        completed = self.run_script("audit_route.py", "--spec", ASSETS / "example_route_spec.json",
                                    "--svg", original, "--manifest", manifest, "--output", audit)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        root = ET.parse(original).getroot()
        ids = [element.get("id") for element in root.iter() if element.get("id")]
        self.assertEqual(len(ids), len(set(ids)))
        relation = next(element for element in root.iter() if element.get("data-relation-id") == "recycle-1")
        self.assertEqual(relation.get("data-from"), "reactor")
        self.assertEqual(relation.get("data-to"), "feed")

    def test_geometry_free_layout_evidence_build_and_symbol_audit(self):
        resolved = self.work / "resolved.json"
        layout = self.work / "layout.json"
        completed = self.run_script("layout_route.py", "--spec", ASSETS / "example_layout_spec.json",
                                    "--output", resolved, "--report", layout)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        evidence_audit = self.work / "evidence-audit.json"
        completed = self.run_script("audit_evidence.py", "--evidence", ASSETS / "example_evidence.json",
                                    "--spec", resolved, "--output", evidence_audit)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        built, svg, manifest = self.build_route(resolved, "apparatus")
        self.assertEqual(built.returncode, 0, built.stderr)
        audit = self.work / "route-audit.json"
        completed = self.run_script("audit_route.py", "--spec", resolved, "--svg", svg,
                                    "--manifest", manifest, "--output", audit)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        root = ET.parse(svg).getroot()
        pump = next(element for element in root.iter() if element.get("id") == "node-pump-symbol-impeller")
        self.assertEqual(pump.tag.rsplit("}", 1)[-1], "path")

    def test_invalid_port_duplicate_step_and_generated_id_collision_fail(self):
        spec = self.load_json(ASSETS / "example_route_spec.json")
        spec["edges"][0]["to_port"] = "missing"
        bad_port = self.work / "bad-port.json"
        self.write_json(bad_port, spec)
        completed, _, _ = self.build_route(bad_port, "bad-port")
        self.assertNotEqual(completed.returncode, 0)
        spec = self.load_json(ASSETS / "example_route_spec.json")
        spec["nodes"][2]["step_number"] = "1"
        duplicate_step = self.work / "duplicate-step.json"
        self.write_json(duplicate_step, spec)
        completed, _, _ = self.build_route(duplicate_step, "duplicate-step")
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("duplicate step number", completed.stderr)
        generic = self.load_json(ASSETS / "example_spec.json")
        collision = copy.deepcopy(generic["nodes"][0])
        collision.update({"id": "a-label", "label": "Collision", "x": 100, "y": 250})
        generic["nodes"].append(collision)
        generic["groups"][0]["contains"].append("a-label")
        path = self.work / "collision.json"
        self.write_json(path, generic)
        completed, _, _ = self.build_generic(path, "collision")
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("duplicate IDs", completed.stderr)

    def test_generic_geometry_and_legend_tampering_are_rejected(self):
        built, svg, manifest = self.build_generic(ASSETS / "example_spec.json", "generic")
        self.assertEqual(built.returncode, 0, built.stderr)
        audit = self.work / "generic-audit.json"
        completed = self.run_script("audit_schematic.py", "--spec", ASSETS / "example_spec.json",
                                    "--svg", svg, "--manifest", manifest, "--output", audit)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        root = ET.parse(svg)
        edge = next(element for element in root.iter() if element.get("id") == "edge-r1")
        edge.set("d", "M 0 0 L 1 1")
        root.write(svg, encoding="utf-8", xml_declaration=True)
        payload = self.load_json(manifest)
        payload["svg_sha256"] = sha256(svg)
        self.write_json(manifest, payload)
        completed = self.run_script("audit_schematic.py", "--spec", ASSETS / "example_spec.json",
                                    "--svg", svg, "--manifest", manifest, "--output", audit)
        self.assertNotEqual(completed.returncode, 0)
        self.assertTrue(any("path geometry" in error for error in self.load_json(audit)["errors"]))

        spec = self.load_json(ASSETS / "example_spec.json")
        spec["edges"][0]["color"] = "#123456"
        custom_spec = self.work / "custom-color.json"
        self.write_json(custom_spec, spec)
        built, custom_svg, custom_manifest = self.build_generic(custom_spec, "custom")
        self.assertEqual(built.returncode, 0, built.stderr)
        root = ET.parse(custom_svg)
        legend = next(element for element in root.iter() if element.get("id") == "legend-leg-a-line")
        self.assertEqual(legend.get("stroke"), "#123456")
        legend.set("stroke", "#000000")
        root.write(custom_svg, encoding="utf-8", xml_declaration=True)
        payload = self.load_json(custom_manifest)
        payload["svg_sha256"] = sha256(custom_svg)
        self.write_json(custom_manifest, payload)
        completed = self.run_script("audit_schematic.py", "--spec", custom_spec, "--svg", custom_svg,
                                    "--manifest", custom_manifest, "--output", self.work / "color-audit.json")
        self.assertNotEqual(completed.returncode, 0)
        self.assertTrue(any("legend" in error and "color" in error for error in self.load_json(self.work / "color-audit.json")["errors"]))

    def test_biological_membrane_encoding_and_explicit_endpoint_audit(self):
        evidence_audit = self.work / "pathway-evidence-audit.json"
        completed = self.run_script("audit_evidence.py", "--evidence", ASSETS / "example_pathway_evidence.json",
                                    "--spec", ASSETS / "example_pathway_spec.json", "--output", evidence_audit)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        built, svg, manifest = self.build_generic(ASSETS / "example_pathway_spec.json", "pathway")
        self.assertEqual(built.returncode, 0, built.stderr)
        audit = self.work / "pathway-audit.json"
        completed = self.run_script("audit_schematic.py", "--spec", ASSETS / "example_pathway_spec.json",
                                    "--svg", svg, "--manifest", manifest, "--output", audit)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        tree = ET.parse(svg)
        receptor = next(element for element in tree.getroot().iter() if element.get("id") == "node-receptor")
        self.assertEqual(receptor.get("data-transmembrane"), "true")
        self.assertEqual(receptor.get("data-membrane-id"), "plasma_membrane")
        activation = next(element for element in tree.getroot().iter() if element.get("id") == "edge-r_activate")
        self.assertIsNone(activation.get("marker-end"))
        marker = next(element for element in tree.getroot().iter() if element.get("id") == "marker-r_activate")
        marker.set("d", "M 0 0 L 1 1 L 2 2 Z")
        tree.write(svg, encoding="utf-8", xml_declaration=True)
        payload = self.load_json(manifest)
        payload["svg_sha256"] = sha256(svg)
        self.write_json(manifest, payload)
        completed = self.run_script("audit_schematic.py", "--spec", ASSETS / "example_pathway_spec.json",
                                    "--svg", svg, "--manifest", manifest, "--output", audit)
        self.assertNotEqual(completed.returncode, 0)
        self.assertTrue(any("marker geometry/direction" in error for error in self.load_json(audit)["errors"]))

    def test_biological_invalid_location_category_and_legend_tampering_fail(self):
        spec = self.load_json(ASSETS / "example_pathway_spec.json")
        spec["nodes"][1]["y"] = 100
        invalid_location = self.work / "invalid-location.json"
        self.write_json(invalid_location, spec)
        completed, _, _ = self.build_generic(invalid_location, "invalid-location")
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("cross and be centered", completed.stderr)
        spec = self.load_json(ASSETS / "example_pathway_spec.json")
        spec["nodes"][2]["encodings"][0]["value"] = "undeclared"
        unknown_category = self.work / "unknown-category.json"
        self.write_json(unknown_category, spec)
        completed, _, _ = self.build_generic(unknown_category, "unknown-category")
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("no category", completed.stderr)
        evidence = self.load_json(ASSETS / "example_pathway_evidence.json")
        evidence["relations"][0]["directed"] = True
        bad_evidence = self.work / "bad-binding-evidence.json"
        self.write_json(bad_evidence, evidence)
        completed = self.run_script("audit_evidence.py", "--evidence", bad_evidence,
                                    "--spec", ASSETS / "example_pathway_spec.json", "--output", self.work / "bad-binding-audit.json")
        self.assertNotEqual(completed.returncode, 0)
        built, svg, manifest = self.build_generic(ASSETS / "example_pathway_spec.json", "encoding-tamper")
        self.assertEqual(built.returncode, 0, built.stderr)
        tree = ET.parse(svg)
        swatch = next(element for element in tree.getroot().iter() if element.get("id") == "encoding-abundance-item-0")
        swatch.set("fill", "#000000")
        tree.write(svg, encoding="utf-8", xml_declaration=True)
        payload = self.load_json(manifest)
        payload["svg_sha256"] = sha256(svg)
        self.write_json(manifest, payload)
        audit = self.work / "encoding-tamper-audit.json"
        completed = self.run_script("audit_schematic.py", "--spec", ASSETS / "example_pathway_spec.json",
                                    "--svg", svg, "--manifest", manifest, "--output", audit)
        self.assertNotEqual(completed.returncode, 0)
        self.assertTrue(any("visible color" in error for error in self.load_json(audit)["errors"]))

    def test_size_encoding_updates_geometry_and_audits(self):
        spec = self.load_json(ASSETS / "example_pathway_spec.json")
        spec["encodings"].append({"id": "encoded_width", "label": "Synthetic width", "channel": "width",
                                  "mode": "categorical", "source_ids": ["SYNTHETIC"], "items": [
                                      {"value": "large", "label": "Large", "size": 180},
                                      {"value": "small", "label": "Small", "size": 130}]})
        spec["nodes"][2]["encodings"].append({"id": "encoded_width", "value": "large"})
        path = self.work / "size-encoding.json"
        self.write_json(path, spec)
        built, svg, manifest = self.build_generic(path, "size-encoding")
        self.assertEqual(built.returncode, 0, built.stderr)
        audit = self.work / "size-encoding-audit.json"
        completed = self.run_script("audit_schematic.py", "--spec", path, "--svg", svg, "--manifest", manifest, "--output", audit)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        shape = next(element for element in ET.parse(svg).getroot().iter() if element.get("id") == "node-kinase-shape")
        self.assertEqual(float(shape.get("width")), 180)

    def test_hardlink_alias_cannot_modify_original(self):
        built, original, _ = self.build_generic(ASSETS / "example_spec.json", "hardlink")
        self.assertEqual(built.returncode, 0, built.stderr)
        alias = self.work / "alias.svg"
        os.link(original, alias)
        before = sha256(original)
        completed = self.run_script("edit_svg.py", "--source", original, "--operations", ASSETS / "example_edits.json",
                                    "--output", alias, "--manifest", self.work / "hardlink-edit.json")
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("same file", completed.stderr)
        self.assertEqual(sha256(original), before)

    def test_multiline_tspans_are_preserved_and_mismatch_fails(self):
        spec = self.load_json(ASSETS / "example_spec.json")
        spec["nodes"][0]["label"] = "Entity\nA"
        path = self.work / "multiline.json"
        self.write_json(path, spec)
        built, original, _ = self.build_generic(path, "multiline")
        self.assertEqual(built.returncode, 0, built.stderr)
        operations = self.work / "multiline-edits.json"
        operation = {"op": "set_text", "id": "node-a-label", "text": "Entity\nA edited",
                     "reason": "Synthetic multiline preservation test", "source_ids": ["SYNTHETIC"]}
        self.write_json(operations, {"operations": [operation]})
        edited = self.work / "multiline-edited.svg"
        completed = self.run_script("edit_svg.py", "--source", original, "--operations", operations,
                                    "--output", edited, "--manifest", self.work / "multiline-edit.json")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        root = ET.parse(edited).getroot()
        label = next(element for element in root.iter() if element.get("id") == "node-a-label")
        tspans = [child for child in label if child.tag.rsplit("}", 1)[-1] == "tspan"]
        self.assertEqual(["".join(item.itertext()) for item in tspans], ["Entity", "A edited"])
        operation["text"] = "flattened"
        self.write_json(operations, {"operations": [operation]})
        completed = self.run_script("edit_svg.py", "--source", original, "--operations", operations,
                                    "--output", self.work / "bad.svg", "--manifest", self.work / "bad-edit.json")
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("tspans", completed.stderr)

    def test_linked_artwork_is_embedded_and_active_content_fails(self):
        (self.work / "pixel.png").write_bytes(synthetic_png())
        source = self.work / "linked.svg"
        source.write_text('<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 50">'
                          '<text id="label" x="5" y="20">Old</text>'
                          '<image id="pixel" href="pixel.png" x="5" y="25" width="10" height="10"/></svg>', encoding="utf-8")
        operations = self.work / "linked-edits.json"
        self.write_json(operations, {"operations": [{"op": "set_text", "id": "label", "text": "New",
                        "reason": "Synthetic linked-resource edit", "source_ids": ["SYNTHETIC"]}]})
        before = sha256(source)
        edited = self.work / "out" / "edited.svg"
        completed = self.run_script("edit_svg.py", "--source", source, "--operations", operations,
                                    "--output", edited, "--manifest", self.work / "out" / "manifest.json")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn("data:image/png;base64,", edited.read_text(encoding="utf-8"))
        self.assertEqual(sha256(source), before)
        source.write_text('<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script>'
                          '<text id="label">Old</text></svg>', encoding="utf-8")
        completed = self.run_script("edit_svg.py", "--source", source, "--operations", operations,
                                    "--output", self.work / "unsafe.svg", "--manifest", self.work / "unsafe.json")
        self.assertNotEqual(completed.returncode, 0)

    def test_chart_order_null_category_and_duplicate_header(self):
        try:
            import matplotlib  # noqa: F401
            import numpy  # noqa: F401
        except ImportError:
            self.skipTest("Matplotlib/NumPy unavailable")
        (self.work / "data.csv").write_text("condition,response,group\ncontrol,1,A\ntreated,2,A\ncontrol,1.5,B\ntreated,2.5,B\n", encoding="utf-8")
        spec = {"data": "data.csv", "chart_type": "bar", "x": "condition", "y": "response", "category": "group",
                "categories": [{"value": "B", "label": "Group B", "color": "#CC6677", "marker": "s"},
                               {"value": "A", "label": "Group A", "color": "#4477AA", "marker": "o"}],
                "source_ids": ["SYNTHETIC"]}
        path = self.work / "chart.json"
        self.write_json(path, spec)
        completed = self.run_script("plot_chart.py", "--spec", path, "--output", self.work / "chart.svg",
                                    "--manifest", self.work / "chart-manifest.json")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual([item["value"] for item in self.load_json(self.work / "chart-manifest.json")["categories"]], ["B", "A"])
        (self.work / "null.json").write_text(json.dumps([{"x": 1, "y": 1, "category": None}]), encoding="utf-8")
        spec.update({"data": "null.json", "chart_type": "scatter", "x": "x", "y": "y",
                     "category": "category", "x_type": "numeric", "categories": None})
        null_spec = self.work / "null-spec.json"
        self.write_json(null_spec, spec)
        completed = self.run_script("plot_chart.py", "--spec", null_spec, "--output", self.work / "null.svg",
                                    "--manifest", self.work / "null-manifest.json")
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("null", completed.stderr.lower())
        (self.work / "duplicate.csv").write_text("x,x,y\n1,2,3\n", encoding="utf-8")
        duplicate_spec = self.work / "duplicate.json"
        self.write_json(duplicate_spec, {"data": "duplicate.csv", "chart_type": "scatter", "x": "x", "y": "y",
                                         "source_ids": ["SYNTHETIC"]})
        completed = self.run_script("plot_chart.py", "--spec", duplicate_spec, "--output", self.work / "duplicate.svg",
                                    "--manifest", self.work / "duplicate-manifest.json")
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("unique", completed.stderr)

    def test_png_crc_truncation_and_valid_fixture(self):
        path = self.work / "valid.png"
        path.write_bytes(synthetic_png())
        self.assertEqual(check_png(path)["width_px"], 1)
        truncated = self.work / "truncated.png"
        truncated.write_bytes(synthetic_png()[:-5])
        with self.assertRaises(ValueError):
            check_png(truncated)
        damaged = bytearray(synthetic_png())
        damaged[35] ^= 1
        damaged_path = self.work / "damaged.png"
        damaged_path.write_bytes(damaged)
        with self.assertRaises(ValueError):
            check_png(damaged_path)

    def test_export_failure_and_alias_protection_are_honest(self):
        built, svg, _ = self.build_generic(ASSETS / "example_spec.json", "export")
        self.assertEqual(built.returncode, 0, built.stderr)
        env = dict(self.env, SVG_RENDERER="definitely-unavailable")
        report = self.work / "export.json"
        completed = self.run_script("export_svg.py", "--input", svg, "--output-dir", self.work,
                                    "--basename", "exported", "--png", "--pdf", "--report", report, env=env)
        self.assertNotEqual(completed.returncode, 0)
        self.assertEqual(self.load_json(report)["status"], "failed")
        before = sha256(svg)
        completed = self.run_script("export_svg.py", "--input", svg, "--output-dir", self.work,
                                    "--basename", "export", "--png", "--report", report, env=env)
        self.assertNotEqual(completed.returncode, 0)
        self.assertEqual(sha256(svg), before)
        collision = self.work / "collision.png"
        collision.write_bytes(svg.read_bytes())
        collision_before = sha256(collision)
        completed = self.run_script("export_svg.py", "--input", collision, "--output-dir", self.work,
                                    "--basename", "collision", "--png", "--report", self.work / "collision.json", env=env)
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("distinct", completed.stderr)
        self.assertEqual(sha256(collision), collision_before)
        report_alias = self.work / "report-alias.json"
        os.link(svg, report_alias)
        completed = self.run_script("export_svg.py", "--input", svg, "--output-dir", self.work,
                                    "--basename", "other", "--png", "--report", report_alias, env=env)
        self.assertNotEqual(completed.returncode, 0)
        self.assertEqual(sha256(svg), before)

    def test_initialize_audit_and_wrong_contract_type(self):
        result = self.work / "result.json"
        completed = self.run_script("init_result.py", "--case", ASSETS / "example_case.json", "--output", result)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        payload = self.load_json(result)
        self.assertEqual(payload["own16rubric"], self.load_json(ASSETS / "example_case.json")["own16rubric"])
        audit = self.work / "delivery-audit.json"
        completed = self.run_script("audit_delivery.py", "--case", ASSETS / "example_case.json",
                                    "--result", result, "--output", audit)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertFalse(self.load_json(audit)["delivery_complete"])
        payload["status"] = "failed"
        payload["summary"] = 123
        self.write_json(result, payload)
        completed = self.run_script("audit_delivery.py", "--case", ASSETS / "example_case.json",
                                    "--result", result, "--output", audit)
        self.assertNotEqual(completed.returncode, 0)
        self.assertTrue(any("summary" in error for error in self.load_json(audit)["errors"]))
        before = sha256(result)
        completed = self.run_script("audit_delivery.py", "--case", ASSETS / "example_case.json",
                                    "--result", result, "--output", result)
        self.assertEqual(completed.returncode, 2)
        self.assertEqual(sha256(result), before)

    def test_containment_parallel_and_resolved_issue_semantics(self):
        evidence = self.load_json(ASSETS / "example_evidence.json")
        evidence["relations"].extend([
            {"relation_id": "contains-feed", "subject": "preparation", "object": "feed", "type": "containment",
             "directed": True, "source_ids": ["SYNTHETIC"], "locator": "Preparation stage", "inferred": False},
            {"relation_id": "parallel-pump-reactor", "subject": "pump", "object": "reactor", "type": "parallel",
             "directed": False, "source_ids": ["SYNTHETIC"], "locator": "Synthetic scheduling statement", "inferred": False}
        ])
        path = self.work / "containment-evidence.json"
        self.write_json(path, evidence)
        (self.work / "example_source.md").write_bytes((ASSETS / "example_source.md").read_bytes())
        spec_path = self.work / "route-spec.json"
        spec_path.write_bytes((ASSETS / "example_route_spec.json").read_bytes())
        audit = self.work / "containment-audit.json"
        completed = self.run_script("audit_evidence.py", "--evidence", path, "--spec", spec_path, "--output", audit)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        evidence["relations"][-2]["object"] = "collector"
        self.write_json(path, evidence)
        completed = self.run_script("audit_evidence.py", "--evidence", path, "--spec", spec_path, "--output", audit)
        self.assertNotEqual(completed.returncode, 0)
        self.assertTrue(any("not represented" in error for error in self.load_json(audit)["errors"]))
        evidence["relations"][-2]["object"] = "feed"
        evidence["entities"][0]["inferred"] = True
        evidence["issues"] = [{"element_ids": ["feed"], "resolved": True}]
        self.write_json(path, evidence)
        completed = self.run_script("audit_evidence.py", "--evidence", path, "--spec", spec_path, "--output", audit)
        self.assertNotEqual(completed.returncode, 0)

    def test_blocked_without_artifacts_and_complete_gate(self):
        result = self.work / "result.json"
        completed = self.run_script("init_result.py", "--case", ASSETS / "example_case.json", "--output", result)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        payload = self.load_json(result)
        payload.update({"status": "blocked", "summary": "Synthetic blocked result without a usable figure.",
                        "uncertainty": [{"kind": "missing_material", "element_ids": [], "detail": "Synthetic missing source",
                                         "impact": "no figure", "resolution": "supply source", "resolved": False}]})
        self.write_json(result, payload)
        audit = self.work / "delivery-audit.json"
        completed = self.run_script("audit_delivery.py", "--case", ASSETS / "example_case.json", "--result", result, "--output", audit)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertFalse(self.load_json(audit)["delivery_complete"])
        payload["status"] = "complete"
        self.write_json(result, payload)
        completed = self.run_script("audit_delivery.py", "--case", ASSETS / "example_case.json", "--result", result,
                                    "--output", audit, "--downgrade-on-error")
        self.assertNotEqual(completed.returncode, 0)
        self.assertEqual(self.load_json(result)["status"], "failed")
        errors = self.load_json(audit)["errors"]
        self.assertTrue(any("structured evidence check" in error for error in errors))
        self.assertTrue(any("unresolved uncertainty" in error for error in errors))

    def prepare_finalizer(self):
        output = self.work / "output"
        work = self.work / "work"
        output.mkdir()
        work.mkdir()
        evidence = work / "evidence.json"
        evidence.write_bytes((ASSETS / "example_evidence.json").read_bytes())
        (work / "example_source.md").write_bytes((ASSETS / "example_source.md").read_bytes())
        spec = work / "figure.spec.json"
        spec.write_bytes((ASSETS / "example_route_spec.json").read_bytes())
        result = output / "result.json"
        completed = self.run_script("init_result.py", "--case", ASSETS / "example_case.json", "--output", result)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        svg = output / "figure.svg"
        manifest = output / "route-manifest.json"
        completed = self.run_script("build_route.py", "--spec", spec, "--output", svg, "--manifest", manifest)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        evidence_audit = output / "evidence-audit.json"
        completed = self.run_script("audit_evidence.py", "--evidence", evidence, "--spec", spec, "--output", evidence_audit)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        route_audit = output / "route-audit.json"
        completed = self.run_script("audit_route.py", "--spec", spec, "--svg", svg,
                                    "--manifest", manifest, "--output", route_audit)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        # This valid synthetic PNG tests partial-status bookkeeping only; it is not a rendered figure.
        png = output / "figure.png"
        png.write_bytes(synthetic_png())
        export = output / "export-report.json"
        self.write_json(export, {"status": "partial", "input_sha256": sha256(svg), "exports": [
            {"format": "png", "status": "complete", "path": str(png), "sha256": sha256(png), "renderer": "synthetic-status-fixture"},
            {"format": "pdf", "status": "failed", "path": str(output / "figure.pdf"), "error": "synthetic renderer failure"}
        ]})
        return output, work, evidence, spec, result, svg, manifest, evidence_audit, route_audit, export

    def finalize(self, prepared, change=None, scientific=None):
        output, _, evidence, spec, result, svg, manifest, evidence_audit, route_audit, export = prepared
        arguments = ["--case", ASSETS / "example_case.json", "--result", result, "--evidence", evidence,
                     "--spec", spec, "--editable-source", svg, "--export-report", export,
                     "--evidence-audit", evidence_audit, "--topology-audit", route_audit, "--manifest", manifest]
        if change:
            arguments.extend(["--change-record", change])
        if scientific:
            arguments.extend(["--scientific-review", scientific])
        return self.run_script("finalize_result.py", *arguments)

    def test_finalizer_partial_export_idempotency_and_stale_bindings(self):
        prepared = self.prepare_finalizer()
        output, _, evidence, _, result, svg, *_ = prepared
        change = self.work / "change.json"
        self.write_json(change, {"element_ids": ["flow-1"], "before": "draft", "after": "source-checked",
                                 "reason": "Synthetic change-record idempotency test", "source_ids": ["SYNTHETIC"]})
        completed = self.finalize(prepared, change=change)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        payload = self.load_json(result)
        self.assertEqual(payload["status"], "partial")
        self.assertTrue(any("PDF export" in item.get("detail", "") for item in payload["uncertainty"]))
        self.assertIn("preview_png", payload["artifacts"])
        completed = self.finalize(prepared, change=change)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        payload = self.load_json(result)
        self.assertEqual(len(payload["change_records"]), 1, payload["change_records"])
        audit = output / "delivery-audit.json"
        completed = self.run_script("audit_delivery.py", "--case", ASSETS / "example_case.json",
                                    "--result", result, "--output", audit)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr + json.dumps(self.load_json(audit), ensure_ascii=False))
        self.assertFalse(self.load_json(audit)["delivery_complete"])
        ledger = self.load_json(evidence)
        ledger["entities"][0]["display_label"] = "Changed after evidence audit"
        self.write_json(evidence, ledger)
        completed = self.finalize(prepared, change=change)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        payload = self.load_json(result)
        self.assertTrue(any("evidence-ledger hash" in item.get("detail", "") for item in payload["uncertainty"]))

        export_path = prepared[-1]
        export_payload = self.load_json(export_path)
        export_payload["exports"].append(copy.deepcopy(export_payload["exports"][-1]))
        self.write_json(export_path, export_payload)
        before = sha256(result)
        completed = self.finalize(prepared, change=change)
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("duplicate export format", completed.stderr)
        self.assertEqual(sha256(result), before)
        export_payload["exports"] = export_payload["exports"][:-1]
        self.write_json(export_path, export_payload)

        before = sha256(result)
        svg.write_text(svg.read_text(encoding="utf-8").replace("Feed reservoir", "Tampered"), encoding="utf-8")
        completed = self.finalize(prepared, change=change)
        self.assertNotEqual(completed.returncode, 0)
        self.assertEqual(sha256(result), before)

    def test_original_biological_contract_fields_are_populated_and_preserved(self):
        output = self.work / "contract-output"
        output.mkdir()
        result = output / "result.json"
        completed = self.run_script("init_result.py", "--case", ASSETS / "example_pathway_case.json", "--output", result)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        svg = output / "figure.svg"
        manifest = output / "build-manifest.json"
        completed = self.run_script("build_schematic.py", "--spec", ASSETS / "example_pathway_spec.json",
                                    "--output", svg, "--manifest", manifest)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        evidence_audit = output / "evidence-audit.json"
        completed = self.run_script("audit_evidence.py", "--evidence", ASSETS / "example_pathway_evidence.json",
                                    "--spec", ASSETS / "example_pathway_spec.json", "--output", evidence_audit)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        topology_audit = output / "topology-audit.json"
        completed = self.run_script("audit_schematic.py", "--spec", ASSETS / "example_pathway_spec.json",
                                    "--svg", svg, "--manifest", manifest, "--output", topology_audit)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        completed = self.run_script("finalize_result.py", "--case", ASSETS / "example_pathway_case.json", "--result", result,
                                    "--evidence", ASSETS / "example_pathway_evidence.json", "--spec", ASSETS / "example_pathway_spec.json",
                                    "--editable-source", svg, "--evidence-audit", evidence_audit,
                                    "--topology-audit", topology_audit, "--manifest", manifest)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        payload = self.load_json(result)
        self.assertEqual(payload["case_id"], "SYN-FIGURE")
        self.assertEqual(payload["editable_source"], "figure.svg")
        self.assertEqual(payload["export_artifact"], [])
        self.assertIsInstance(payload["content_map"], dict)
        self.assertIsInstance(payload["compliance_checks"], dict)
        self.assertTrue(payload["exceptions"])
        self.assertEqual(payload["own16rubric"], self.load_json(ASSETS / "example_pathway_case.json")["own16rubric"])
        completed = self.run_script("audit_delivery.py", "--case", ASSETS / "example_pathway_case.json",
                                    "--result", result, "--output", output / "delivery-audit.json")
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertFalse(self.load_json(output / "delivery-audit.json")["delivery_complete"])

    def test_unknown_scientific_review_id_is_not_accepted(self):
        prepared = self.prepare_finalizer()
        output, _, _, spec, result, svg, *_ = prepared
        scientific = self.work / "scientific.json"
        self.write_json(scientific, {"status": "passed", "method": "Synthetic negative test",
                                     "spec_sha256": sha256(spec), "svg_sha256": sha256(svg),
                                     "verified_elements": ["unknown-element"]})
        completed = self.finalize(prepared, scientific=scientific)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        payload = self.load_json(result)
        self.assertEqual(payload["status"], "partial")
        self.assertTrue(any("unknown-element" in item.get("element_ids", []) for item in payload["uncertainty"]))
    def test_png_only_requirement_does_not_invent_pdf_requirement(self):
        prepared = self.prepare_finalizer()
        _, _, evidence, spec, result, _, _, evidence_audit, _, export = prepared
        ledger = self.load_json(evidence)
        ledger["constraints"]["formats"] = ["svg", "png"]
        self.write_json(evidence, ledger)
        completed = self.run_script("audit_evidence.py", "--evidence", evidence, "--spec", spec, "--output", evidence_audit)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        report = self.load_json(export)
        report["status"] = "complete"
        report["exports"] = report["exports"][:1]
        self.write_json(export, report)
        completed = self.finalize(prepared)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        payload = self.load_json(result)
        self.assertEqual(payload["checks"]["export"]["required_formats"], ["png"])
        self.assertEqual(payload["checks"]["export"]["status"], "passed")
        self.assertFalse(any("PDF export" in item.get("detail", "") for item in payload["uncertainty"]))

    def test_inhibition_contact_transmembrane_end_and_unicode_identifiers(self):
        built, svg, manifest = self.build_generic(ASSETS / "example_spec.json", "inhibition")
        self.assertEqual(built.returncode, 0, built.stderr)
        root = ET.parse(svg).getroot()
        edge = next(item for item in root.iter() if item.get("id") == "edge-r2")
        endpoint = [float(value) for value in edge.get("d").split()[-2:]]
        self.assertEqual(endpoint, [530.0, 187.5])
        spec = self.load_json(ASSETS / "example_pathway_spec.json")
        spec["membranes"][0]["width"] = 800
        spec["nodes"][1]["x"] = 800
        path = self.work / "off-end.json"
        self.write_json(path, spec)
        completed, _, _ = self.build_generic(path, "off-end")
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("longitudinal span", completed.stderr)
        spec = self.load_json(ASSETS / "example_pathway_spec.json")
        spec["nodes"][1]["identifiers"] = ["HGNC: 1", "受体 β"]
        path = self.work / "identifiers.json"
        self.write_json(path, spec)
        built, svg, manifest = self.build_generic(path, "identifiers")
        self.assertEqual(built.returncode, 0, built.stderr)
        node = next(item for item in ET.parse(svg).getroot().iter() if item.get("id") == "node-receptor")
        self.assertEqual(json.loads(node.get("data-identifiers")), ["HGNC: 1", "受体 β"])
        audit = self.work / "identifiers-audit.json"
        completed = self.run_script("audit_schematic.py", "--spec", path, "--svg", svg,
                                    "--manifest", manifest, "--output", audit)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)

    def test_visible_text_font_canvas_marker_and_size_swatch_tampering_fail(self):
        built, svg, manifest = self.build_generic(ASSETS / "example_pathway_spec.json", "visible")
        self.assertEqual(built.returncode, 0, built.stderr)
        tree = ET.parse(svg)
        root = tree.getroot()
        group_label = next(item for item in root.iter() if item.get("id") == "group-cytosol-label")
        group_label.text = "Tampered compartment"
        gene = next(item for item in root.iter() if item.get("id") == "node-target_gene-label")
        gene.set("font-style", "normal")
        panel = next(item for item in root.iter() if item.get("id") == "note-synthetic")
        panel.set("x", "5000")
        tree.write(svg, encoding="utf-8", xml_declaration=True)
        payload = self.load_json(manifest)
        payload["svg_sha256"] = sha256(svg)
        self.write_json(manifest, payload)
        audit = self.work / "visible-audit.json"
        completed = self.run_script("audit_schematic.py", "--spec", ASSETS / "example_pathway_spec.json",
                                    "--svg", svg, "--manifest", manifest, "--output", audit)
        self.assertNotEqual(completed.returncode, 0)
        errors = self.load_json(audit)["errors"]
        self.assertTrue(any("group" in error and ("text" in error or "label" in error) for error in errors), errors)
        self.assertTrue(any("font" in error and "style" in error for error in errors), errors)
        self.assertTrue(any("canvas" in error for error in errors))

        spec = self.load_json(ASSETS / "example_pathway_spec.json")
        spec["encodings"].append({"id": "encoded_width", "label": "Width", "channel": "width",
                                  "mode": "categorical", "source_ids": ["SYNTHETIC"],
                                  "items": [{"value": "large", "label": "Large", "size": 180}]})
        spec["nodes"][2]["encodings"].append({"id": "encoded_width", "value": "large"})
        path = self.work / "swatch.json"
        self.write_json(path, spec)
        built, svg, manifest = self.build_generic(path, "swatch")
        self.assertEqual(built.returncode, 0, built.stderr)
        tree = ET.parse(svg)
        swatch = next(item for item in tree.getroot().iter() if item.get("id") == "encoding-encoded_width-item-0")
        swatch.set("width", "20")
        tree.write(svg, encoding="utf-8", xml_declaration=True)
        payload = self.load_json(manifest)
        payload["svg_sha256"] = sha256(svg)
        self.write_json(manifest, payload)
        completed = self.run_script("audit_schematic.py", "--spec", path, "--svg", svg,
                                    "--manifest", manifest, "--output", audit)
        self.assertNotEqual(completed.returncode, 0)
        self.assertTrue(any("width" in error for error in self.load_json(audit)["errors"]))
        vertical = self.load_json(ASSETS / "example_pathway_spec.json")
        vertical["encoding_legend_y"] = 750
        vertical["encodings"].append({"id": "encoded_height", "label": "Height", "channel": "height",
                                      "mode": "categorical", "source_ids": ["SYNTHETIC"],
                                      "items": [{"value": "large", "label": "Large", "size": 100}]})
        vertical["nodes"][2]["encodings"].append({"id": "encoded_height", "value": "large"})
        vertical_path = self.work / "vertical-swatch.json"
        self.write_json(vertical_path, vertical)
        completed, _, _ = self.build_generic(vertical_path, "vertical-swatch")
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("vertically", completed.stderr)

    def test_third_node_crossing_and_curved_feedback_are_checked(self):
        spec = self.load_json(ASSETS / "example_spec.json")
        spec["edges"] = [{"id": "through", "from": "a", "to": "c", "relation": "activation",
                          "source_ids": ["SYNTHETIC"]}]
        spec["legend"] = [{"id": "leg-a", "label": "Activation", "relation": "activation"}]
        path = self.work / "through.json"
        self.write_json(path, spec)
        completed, _, _ = self.build_generic(path, "through")
        self.assertNotEqual(completed.returncode, 0)
        self.assertTrue("unrelated node" in completed.stderr or "intersect" in completed.stderr, completed.stderr)
        spec = self.load_json(ASSETS / "example_spec.json")
        spec["edges"] = [{"id": "feedback", "from": "c", "to": "a", "relation": "inhibition",
                          "curve": -0.4, "source_ids": ["SYNTHETIC"]}]
        spec["legend"] = [{"id": "leg-i", "label": "Inhibition", "relation": "inhibition"}]
        path = self.work / "curved.json"
        self.write_json(path, spec)
        built, svg, manifest = self.build_generic(path, "curved")
        self.assertEqual(built.returncode, 0, built.stderr)
        audit = self.work / "curved-audit.json"
        completed = self.run_script("audit_schematic.py", "--spec", path, "--svg", svg,
                                    "--manifest", manifest, "--output", audit)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)

    def test_evidence_dispositions_membrane_type_and_encoding_provenance(self):
        evidence = self.load_json(ASSETS / "example_pathway_evidence.json")
        evidence["relations"][2].pop("qualifier", None)
        evidence["relations"][2].pop("qualifier_disposition", None)
        spec = self.load_json(ASSETS / "example_pathway_spec.json")
        spec["edges"][2].pop("qualifier_disposition", None)
        bad_spec = self.work / "missing-disposition.json"
        bad_evidence = self.work / "missing-disposition-evidence.json"
        self.write_json(bad_spec, spec)
        self.write_json(bad_evidence, evidence)
        audit = self.work / "disposition-audit.json"
        completed = self.run_script("audit_evidence.py", "--evidence", bad_evidence,
                                    "--spec", bad_spec, "--output", audit)
        self.assertNotEqual(completed.returncode, 0)
        evidence = self.load_json(ASSETS / "example_pathway_evidence.json")
        membrane = next(item for item in evidence["entities"] if item["entity_id"] == "plasma_membrane")
        membrane["entity_type"] = "protein"
        self.write_json(bad_evidence, evidence)
        completed = self.run_script("audit_evidence.py", "--evidence", bad_evidence,
                                    "--spec", ASSETS / "example_pathway_spec.json", "--output", audit)
        self.assertNotEqual(completed.returncode, 0)
        self.assertTrue(any("membrane" in error for error in self.load_json(audit)["errors"]))
        evidence = self.load_json(ASSETS / "example_pathway_evidence.json")
        evidence["data_mappings"][0]["locator"] = ""
        self.write_json(bad_evidence, evidence)
        completed = self.run_script("audit_evidence.py", "--evidence", bad_evidence,
                                    "--spec", ASSETS / "example_pathway_spec.json", "--output", audit)
        self.assertNotEqual(completed.returncode, 0)
        self.assertTrue(any("locator" in error for error in self.load_json(audit)["errors"]))

    def test_editor_rejects_malformed_xml_and_mixed_text_without_publishing(self):
        built, svg, _ = self.build_generic(ASSETS / "example_spec.json", "editor-safe")
        self.assertEqual(built.returncode, 0, built.stderr)
        output = self.work / "editor-output.svg"
        manifest = self.work / "editor-manifest.json"
        operations = self.work / "bad-name.json"
        self.write_json(operations, {"operations": [{"op": "set_attribute", "id": "node-a-label",
                        "name": "bad name", "value": "x", "reason": "Synthetic malformed-name rejection",
                        "evidence_role": "layout_only"}]})
        completed = self.run_script("edit_svg.py", "--source", svg, "--operations", operations,
                                    "--output", output, "--manifest", manifest)
        self.assertNotEqual(completed.returncode, 0)
        self.assertFalse(output.exists())
        mixed = self.work / "mixed.svg"
        mixed.write_text('<svg xmlns="http://www.w3.org/2000/svg"><text id="label">Prefix<tspan>Old</tspan></text></svg>',
                         encoding="utf-8")
        self.write_json(operations, {"operations": [{"op": "set_text", "id": "label", "text": "New",
                        "reason": "Synthetic mixed-content rejection", "source_ids": ["SYNTHETIC"]}]})
        completed = self.run_script("edit_svg.py", "--source", mixed, "--operations", operations,
                                    "--output", output, "--manifest", manifest)
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("mixed", completed.stderr)
        self.assertFalse(output.exists())

    def test_png_requires_valid_zlib_stream_and_scanlines(self):
        valid = synthetic_png()
        ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0)
        corrupt = (b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", ihdr) +
                   png_chunk(b"IDAT", zlib.compress(b"not-scanlines")) + png_chunk(b"IEND", b""))
        path = self.work / "bad-stream.png"
        path.write_bytes(corrupt)
        with self.assertRaises(ValueError):
            check_png(path)
        valid_path = self.work / "valid-stream.png"
        valid_path.write_bytes(valid)
        self.assertTrue(check_png(valid_path)["pixel_stream_validated"])
        bad_depth_header = struct.pack(">IIBBBBB", 1, 1, 1, 6, 0, 0, 0)
        bad_depth = (b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", bad_depth_header) +
                     png_chunk(b"IDAT", zlib.compress(b"\x00\x00")) + png_chunk(b"IEND", b""))
        path = self.work / "bad-depth.png"
        path.write_bytes(bad_depth)
        with self.assertRaises(ValueError):
            check_png(path)
        interlace_header = struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 1)
        bad_interlace = (b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", interlace_header) +
                         png_chunk(b"IDAT", zlib.compress(b"\x00")) + png_chunk(b"IEND", b""))
        path = self.work / "bad-adam7.png"
        path.write_bytes(bad_interlace)
        with self.assertRaises(ValueError):
            check_png(path)
        valid_interlace = (b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", interlace_header) +
                           png_chunk(b"IDAT", zlib.compress(b"\x00\x00\x00\x00\xff")) + png_chunk(b"IEND", b""))
        path = self.work / "valid-adam7.png"
        path.write_bytes(valid_interlace)
        self.assertTrue(check_png(path)["pixel_stream_validated"])

    def pathway_element_ids(self, evidence, spec):
        ids = []
        for collection, key in (("entities", "entity_id"), ("interfaces", "interface_id"), ("relations", "relation_id")):
            ids.extend(item[key] for item in evidence.get(collection, []))
        for index, item in enumerate(evidence.get("data_mappings", [])):
            ids.append(item.get("element_id", f"data-mapping-{index + 1}"))
        known = set(ids)
        for collection in ("lanes", "groups", "membranes"):
            ids.extend(item["id"] for item in spec.get(collection, []) if item["id"] not in known)
            known.update(item["id"] for item in spec.get(collection, []))
        ids.extend(item["id"] for item in spec.get("annotations", [])
                   if item.get("role", "scientific") not in {"panel_label", "navigation", "decorative"})
        return ids

    def test_svg_only_complete_and_role_specific_hash_binding(self):
        output = self.work / "svg-only"
        output.mkdir()
        evidence = self.load_json(ASSETS / "example_pathway_evidence.json")
        evidence["constraints"]["formats"] = ["svg"]
        evidence_path = output / "evidence.json"
        (output / "example_pathway_source.md").write_bytes((ASSETS / "example_pathway_source.md").read_bytes())
        self.write_json(evidence_path, evidence)
        spec = output / "figure.spec.json"
        spec.write_bytes((ASSETS / "example_pathway_spec.json").read_bytes())
        result = output / "result.json"
        completed = self.run_script("init_result.py", "--case", ASSETS / "example_pathway_case.json", "--output", result)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        svg = output / "figure.svg"
        manifest = output / "build-manifest.json"
        built = self.run_script("build_schematic.py", "--spec", spec, "--output", svg, "--manifest", manifest)
        self.assertEqual(built.returncode, 0, built.stderr)
        evidence_audit = output / "evidence-audit.json"
        completed = self.run_script("audit_evidence.py", "--evidence", evidence_path, "--spec", spec, "--output", evidence_audit)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr + evidence_audit.read_text(encoding="utf-8"))
        topology = output / "topology-audit.json"
        completed = self.run_script("audit_schematic.py", "--spec", spec, "--svg", svg, "--manifest", manifest, "--output", topology)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        scientific = output / "scientific.json"
        self.write_json(scientific, {"status": "passed", "method": "Synthetic complete coverage test",
                                     "spec_sha256": sha256(spec), "svg_sha256": sha256(svg),
                                     "verified_elements": self.pathway_element_ids(evidence, self.load_json(spec))})
        visual = output / "visual.json"
        self.write_json(visual, {"status": "passed", "detail": "Synthetic SVG readback", "svg_sha256": sha256(svg)})
        completed = self.run_script("finalize_result.py", "--case", ASSETS / "example_pathway_case.json", "--result", result,
                                    "--evidence", evidence_path, "--spec", spec, "--editable-source", svg,
                                    "--evidence-audit", evidence_audit, "--topology-audit", topology,
                                    "--manifest", manifest, "--scientific-review", scientific, "--visual-review", visual)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        payload = self.load_json(result)
        self.assertEqual(payload["status"], "complete", json.dumps(payload["uncertainty"], ensure_ascii=False))
        self.assertEqual(payload["export_artifact"], [])
        delivery = output / "delivery-audit.json"
        completed = self.run_script("audit_delivery.py", "--case", ASSETS / "example_pathway_case.json",
                                    "--result", result, "--output", delivery)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr + delivery.read_text(encoding="utf-8"))
        scientific_payload = self.load_json(scientific)
        scientific_payload["spec_sha256"], scientific_payload["svg_sha256"] = scientific_payload["svg_sha256"], scientific_payload["spec_sha256"]
        self.write_json(scientific, scientific_payload)
        completed = self.run_script("audit_delivery.py", "--case", ASSETS / "example_pathway_case.json",
                                    "--result", result, "--output", delivery)
        self.assertNotEqual(completed.returncode, 0)
        self.assertTrue(any("specifically" in error for error in self.load_json(delivery)["errors"]))

    def test_png_complete_requires_designated_visual_export_and_evidence_bindings(self):
        prepared = self.prepare_finalizer()
        output, _, evidence, spec, result, svg, manifest, evidence_audit, route_audit, export = prepared
        ledger = self.load_json(evidence)
        ledger["constraints"]["formats"] = ["svg", "png"]
        self.write_json(evidence, ledger)
        completed = self.run_script("audit_evidence.py", "--evidence", evidence, "--spec", spec, "--output", evidence_audit)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        report = self.load_json(export)
        report["status"] = "complete"
        report["exports"] = report["exports"][:1]
        self.write_json(export, report)
        scientific = output / "scientific.json"
        self.write_json(scientific, {"status": "passed", "method": "Synthetic binding interface test",
                                     "spec_sha256": sha256(spec), "svg_sha256": sha256(svg),
                                     "verified_elements": self.pathway_element_ids(ledger, self.load_json(spec))})
        visual = output / "visual.json"
        self.write_json(visual, {"status": "passed", "detail": "Synthetic binding interface test",
                                 "png_sha256": sha256(output / "figure.png")})
        completed = self.run_script("finalize_result.py", "--case", ASSETS / "example_case.json", "--result", result,
                                    "--evidence", evidence, "--spec", spec, "--editable-source", svg,
                                    "--export-report", export, "--evidence-audit", evidence_audit,
                                    "--topology-audit", route_audit, "--manifest", manifest,
                                    "--scientific-review", scientific, "--visual-review", visual)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(self.load_json(result)["status"], "complete")
        delivery = output / "delivery-audit.json"
        completed = self.run_script("audit_delivery.py", "--case", ASSETS / "example_case.json",
                                    "--result", result, "--output", delivery)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr + delivery.read_text(encoding="utf-8"))

        original_result = self.load_json(result)
        original_visual = self.load_json(visual)
        payload = copy.deepcopy(original_result)
        payload["artifacts"]["other_png"] = payload["artifacts"].pop("preview_png")
        self.write_json(result, payload)
        visual_payload = copy.deepcopy(original_visual)
        visual_payload.pop("png_sha256")
        self.write_json(visual, visual_payload)
        completed = self.run_script("audit_delivery.py", "--case", ASSETS / "example_case.json",
                                    "--result", result, "--output", delivery)
        self.assertNotEqual(completed.returncode, 0)
        self.assertTrue(any("designated current PNG" in error for error in self.load_json(delivery)["errors"]))

        self.write_json(result, original_result)
        self.write_json(visual, original_visual)
        report["exports"][0]["sha256"] = sha256(output / "figure.spec.json")
        self.write_json(export, report)
        completed = self.run_script("audit_delivery.py", "--case", ASSETS / "example_case.json",
                                    "--result", result, "--output", delivery)
        self.assertNotEqual(completed.returncode, 0)
        self.assertTrue(any("entry is not bound specifically" in error for error in self.load_json(delivery)["errors"]))

        report["exports"][0]["sha256"] = sha256(output / "figure.png")
        self.write_json(export, report)
        payload = self.load_json(result)
        payload["checks"]["evidence"]["report"] = None
        self.write_json(result, payload)
        completed = self.run_script("audit_delivery.py", "--case", ASSETS / "example_case.json",
                                    "--result", result, "--output", delivery)
        self.assertNotEqual(completed.returncode, 0)
        self.assertTrue(any("evidence check lacks a report pointer" in error for error in self.load_json(delivery)["errors"]))

    def test_audit_output_cannot_alias_declared_source(self):
        prepared = self.prepare_finalizer()
        output, _, evidence, _, result, _, *_ = prepared
        completed = self.finalize(prepared)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        before = sha256(output / "evidence.json")
        completed = self.run_script("audit_delivery.py", "--case", ASSETS / "example_case.json",
                                    "--result", result, "--output", output / "evidence.json")
        self.assertEqual(completed.returncode, 2)
        self.assertEqual(sha256(output / "evidence.json"), before)
        payload = self.load_json(result)
        protected_source = Path(payload["sources"][0]["path"])
        if not protected_source.is_absolute():
            protected_source = output / protected_source
        protected_before = sha256(protected_source)
        payload["sources"].insert(0, {"source_id": "BROKEN", "path": 123})
        self.write_json(result, payload)
        completed = self.run_script("audit_delivery.py", "--case", ASSETS / "example_case.json",
                                    "--result", result, "--output", protected_source)
        self.assertEqual(completed.returncode, 2)
        self.assertEqual(sha256(protected_source), protected_before)


if __name__ == "__main__":
    unittest.main()
