"""Low-latency adaptive smoothing for normalized monitor coordinates."""

from __future__ import annotations

import numpy as np


class AdaptiveResolutionController:
    """Slowly downscale inference input when the selected FPS budget is missed."""

    def __init__(self, minimum_scale: float = 0.55) -> None:
        self.minimum_scale = float(np.clip(minimum_scale, 0.4, 0.9))
        self.scale = 1.0
        self._over_budget = 0
        self._under_budget = 0

    def update(self, latency_ms: float, target_fps: int) -> float:
        budget_ms = 1000.0 / max(int(target_fps), 1)
        if latency_ms > budget_ms * 0.92:
            self._over_budget += 1
            self._under_budget = 0
        elif latency_ms < budget_ms * 0.60:
            self._under_budget += 1
            self._over_budget = 0
        else:
            self._over_budget = max(0, self._over_budget - 1)
            self._under_budget = 0

        if self._over_budget >= 24 and self.scale > self.minimum_scale:
            self.scale = max(self.minimum_scale, self.scale * 0.86)
            self._over_budget = 0
        elif self._under_budget >= 150 and self.scale < 1.0:
            self.scale = min(1.0, self.scale + 0.08)
            self._under_budget = 0
        return self.scale


class AdaptiveSmoother:
    """Confidence-aware EMA with a velocity bypass for intentional eye jumps.

    ``smoothing`` is a 0–1 user control. The base filter attenuates jitter, while
    large, intentional movements increase the blend factor so the indicator does
    not lag behind saccades.
    """

    def __init__(self, smoothing: float = 0.52) -> None:
        self.smoothing = float(np.clip(smoothing, 0.0, 1.0))
        self._value: np.ndarray | None = None
        self._timestamp: float | None = None

    def configure(self, smoothing: float) -> None:
        self.smoothing = float(np.clip(smoothing, 0.0, 1.0))

    def reset(self) -> None:
        self._value = None
        self._timestamp = None

    def update(
        self,
        point: tuple[float, float] | np.ndarray,
        confidence: float,
        timestamp: float,
    ) -> tuple[float, float]:
        current = np.asarray(point, dtype=np.float64).reshape(2)
        if not np.isfinite(current).all():
            raise ValueError("Gaze coordinates must be finite")
        if self._value is None or self._timestamp is None:
            self._value = current.copy()
            self._timestamp = float(timestamp)
            return float(current[0]), float(current[1])

        dt = float(timestamp) - self._timestamp
        if dt <= 0.0 or dt > 1.0:
            self._value = current.copy()
            self._timestamp = float(timestamp)
            return float(current[0]), float(current[1])

        speed = float(np.linalg.norm(current - self._value) / max(dt, 1e-4))
        base_alpha = 0.90 - 0.72 * self.smoothing
        motion_bypass = min(speed * 0.16, 0.42)
        confidence_scale = 0.72 + 0.28 * float(np.clip(confidence, 0.0, 1.0))
        alpha = float(np.clip((base_alpha + motion_bypass) * confidence_scale, 0.12, 0.95))
        self._value += alpha * (current - self._value)
        self._timestamp = float(timestamp)
        return float(self._value[0]), float(self._value[1])
