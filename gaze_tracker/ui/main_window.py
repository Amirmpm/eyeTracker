"""Main application shell, navigation, profile lifecycle, and session orchestration."""

from __future__ import annotations

import logging
from dataclasses import asdict
from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt, QThread, QTimer
from PySide6.QtGui import QCloseEvent, QImage, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from gaze_tracker.config import AppSettings, SettingsStore, apply_startup_setting
from gaze_tracker.core.calibration import (
    CalibrationError,
    CalibrationModel,
    CalibrationPoint,
    CalibrationProfile,
    ProfileStore,
)
from gaze_tracker.core.evaluation import (
    ReportStore,
    ValidationObservation,
    ValidationReport,
    build_validation_report,
)
from gaze_tracker.core.screen import ScreenMapping
from gaze_tracker.core.worker import CameraScanWorker, ModelFitWorker, TrackingWorker
from gaze_tracker.ui.flows import CalibrationWindow, GazeOverlay, ValidationWindow
from gaze_tracker.ui.pages import DashboardPage, ReportsPage, SettingsPage, TrackingPage
from gaze_tracker.ui.styles import apply_theme
from gaze_tracker.ui.widgets import BrandMark, StatusPill

LOG = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    def __init__(self, model_path: Path, parent=None) -> None:
        super().__init__(parent)
        self.model_path = Path(model_path)
        self.settings_store = SettingsStore()
        self.settings = self.settings_store.load()
        self.profile_store = ProfileStore()
        self.report_store = ReportStore()
        self.profiles = self.profile_store.list_profiles()
        self.camera_devices: list[tuple[int, str]] = []
        self.worker: TrackingWorker | None = None
        self.scanner: CameraScanWorker | None = None
        self.fit_worker: ModelFitWorker | None = None
        self.fit_kind = ""
        self.fit_previous_profile: CalibrationProfile | None = None
        self.fit_previous_model: CalibrationModel | None = None
        self.fit_previous_profile_id = ""
        self.active_profile: CalibrationProfile | None = None
        self.model: CalibrationModel | None = None
        self.latest_packet = None
        self.last_report: ValidationReport | None = self.report_store.load_latest()
        self.camera_state = "Camera off · webcam is not in use"
        self.camera_connected = False
        self.session_mode = "idle"
        self.mode_before_flow = "idle"
        self.pending_validation = False
        self.calibration_dialog: CalibrationWindow | None = None
        self.validation_dialog: ValidationWindow | None = None
        self.overlay: GazeOverlay | None = None
        self.flow_mapping: ScreenMapping | None = None
        self._closing = False

        self._resolve_initial_monitor()
        self._load_initial_profile()
        self._build_ui()
        self._refresh_profile_data()
        if self.last_report is not None:
            self.report_page.show_report(self.last_report)
        self._refresh_state()
        if self.active_profile is not None:
            QTimer.singleShot(0, lambda: self._fit_profile(self.active_profile, "startup"))

    def _resolve_initial_monitor(self) -> None:
        screens = QApplication.screens()
        if not screens:
            self.settings.monitor_name = ""
            return
        names = {screen.name() for screen in screens}
        if self.settings.monitor_name not in names:
            primary = QApplication.primaryScreen() or screens[0]
            self.settings.monitor_name = primary.name()
            try:
                self.settings_store.save(self.settings)
            except OSError as exc:
                LOG.warning("Could not persist the default monitor selection: %s", exc)

    def _load_initial_profile(self) -> None:
        profile_id = self.settings.active_profile_id
        if not profile_id:
            return
        try:
            self.active_profile = self.profile_store.load(profile_id)
        except (OSError, ValueError, CalibrationError) as exc:
            LOG.warning("Could not load selected profile: %s", exc)
            self.settings.active_profile_id = ""
            try:
                self.settings_store.save(self.settings)
            except OSError as save_error:
                LOG.warning("Could not clear the unavailable profile selection: %s", save_error)
            self.active_profile = None

    def _build_ui(self) -> None:
        self.setObjectName("appWindow")
        self.setWindowTitle("GazePilot · Local gaze tracking")
        self.setMinimumSize(1030, 680)
        self.resize(1380, 870)
        central = QWidget()
        central.setObjectName("appRoot")
        outer = QHBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.setCentralWidget(central)

        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(232)
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(18, 22, 18, 18)
        side_layout.setSpacing(9)
        brand_row = QHBoxLayout()
        self.brand_mark = BrandMark(38, self.settings.theme)
        brand_copy = QVBoxLayout()
        brand_copy.setSpacing(1)
        brand_copy.addWidget(QLabel("GazePilot"))
        build = QLabel("DESKTOP · 0.1.0")
        build.setObjectName("subtle")
        build.setStyleSheet("font-size: 9px; letter-spacing: 1px;")
        brand_copy.addWidget(build)
        brand_row.addWidget(self.brand_mark)
        brand_row.addLayout(brand_copy)
        brand_row.addStretch(1)
        side_layout.addLayout(brand_row)
        side_layout.addSpacing(20)

        section = QLabel("WORKSPACE")
        section.setObjectName("eyebrow")
        side_layout.addWidget(section)
        self.nav_buttons: dict[str, QPushButton] = {}
        nav = [
            ("overview", "◫   Overview"),
            ("tracking", "◎   Live tracking"),
            ("report", "⌁   Accuracy report"),
        ]
        for key, text in nav:
            button = QPushButton(text)
            button.setObjectName("navButton")
            button.setProperty("active", False)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _checked=False, page=key: self.switch_page(page))
            self.nav_buttons[key] = button
            side_layout.addWidget(button)
        side_layout.addSpacing(20)
        prefs = QLabel("PREFERENCES")
        prefs.setObjectName("eyebrow")
        side_layout.addWidget(prefs)
        self.nav_buttons["settings"] = QPushButton("⚙   Settings")
        self.nav_buttons["settings"].setObjectName("navButton")
        self.nav_buttons["settings"].setProperty("active", False)
        self.nav_buttons["settings"].clicked.connect(lambda: self.switch_page("settings"))
        side_layout.addWidget(self.nav_buttons["settings"])
        side_layout.addStretch(1)

        privacy = QFrame()
        privacy.setObjectName("surfaceSoft")
        privacy_layout = QVBoxLayout(privacy)
        privacy_layout.setContentsMargins(12, 12, 12, 12)
        privacy_layout.setSpacing(6)
        privacy_layout.addWidget(QLabel("LOCAL BY DESIGN"))
        privacy_text = QLabel("No cloud inference.\nNo video recordings.")
        privacy_text.setObjectName("muted")
        privacy_text.setStyleSheet("font-size: 11px;")
        privacy_layout.addWidget(privacy_text)
        side_layout.addWidget(privacy)
        side_layout.addSpacing(6)
        side_layout.addWidget(QLabel("Build 0.1.0 · Windows 10/11"))

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)
        self.topbar = QFrame()
        self.topbar.setObjectName("sidebar")
        topbar_layout = QHBoxLayout(self.topbar)
        topbar_layout.setContentsMargins(28, 13, 30, 13)
        topbar_layout.addWidget(QLabel("PERSONAL GAZE WORKSPACE"))
        topbar_layout.addStretch(1)
        self.top_profile_label = QLabel("No calibration profile")
        self.top_profile_label.setObjectName("muted")
        topbar_layout.addWidget(self.top_profile_label)
        self.top_status = StatusPill("Camera off", "muted", self.settings.theme)
        topbar_layout.addWidget(self.top_status)
        right_layout.addWidget(self.topbar)

        self.stack = QStackedWidget()
        self.stack.setContentsMargins(0, 0, 0, 0)
        self.dashboard_page = DashboardPage(self.settings.theme)
        self.tracking_page = TrackingPage(self.settings.theme)
        self.report_page = ReportsPage(self.settings.theme)
        self.settings_page = SettingsPage(self.settings.theme)
        self._page_keys = ("overview", "tracking", "report", "settings")
        for page in (self.dashboard_page, self.tracking_page, self.report_page, self.settings_page):
            wrapper = QWidget()
            wrapper.setObjectName("appRoot")
            layout = QVBoxLayout(wrapper)
            layout.setContentsMargins(30, 25, 30, 26)
            layout.addWidget(page)
            self.stack.addWidget(wrapper)
        right_layout.addWidget(self.stack, 1)
        outer.addWidget(sidebar)
        outer.addWidget(right, 1)

        self.dashboard_page.start_calibration.connect(self.start_calibration)
        self.dashboard_page.start_tracking.connect(self.start_tracking)
        self.dashboard_page.run_validation.connect(self.start_validation)
        self.dashboard_page.open_settings.connect(lambda: self.switch_page("settings"))
        self.tracking_page.stop_tracking.connect(self.stop_tracking)
        self.tracking_page.pause_toggled.connect(self._pause_tracking)
        self.tracking_page.start_calibration.connect(self.start_calibration)
        self.report_page.run_validation.connect(self.start_validation)
        self.settings_page.save_requested.connect(self._save_settings)
        self.settings_page.scan_cameras.connect(self._scan_cameras)
        self.settings_page.profile_selected.connect(self._activate_profile)
        self.settings_page.delete_profile.connect(self._delete_profile)
        self.settings_page.delete_all_data.connect(self._delete_all_data)
        self.switch_page("overview")

    def _screen_entries(self) -> list[tuple[str, str]]:
        result = []
        for index, screen in enumerate(QApplication.screens()):
            geometry = screen.geometry()
            name = screen.name() or f"Display {index + 1}"
            label = f"{name} · {geometry.width()} × {geometry.height()}"
            if screen is QApplication.primaryScreen():
                label += " · primary"
            result.append((label, name))
        return result

    def _selected_qscreen(self):
        screens = QApplication.screens()
        if not screens:
            return None
        selected = next(
            (screen for screen in screens if screen.name() == self.settings.monitor_name), None
        )
        return selected or QApplication.primaryScreen() or screens[0]

    def _mapping(self) -> ScreenMapping | None:
        screen = self._selected_qscreen()
        if screen is None:
            return None
        geometry = screen.geometry()
        ratio = float(screen.devicePixelRatio())
        return ScreenMapping(
            name=screen.name() or "Display",
            x=geometry.x(),
            y=geometry.y(),
            width=geometry.width(),
            height=geometry.height(),
            device_pixel_ratio=ratio,
        )

    def _refresh_profile_data(self) -> None:
        self.profiles = self.profile_store.list_profiles()
        self.settings_page.load_data(
            self.settings,
            self._screen_entries(),
            self.camera_devices,
            self.profiles,
        )

    def switch_page(self, key: str) -> None:
        if key not in self._page_keys:
            return
        self.stack.setCurrentIndex(self._page_keys.index(key))
        for item, button in self.nav_buttons.items():
            button.setProperty("active", item == key)
            button.style().unpolish(button)
            button.style().polish(button)
        if key == "tracking" and self.latest_packet is not None:
            self._update_tracking_page(self.latest_packet)

    def _refresh_state(self) -> None:
        mapping = self._mapping()
        monitor_text = (
            f"{mapping.name} · {mapping.width} × {mapping.height}"
            if mapping is not None
            else "Monitor not selected"
        )
        packet = self.latest_packet
        self.dashboard_page.update_state(
            camera_active=self.camera_connected,
            camera_text=self.camera_state,
            face_detected=bool(packet and packet.face_detected),
            confidence=float(packet.confidence) if packet else None,
            fps=float(packet.fps) if packet else None,
            latency_ms=float(packet.latency_ms) if packet else None,
            profile=self.active_profile,
            model_ready=self.model is not None,
            monitor_text=monitor_text,
            reason=packet.reason if packet else "",
            latest_report=self.last_report,
        )
        self.top_profile_label.setText(
            self.active_profile.name if self.active_profile else "No calibration profile"
        )
        if self.camera_connected:
            tone = "good"
            text = "Camera connected"
        elif self.camera_state.startswith("Camera error"):
            tone = "red"
            text = "Camera unavailable"
        elif self.session_mode in {"connecting", "calibrating", "validating", "tracking"}:
            tone = "amber"
            text = "Starting camera"
        else:
            tone = "muted"
            text = "Camera off"
        self.top_status.set_text(text)
        self.top_status.set_tone(tone)

    def _make_preview_pixmap(self, image: np.ndarray) -> QPixmap:
        rgb = np.ascontiguousarray(image[:, ::-1, ::-1])
        height, width = rgb.shape[:2]
        qimage = QImage(
            rgb.data, width, height, int(rgb.strides[0]), QImage.Format.Format_RGB888
        ).copy()
        return QPixmap.fromImage(qimage)

    def _on_frame(self, packet) -> None:
        if self.worker is None or not self.worker.isRunning():
            return
        self.latest_packet = packet
        if self.stack.currentIndex() == self._page_keys.index("tracking"):
            self._update_tracking_page(packet)
        if self.calibration_dialog is not None:
            self.calibration_dialog.on_frame(packet)
        if self.validation_dialog is not None:
            self.validation_dialog.on_frame(packet)
        if self.overlay is not None and self.session_mode == "tracking":
            self.overlay.update_gaze(packet.gaze, packet.confidence, packet.face_detected)
        self._refresh_state()

    def _update_tracking_page(self, packet) -> None:
        self.tracking_page.set_frame_pixmap(self._make_preview_pixmap(packet.image))
        self.tracking_page.update_packet(packet)

    def _start_worker(self) -> bool:
        if self.worker is not None and self.worker.isRunning():
            return True
        if not self.model_path.is_file():
            QMessageBox.warning(
                self,
                "Face Landmarker model is missing",
                "This source checkout needs the pinned local model asset before camera use.\n\n"
                "Run `python scripts/download_model.py` and restart GazePilot. The Windows bundle includes it.",
            )
            self.camera_state = "Camera off · model asset is not installed"
            self._refresh_state()
            return False
        worker = TrackingWorker(
            self.settings.camera_index,
            self.model_path,
            self.settings,
            self.model,
            self,
        )
        worker.frame_ready.connect(self._on_frame)
        worker.camera_ready.connect(self._on_camera_ready)
        worker.error.connect(self._on_worker_error)
        worker.state_changed.connect(self._on_worker_state)
        worker.finished.connect(lambda current=worker: self._on_worker_finished(current))
        self.worker = worker
        self.camera_state = "Camera connecting · permission may be requested by Windows"
        self.camera_connected = False
        if self.session_mode not in {"calibrating", "validating", "tracking"}:
            self.session_mode = "connecting"
        self._refresh_state()
        worker.start()
        return True

    def _on_camera_ready(self, message: str) -> None:
        if self.worker is None or not self.worker.isRunning() or self.session_mode == "idle":
            return
        self.camera_connected = True
        self.camera_state = message
        if self.calibration_dialog is not None:
            self.calibration_dialog.start_button.setEnabled(True)
        if self.pending_validation:
            self.pending_validation = False
            if self.worker is not None:
                self.worker.set_evaluation_mode(True)
            self._show_validation_window()
        self._refresh_state()

    def _on_worker_state(self, state: str) -> None:
        if state == "paused":
            self.camera_state = "Camera connected · gaze processing paused"
        elif state == "tracking" and self.camera_connected:
            self.camera_state = self.camera_state.replace("paused", "ready")
        elif state == "stopped":
            self.camera_connected = False
            if self.session_mode not in {"calibrating", "validating"}:
                self.camera_state = "Camera off · webcam is not in use"
        self._refresh_state()

    def _on_worker_finished(self, worker: TrackingWorker) -> None:
        if self.worker is worker:
            self.worker = None
        self.camera_connected = False
        self.latest_packet = None
        self.tracking_page.clear_preview()
        if not self._closing and self.session_mode not in {"calibrating", "validating"}:
            self.session_mode = "idle"
            self.camera_state = "Camera off · webcam is not in use"
            self._hide_overlay()
            self._refresh_state()

    def _on_worker_error(self, message: str) -> None:
        LOG.error("Camera/vision worker error: %s", message)
        self.camera_connected = False
        self.camera_state = f"Camera error · {message[:90]}"
        self.session_mode = "idle"
        self.pending_validation = False
        if self.worker is not None:
            self.worker.set_evaluation_mode(False)
        self._hide_overlay()
        if self.calibration_dialog is not None:
            self.calibration_dialog._closed = True
            self.calibration_dialog.timer.stop()
            self.calibration_dialog.close()
            self.calibration_dialog = None
        if self.validation_dialog is not None:
            self.validation_dialog._closed = True
            self.validation_dialog.timer.stop()
            self.validation_dialog.close()
            self.validation_dialog = None
        self._refresh_state()
        QMessageBox.critical(self, "Camera or tracking unavailable", message)

    def _stop_worker(self) -> None:
        worker = self.worker
        if worker is None:
            self.camera_connected = False
            self.latest_packet = None
            if hasattr(self, "tracking_page"):
                self.tracking_page.clear_preview()
            return
        if worker.isRunning():
            worker.request_stop()
            if not worker.wait(4000):
                LOG.warning("Camera worker did not stop within four seconds")
                return
        if self.worker is worker:
            self.worker = None
        worker.deleteLater()
        self.camera_connected = False
        self.latest_packet = None
        if hasattr(self, "tracking_page"):
            self.tracking_page.clear_preview()
        self.camera_state = "Camera off · webcam is not in use"
        self._refresh_state()

    def _hide_overlay(self) -> None:
        if self.overlay is not None:
            self.overlay.hide()
            self.overlay.deleteLater()
            self.overlay = None

    def _show_overlay(self) -> None:
        mapping = self._mapping()
        if not self.settings.show_overlay or mapping is None:
            self._hide_overlay()
            return
        self._hide_overlay()
        self.overlay = GazeOverlay(
            mapping,
            color=self.settings.gaze_color,
            size=self.settings.gaze_size,
            show_trail=self.settings.show_trail,
            minimum_confidence=self.settings.min_confidence,
            theme=self.settings.theme,
        )
        self.overlay.show()
        self.overlay.raise_()
        if self.latest_packet is not None:
            self.overlay.update_gaze(
                self.latest_packet.gaze,
                self.latest_packet.confidence,
                self.latest_packet.face_detected,
            )

    def _profile_monitor_warning(self, profile: CalibrationProfile, mapping: ScreenMapping) -> bool:
        old_aspect = profile.logical_width / max(profile.logical_height, 1)
        new_aspect = mapping.width / max(mapping.height, 1)
        name_changed = bool(profile.screen_name and profile.screen_name != mapping.name)
        aspect_changed = abs(old_aspect - new_aspect) / max(old_aspect, 1e-6) > 0.05
        size_changed = (
            abs(profile.logical_width - mapping.width) / max(profile.logical_width, 1) > 0.10
            or abs(profile.logical_height - mapping.height) / max(profile.logical_height, 1) > 0.10
        )
        return name_changed or aspect_changed or size_changed

    def start_calibration(self) -> None:
        if self.calibration_dialog is not None:
            return
        if self.validation_dialog is not None or self.pending_validation:
            QMessageBox.information(
                self,
                "Accuracy check in progress",
                "Finish or cancel validation before recalibrating.",
            )
            return
        if self.fit_worker is not None and self.fit_worker.isRunning():
            QMessageBox.information(
                self,
                "Model is being prepared",
                "Wait for the current profile model operation to finish.",
            )
            return
        mapping = self._mapping()
        if mapping is None:
            QMessageBox.warning(
                self, "No display found", "GazePilot could not identify a display for calibration."
            )
            return
        if not self.model_path.is_file():
            self._start_worker()
            return
        self.mode_before_flow = self.session_mode if self.session_mode == "tracking" else "idle"
        self.session_mode = "calibrating"
        self.flow_mapping = mapping
        self._hide_overlay()
        if self.worker is not None and self.worker.isRunning():
            self.worker.set_paused(False)
            self.tracking_page.reset_pause()
        window = CalibrationWindow(
            mapping,
            self.settings.theme,
            self,
            confidence_threshold=self.settings.min_confidence,
        )
        self.calibration_dialog = window
        window.completed.connect(self._calibration_collected)
        window.cancelled.connect(self._calibration_cancelled)
        if self.worker is not None and self.worker.isRunning() and self.camera_connected:
            window.start_button.setEnabled(True)
        else:
            window.start_button.setEnabled(False)
            if not self._start_worker():
                window.cancel()
                return
        window.showFullScreen()
        self._refresh_state()

    def _calibration_collected(self, points: list[CalibrationPoint]) -> None:
        self.calibration_dialog = None
        mapping = self.flow_mapping or self._mapping()
        if mapping is None:
            QMessageBox.warning(
                self, "Display unavailable", "The selected display is no longer available."
            )
            self._calibration_cancelled()
            return
        usable = sum(
            len(point.features) >= CalibrationModel.MIN_SAMPLES_PER_POINT for point in points
        )
        if usable < CalibrationModel.MIN_POINTS:
            QMessageBox.warning(
                self,
                "More stable samples needed",
                f"Only {usable} points have enough stable frames. At least {CalibrationModel.MIN_POINTS} are required.\n\n"
                "Repeat calibration with your face centered, eyes visible, and steady room lighting.",
            )
            if (
                self.mode_before_flow == "tracking"
                and self.active_profile is not None
                and self._mapping() is not None
            ):
                self.session_mode = "tracking"
                self.tracking_page.reset_pause()
                self._show_overlay()
            else:
                self.session_mode = "idle"
                self._stop_worker()
            self.switch_page("overview")
            return
        name, ok = QInputDialog.getText(
            self,
            "Save calibration profile",
            "Profile name",
        )
        if not ok:
            self._calibration_cancelled()
            return
        profile = CalibrationProfile.create(
            name=name or "My calibration",
            screen_name=mapping.name,
            logical_width=mapping.width,
            logical_height=mapping.height,
            device_pixel_ratio=mapping.device_pixel_ratio,
            points=points,
        )
        self._fit_profile(profile, "new")

    def _calibration_cancelled(self) -> None:
        self.calibration_dialog = None
        previous = self.mode_before_flow
        if (
            previous == "tracking"
            and self.active_profile is not None
            and self._mapping() is not None
        ):
            self.session_mode = "tracking"
            self.tracking_page.reset_pause()
            self._show_overlay()
        else:
            self.session_mode = "idle"
            self._hide_overlay()
            self._stop_worker()
        self.switch_page("overview")
        self._refresh_state()

    def _fit_profile(self, profile: CalibrationProfile, kind: str) -> None:
        if self.fit_worker is not None and self.fit_worker.isRunning():
            QMessageBox.information(
                self, "Please wait", "A calibration model is already being prepared."
            )
            return
        self.fit_previous_profile = self.active_profile
        self.fit_previous_model = self.model
        self.fit_previous_profile_id = self.settings.active_profile_id
        size = (
            round(profile.logical_width * profile.device_pixel_ratio),
            round(profile.logical_height * profile.device_pixel_ratio),
        )
        worker = ModelFitWorker(profile, size, self)
        self.fit_worker = worker
        self.fit_kind = kind
        worker.completed.connect(self._profile_fit_completed)
        worker.failed.connect(self._profile_fit_failed)
        worker.finished.connect(lambda current=worker: self._fit_worker_finished(current))
        if kind == "new":
            self.camera_state = "Camera connected · fitting calibration models"
            self._refresh_state()
        worker.start()

    def _fit_worker_finished(self, worker: ModelFitWorker) -> None:
        if self.fit_worker is worker:
            self.fit_worker = None
        worker.deleteLater()

    def _profile_fit_completed(self, profile: CalibrationProfile, model: CalibrationModel) -> None:
        kind = self.fit_kind
        self.active_profile = profile
        self.model = model
        if self.worker is not None and self.worker.isRunning():
            self.worker.replace_model(model)
        if kind == "new":
            try:
                self.profile_store.save(profile)
            except OSError as exc:
                self._profile_fit_failed(f"Could not save the calibration profile: {exc}")
                return
            self.settings.active_profile_id = profile.profile_id
        else:
            self.settings.active_profile_id = profile.profile_id
        try:
            self.settings_store.save(self.settings)
        except OSError as exc:
            LOG.error("Active calibration selection could not be persisted: %s", exc)
            QMessageBox.warning(
                self,
                "Profile is active for this session",
                "The profile loaded successfully, but GazePilot could not save the selection for next launch. "
                f"Details: {exc}",
            )
        self.fit_previous_profile = None
        self.fit_previous_model = None
        self.fit_previous_profile_id = ""
        self._refresh_profile_data()
        self._refresh_state()
        if kind == "new":
            score = model.selected_score
            estimate = (
                f"{score.median_error_px:.0f} px median held-out target error"
                if score
                else "model selected"
            )
            candidates = sorted(model.scores, key=lambda item: item.median_error_px)
            candidate_summary = " · ".join(
                f"{item.name} {item.median_error_px:.0f}px" for item in candidates
            )
            QMessageBox.information(
                self,
                "Calibration profile saved",
                f"{profile.name} is ready.\n\n"
                f"Model: {model.model_name} · {estimate}.\n"
                f"Calibration sample quality: {model.calibration_quality_score:.0f}/100 (heuristic, not accuracy).\n"
                f"Candidate CV medians: {candidate_summary}.\n\n"
                "These are leave-one-calibration-target-out diagnostics, not independent screen accuracy. "
                "Run the independent test to measure that.",
            )
            answer = QMessageBox.question(
                self,
                "Start live tracking?",
                "Your calibration is saved locally. Start the live gaze indicator now?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if answer == QMessageBox.StandardButton.Yes:
                self.start_tracking()
            else:
                previous = self.mode_before_flow
                if previous == "tracking" and self._mapping() is not None:
                    self.session_mode = "tracking"
                    self.tracking_page.reset_pause()
                    self._show_overlay()
                else:
                    self.session_mode = "idle"
                    self._stop_worker()
                self.switch_page("overview")
        else:
            self.camera_state = "Camera off · profile loaded locally"
            self.switch_page("settings")
        self._refresh_state()

    def _profile_fit_failed(self, message: str) -> None:
        kind = self.fit_kind
        LOG.error("Calibration fit failed: %s", message)
        self.active_profile = self.fit_previous_profile
        self.model = self.fit_previous_model
        self.settings.active_profile_id = self.fit_previous_profile_id
        if self.worker is not None and self.worker.isRunning():
            self.worker.replace_model(self.model)

        if kind == "new":
            if (
                self.mode_before_flow == "tracking"
                and self.active_profile is not None
                and self.model is not None
                and self._mapping() is not None
            ):
                self.session_mode = "tracking"
                self.tracking_page.reset_pause()
                self._show_overlay()
            else:
                self.session_mode = "idle"
                self._hide_overlay()
                self._stop_worker()
            self.switch_page("overview")
            QMessageBox.warning(self, "Calibration could not be fitted", message)
        else:
            # A failed profile switch should not discard the previously working
            # model. A failed startup fit has no prior model, so clear that id.
            if kind != "activate" or self.model is None:
                self.active_profile = None
                self.model = None
                self.settings.active_profile_id = ""
                if self.worker is not None and self.worker.isRunning():
                    self.worker.replace_model(None)
            try:
                self.settings_store.save(self.settings)
            except OSError as exc:
                LOG.warning("Could not persist profile-fit recovery: %s", exc)
            self._refresh_profile_data()
            QMessageBox.warning(self, "Calibration profile unavailable", message)

        self.fit_previous_profile = None
        self.fit_previous_model = None
        self.fit_previous_profile_id = ""
        self._refresh_state()

    def start_tracking(self) -> None:
        if (
            self.calibration_dialog is not None
            or self.validation_dialog is not None
            or self.pending_validation
        ):
            QMessageBox.information(
                self,
                "Guided flow in progress",
                "Finish or cancel calibration/validation before tracking.",
            )
            return
        if self.fit_worker is not None and self.fit_worker.isRunning():
            QMessageBox.information(
                self,
                "Model is being prepared",
                "Wait for the profile model operation to finish before tracking.",
            )
            return
        if self.active_profile is None or self.model is None:
            QMessageBox.information(
                self,
                "Calibration required",
                "Create or select a calibration profile before starting gaze tracking.",
            )
            self.start_calibration()
            return
        mapping = self._mapping()
        if mapping is None:
            QMessageBox.warning(
                self, "No display found", "Select a monitor in Settings before tracking."
            )
            return
        if self._profile_monitor_warning(self.active_profile, mapping):
            dialog = QMessageBox(self)
            dialog.setIcon(QMessageBox.Icon.Warning)
            dialog.setWindowTitle("Calibration display changed")
            dialog.setText(
                "This profile was calibrated for a different monitor or display geometry. "
                "Accuracy may be reduced; recalibration is recommended."
            )
            recalibrate_button = dialog.addButton("Recalibrate", QMessageBox.ButtonRole.AcceptRole)
            use_button = dialog.addButton(
                "Use profile anyway", QMessageBox.ButtonRole.DestructiveRole
            )
            dialog.addButton(QMessageBox.StandardButton.Cancel)
            dialog.setDefaultButton(recalibrate_button)
            dialog.exec()
            if dialog.clickedButton() == recalibrate_button:
                self.start_calibration()
                return
            if dialog.clickedButton() != use_button:
                return
        if not self._start_worker():
            return
        self.session_mode = "tracking"
        if self.worker is not None:
            self.worker.replace_model(self.model)
            self.worker.set_paused(False)
        self.tracking_page.reset_pause()
        self._show_overlay()
        self.switch_page("tracking")
        self._refresh_state()

    def stop_tracking(self) -> None:
        if self.fit_worker is not None and self.fit_worker.isRunning():
            QMessageBox.information(
                self,
                "Model is being prepared",
                "Wait for model fitting to finish before stopping the session.",
            )
            return
        if self.calibration_dialog is not None:
            self.mode_before_flow = "idle"
            self.calibration_dialog.cancel()
            return
        if self.validation_dialog is not None:
            self.mode_before_flow = "idle"
            self.validation_dialog.cancel()
            return
        if self.pending_validation:
            self.pending_validation = False
            if self.worker is not None:
                self.worker.set_evaluation_mode(False)
        self.session_mode = "idle"
        self._hide_overlay()
        self._stop_worker()
        self.tracking_page.reset_pause()
        self.switch_page("overview")
        self._refresh_state()

    def _pause_tracking(self, paused: bool) -> None:
        if self.worker is not None and self.worker.isRunning():
            self.worker.set_paused(paused)
        if paused:
            self.latest_packet = None
            self.tracking_page.clear_preview()
            if self.overlay is not None:
                self.overlay.update_gaze(None, 0.0, True)
        else:
            self._show_overlay()

    def start_validation(self) -> None:
        if (
            self.calibration_dialog is not None
            or self.validation_dialog is not None
            or self.pending_validation
        ):
            QMessageBox.information(
                self,
                "Guided flow in progress",
                "Finish or cancel calibration/validation before testing.",
            )
            return
        if self.fit_worker is not None and self.fit_worker.isRunning():
            QMessageBox.information(
                self,
                "Model is being prepared",
                "Wait for calibration model fitting to finish before testing.",
            )
            return
        if self.active_profile is None or self.model is None:
            QMessageBox.information(
                self, "Calibration required", "Run calibration before measuring accuracy."
            )
            self.start_calibration()
            return
        mapping = self._mapping()
        if mapping is None:
            QMessageBox.warning(
                self, "No display found", "Select a monitor in Settings before testing."
            )
            return
        if self._profile_monitor_warning(self.active_profile, mapping):
            QMessageBox.warning(
                self,
                "Calibration display changed",
                "The validation would not be comparable because the selected monitor differs from the profile. "
                "Recalibrate for this display first.",
            )
            return
        self.mode_before_flow = self.session_mode if self.session_mode == "tracking" else "idle"
        self.session_mode = "validating"
        self.flow_mapping = mapping
        self._hide_overlay()
        if self.worker is not None and self.worker.isRunning():
            self.worker.set_paused(False)
            self.worker.set_evaluation_mode(True)
            self.tracking_page.reset_pause()
            self._show_validation_window()
        else:
            self.pending_validation = True
            if not self._start_worker():
                self.pending_validation = False
                self.session_mode = "idle"
        self._refresh_state()

    def _show_validation_window(self) -> None:
        mapping = self.flow_mapping or self._mapping()
        if mapping is None:
            QMessageBox.warning(
                self, "Display unavailable", "The selected display is no longer available."
            )
            self._validation_cancelled()
            return
        window = ValidationWindow(
            mapping,
            confidence_threshold=self.settings.min_confidence,
            theme=self.settings.theme,
            parent=self,
        )
        self.validation_dialog = window
        window.completed.connect(self._validation_completed)
        window.cancelled.connect(self._validation_cancelled)
        window.showFullScreen()

    def _validation_completed(self, observations: list[ValidationObservation]) -> None:
        self.validation_dialog = None
        if self.worker is not None:
            self.worker.set_evaluation_mode(False)
        mapping = self.flow_mapping or self._mapping()
        if mapping is None:
            QMessageBox.warning(
                self, "Display unavailable", "The selected display is no longer available."
            )
            self._validation_cancelled()
            return
        if self.active_profile is None or self.model is None:
            self._validation_cancelled()
            return
        latencies = [latency for item in observations for latency in item.latencies_ms]
        report = build_validation_report(
            observations,
            mapping.physical_size,
            average_latency_ms=float(np.mean(latencies)) if latencies else None,
            screen_diagonal_inches=self.settings.screen_diagonal_inches or None,
            eye_to_screen_cm=self.settings.eye_to_screen_cm or None,
            calibration_model=self.model.model_name,
            calibration_cv_median_error_px=(
                self.model.selected_score.median_error_px if self.model.selected_score else None
            ),
        )
        self.last_report = report
        try:
            self.report_store.save(report)
        except OSError as exc:
            LOG.warning("Validation report could not be saved: %s", exc)
        self.report_page.show_report(report)
        previous = self.mode_before_flow
        if previous == "tracking" and self._mapping() is not None:
            self.session_mode = "tracking"
            self.tracking_page.reset_pause()
            self._show_overlay()
        else:
            self.session_mode = "idle"
            self._hide_overlay()
            self._stop_worker()
        self.switch_page("report")
        self._refresh_state()

    def _validation_cancelled(self) -> None:
        self.validation_dialog = None
        self.pending_validation = False
        if self.worker is not None:
            self.worker.set_evaluation_mode(False)
        if (
            self.mode_before_flow == "tracking"
            and self.active_profile is not None
            and self._mapping() is not None
        ):
            self.session_mode = "tracking"
            self.tracking_page.reset_pause()
            self._show_overlay()
        else:
            self.session_mode = "idle"
            self._hide_overlay()
            self._stop_worker()
        self._refresh_state()

    def _scan_cameras(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            QMessageBox.information(
                self, "Camera is active", "Stop calibration or tracking before scanning devices."
            )
            return
        if self.scanner is not None and self.scanner.isRunning():
            return
        self.settings_page.scan_button.setEnabled(False)
        self.settings_page.scan_button.setText("Scanning…")
        scanner = CameraScanWorker(6, self)
        self.scanner = scanner
        scanner.completed.connect(self._camera_scan_completed)
        scanner.failed.connect(self._camera_scan_failed)
        scanner.finished.connect(lambda current=scanner: self._camera_scan_finished(current))
        scanner.start()

    def _camera_scan_completed(self, devices: list[tuple[int, str]]) -> None:
        self.camera_devices = list(devices)
        self.settings_page.load_data(
            self.settings, self._screen_entries(), self.camera_devices, self.profiles
        )
        if devices:
            self.camera_state = f"Found {len(devices)} camera device(s)"
        else:
            self.camera_state = "Camera scan complete · no webcam found"
        self._refresh_state()

    def _camera_scan_failed(self, message: str) -> None:
        QMessageBox.warning(self, "Camera scan failed", message)

    def _camera_scan_finished(self, scanner: CameraScanWorker) -> None:
        if self.scanner is scanner:
            self.scanner = None
        self.settings_page.scan_button.setEnabled(True)
        self.settings_page.scan_button.setText("Rescan")
        scanner.deleteLater()

    def _activate_profile(self, profile_id: str) -> None:
        if (
            self.calibration_dialog is not None
            or self.validation_dialog is not None
            or self.pending_validation
        ):
            QMessageBox.information(
                self,
                "Guided flow in progress",
                "Finish or cancel the current flow before changing profiles.",
            )
            self.settings_page.load_data(
                self.settings, self._screen_entries(), self.camera_devices, self.profiles
            )
            return
        if self.fit_worker is not None and self.fit_worker.isRunning():
            QMessageBox.information(
                self,
                "Model is being prepared",
                "Wait for the current profile model operation to finish.",
            )
            self.settings_page.load_data(
                self.settings, self._screen_entries(), self.camera_devices, self.profiles
            )
            return
        if not profile_id or (
            self.active_profile is not None and profile_id == self.active_profile.profile_id
        ):
            return
        try:
            profile = self.profile_store.load(profile_id)
        except (OSError, ValueError, CalibrationError) as exc:
            QMessageBox.warning(self, "Could not load profile", str(exc))
            return
        self._fit_profile(profile, "activate")

    def _delete_profile(self, profile_id: str) -> None:
        if (
            self.calibration_dialog is not None
            or self.validation_dialog is not None
            or self.pending_validation
        ):
            QMessageBox.information(
                self,
                "Guided flow in progress",
                "Finish or cancel the current flow before deleting a profile.",
            )
            return
        if self.fit_worker is not None and self.fit_worker.isRunning():
            QMessageBox.information(
                self, "Model is being prepared", "Wait for the profile model operation to finish."
            )
            return
        profile = next((item for item in self.profiles if item.profile_id == profile_id), None)
        if profile is None:
            return
        answer = QMessageBox.question(
            self,
            "Delete calibration profile?",
            f"Delete {profile.name}? This removes its locally stored numeric calibration samples.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.profile_store.delete(profile_id)
        except OSError as exc:
            QMessageBox.critical(self, "Could not delete profile", str(exc))
            return
        if self.active_profile and self.active_profile.profile_id == profile_id:
            self.session_mode = "idle"
            self._hide_overlay()
            self.active_profile = None
            self.model = None
            self.settings.active_profile_id = ""
            if self.worker is not None:
                self.worker.replace_model(None)
            self._stop_worker()
        try:
            self.settings_store.save(self.settings)
        except OSError as exc:
            LOG.warning("Could not persist deleted-profile selection: %s", exc)
            QMessageBox.warning(
                self,
                "Profile deleted",
                f"The profile was deleted, but settings could not be saved: {exc}",
            )
        self._refresh_profile_data()
        self._refresh_state()

    def _delete_all_data(self) -> None:
        if (
            self.calibration_dialog is not None
            or self.validation_dialog is not None
            or self.pending_validation
        ):
            QMessageBox.information(
                self,
                "Guided flow in progress",
                "Finish or cancel the current flow before deleting data.",
            )
            return
        if self.fit_worker is not None and self.fit_worker.isRunning():
            QMessageBox.information(
                self, "Model is being prepared", "Wait for the profile model operation to finish."
            )
            return
        answer = QMessageBox.warning(
            self,
            "Delete all calibration data?",
            "This permanently removes all saved profiles and validation reports from this device. "
            "Camera footage is never stored.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        self.session_mode = "idle"
        self._hide_overlay()
        if self.worker is not None:
            self.worker.replace_model(None)
        self._stop_worker()
        errors: list[str] = []
        try:
            self.profile_store.delete_all()
        except OSError as exc:
            errors.append(f"Profiles: {exc}")
        try:
            self.report_store.delete_all()
        except OSError as exc:
            errors.append(f"Reports: {exc}")

        self.active_profile = None
        self.model = None
        self.settings.active_profile_id = ""
        try:
            self.settings_store.save(self.settings)
        except OSError as exc:
            errors.append(f"Settings: {exc}")
        self.profiles = self.profile_store.list_profiles()
        self.last_report = self.report_store.load_latest() if errors else None
        if self.last_report is None:
            self.report_page.clear_report()
        else:
            self.report_page.show_report(self.last_report)
        self._refresh_profile_data()
        self._refresh_state()
        if errors:
            QMessageBox.warning(
                self,
                "Some local data could not be removed",
                "The camera session was stopped and in-memory profile data was cleared, but some disk files may remain:\n\n"
                + "\n".join(errors),
            )
        else:
            QMessageBox.information(
                self,
                "Local calibration data deleted",
                "Saved profiles and validation reports were removed.",
            )

    def _save_settings(self, value: AppSettings) -> None:
        old = self.settings
        if (
            self.calibration_dialog is not None
            or self.validation_dialog is not None
            or self.pending_validation
        ):
            QMessageBox.information(
                self,
                "Guided flow in progress",
                "Finish or cancel the current flow before changing settings.",
            )
            self.settings_page.load_data(
                old, self._screen_entries(), self.camera_devices, self.profiles
            )
            return
        camera_changed = (
            value.camera_index != old.camera_index
            or value.camera_width != old.camera_width
            or value.camera_height != old.camera_height
        )
        if camera_changed and self.worker is not None and self.worker.isRunning():
            answer = QMessageBox.question(
                self,
                "Restart camera session?",
                "Changing the camera or resolution requires the current camera session to stop. Continue?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Yes,
            )
            if answer != QMessageBox.StandardButton.Yes:
                self.settings_page.load_data(
                    old, self._screen_entries(), self.camera_devices, self.profiles
                )
                return
            self.session_mode = "idle"
            self._hide_overlay()
            self._stop_worker()
        monitor_changed = value.monitor_name != old.monitor_name
        if monitor_changed and self.worker is not None and self.worker.isRunning():
            self.session_mode = "idle"
            self._hide_overlay()
            self._stop_worker()
            QMessageBox.information(
                self,
                "Monitor selection changed",
                "The camera session was stopped. A calibration profile is tied to its original monitor; "
                "recalibrate before using it on the newly selected display.",
            )
        value.active_profile_id = self.active_profile.profile_id if self.active_profile else ""
        if monitor_changed and self.active_profile is not None:
            LOG.info(
                "Selected monitor changed; active profile compatibility will be checked at use time"
            )
        new_settings = AppSettings.from_mapping(asdict(value))
        try:
            self.settings_store.save(new_settings)
        except OSError as exc:
            LOG.error("Settings could not be saved: %s", exc)
            self.settings_page.load_data(
                old, self._screen_entries(), self.camera_devices, self.profiles
            )
            QMessageBox.critical(self, "Preferences could not be saved", str(exc))
            self._refresh_state()
            return
        self.settings = new_settings
        startup_ok, startup_message = apply_startup_setting(self.settings.start_with_windows)
        if not startup_ok:
            QMessageBox.warning(self, "Startup setting not applied", startup_message)
        if self.settings.theme != old.theme:
            app = QApplication.instance()
            if app is not None:
                apply_theme(app, self.settings.theme)
            self.brand_mark.set_theme(self.settings.theme)
            self.dashboard_page.set_theme(self.settings.theme)
            self.tracking_page.set_theme(self.settings.theme)
            self.report_page.set_theme(self.settings.theme)
            for pill in (self.top_status,):
                pill.set_theme(self.settings.theme)
        if self.worker is not None and self.worker.isRunning():
            self.worker.update_settings(self.settings)
        if self.overlay is not None:
            self.overlay.update_settings(
                color=self.settings.gaze_color,
                size=self.settings.gaze_size,
                show_trail=self.settings.show_trail,
                minimum_confidence=self.settings.min_confidence,
            )
        self._refresh_profile_data()
        self._refresh_state()
        self.switch_page("settings")
        QMessageBox.information(self, "Preferences saved", "Your settings are stored locally.")

    def closeEvent(self, event: QCloseEvent) -> None:
        self._closing = True
        threads: list[tuple[QThread, str, int]] = []
        if self.scanner is not None and self.scanner.isRunning():
            self.scanner.requestInterruption()
            threads.append((self.scanner, "camera scan", 4000))
        if self.worker is not None and self.worker.isRunning():
            self.worker.request_stop()
            threads.append((self.worker, "camera", 5000))
        if self.fit_worker is not None and self.fit_worker.isRunning():
            self.fit_worker.requestInterruption()
            threads.append((self.fit_worker, "calibration model fit", 5000))
        for thread, name, timeout_ms in threads:
            if not thread.wait(timeout_ms):
                self._closing = False
                LOG.error("Could not stop the %s worker before application close", name)
                QMessageBox.warning(
                    self,
                    "Still stopping",
                    f"The {name} worker has not stopped yet. GazePilot kept the window open; wait briefly and close again.",
                )
                event.ignore()
                return

        self._hide_overlay()
        if self.calibration_dialog is not None:
            self.calibration_dialog._closed = True
            self.calibration_dialog.timer.stop()
            self.calibration_dialog.close()
        if self.validation_dialog is not None:
            self.validation_dialog._closed = True
            self.validation_dialog.timer.stop()
            self.validation_dialog.close()
        event.accept()
