#!/usr/bin/env python3
"""Reproducible synthetic interface/regression tests; no official case or quality benchmark."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from PIL import Image
from pptx import Presentation
from pptx.util import Inches


SCRIPT_DIR = Path(__file__).resolve().parent


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_two_page_pdf(path: Path) -> None:
    """Write a tiny valid text PDF for optional real Poppler extraction tests."""
    streams = {
        6: b"BT /F1 18 Tf 72 720 Td (Synthetic page one evidence text for extraction.) Tj ET",
        7: b"BT /F1 18 Tf 72 720 Td (Synthetic page two figure caption and limitation.) Tj ET",
    }
    objects = {
        1: b"<< /Type /Catalog /Pages 2 0 R >>",
        2: b"<< /Type /Pages /Kids [3 0 R 5 0 R] /Count 2 >>",
        3: b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 6 0 R >>",
        4: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        5: b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 7 0 R >>",
        6: b"<< /Length " + str(len(streams[6])).encode() + b" >>\nstream\n" + streams[6] + b"\nendstream",
        7: b"<< /Length " + str(len(streams[7])).encode() + b" >>\nstream\n" + streams[7] + b"\nendstream",
    }
    data = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for number in range(1, 8):
        offsets.append(len(data))
        data.extend(f"{number} 0 obj\n".encode())
        data.extend(objects[number])
        data.extend(b"\nendobj\n")
    xref = len(data)
    data.extend(b"xref\n0 8\n0000000000 65535 f \n")
    for offset in offsets[1:]:
        data.extend(f"{offset:010d} 00000 n \n".encode())
    data.extend(f"trailer\n<< /Size 8 /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    path.write_bytes(bytes(data))


class SkillRegressionTests(unittest.TestCase):
    """Create all fixtures afresh; nothing in this suite is an organizer answer."""

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="academic-slide-skill-test-")
        self.root = Path(self.temporary.name)
        self.template = self.root / "template.pptx"
        self.starting = self.root / "starting-deck.pptx"
        self.source = self.root / "source.txt"
        self.source.write_text(
            "Synthetic interface fixture only. The reported direction is higher under condition B; no scientific claim is made.\n",
            encoding="utf-8",
        )
        template = Presentation()
        template.slide_width = Inches(13.333333)
        template.slide_height = Inches(7.5)
        example = template.slides.add_slide(self.layout(template, "Title Only"))
        example.shapes.title.text = "Synthetic template example"
        template.save(self.template)

        starting = Presentation()
        starting.slide_width = Inches(13.333333)
        starting.slide_height = Inches(7.5)
        for index in (1, 2):
            slide = starting.slides.add_slide(self.layout(starting, "Title Only"))
            slide.shapes.title.text = f"Old title {index}"
            old = slide.shapes.add_textbox(Inches(1), Inches(2), Inches(4), Inches(1))
            old.name = "Old object"
            old.text_frame.text = f"Old body {index}"
        starting.save(self.starting)

        self.workorder = self.root / "slide-workorder.json"
        self.material = self.root / "material.json"
        self.case = self.root / "case.json"
        write_json(self.workorder, {
            "case_id": "synthetic-regression",
            "mode": "create",
            "total_slide_count": 2,
            "duration_seconds": 120,
            "audience": "Synthetic methods audience",
            "language": "en",
            "target_template": str(self.template),
            "preserve_sources": True,
            "output_formats": ["pptx", "pdf", "png"],
        })
        write_json(self.material, {"files": [str(self.source), str(self.template)]})
        write_json(self.case, {
            "case_id": "synthetic-regression",
            "output_contract": [
                "case_id", "status", "editable_source", "export_artifact",
                "content_map", "compliance_checks", "exceptions",
            ],
        })

    def tearDown(self) -> None:
        self.temporary.cleanup()

    @staticmethod
    def layout(prs: Presentation, name: str):
        return next(layout for layout in prs.slide_layouts if layout.name == name)

    def run_script(self, name: str, *arguments: object, expected: int = 0) -> subprocess.CompletedProcess[str]:
        environment = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        result = subprocess.run(
            [sys.executable, "-B", str(SCRIPT_DIR / name), *(str(item) for item in arguments)],
            cwd=self.root,
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != expected:
            self.fail(
                f"{name} returned {result.returncode}, expected {expected}\n"
                f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
            )
        return result

    def plan(self, mode: str = "create") -> dict:
        result = {
            "schema_version": "1.0",
            "case_id": "synthetic-regression",
            "mode": mode,
            "constraints": {
                "audience": "Synthetic methods audience",
                "language": "en",
                "duration_seconds": 120,
                "slide_count": 2,
            },
            "sources": [{"id": "source", "path": str(self.source), "sha256": sha256_file(self.source)}],
            "audit": {"min_font_pt": 14},
            "slides": [],
        }
        result["template" if mode == "create" else "source_deck"] = str(self.template if mode == "create" else self.starting)
        for index, seconds in ((1, 40), (2, 80)):
            slide = {
                "id": f"s{index:02d}",
                "narrative_role": "Synthetic question" if index == 1 else "Synthetic result",
                "planned_seconds": seconds,
                "title": f"Synthetic slide {index}",
                "claim": "This synthetic fixture demonstrates an interface, not a research finding.",
                "speaker_notes": "Explain the synthetic interface qualification and transition without presenting a scientific result.",
                "uncertainty": "Synthetic fixture only.",
                "evidence": [{
                    "source_id": "source",
                    "locator": "source.txt, line 1",
                    "supports": "Synthetic source-locking interface only",
                    "evidence_type": "section",
                    "attribution": "external_context",
                    "source_excerpt": "Synthetic interface fixture only.",
                }],
                "blocks": [],
                "textboxes": [{
                    "id": f"note-{index}",
                    "x": 0.8, "y": 1.7, "w": 5.0, "h": 1.0,
                    "text": "Synthetic editable content",
                    "font_size": 18,
                    "font_family": "Arial",
                    "color": "#333333",
                }],
                "images": [],
            }
            if mode == "create":
                slide["layout"] = "Title Slide" if index == 1 else "Title Only"
                if index == 1:
                    slide["blocks"] = [{
                        "placeholder": "subtitle",
                        "paragraphs": [{"text": "Synthetic subtitle"}],
                    }]
            else:
                slide["layout"] = "Title Only"
                slide["remove_shapes"] = ["Old object"]
            result["slides"].append(slide)
        return result

    def write_plan(self, plan: dict, name: str = "plan.json") -> Path:
        path = self.root / name
        write_json(path, plan)
        return path

    def build(self, plan: dict, stem: str = "presentation") -> tuple[Path, Path]:
        plan_path = self.write_plan(plan, f"{stem}-plan.json")
        output = self.root / f"{stem}.pptx"
        report = self.root / f"{stem}-build.json"
        self.run_script("build_deck.py", "--plan", plan_path, "--output", output, "--report", report)
        return output, report

    def inspect_workorder(self) -> Path:
        output = self.root / "workorder-inventory.json"
        self.run_script(
            "inspect_workorder.py", "--case", self.case, "--material", self.material,
            "--workorder", self.workorder, "--out", output,
        )
        return output

    def initialize(self) -> Path:
        result = self.root / "result.json"
        self.run_script("init_result.py", "--case", self.case, "--output", result)
        return result

    def diff(self, before: Path, after: Path, plan: Path) -> Path:
        output = self.root / "diff.json"
        self.run_script("diff_decks.py", "--before", before, "--after", after, "--plan", plan, "--out", output)
        return output

    def test_01_workorder_inventory_and_early_contract(self) -> None:
        inventory_path = self.inspect_workorder()
        inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
        workorder = next(item for item in inventory["documents"] if item["role"] == "workorder")
        self.assertEqual(workorder["field_candidates"]["slide_count"]["normalized_value"], 2)
        self.assertEqual(workorder["field_candidates"]["mode"]["normalized_value"], "create")
        self.assertTrue(any(item["path"] == str(self.template) for item in workorder["file_references"][0]["existing_files"]))
        result_path = self.initialize()
        result = json.loads(result_path.read_text(encoding="utf-8"))
        self.assertEqual(result["status"], "in_progress")
        for field in ("editable_source", "export_artifact", "content_map", "compliance_checks", "exceptions"):
            self.assertIn(field, result)

    def test_02_create_build_structure_and_diff(self) -> None:
        template_hash = sha256_file(self.template)
        deck, _ = self.build(self.plan())
        self.assertEqual(sha256_file(self.template), template_hash)
        plan_path = self.root / "presentation-plan.json"
        audit = self.root / "audit.json"
        self.run_script("audit_deck.py", "--deck", deck, "--plan", plan_path, "--out", audit)
        report = json.loads(audit.read_text(encoding="utf-8"))
        self.assertEqual(report["summary"]["fail"], 0)
        diff_path = self.diff(self.template, deck, plan_path)
        diff = json.loads(diff_path.read_text(encoding="utf-8"))
        self.assertEqual(diff["summary"]["modified"], 1)
        self.assertEqual(diff["summary"]["added"], 1)
        self.assertEqual(diff["summary"]["removed"], 0)
        self.assertEqual([item["slide_id"] for item in diff["slides"][:2]], ["s01", "s02"])

    def test_03_adapt_removes_only_targets_and_preserves_input(self) -> None:
        before_hash = sha256_file(self.starting)
        deck, _ = self.build(self.plan("adapt"), "adapted")
        self.assertEqual(sha256_file(self.starting), before_hash)
        plan_path = self.root / "adapted-plan.json"
        diff_path = self.diff(self.starting, deck, plan_path)
        diff = json.loads(diff_path.read_text(encoding="utf-8"))
        self.assertEqual(diff["summary"]["removed_shapes"], 2)
        self.assertTrue(all(item["status"] == "modified" for item in diff["slides"]))
        reopened = Presentation(deck)
        for slide in reopened.slides:
            self.assertNotIn("Old object", [shape.name for shape in slide.shapes])
            self.assertEqual(len([shape for shape in slide.shapes if shape.name.startswith("TextBox")]), 1)

    def test_04_title_fallback_is_editable_and_recorded(self) -> None:
        plan = self.plan()
        plan["constraints"]["slide_count"] = 1
        plan["constraints"]["duration_seconds"] = 40
        plan["slides"] = [plan["slides"][0]]
        plan["slides"][0]["layout"] = "Blank"
        plan["slides"][0]["blocks"] = []
        plan["slides"][0]["title_fallback"] = {
            "x": 0.7, "y": 0.4, "w": 11.8, "h": 0.8,
            "font_size": 28, "font_family": "Arial", "color": "#222222",
        }
        deck, report_path = self.build(plan, "fallback")
        report = json.loads(report_path.read_text(encoding="utf-8"))
        self.assertTrue(report["slides"][0]["title_fallback"]["used"])
        reopened = Presentation(deck)
        fallback = next(shape for shape in reopened.slides[0].shapes if shape.name == "Title")
        self.assertEqual(fallback.text_frame.text, "Synthetic slide 1")

    def test_05_rejects_time_count_and_image_evidence_mismatch(self) -> None:
        over_time = self.plan()
        over_time["constraints"]["duration_seconds"] = 30
        path = self.write_plan(over_time, "over-time.json")
        self.run_script(
            "build_deck.py", "--plan", path, "--output", self.root / "over-time.pptx",
            "--report", self.root / "over-time-build.json", expected=1,
        )
        self.assertEqual(json.loads((self.root / "over-time-build.json").read_text(encoding="utf-8"))["errors"][0]["code"], "TIME_BUDGET_EXCEEDED")

        wrong_count = self.plan()
        wrong_count["constraints"]["slide_count"] = 3
        path = self.write_plan(wrong_count, "wrong-count.json")
        self.run_script(
            "build_deck.py", "--plan", path, "--output", self.root / "wrong-count.pptx",
            "--report", self.root / "wrong-count-build.json", expected=1,
        )
        self.assertEqual(json.loads((self.root / "wrong-count-build.json").read_text(encoding="utf-8"))["errors"][0]["code"], "SLIDE_COUNT_MISMATCH")

        image_path = self.root / "figure.png"
        Image.new("RGB", (320, 180), "#336699").save(image_path)
        wrong_image = self.plan()
        wrong_image["slides"][1]["images"] = [{
            "id": "figure", "path": str(image_path), "source_id": "source",
            "locator": "source.txt, wrong locator", "x": 7.0, "y": 1.5, "w": 5.0, "h": 3.0,
            "fit": "contain", "alt_text": "Synthetic fixture", "caption": "Synthetic fixture",
        }]
        path = self.write_plan(wrong_image, "wrong-image.json")
        self.run_script(
            "build_deck.py", "--plan", path, "--output", self.root / "wrong-image.pptx",
            "--report", self.root / "wrong-image-build.json", expected=1,
        )
        self.assertEqual(json.loads((self.root / "wrong-image-build.json").read_text(encoding="utf-8"))["errors"][0]["code"], "IMAGE_EVIDENCE_MISMATCH")

    def test_06_missing_renderer_produces_partial_not_complete(self) -> None:
        deck, build_report = self.build(self.plan())
        plan_path = self.root / "presentation-plan.json"
        workorder_report = self.inspect_workorder()
        result_path = self.initialize()
        render_dir = self.root / "rendered"
        self.run_script(
            "render_deck.py", "--input", deck, "--out", render_dir,
            "--soffice", self.root / "missing-soffice", expected=1,
        )
        render_report = render_dir / "render-report.json"
        self.assertEqual(json.loads(render_report.read_text(encoding="utf-8"))["status"], "failed")
        audit = self.root / "failed-render-audit.json"
        self.run_script(
            "audit_deck.py", "--deck", deck, "--plan", plan_path,
            "--render-report", render_report, "--require-render", "--out", audit, expected=1,
        )
        diff_report = self.diff(self.template, deck, plan_path)
        self.run_script(
            "finalize_result.py", "--case", self.case, "--result", result_path,
            "--plan", plan_path, "--workorder-report", workorder_report,
            "--build-report", build_report, "--render-report", render_report,
            "--diff-report", diff_report, "--audit", audit, "--allow-partial", expected=1,
        )
        result = json.loads(result_path.read_text(encoding="utf-8"))
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["editable_source"], str(deck))
        self.assertEqual(result["export_artifact"], "")
        self.assertIn("unresolved stage: render", result["exceptions"])
        self.assertEqual(result["checks"]["contract"]["status"], "pass")

    def test_07_finalizer_complete_branch_uses_explicit_test_doubles(self) -> None:
        """Exercise schema plumbing only; PDF/PNG/review pass values are not real render/review evidence."""
        deck, build_report = self.build(self.plan())
        plan_path = self.root / "presentation-plan.json"
        workorder_report = self.inspect_workorder()
        result_path = self.initialize()
        diff_report = self.diff(self.template, deck, plan_path)
        render_dir = self.root / "double-render"
        render_dir.mkdir()
        pdf = render_dir / "presentation.pdf"
        pdf.write_bytes(b"%PDF-1.4\n% Synthetic finalizer test double; not a deck export.\n")
        png_records = []
        for page in (1, 2):
            png = render_dir / f"slide-{page:03d}.png"
            Image.new("RGB", (640, 360), "#eeeeee").save(png)
            png_records.append({
                "page_number": page, "path": str(png), "valid": True,
                "width_px": 640, "height_px": 360, "sha256": sha256_file(png),
            })
        render_report = self.root / "double-render.json"
        write_json(render_report, {
            "status": "complete", "synthetic_test_double": True,
            "deck_sha256": sha256_file(deck), "deck_slide_count": 2, "expected_png_count": 2,
            "pdf": {"path": str(pdf)}, "pdf_sha256": sha256_file(pdf),
            "png_count": 2, "valid_png_count": 2, "pngs": png_records,
            "tools": {"synthetic_test_double": True}, "fonts": {"checked": False},
            "warnings": [], "errors": [],
        })
        audit = self.root / "double-audit.json"
        self.run_script(
            "audit_deck.py", "--deck", deck, "--plan", plan_path,
            "--render-report", render_report, "--require-render", "--out", audit,
        )
        groups = {
            "scientific": [
                "source_locators_checked", "values_units_checked", "figure_identity_checked",
                "attribution_checked", "claim_strength_checked", "limitations_checked",
            ],
            "visual": [
                "whole_slide_viewed", "overflow_clipping_checked", "legibility_contrast_checked",
                "figure_labels_checked", "template_consistency_checked",
            ],
            "speaker_notes": ["transition_checked", "not_duplicate_checked"],
        }
        reviews = self.root / "double-reviews.json"
        write_json(reviews, {
            "schema_version": "1.0", "case_id": "synthetic-regression",
            "synthetic_test_double": True, "deck_sha256": sha256_file(deck),
            "reviews": [{
                "slide_id": f"s{index:02d}",
                **{
                    group: {"status": "pass", **{flag: True for flag in flags}, "notes": "Synthetic branch fixture only; no real review claimed."}
                    for group, flags in groups.items()
                },
                "changes": [], "uncertainty": "Synthetic finalizer test double.",
            } for index in (1, 2)],
        })
        review_report = self.root / "double-review-report.json"
        self.run_script(
            "review_deck.py", "--deck", deck, "--plan", plan_path,
            "--render-report", render_report, "--reviews", reviews, "--out", review_report,
        )
        self.run_script(
            "finalize_result.py", "--case", self.case, "--result", result_path,
            "--plan", plan_path, "--workorder-report", workorder_report,
            "--build-report", build_report, "--render-report", render_report,
            "--diff-report", diff_report, "--audit", audit, "--review-report", review_report,
        )
        result = json.loads(result_path.read_text(encoding="utf-8"))
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["editable_source"], str(deck))
        self.assertEqual(result["export_artifact"], str(pdf))
        self.assertEqual(len(result["content_map"]), 2)
        self.assertEqual(result["exceptions"], [])
        self.assertEqual(result["checks"]["contract"]["status"], "pass")

    def test_08_partial_finalizer_tolerates_omitted_reports(self) -> None:
        result_path = self.initialize()
        self.run_script(
            "finalize_result.py", "--case", self.case, "--result", result_path,
            "--allow-partial", expected=1,
        )
        result = json.loads(result_path.read_text(encoding="utf-8"))
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["content_map"], [])
        self.assertIn("unresolved stage: build", result["exceptions"])
        self.assertEqual(result["checks"]["contract"]["status"], "pass")

    def test_09_unchanged_diff_has_no_shape_changes(self) -> None:
        output = self.root / "unchanged-diff.json"
        self.run_script("diff_decks.py", "--before", self.template, "--after", self.template, "--out", output)
        report = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(report["summary"]["unchanged"], 1)
        self.assertEqual(report["summary"]["modified_shapes"], 0)

    @unittest.skipUnless(shutil.which("pdftotext") and shutil.which("pdftoppm"), "Poppler is unavailable")
    def test_10_real_poppler_extraction_and_source_crop(self) -> None:
        pdf = self.root / "two-page-source.pdf"
        write_two_page_pdf(pdf)
        extracted = self.root / "extracted"
        self.run_script("extract_pdf.py", "--input", pdf, "--out", extracted, "--dpi", 72)
        manifest = json.loads((extracted / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["status"], "complete")
        self.assertEqual(manifest["page_count"], 2)
        self.assertEqual(len(manifest["pages"]), 2)
        self.assertIn("Synthetic page one evidence text", (extracted / "text" / "page-001.txt").read_text(encoding="utf-8"))
        cropped = self.root / "figure-crop.png"
        crop_report = self.root / "figure-crop.json"
        self.run_script(
            "crop_image.py", "--input", extracted / "pages" / "page-001.png",
            "--output", cropped, "--box-px", "20,20,300,220",
            "--source-id", "source", "--locator", "two-page-source.pdf, p. 1, synthetic region",
            "--report", crop_report,
        )
        report = json.loads(crop_report.read_text(encoding="utf-8"))
        self.assertEqual(report["status"], "complete")
        self.assertEqual(report["output"]["dimensions_px"], [280, 200])
        with Image.open(cropped) as image:
            self.assertEqual(image.size, (280, 200))

    def test_11_typed_early_fields_preserve_container_types(self) -> None:
        typed_case = self.root / "typed-case.json"
        write_json(typed_case, {
            "case_id": "synthetic-regression",
            "output_contract": {
                "type": "object",
                "required": ["status", "editable_source", "content_map", "compliance_checks"],
                "properties": {
                    "status": {"type": "string", "enum": ["complete", "partial"]},
                    "editable_source": {"type": "string"},
                    "content_map": {"type": "array"},
                    "compliance_checks": {"type": "object"},
                },
            },
        })
        output = self.root / "typed-result.json"
        self.run_script("init_result.py", "--case", typed_case, "--output", output)
        result = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["editable_source"], "")
        self.assertEqual(result["content_map"], [])
        self.assertEqual(result["compliance_checks"], {})


if __name__ == "__main__":
    unittest.main(verbosity=2)
