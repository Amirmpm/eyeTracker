#!/usr/bin/env python3
"""Construct the desktop UI without starting a camera or requiring a model.

Used by Windows CI to catch Qt widget construction regressions in addition to
headless core tests. The test isolates application data in a temporary folder.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import QApplication

from gaze_tracker.ui.main_window import MainWindow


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
    print("GazePilot UI construction smoke test passed (camera not started).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
