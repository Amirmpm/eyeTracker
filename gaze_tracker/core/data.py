"""Small immutable records shared between the vision, worker, and UI layers."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np


@dataclass(slots=True)
class VisionResult:
    features: np.ndarray | None
    confidence: float
    eye_confidence: float
    left_eye_confidence: float
    right_eye_confidence: float
    face_detected: bool
    blink: bool
    reason: str
    head_pose_ypr: tuple[float, float, float] | None = None
    face_box: tuple[float, float, float, float] | None = None


@dataclass(slots=True)
class FramePacket:
    """One ephemeral camera frame and its derived values; never serialized."""

    frame_id: int
    image: np.ndarray
    features: np.ndarray | None
    confidence: float
    eye_confidence: float
    left_eye_confidence: float
    right_eye_confidence: float
    face_detected: bool
    blink: bool
    reason: str
    fps: float = 0.0
    latency_ms: float = 0.0
    gaze: tuple[float, float] | None = None
    head_pose_ypr: tuple[float, float, float] | None = None
    face_box: tuple[float, float, float, float] | None = None
    created_at: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)
