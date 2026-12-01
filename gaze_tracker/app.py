"""GazePilot desktop entry point and packaged-resource resolution."""

from __future__ import annotations

import argparse
import hashlib
import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from gaze_tracker import __version__
from gaze_tracker.config import APP_NAME, data_root, logs_dir

EXPECTED_MODEL_SHA256 = "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff"


def resource_path(relative_path: str) -> Path:
    """Resolve a resource in source mode or a PyInstaller bundle."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    return base / relative_path


def configure_logging() -> None:
    try:
        log_path = logs_dir() / "GazePilot.log"
        handler = RotatingFileHandler(log_path, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
            handlers=[handler],
        )
    except OSError:
        logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("mediapipe").setLevel(logging.WARNING)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _healthcheck_line(message: str, *, error: bool = False) -> None:
    diagnostic_path = os.environ.get("GAZEPILOT_HEALTHCHECK_LOG")
    if diagnostic_path:
        try:
            path = Path(diagnostic_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as stream:
                stream.write(f"{message}\n")
        except OSError:
            logging.getLogger(__name__).exception("Unable to write health-check diagnostics")

    logger = logging.getLogger(__name__)
    logger.error(message) if error else logger.info(message)
    stream = sys.stderr if error else sys.stdout
    if stream is not None:
        print(message, file=stream)


def run_healthcheck() -> int:
    _healthcheck_line(f"{APP_NAME} {__version__} · local runtime check")
    failures = 0
    checks = (
        ("PySide6 Qt Widgets", "PySide6.QtWidgets"),
        ("MediaPipe", "mediapipe"),
        ("OpenCV", "cv2"),
        ("scikit-learn", "sklearn"),
    )
    for label, module_name in checks:
        try:
            module = __import__(module_name, fromlist=["*"])
            package_name = module_name.split(".", 1)[0]
            package = sys.modules.get(package_name)
            version = getattr(module, "__version__", getattr(package, "__version__", "available"))
            _healthcheck_line(f"  OK  {label}: {version}")
        except Exception as exc:
            failures += 1
            _healthcheck_line(f"  ERR {label}: {exc}", error=True)
    model = resource_path("models/face_landmarker.task")
    if model.is_file():
        digest = _sha256(model)
        if digest == EXPECTED_MODEL_SHA256:
            _healthcheck_line(
                f"  OK  Face Landmarker asset: verified ({model.stat().st_size:,} bytes)"
            )
        else:
            failures += 1
            _healthcheck_line(
                f"  ERR Face Landmarker asset checksum mismatch: {digest}", error=True
            )
    else:
        failures += 1
        _healthcheck_line(f"  ERR Face Landmarker asset missing: {model}", error=True)
    _healthcheck_line(f"  DATA {data_root()}")
    return 1 if failures else 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="GazePilot", description="Local webcam gaze tracking")
    parser.add_argument(
        "--healthcheck", action="store_true", help="check runtime dependencies and model asset"
    )
    parser.add_argument("--version", action="store_true", help="print the application version")
    parser.add_argument("--minimized", action="store_true", help="start minimized to the taskbar")
    args, _unknown = parser.parse_known_args()
    if args.version:
        if sys.stdout is not None:
            print(__version__)
        else:
            configure_logging()
            logging.getLogger(__name__).info("GazePilot version %s", __version__)
        return 0
    if args.healthcheck:
        configure_logging()
        return run_healthcheck()

    configure_logging()
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    from gaze_tracker.config import SettingsStore
    from gaze_tracker.ui.main_window import MainWindow
    from gaze_tracker.ui.styles import apply_theme

    try:
        QApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )
    except AttributeError:  # pragma: no cover - Qt platform variation
        pass
    app = QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("GazePilot")
    app.setApplicationVersion(__version__)
    app.setQuitOnLastWindowClosed(True)
    icon_path = resource_path("assets/gazepilot.png")
    if icon_path.is_file():
        app.setWindowIcon(QIcon(str(icon_path)))
    settings = SettingsStore().load()
    apply_theme(app, settings.theme)
    window = MainWindow(resource_path("models/face_landmarker.task"))
    window.show()
    if args.minimized:
        QTimer.singleShot(0, window.showMinimized)
    logging.getLogger(__name__).info("GazePilot started; image processing remains local")
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
