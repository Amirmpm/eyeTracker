#!/usr/bin/env python3
"""Exercise the desktop UI and guided-flow controls without camera/model access.

Windows CI uses this smoke test to catch Qt construction, child-widget, settings,
and calibration/validation-start regressions. Application data is isolated in a
temporary folder and no webcam is started.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from gaze_tracker.config import AppSettings  # noqa: E402
from gaze_tracker.core.screen import ScreenMapping  # noqa: E402
from gaze_tracker.ui.flows import CalibrationWindow, ValidationWindow  # noqa: E402
from gaze_tracker.ui.main_window import MainWindow  # noqa: E402
from gaze_tracker.ui.pages import SettingsPage  # noqa: E402


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="GazePilot-ui-smoke-") as data_home:
        if os.name == "nt":
            os.environ["LOCALAPPDATA"] = data_home
        else:
            os.environ["XDG_DATA_HOME"] = data_home
        app = QApplication(["GazePilot UI smoke test"])
        app.setApplicationName("GazePilot UI smoke test")
        missing_model = Path(data_home) / "intentionally-missing.task"
        window = MainWindow(missing_model)
        window.show()
        app.processEvents()
        if not window.isVisible():
            raise RuntimeError("The GazePilot main window could not be shown")
        for page in ("overview", "tracking", "report", "settings"):
            window.switch_page(page)
            app.processEvents()
        window.close()
        app.processEvents()
        if window.isVisible():
            raise RuntimeError("The GazePilot main window did not close cleanly")
        window.deleteLater()
        app.processEvents()

        settings_page = SettingsPage()
        settings_page.load_data(
            AppSettings(),
            [("Smoke monitor", "Smoke monitor")],
            [],
            [],
        )
        emitted_settings = []
        settings_page.save_requested.connect(emitted_settings.append)
        settings_page.show()
        app.processEvents()
        settings_page.color_combo.setCurrentIndex(1)
        settings_page.smoothing_slider.setValue(64)
        settings_page.size_slider.setValue(24)
        settings_page.resolution_combo.setCurrentIndex(1)
        settings_page.fps_combo.setCurrentIndex(settings_page.fps_combo.findData(30))
        settings_page.theme_combo.setCurrentIndex(settings_page.theme_combo.findData("light"))
        settings_page.show_trail.setChecked(False)
        settings_page.save_button.click()
        app.processEvents()
        if len(emitted_settings) != 1:
            raise RuntimeError("Saving preferences did not emit settings")
        saved = emitted_settings[0]
        if (
            saved.gaze_color != "#8FB7FF"
            or saved.smoothing != 0.64
            or saved.gaze_size != 24
            or (saved.camera_width, saved.camera_height) != (960, 540)
            or saved.processing_fps != 30
            or saved.theme != "light"
            or saved.show_trail
        ):
            raise RuntimeError("Preference controls did not map to the saved settings")
        settings_page.close()
        settings_page.deleteLater()
        app.processEvents()

        mapping = ScreenMapping("UI smoke display", 0, 0, 1280, 720, 1.0)
        calibration = CalibrationWindow(mapping)
        calibration.show()
        app.processEvents()
        calibration_controls = (
            calibration.start_button,
            calibration.repeat_button,
            calibration.previous_button,
            calibration.cancel_button,
            calibration.continue_button,
            calibration.review_combo,
            calibration.repeat_selected_button,
        )
        if any(control.parentWidget() is not calibration for control in calibration_controls):
            raise RuntimeError("Calibration controls must belong to the fullscreen window")
        if not calibration.start_button.isVisible() or not calibration.cancel_button.isVisible():
            raise RuntimeError("Calibration introduction controls are not visible")
        if not calibration.start_button.geometry().intersects(calibration.rect()):
            raise RuntimeError("The Begin calibration button is outside the fullscreen window")
        if calibration.cursor().shape() != Qt.CursorShape.ArrowCursor:
            raise RuntimeError("The calibration introduction must keep the mouse cursor visible")
        calibration.start_button.click()
        app.processEvents()
        if calibration.cursor().shape() != Qt.CursorShape.BlankCursor:
            raise RuntimeError("The calibration cursor should hide only after targets start")
        if calibration.index != 0 or not calibration.start_button.isHidden():
            raise RuntimeError("Begin calibration did not start the first target")
        calibration.cancel()
        app.processEvents()

        validation = ValidationWindow(mapping, confidence_threshold=0.36)
        validation.show()
        app.processEvents()
        validation_controls = (
            validation.start_button,
            validation.finish_button,
            validation.cancel_button,
        )
        if any(control.parentWidget() is not validation for control in validation_controls):
            raise RuntimeError("Validation controls must belong to the fullscreen window")
        if not validation.start_button.isVisible() or not validation.cancel_button.isVisible():
            raise RuntimeError("Validation introduction controls are not visible")
        if validation.cursor().shape() != Qt.CursorShape.ArrowCursor:
            raise RuntimeError("The validation introduction must keep the mouse cursor visible")
        validation.start_button.click()
        app.processEvents()
        if validation.cursor().shape() != Qt.CursorShape.BlankCursor:
            raise RuntimeError("The validation cursor should hide only after targets start")
        if validation.index != 0 or validation.start_button.isVisible():
            raise RuntimeError("Start accuracy check did not start the first target")
        validation.cancel()
        app.processEvents()
    print("GazePilot UI and guided-flow smoke tests passed (camera not started).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
