#!/usr/bin/env python3
"""Portable synthetic regression tests; no official cases or prepared formal outputs."""

import copy
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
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
from export_svg import preflight_svg  # noqa: E402
from finalize_result import normalized_font_name  # noqa: E402
from svg_font import text_font_sizes  # noqa: E402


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
        collision.update({"id": "a-label", "label": "Collision", "x": 700})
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

    def test_scale_bar_geometry_and_mapping_are_audited(self):
        spec = self.load_json(ASSETS / "example_spec.json")
        spec["annotations"].append({"id": "scale-1", "role": "scale_bar", "text": "100 µm",
                                    "x": 100, "y": 440, "length": 80, "value": 100, "unit": "µm",
                                    "target": "a", "geometry_mapping": "SYNTHETIC: 80 SVG units represent the stated 100 µm calibration",
                                    "source_ids": ["SYNTHETIC"]})
        path = self.work / "scale.json"
        self.write_json(path, spec)
        built, svg, manifest = self.build_generic(path, "scale")
        self.assertEqual(built.returncode, 0, built.stderr)
        audit = self.work / "scale-audit.json"
        completed = self.run_script("audit_schematic.py", "--spec", path, "--svg", svg,
                                    "--manifest", manifest, "--output", audit)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr + json.dumps(self.load_json(audit)["errors"], ensure_ascii=False))
        root = ET.parse(svg)
        scale = next(element for element in root.iter() if element.get("id") == "scale-bar-scale-1")
        scale.set("d", "M 0 0 L 1 1")
        root.write(svg, encoding="utf-8", xml_declaration=True)
        payload = self.load_json(manifest)
        payload["svg_sha256"] = sha256(svg)
        self.write_json(manifest, payload)
        completed = self.run_script("audit_schematic.py", "--spec", path, "--svg", svg,
                                    "--manifest", manifest, "--output", audit)
        self.assertNotEqual(completed.returncode, 0)
        self.assertTrue(any("geometry differs" in error for error in self.load_json(audit)["errors"]))
        del spec["annotations"][-1]["geometry_mapping"]
        bad_path = self.work / "bad-scale.json"
        self.write_json(bad_path, spec)
        completed, _, _ = self.build_generic(bad_path, "bad-scale")
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("geometry_mapping", completed.stderr)

    def test_css_inheritance_transform_fonts_and_unknown_size_fail_closed(self):
        root = ET.fromstring('<svg xmlns="http://www.w3.org/2000/svg"><style>.small { font-size: 8px; }</style>'
                             '<g font-size="20"><g transform="scale(0.5)"><text id="inherited">A</text>'
                             '<text id="css" class="small">B</text></g></g></svg>')
        self.assertEqual(dict(text_font_sizes(root)), {"inherited": 10.0, "css": 4.0})
        cascade = ET.fromstring('<svg xmlns="http://www.w3.org/2000/svg"><style>.a {font-size:20px} .b {font-size:8px}</style>'
                                '<text id="cascade" class="a b" font-size="30">A</text>'
                                '<text id="inline" style="font-size:8px" font-size="20">B</text>'
                                '<g font-size="20"><text id="shear" transform="matrix(1 0 .9 .1 0 0)">C</text></g></svg>')
        sizes = dict(text_font_sizes(cascade))
        self.assertEqual(sizes["cascade"], 8.0)
        self.assertEqual(sizes["inline"], 8.0)
        self.assertLess(sizes["shear"], 2.0)
        self.assertGreater(sizes["shear"], 0.0)
        unknown = ET.fromstring('<svg xmlns="http://www.w3.org/2000/svg"><text id="unknown">A</text></svg>')
        with self.assertRaisesRegex(ValueError, "no resolvable font-size"):
            text_font_sizes(unknown)

    def test_svg_viewport_physical_units_control_export_geometry(self):
        source = self.work / "points.svg"
        source.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="460.8pt" height="302.4pt" viewBox="0 0 460.8 302.4"><text font-size="12">A</text></svg>', encoding="utf-8")
        geometry = preflight_svg(source)
        self.assertAlmostEqual(geometry["width_user"], 614.4)
        self.assertAlmostEqual(geometry["height_user"], 403.2)
        relative = self.work / "relative.svg"
        relative.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" viewBox="0 0 100 100"/>', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "absolute length"):
            preflight_svg(relative)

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

    def test_mixed_direct_text_and_tspans_round_trip_without_stale_text(self):
        source = self.work / "mixed-text.svg"
        source.write_text('<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 80">'
                          '<text id="claim" x="5" y="20">Old first<tspan x="5" dy="20">old second</tspan></text></svg>',
                          encoding="utf-8")
        operations = self.work / "mixed-text-edits.json"
        self.write_json(operations, {"operations": [{"op": "set_text", "id": "claim", "text": "New first\nnew second",
                        "reason": "Synthetic mixed-content preservation test", "source_ids": ["SYNTHETIC"]}]})
        edited = self.work / "mixed-text-edited.svg"
        completed = self.run_script("edit_svg.py", "--source", source, "--operations", operations,
                                    "--output", edited, "--manifest", self.work / "mixed-text-manifest.json")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        root = ET.parse(edited).getroot()
        claim = next(element for element in root.iter() if element.get("id") == "claim")
        self.assertEqual(re.sub(r"\s+", "", "".join(claim.itertext())), "Newfirstnewsecond")
        self.assertNotIn("Old", "".join(claim.itertext()))
        before = sha256(edited)
        self.write_json(operations, {"operations": [{"op": "set_text", "id": "claim", "text": "one line",
                        "reason": "Synthetic mixed-content negative test", "source_ids": ["SYNTHETIC"]}]})
        completed = self.run_script("edit_svg.py", "--source", source, "--operations", operations,
                                    "--output", edited, "--manifest", self.work / "mixed-text-manifest.json")
        self.assertNotEqual(completed.returncode, 0)
        self.assertEqual(sha256(edited), before)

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
        bad_noncolor = copy.deepcopy(spec)
        for category in bad_noncolor["categories"]:
            category["hatch"] = ""
        bad_noncolor_path = self.work / "bad-noncolor.json"
        self.write_json(bad_noncolor_path, bad_noncolor)
        completed = self.run_script("plot_chart.py", "--spec", bad_noncolor_path,
                                    "--output", self.work / "bad-noncolor.svg", "--manifest", self.work / "bad-noncolor-manifest.json")
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("unique hatch", completed.stderr)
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

    def test_scatter_brightness_area_domains_units_and_audit(self):
        try:
            import matplotlib  # noqa: F401
            import numpy  # noqa: F401
        except ImportError:
            self.skipTest("Matplotlib/NumPy unavailable")
        (self.work / "bubble.csv").write_text(
            "dose,response,group,intensity,weight\n1,2,A,2,1\n2,4,A,8,5\n1,1,B,4,2\n2,3,B,6,4\n", encoding="utf-8")
        spec = {"data": "bubble.csv", "chart_type": "scatter", "x": "dose", "y": "response", "category": "group",
                "x_type": "numeric", "color_field": "intensity", "size_field": "weight",
                "x_label": "Dose", "y_label": "Response", "color_label": "Intensity (a.u.)", "size_label": "Weight (mg)",
                "units": {"color": "a.u.", "size": "mg"}, "color_domain": [0, 10], "size_domain": [1, 5],
                "size_range": [40, 400], "categories": [{"value": "A", "marker": "o"}, {"value": "B", "marker": "s"}],
                "source_ids": ["SYNTHETIC_CHART"]}
        spec_path = self.work / "bubble-spec.json"
        self.write_json(spec_path, spec)
        evidence = {"sources": [{"source_id": "SYNTHETIC_CHART", "path": "bubble.csv", "version": "1.0",
                                 "sha256": sha256(self.work / "bubble.csv"), "locators": ["all synthetic bubble rows"]}],
                    "entities": [], "interfaces": [], "relations": [],
                    "data_mappings": [{"element_id": "bubble-map", "source_ids": ["SYNTHETIC_CHART"],
                                       "locator": "all synthetic bubble rows",
                                       "fields": {"x": "dose", "y": "response", "category": "group", "color": "intensity", "size": "weight"},
                                       "units": {"color": "a.u.", "size": "mg"},
                                       "visual_channels": ["position", "brightness", "area"], "transform": "none"}],
                    "constraints": {"formats": ["svg"]}, "issues": []}
        evidence_path = self.work / "bubble-evidence.json"
        self.write_json(evidence_path, evidence)
        svg = self.work / "bubble.svg"
        manifest = self.work / "bubble-manifest.json"
        completed = self.run_script("plot_chart.py", "--spec", spec_path, "--output", svg, "--manifest", manifest)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        completed = self.run_script("audit_evidence.py", "--spec", spec_path, "--evidence", evidence_path,
                                    "--output", self.work / "bubble-evidence-audit.json")
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        audit = self.work / "bubble-chart-audit.json"
        completed = self.run_script("audit_chart.py", "--spec", spec_path, "--evidence", evidence_path,
                                    "--svg", svg, "--manifest", manifest, "--output", audit)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr + json.dumps(self.load_json(audit), ensure_ascii=False))
        payload = self.load_json(manifest)
        self.assertEqual(payload["visual_channels"], ["position", "brightness", "area"])
        auto_spec = copy.deepcopy(spec)
        auto_spec.pop("color_domain")
        auto_spec.pop("size_domain")
        auto_spec_path = self.work / "auto-bubble-spec.json"
        self.write_json(auto_spec_path, auto_spec)
        auto_svg = self.work / "auto-bubble.svg"
        auto_manifest = self.work / "auto-bubble-manifest.json"
        completed = self.run_script("plot_chart.py", "--spec", auto_spec_path, "--output", auto_svg, "--manifest", auto_manifest)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        completed = self.run_script("audit_chart.py", "--spec", auto_spec_path, "--evidence", evidence_path,
                                    "--svg", auto_svg, "--manifest", auto_manifest, "--output", self.work / "auto-bubble-audit.json")
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr + json.dumps(self.load_json(self.work / "auto-bubble-audit.json"), ensure_ascii=False))
        self.assertEqual(self.load_json(auto_manifest)["quantitative_encodings"]["color"]["domain"], [2.0, 8.0])
        tampered_manifest = copy.deepcopy(payload)
        tampered_manifest["quantitative_encodings"]["color"]["domain"] = [0, 999]
        tampered_manifest["quantitative_encodings"]["size"]["marker_area_range"] = [1, 2]
        tampered_path = self.work / "tampered-bubble-manifest.json"
        self.write_json(tampered_path, tampered_manifest)
        completed = self.run_script("audit_chart.py", "--spec", spec_path, "--evidence", evidence_path,
                                    "--svg", svg, "--manifest", tampered_path, "--output", self.work / "tampered-bubble-audit.json")
        self.assertNotEqual(completed.returncode, 0)
        errors = self.load_json(self.work / "tampered-bubble-audit.json")["errors"]
        self.assertTrue(any("domain differs" in error for error in errors), errors)
        self.assertTrue(any("area range differs" in error for error in errors), errors)
        missing_channels = copy.deepcopy(evidence)
        del missing_channels["data_mappings"][0]["visual_channels"]
        missing_channels_path = self.work / "missing-channels-evidence.json"
        self.write_json(missing_channels_path, missing_channels)
        completed = self.run_script("audit_chart.py", "--spec", spec_path, "--evidence", missing_channels_path,
                                    "--svg", svg, "--manifest", manifest, "--output", self.work / "missing-channels-audit.json")
        self.assertNotEqual(completed.returncode, 0)
        self.assertTrue(any("must declare visual_channels" in error for error in self.load_json(self.work / "missing-channels-audit.json")["errors"]))
        spec["color_domain"] = [0, 1]
        self.write_json(spec_path, spec)
        completed = self.run_script("plot_chart.py", "--spec", spec_path, "--output", self.work / "bad-bubble.svg",
                                    "--manifest", self.work / "bad-bubble-manifest.json")
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("outside color_domain", completed.stderr)

    def prepare_abstract(self):
        for source in ASSETS.iterdir():
            if source.is_file():
                shutil.copy2(source, self.work / source.name)
        built, method_svg, method_manifest = self.build_route(self.work / "example_route_spec.json", "method")
        self.assertEqual(built.returncode, 0, built.stderr)
        completed = self.run_script("audit_evidence.py", "--evidence", self.work / "example_evidence.json",
                                    "--spec", self.work / "example_route_spec.json",
                                    "--output", self.work / "method-evidence-audit.json")
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        completed = self.run_script("audit_route.py", "--spec", self.work / "example_route_spec.json",
                                    "--svg", method_svg, "--manifest", method_manifest,
                                    "--output", self.work / "method-route-audit.json")
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        completed = self.run_script("plot_chart.py", "--spec", self.work / "example_chart_spec.json",
                                    "--output", self.work / "results.svg", "--manifest", self.work / "results-manifest.json")
        if completed.returncode != 0 and "requires existing Matplotlib" in completed.stderr:
            self.skipTest("Matplotlib/NumPy unavailable")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        completed = self.run_script("audit_evidence.py", "--evidence", self.work / "example_chart_evidence.json",
                                    "--spec", self.work / "example_chart_spec.json",
                                    "--output", self.work / "results-evidence-audit.json")
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        completed = self.run_script("audit_chart.py", "--evidence", self.work / "example_chart_evidence.json",
                                    "--spec", self.work / "example_chart_spec.json", "--svg", self.work / "results.svg",
                                    "--manifest", self.work / "results-manifest.json",
                                    "--output", self.work / "results-chart-audit.json")
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        completed = self.run_script("audit_evidence.py", "--evidence", self.work / "example_abstract_evidence.json",
                                    "--spec", self.work / "example_abstract_spec.json",
                                    "--output", self.work / "abstract-evidence-audit.json")
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)

    def audit_abstract(self, svg=None, manifest=None):
        return self.run_script("audit_abstract.py", "--spec", self.work / "example_abstract_spec.json",
                               "--evidence", self.work / "example_abstract_evidence.json",
                               "--svg", svg or self.work / "abstract.svg",
                               "--manifest", manifest or self.work / "abstract-manifest.json",
                               "--output", self.work / "abstract-audit.json")

    def test_abstract_composition_determinism_data_and_failure_gates(self):
        self.prepare_abstract()
        arguments = ("--spec", self.work / "example_abstract_spec.json")
        completed = self.run_script("compose_abstract.py", *arguments, "--output", self.work / "abstract.svg",
                                    "--manifest", self.work / "abstract-manifest.json")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        completed = self.run_script("compose_abstract.py", *arguments, "--output", self.work / "abstract-second.svg",
                                    "--manifest", self.work / "abstract-second-manifest.json")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(sha256(self.work / "abstract.svg"), sha256(self.work / "abstract-second.svg"))
        completed = self.audit_abstract()
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr + json.dumps(self.load_json(self.work / "abstract-audit.json")["errors"], ensure_ascii=False))
        report = self.load_json(self.work / "abstract-audit.json")
        self.assertEqual(report["coverage"], {"panels": 4, "claims": 4, "components": 2, "data_mappings": 1})
        categories = self.load_json(self.work / "results-manifest.json")["categories"]
        self.assertEqual(len({item["hatch"] for item in categories}), 2)
        root = ET.parse(self.work / "abstract.svg").getroot()
        self.assertFalse(any(element.tag.rsplit("}", 1)[-1] == "image" for element in root.iter()))
        self.assertEqual(len([element for element in root.iter() if element.get("data-panel-role")]), 4)

        excessive = self.load_json(self.work / "example_abstract_spec.json")
        excessive["min_effective_font_size"] = 100
        excessive_path = self.work / "excessive-font.json"
        self.write_json(excessive_path, excessive)
        completed = self.run_script("compose_abstract.py", "--spec", excessive_path,
                                    "--output", self.work / "excessive.svg", "--manifest", self.work / "excessive-manifest.json")
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("effective font size", completed.stderr)
        overfull = self.load_json(self.work / "example_abstract_spec.json")
        overfull["panels"][0]["claims"].append({
            "id": "question-long-claim",
            "text": "A deliberately extended synthetic claim " * 18,
            "source_ids": ["SYNTHETIC"]
        })
        overfull_path = self.work / "overfull-claims.json"
        self.write_json(overfull_path, overfull)
        completed = self.run_script("compose_abstract.py", "--spec", overfull_path,
                                    "--output", self.work / "overfull.svg", "--manifest", self.work / "overfull-manifest.json")
        self.assertNotEqual(completed.returncode, 0)
        self.assertTrue("overflows" in completed.stderr or "overlaps" in completed.stderr, completed.stderr)
        before_method = sha256(self.work / "method.svg")
        completed = self.run_script("compose_abstract.py", *arguments, "--output", self.work / "method.svg",
                                    "--manifest", self.work / "alias-manifest.json")
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("must not overwrite", completed.stderr)
        self.assertEqual(sha256(self.work / "method.svg"), before_method)

        bad_evidence = self.load_json(self.work / "example_abstract_evidence.json")
        bad_evidence["claims"][0]["text"] = "Unsupported changed claim"
        self.write_json(self.work / "bad-abstract-evidence.json", bad_evidence)
        completed = self.run_script("audit_evidence.py", "--evidence", self.work / "bad-abstract-evidence.json",
                                    "--spec", self.work / "example_abstract_spec.json",
                                    "--output", self.work / "bad-abstract-evidence-audit.json")
        self.assertNotEqual(completed.returncode, 0)

        method = self.work / "method.svg"
        method.write_text(method.read_text(encoding="utf-8").replace("Feed reservoir", "Tampered"), encoding="utf-8")
        completed = self.audit_abstract()
        self.assertNotEqual(completed.returncode, 0)
        self.assertTrue(any("hash mismatch" in error or "stale" in error for error in self.load_json(self.work / "abstract-audit.json")["errors"]))

    def test_long_identifier_claims_and_order_badges_pass_independent_audit(self):
        self.prepare_abstract()
        spec = self.load_json(self.work / "example_abstract_spec.json")
        for panel in spec["panels"]:
            panel.pop("component", None)
            panel["claim_area"] = 54
        spec["panels"][0]["claims"][0]["text"] = "SYNTHETIC" + "X" * 100
        spec["panels"][0]["claim_area"] = 180
        spec["font"].update({"title_size": 20, "panel_title_size": 20, "claim_size": 20})
        spec["min_effective_font_size"] = 20
        self.write_json(self.work / "example_abstract_spec.json", spec)
        evidence = self.load_json(self.work / "example_abstract_evidence.json")
        evidence["claims"][0]["text"] = spec["panels"][0]["claims"][0]["text"]
        evidence["data_mappings"] = []
        self.write_json(self.work / "example_abstract_evidence.json", evidence)
        completed = self.run_script("audit_evidence.py", "--evidence", self.work / "example_abstract_evidence.json",
                                    "--spec", self.work / "example_abstract_spec.json", "--output", self.work / "abstract-evidence-audit.json")
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr + json.dumps(self.load_json(self.work / "abstract-evidence-audit.json"), ensure_ascii=False))
        completed = self.run_script("compose_abstract.py", "--spec", self.work / "example_abstract_spec.json",
                                    "--output", self.work / "long-claim.svg", "--manifest", self.work / "long-claim-manifest.json")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        completed = self.audit_abstract(svg=self.work / "long-claim.svg", manifest=self.work / "long-claim-manifest.json")
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr + json.dumps(self.load_json(self.work / "abstract-audit.json"), ensure_ascii=False))
        root = ET.parse(self.work / "long-claim.svg").getroot()
        badges = [element for element in root.iter() if element.get("data-reading-order") and element.tag.rsplit("}", 1)[-1] == "text"]
        self.assertEqual(len(badges), 4)
        self.assertTrue(all(float(element.get("font-size")) >= 20 for element in badges))
        nan_root = ET.parse(self.work / "long-claim.svg").getroot()
        order_node = next(element for element in nan_root.iter() if element.get("id") == "abstract-panel-question-panel-order")
        order_node.set("font-size", "nan")
        nan_svg = self.work / "nan-badge.svg"
        ET.ElementTree(nan_root).write(nan_svg, encoding="utf-8", xml_declaration=True)
        nan_manifest = self.load_json(self.work / "long-claim-manifest.json")
        nan_manifest["svg_sha256"] = sha256(nan_svg)
        nan_manifest_path = self.work / "nan-badge-manifest.json"
        self.write_json(nan_manifest_path, nan_manifest)
        completed = self.audit_abstract(svg=nan_svg, manifest=nan_manifest_path)
        self.assertNotEqual(completed.returncode, 0)
        self.assertTrue(any("root typography" in error for error in self.load_json(self.work / "abstract-audit.json")["errors"]))

    def test_standalone_chart_audit_rejects_row_count_and_transform_drift(self):
        self.prepare_abstract()
        manifest_path = self.work / "results-manifest.json"
        manifest = self.load_json(manifest_path)
        manifest["row_count"] += 1
        manifest["transform"] = "unexpected normalization"
        self.write_json(manifest_path, manifest)
        audit = self.work / "standalone-chart-negative.json"
        completed = self.run_script("audit_chart.py", "--evidence", self.work / "example_chart_evidence.json",
                                    "--spec", self.work / "example_chart_spec.json", "--svg", self.work / "results.svg",
                                    "--manifest", manifest_path, "--output", audit)
        self.assertNotEqual(completed.returncode, 0)
        errors = self.load_json(audit)["errors"]
        self.assertTrue(any("row_count" in error for error in errors), errors)
        self.assertTrue(any("transform" in error for error in errors), errors)

    def test_abstract_finalizer_requires_reviews_and_registers_child_elements(self):
        self.prepare_abstract()
        completed = self.run_script("compose_abstract.py", "--spec", self.work / "example_abstract_spec.json",
                                    "--output", self.work / "abstract.svg", "--manifest", self.work / "abstract-manifest.json")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        ledger = self.load_json(self.work / "example_abstract_evidence.json")
        ledger["constraints"]["formats"] = ["svg", "png"]
        self.write_json(self.work / "example_abstract_evidence.json", ledger)
        completed = self.run_script("audit_evidence.py", "--evidence", self.work / "example_abstract_evidence.json",
                                    "--spec", self.work / "example_abstract_spec.json",
                                    "--output", self.work / "abstract-evidence-audit.json")
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        completed = self.audit_abstract()
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        result = self.work / "result.json"
        completed = self.run_script("init_result.py", "--case", ASSETS / "example_case.json", "--output", result)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        # This parser-valid PNG tests partial-status bookkeeping only; it is not a rendered abstract or visual pass.
        png = self.work / "abstract.png"
        png.write_bytes(synthetic_png())
        export = self.work / "abstract-export.json"
        self.write_json(export, {"status": "complete", "input_sha256": sha256(self.work / "abstract.svg"), "exports": [
            {"format": "png", "status": "complete", "path": str(png), "sha256": sha256(png),
             "renderer": "synthetic-status-fixture"}]})
        completed = self.run_script("finalize_result.py", "--case", ASSETS / "example_case.json", "--result", result,
                                    "--evidence", self.work / "example_abstract_evidence.json",
                                    "--spec", self.work / "example_abstract_spec.json",
                                    "--editable-source", self.work / "abstract.svg", "--export-report", export,
                                    "--evidence-audit", self.work / "abstract-evidence-audit.json",
                                    "--topology-audit", self.work / "abstract-audit.json",
                                    "--manifest", self.work / "abstract-manifest.json")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        payload = self.load_json(result)
        self.assertEqual(payload["status"], "partial")
        element_ids = {item["element_id"] for item in payload["evidence"]}
        self.assertTrue({"question-panel", "question-claim", "feed", "feed.outlet", "flow-1", "synthetic-chart-series"} <= element_ids)
        question = next(item for item in payload["evidence"] if item["element_id"] == "question-claim")
        self.assertEqual(question["locator"], "synthetic interface purpose statement")
        self.assertEqual(payload["own16rubric"], self.load_json(ASSETS / "example_case.json")["own16rubric"])
        self.assertTrue(any("Scientific source comparison" in item.get("detail", "") for item in payload["uncertainty"]))
        self.assertTrue(any("Rendered visual inspection" in item.get("detail", "") for item in payload["uncertainty"]))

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

    def test_canvas_and_font_constraints_are_enforced(self):
        evidence = self.load_json(ASSETS / "example_evidence.json")
        evidence["constraints"]["width"] = 999
        evidence["constraints"]["font"] = "Definitely Missing Font"
        path = self.work / "constraint-mismatch-evidence.json"
        self.write_json(path, evidence)
        (self.work / "example_source.md").write_bytes((ASSETS / "example_source.md").read_bytes())
        spec = self.work / "route-spec.json"
        spec.write_bytes((ASSETS / "example_route_spec.json").read_bytes())
        audit = self.work / "constraint-mismatch-audit.json"
        completed = self.run_script("audit_evidence.py", "--evidence", path, "--spec", spec, "--output", audit)
        self.assertNotEqual(completed.returncode, 0)
        errors = self.load_json(audit)["errors"]
        self.assertTrue(any("constraint width" in error for error in errors), errors)
        self.assertNotEqual(normalized_font_name("Arial"), normalized_font_name("NotArial"))
        self.assertNotEqual(normalized_font_name("Arial"), normalized_font_name("Arial Narrow"))
        self.assertEqual(normalized_font_name("Arial"), normalized_font_name("BAAAAA+Arial-Bold"))
        evidence["constraints"]["width"] = None
        evidence["constraints"]["font"] = "Arial"
        self.write_json(path, evidence)
        deceptive_spec = self.load_json(ASSETS / "example_route_spec.json")
        deceptive_spec["font"]["family"] = "NotArial"
        self.write_json(spec, deceptive_spec)
        completed = self.run_script("audit_evidence.py", "--evidence", path, "--spec", spec, "--output", audit)
        self.assertNotEqual(completed.returncode, 0)
        self.assertTrue(any("constraint font" in error for error in self.load_json(audit)["errors"]))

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

        before = sha256(result)
        svg.write_text(svg.read_text(encoding="utf-8").replace("Feed reservoir", "Tampered"), encoding="utf-8")
        completed = self.finalize(prepared, change=change)
        self.assertNotEqual(completed.returncode, 0)
        self.assertEqual(sha256(result), before)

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
    def test_requested_dpi_requires_verified_export_dimensions(self):
        prepared = self.prepare_finalizer()
        _, _, evidence, _, result, _, _, evidence_audit, _, export = prepared
        ledger = self.load_json(evidence)
        ledger["constraints"]["formats"] = ["svg", "png"]
        ledger["constraints"]["dpi"] = 300
        self.write_json(evidence, ledger)
        completed = self.run_script("audit_evidence.py", "--evidence", evidence, "--spec", self.work / "work" / "figure.spec.json",
                                    "--output", evidence_audit)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        report = self.load_json(export)
        report["status"] = "complete"
        report["requested_dpi"] = 96
        report["exports"] = report["exports"][:1]
        report["exports"][0]["inspection"] = {"dimension_matches_requested_dpi": False}
        self.write_json(export, report)
        completed = self.finalize(prepared)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        payload = self.load_json(result)
        self.assertEqual(payload["checks"]["resolution"]["status"], "not_checked")
        self.assertTrue(any("300 DPI" in item.get("detail", "") for item in payload["uncertainty"]))

    def test_svg_only_completion_clears_stale_constraints_and_audit_rederives_requirements(self):
        prepared = self.prepare_finalizer()
        output, _, evidence, spec, result, svg, manifest, evidence_audit, route_audit, _ = prepared
        ledger = self.load_json(evidence)
        ledger["constraints"]["formats"] = ["svg"]
        ledger["constraints"]["font"] = "Arial"
        self.write_json(evidence, ledger)
        completed = self.run_script("audit_evidence.py", "--evidence", evidence, "--spec", spec, "--output", evidence_audit)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)

        def finalize_svg_only(scientific=None, visual=None):
            arguments = ["--case", ASSETS / "example_case.json", "--result", result, "--evidence", evidence,
                         "--spec", spec, "--editable-source", svg, "--evidence-audit", evidence_audit,
                         "--topology-audit", route_audit, "--manifest", manifest]
            if scientific:
                arguments.extend(["--scientific-review", scientific])
            if visual:
                arguments.extend(["--visual-review", visual])
            return self.run_script("finalize_result.py", *arguments)

        completed = finalize_svg_only()
        self.assertEqual(completed.returncode, 0, completed.stderr)
        payload = self.load_json(result)
        self.assertEqual(payload["status"], "partial")
        self.assertEqual(payload["checks"]["font"]["status"], "not_checked")
        ledger.pop("font", None)
        ledger["constraints"].pop("font", None)
        self.write_json(evidence, ledger)
        completed = self.run_script("audit_evidence.py", "--evidence", evidence, "--spec", spec, "--output", evidence_audit)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        completed = finalize_svg_only()
        self.assertEqual(completed.returncode, 0, completed.stderr)
        payload = self.load_json(result)
        self.assertEqual(payload["checks"]["font"], {"status": "not_applicable", "required": False})
        scientific = self.work / "svg-only-scientific.json"
        self.write_json(scientific, {"status": "passed", "method": "Synthetic SVG-only source comparison",
                                     "spec_sha256": sha256(spec), "svg_sha256": sha256(svg),
                                     "verified_elements": [item["element_id"] for item in payload["evidence"]]})
        visual = self.work / "svg-only-visual.json"
        self.write_json(visual, {"status": "passed", "detail": "Stale visual review without an SVG binding"})
        completed = finalize_svg_only(scientific, visual)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(self.load_json(result)["status"], "partial")
        self.assertTrue(any("SVG-only visual review" in item.get("detail", "") for item in self.load_json(result)["uncertainty"]))
        self.write_json(visual, {"status": "passed", "detail": "Synthetic SVG-only render inspected; no PNG/PDF required",
                                 "svg_sha256": sha256(svg)})
        completed = finalize_svg_only(scientific, visual)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        payload = self.load_json(result)
        self.assertEqual(payload["status"], "complete", payload["uncertainty"])
        self.assertEqual(payload["checks"]["export"]["status"], "not_applicable")
        self.assertEqual(payload["exports"], [])
        audit = output / "delivery-audit.json"
        completed = self.run_script("audit_delivery.py", "--case", ASSETS / "example_case.json", "--result", result, "--output", audit)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr + json.dumps(self.load_json(audit), ensure_ascii=False))
        copied_visual = output / payload["artifacts"]["visual_review_report"]
        valid_visual_payload = self.load_json(copied_visual)
        stale_visual_payload = copy.deepcopy(valid_visual_payload)
        stale_visual_payload["svg_sha256"] = "0" * 64
        self.write_json(copied_visual, stale_visual_payload)
        completed = self.run_script("audit_delivery.py", "--case", ASSETS / "example_case.json", "--result", result, "--output", audit)
        self.assertNotEqual(completed.returncode, 0)
        self.assertTrue(any("SVG-only visual review" in error for error in self.load_json(audit)["errors"]))
        self.write_json(copied_visual, valid_visual_payload)
        copied_ledger_path = payload["artifacts"]["evidence_ledger"]
        copied_ledger = output / copied_ledger_path
        copied_payload = self.load_json(copied_ledger)
        copied_payload["constraints"]["font"] = "Arial"
        self.write_json(copied_ledger, copied_payload)
        payload["artifacts"]["evidence_ledger"] = {"path": copied_ledger_path}
        del payload["checks"]["font"]
        self.write_json(result, payload)
        completed = self.run_script("audit_delivery.py", "--case", ASSETS / "example_case.json", "--result", result, "--output", audit)
        self.assertNotEqual(completed.returncode, 0)
        self.assertTrue(any("required font quality check" in error for error in self.load_json(audit)["errors"]))
        payload["checks"]["font"] = {"required": True, "requested": "Arial", "actual": ["NotArial"], "status": "passed"}
        self.write_json(result, payload)
        completed = self.run_script("audit_delivery.py", "--case", ASSETS / "example_case.json", "--result", result, "--output", audit)
        self.assertNotEqual(completed.returncode, 0)
        self.assertTrue(any("without the requested font family" in error for error in self.load_json(audit)["errors"]))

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


if __name__ == "__main__":
    unittest.main()
