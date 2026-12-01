from __future__ import annotations

import os
import time
from importlib import import_module
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest

try:
    qt_gui = import_module("PySide6.QtGui")
    qt_widgets = import_module("PySide6.QtWidgets")
except ImportError as exc:  # pragma: no cover - depends on host Qt shared libraries
    pytest.skip(f"PySide6 Qt runtime is unavailable: {exc}", allow_module_level=True)
QColor = qt_gui.QColor
QApplication = qt_widgets.QApplication

from gaze_tracker.core.screen import ScreenMapping  # noqa: E402
from gaze_tracker.ui.flows import CalibrationWindow  # noqa: E402
from gaze_tracker.ui.styles import palette  # noqa: E402
from gaze_tracker.ui.widgets import MonitorPreview  # noqa: E402


def _application() -> QApplication:
    app = QApplication.instance()
    return app if app is not None else QApplication(["GazePilot UI regression tests"])


def test_monitor_preview_paints_gaze_marker_using_pyside6_alpha_api() -> None:
    app = _application()
    preview = MonitorPreview(theme="dark")
    preview.resize(400, 260)
    preview.set_gaze((0.5, 0.5), 0.95)
    preview.show()
    app.processEvents()
    image = preview.grab().toImage()

    assert not image.isNull()
    accent = QColor(palette("dark")["accent"])
    # The marker's solid center is near the middle of the 16:10 monitor drawn
    # inside this preview. Check actual rendered pixels, not only widget state.
    painted_marker = any(
        image.pixelColor(x, y) == accent for x in range(194, 207) for y in range(117, 130)
    )
    assert painted_marker, "the gaze marker was not painted into the preview"
    preview.close()
    preview.deleteLater()
    app.processEvents()


def test_calibration_honors_configured_confidence_threshold() -> None:
    app = _application()
    window = CalibrationWindow(
        ScreenMapping("UI test display", 0, 0, 1280, 720), confidence_threshold=0.81
    )
    window._started = True
    window.index = 0
    window._point_started = time.monotonic() - 1.0

    def packet(frame_id: int, confidence: float, eye_confidence: float = 0.9) -> SimpleNamespace:
        return SimpleNamespace(
            frame_id=frame_id,
            features=np.zeros(21, dtype=np.float64),
            confidence=confidence,
            eye_confidence=eye_confidence,
            face_detected=True,
            blink=False,
            reason="Stable",
        )

    window.on_frame(packet(1, 0.80))
    assert window._samples == []

    # The eye-quality guard remains independent of the user's aggregate
    # confidence threshold.
    window.on_frame(packet(2, 0.82, eye_confidence=0.24))
    assert window._samples == []

    window.on_frame(packet(3, 0.82, eye_confidence=0.26))
    assert len(window._samples) == 1
    assert window.confidence_threshold == pytest.approx(0.81)
    window.close()
    window.deleteLater()
    app.processEvents()
