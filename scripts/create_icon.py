#!/usr/bin/env python3
"""Build the Windows multi-resolution icon from the curated GazePilot PNG artwork."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
PNG = ROOT / "assets" / "gazepilot.png"
ICO = ROOT / "assets" / "gazepilot.ico"
ICO_SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]


def main() -> None:
    with Image.open(PNG) as source:
        image = source.convert("RGBA")
    if image.width != image.height or image.width < 256:
        raise ValueError(f"Expected a square PNG at least 256px wide; got {image.size}")
    if image.getpixel((0, 0))[3] != 0:
        raise ValueError("The source icon must have transparent rounded-square corners")

    image.save(ICO, format="ICO", sizes=ICO_SIZES)
    print(f"Created {ICO} from {PNG}")


if __name__ == "__main__":
    main()
