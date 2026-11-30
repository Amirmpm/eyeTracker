from __future__ import annotations

import numpy as np
import pytest

from gaze_tracker.core.filtering import AdaptiveResolutionController, AdaptiveSmoother
from gaze_tracker.core.screen import ScreenMapping, clamp_normalized


def test_screen_mapping_keeps_negative_monitor_origins_and_dpi() -> None:
    screen = ScreenMapping("DISPLAY2", -1920, 0, 1920, 1080, 1.5)
    assert screen.normalized_to_local((0.5, 0.5)) == (960.0, 540.0)
    assert screen.normalized_to_global((0.5, 0.5)) == (-960.0, 540.0)
    assert screen.global_to_normalized((-960.0, 540.0)) == (0.5, 0.5)
    assert screen.physical_size == (2880, 1620)


def test_screen_mapping_rejects_invalid_dimensions() -> None:
    with pytest.raises(ValueError):
        ScreenMapping("bad", 0, 0, 0, 800)


def test_adaptive_smoother_attenuates_jitter_and_bypasses_large_motion() -> None:
    smooth = AdaptiveSmoother(1.0)
    smooth.update((0.2, 0.2), 0.9, 1.0)
    result = smooth.update((0.3, 0.2), 0.9, 1.02)
    # A large rapid movement is intentionally allowed to track rather than lag.
    assert result[0] > 0.25

    smooth.reset()
    smooth.update((0.2, 0.2), 0.9, 2.0)
    jittered = smooth.update((0.205, 0.202), 0.9, 2.03)
    assert 0.2 < jittered[0] < 0.205
    assert np.isfinite(jittered).all()


def test_smoother_resets_for_stale_and_nonmonotonic_timestamps() -> None:
    smooth = AdaptiveSmoother(0.8)
    smooth.update((0.1, 0.2), 0.8, 1.0)
    assert smooth.update((0.9, 0.8), 0.8, 2.5) == (0.9, 0.8)
    assert smooth.update((0.3, 0.4), 0.8, 2.0) == (0.3, 0.4)


def test_clamp_normalized_bounds_estimates() -> None:
    assert clamp_normalized((-0.2, 1.4)) == (0.0, 1.0)


def test_adaptive_resolution_reduces_then_recovers_scale() -> None:
    controller = AdaptiveResolutionController(minimum_scale=0.5)
    for _ in range(24):
        scale = controller.update(70.0, 30)
    assert scale < 1.0
    reduced = scale
    for _ in range(150):
        scale = controller.update(5.0, 30)
    assert scale > reduced
    assert scale <= 1.0
