#!/usr/bin/env python3
"""Render the GazePilot icon to multi-resolution PNG/ICO with Pillow only."""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
PNG = ROOT / "assets" / "gazepilot.png"
ICO = ROOT / "assets" / "gazepilot.ico"


def draw_icon(size: int = 512) -> Image.Image:
    scale = 4
    side = size * scale
    image = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    margin = side * 0.04
    radius = side * 0.25
    for y in range(int(margin), int(side - margin)):
        blend = (y - margin) / max(side - margin * 2, 1)
        color = (int(23 - blend * 7), int(35 - blend * 14), int(43 - blend * 14), 255)
        draw.line((margin, y, side - margin, y), fill=color)
    mask = Image.new("L", (side, side), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (margin, margin, side - margin, side - margin), radius=radius, fill=255
    )
    image.putalpha(mask)
    draw = ImageDraw.Draw(image)

    left, right, center_y = side * 0.16, side * 0.84, side * 0.50
    upper: list[tuple[float, float]] = []
    lower: list[tuple[float, float]] = []
    for index in range(81):
        t = index / 80
        x = left + (right - left) * t
        lift = math.sin(math.pi * t) ** 0.84 * side * 0.205
        upper.append((x, center_y - lift))
        lower.append((x, center_y + lift))
    stroke = max(10, side // 23)
    white = (221, 234, 234, 255)
    draw.line(upper, fill=white, width=stroke, joint="curve")
    draw.line(lower, fill=white, width=stroke, joint="curve")
    draw.line([upper[0], lower[0]], fill=white, width=stroke)
    draw.line([upper[-1], lower[-1]], fill=white, width=stroke)

    center = (side // 2, side // 2)
    draw.ellipse(
        (
            center[0] - side * 0.145,
            center[1] - side * 0.145,
            center[0] + side * 0.145,
            center[1] + side * 0.145,
        ),
        fill=(101, 219, 190, 255),
    )
    draw.ellipse(
        (
            center[0] - side * 0.062,
            center[1] - side * 0.062,
            center[0] + side * 0.062,
            center[1] + side * 0.062,
        ),
        fill=(16, 32, 42, 255),
    )
    draw.ellipse(
        (
            center[0] + side * 0.025,
            center[1] - side * 0.12,
            center[0] + side * 0.075,
            center[1] - side * 0.07,
        ),
        fill=(244, 255, 251, 235),
    )
    draw.arc(
        (side * 0.66, side * 0.15, side * 0.87, side * 0.36),
        start=210,
        end=330,
        fill=(102, 226, 194, 255),
        width=max(6, side // 40),
    )
    return image.resize((size, size), Image.Resampling.LANCZOS)


def main() -> None:
    image = draw_icon(512)
    image.save(PNG)
    image.save(
        ICO,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(f"Created {ICO}")


if __name__ == "__main__":
    main()
