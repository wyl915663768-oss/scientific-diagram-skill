#!/usr/bin/env python3
"""Create synthetic PPTX fixtures for the documented interface example only.

This never reads or reproduces an official case. It creates a template, a
starting deck and a synthetic figure under the requested directory.
"""
from __future__ import annotations

import argparse
from pathlib import Path
from pptx import Presentation
from PIL import Image, ImageDraw


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    template = Presentation()
    template.save(args.out / "template.pptx")

    source = Presentation()
    slide = source.slides.add_slide(source.slide_layouts[5])
    slide.shapes.title.text = "Synthetic original title"
    slide.notes_slide.notes_text_frame.text = "Synthetic original notes"
    source.save(args.out / "source.pptx")

    image = Image.new("RGB", (800, 400), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((30, 30, 770, 370), outline="#0072B2", width=8)
    draw.text((60, 170), "Synthetic figure — not scientific evidence", fill="black")
    image.save(args.out / "figure.png")
    print(args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
