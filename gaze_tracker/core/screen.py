"""Monitor-space mapping helpers (normalized calibration coordinates, Qt logical px).

Qt reports monitor geometry in device-independent logical pixels. Keeping the
model output normalized makes calibration independent of DPI scale; the chosen
screen's logical origin/size and device-pixel ratio are applied only at the edge.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True, slots=True)
class ScreenMapping:
    name: str
    x: int
    y: int
    width: int
    height: int
    device_pixel_ratio: float = 1.0

    def __post_init__(self) -> None:
        if self.width <= 0 or self.height <= 0:
            raise ValueError("Screen dimensions must be positive")
        if not 0.5 <= self.device_pixel_ratio <= 8.0:
            raise ValueError("Invalid device-pixel ratio")

    def normalized_to_local(self, point: tuple[float, float]) -> tuple[float, float]:
        u, v = point
        return float(u) * self.width, float(v) * self.height

    def normalized_to_global(self, point: tuple[float, float]) -> tuple[float, float]:
        local_x, local_y = self.normalized_to_local(point)
        return self.x + local_x, self.y + local_y

    def global_to_normalized(self, point: tuple[float, float]) -> tuple[float, float]:
        x, y = point
        return (x - self.x) / self.width, (y - self.y) / self.height

    @property
    def physical_size(self) -> tuple[int, int]:
        return (
            round(self.width * self.device_pixel_ratio),
            round(self.height * self.device_pixel_ratio),
        )

    def pixels_per_logical_pixel(self) -> float:
        return self.device_pixel_ratio


def clamp_normalized(point: tuple[float, float]) -> tuple[float, float]:
    values = np.clip(np.asarray(point, dtype=np.float64), 0.0, 1.0)
    return float(values[0]), float(values[1])
