"""Application pages: overview, live tracking, settings, and accuracy report."""

from __future__ import annotations

import sys

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from gaze_tracker.config import AppSettings
from gaze_tracker.core.calibration import CalibrationProfile
from gaze_tracker.core.evaluation import ValidationReport
from gaze_tracker.ui.widgets import (
    ErrorRegionChart,
    MetricCard,
    MonitorPreview,
    PageHeader,
    StatusPill,
)


def _surface(parent: QWidget | None = None, soft: bool = False) -> QFrame:
    frame = QFrame(parent)
    frame.setObjectName("surfaceSoft" if soft else "surface")
    return frame


def _label(text: str, object_name: str | None = None, parent: QWidget | None = None) -> QLabel:
    result = QLabel(text, parent)
    if object_name:
        result.setObjectName(object_name)
    return result


def _page_container(widget: QWidget) -> QVBoxLayout:
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(20)
    return layout


class DashboardPage(QWidget):
    start_calibration = Signal()
    start_tracking = Signal()
    run_validation = Signal()
    open_settings = Signal()

    def __init__(self, theme: str = "dark", parent=None) -> None:
        super().__init__(parent)
        self.theme = theme
        self.header = PageHeader(
            "Overview",
            "Your gaze, made visible.",
            "A private, calibrated view of where your attention lands.",
        )
        root = _page_container(self)
        root.addWidget(self.header)

        hero = _surface()
        hero_layout = QHBoxLayout(hero)
        hero_layout.setContentsMargins(28, 25, 28, 25)
        hero_layout.setSpacing(26)
        copy = QVBoxLayout()
        copy.setSpacing(12)
        self.ready_tag = StatusPill("LOCAL PROCESSING", "good", theme)
        self.hero_title = _label("A calmer way to\nunderstand attention.")
        self.hero_title.setStyleSheet("font-size: 26px; font-weight: 700; letter-spacing: -0.5px;")
        self.hero_title.setWordWrap(True)
        self.hero_body = _label(
            "Calibrate once, then follow a live gaze marker on your chosen display. "
            "Your webcam stays on this device.",
            "muted",
        )
        self.hero_body.setWordWrap(True)
        self.hero_body.setMaximumWidth(460)
        actions = QHBoxLayout()
        self.calibrate_button = QPushButton("Start calibration")
        self.calibrate_button.setObjectName("primary")
        self.track_button = QPushButton("Start tracking")
        self.track_button.setObjectName("secondary")
        self.settings_button = QPushButton("Settings")
        self.settings_button.setObjectName("ghost")
        actions.addWidget(self.calibrate_button)
        actions.addWidget(self.track_button)
        actions.addWidget(self.settings_button)
        actions.addStretch(1)
        copy.addWidget(self.ready_tag, 0, Qt.AlignmentFlag.AlignLeft)
        copy.addWidget(self.hero_title)
        copy.addWidget(self.hero_body)
        copy.addSpacing(2)
        copy.addLayout(actions)
        copy.addStretch(1)

        self.hero_monitor = MonitorPreview(theme)
        self.hero_monitor.setMinimumWidth(315)
        self.hero_monitor.setMaximumWidth(415)
        self.hero_monitor.setMinimumHeight(200)
        hero_layout.addLayout(copy, 3)
        hero_layout.addWidget(self.hero_monitor, 2)
        root.addWidget(hero)

        row = QHBoxLayout()
        row.setSpacing(13)
        self.camera_metric = MetricCard(
            "WEBCAM", "Off", "Camera starts only when requested", "◉", theme
        )
        self.face_metric = MetricCard("FACE & EYES", "Waiting", "No camera frames yet", "⌕", theme)
        self.calibration_metric = MetricCard(
            "CALIBRATION", "Not set up", "Personal profile required", "◎", theme
        )
        self.confidence_metric = MetricCard(
            "CONFIDENCE", "—", "Available during a session", "✦", theme
        )
        for card in (
            self.camera_metric,
            self.face_metric,
            self.calibration_metric,
            self.confidence_metric,
        ):
            card.setMinimumWidth(150)
            row.addWidget(card, 1)
        root.addLayout(row)

        bottom = QHBoxLayout()
        bottom.setSpacing(14)
        session = _surface(soft=True)
        session_layout = QVBoxLayout(session)
        session_layout.setContentsMargins(19, 16, 19, 17)
        session_layout.setSpacing(8)
        session_layout.addWidget(_label("SESSION READINESS", "eyebrow"))
        self.session_status = _label("No active camera session", "sectionTitle")
        self.session_detail = _label(
            "Choose Start calibration to collect personalized samples across your monitor.",
            "muted",
        )
        self.session_detail.setWordWrap(True)
        session_layout.addWidget(self.session_status)
        session_layout.addWidget(self.session_detail)
        self.recent_report = _label("No independent accuracy test yet.", "subtle")
        session_layout.addWidget(self.recent_report)
        self.screen_status = StatusPill("Monitor not selected", "muted", theme)
        session_layout.addWidget(self.screen_status, 0, Qt.AlignmentFlag.AlignLeft)
        bottom.addWidget(session, 3)

        privacy = _surface(soft=True)
        privacy_layout = QVBoxLayout(privacy)
        privacy_layout.setContentsMargins(19, 16, 19, 17)
        privacy_layout.setSpacing(8)
        privacy_layout.addWidget(_label("DESIGNED FOR PRIVACY", "eyebrow"))
        privacy_layout.addWidget(_label("Frames stay in memory.", "sectionTitle"))
        privacy_copy = _label(
            "GazePilot stores numeric calibration features and validation summaries locally. "
            "It does not save or upload webcam footage.",
            "muted",
        )
        privacy_copy.setWordWrap(True)
        privacy_layout.addWidget(privacy_copy)
        bottom.addWidget(privacy, 2)
        root.addLayout(bottom)
        root.addStretch(1)

        self.calibrate_button.clicked.connect(self.start_calibration.emit)
        self.track_button.clicked.connect(self.start_tracking.emit)
        self.settings_button.clicked.connect(self.open_settings.emit)

    def update_state(
        self,
        *,
        camera_active: bool,
        camera_text: str,
        face_detected: bool,
        confidence: float | None,
        fps: float | None,
        latency_ms: float | None,
        profile: CalibrationProfile | None,
        model_ready: bool,
        monitor_text: str,
        reason: str = "",
        latest_report: ValidationReport | None = None,
    ) -> None:
        self.camera_metric.set_value("Connected" if camera_active else "Off", camera_text)
        self.face_metric.set_value(
            "Detected" if face_detected else ("Searching" if camera_active else "Waiting"),
            reason or ("Face landmarks available" if face_detected else "No camera frames yet"),
        )
        if profile:
            quality = (
                f" · quality {profile.quality_score:.0f}/100 (heuristic)"
                if profile.quality_score is not None
                else ""
            )
            self.calibration_metric.set_value(
                "Ready", f"{profile.name} · {profile.model_name or 'needs training'}{quality}"
            )
            self.session_status.setText("Calibration profile ready")
            self.session_detail.setText(
                "You can start live tracking or run an independent accuracy check."
            )
        else:
            self.calibration_metric.set_value("Not set up", "Personal profile required")
            self.session_status.setText("No active calibration")
            self.session_detail.setText(
                "Start with a 13-point calibration across the selected display."
            )
        if latest_report is not None:
            date = latest_report.created_at.replace("T", " ")[:16]
            measured = (
                f"{latest_report.median_error_px:.0f} px median · {date} UTC"
                if latest_report.median_error_px is not None
                else f"Test saved · {date} UTC · no valid gaze estimate"
            )
            self.recent_report.setText(f"Latest independent test: {measured}")
        else:
            self.recent_report.setText("No independent accuracy test yet.")
        self.confidence_metric.set_value(
            f"{confidence * 100:.0f}%" if confidence is not None else "—",
            f"{fps:.0f} FPS · {latency_ms:.0f} ms"
            if fps is not None and latency_ms is not None
            else "Available during a session",
        )
        self.screen_status.set_text(monitor_text)
        self.screen_status.set_tone(
            "good" if monitor_text and monitor_text != "Monitor not selected" else "muted"
        )
        self.track_button.setEnabled(model_ready)

    def set_theme(self, theme: str) -> None:
        self.theme = theme
        self.hero_monitor.set_theme(theme)
        self.ready_tag.set_theme(theme)
        self.screen_status.set_theme(theme)
        for card in (
            self.camera_metric,
            self.face_metric,
            self.calibration_metric,
            self.confidence_metric,
        ):
            card.set_theme(theme)


class TrackingPage(QWidget):
    stop_tracking = Signal()
    pause_toggled = Signal(bool)
    start_calibration = Signal()

    def __init__(self, theme: str = "dark", parent=None) -> None:
        super().__init__(parent)
        self.theme = theme
        self.latest_pixmap: QPixmap | None = None
        self.is_paused = False
        root = _page_container(self)
        head_row = QHBoxLayout()
        self.header = PageHeader(
            "Live tracking",
            "Follow the signal.",
            "The visible marker is shown only while the current estimate clears your confidence threshold.",
        )
        head_row.addWidget(self.header)
        head_row.addStretch(1)
        self.state_pill = StatusPill("Camera idle", "muted", theme)
        self.pause_button = QPushButton("Pause")
        self.pause_button.setObjectName("secondary")
        self.stop_button = QPushButton("Stop tracking")
        self.stop_button.setObjectName("ghost")
        head_row.addWidget(self.state_pill, 0, Qt.AlignmentFlag.AlignTop)
        head_row.addWidget(self.pause_button, 0, Qt.AlignmentFlag.AlignTop)
        head_row.addWidget(self.stop_button, 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(head_row)

        grid = QGridLayout()
        grid.setSpacing(14)
        camera_card = _surface()
        camera_layout = QVBoxLayout(camera_card)
        camera_layout.setContentsMargins(16, 15, 16, 16)
        camera_layout.setSpacing(10)
        camera_heading = QHBoxLayout()
        camera_heading.addWidget(_label("WEBCAM PREVIEW", "eyebrow"))
        camera_heading.addStretch(1)
        self.face_status = _label("Searching for a face", "muted")
        camera_heading.addWidget(self.face_status)
        camera_layout.addLayout(camera_heading)
        self.webcam_view = QLabel("Camera preview will appear here")
        self.webcam_view.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.webcam_view.setMinimumSize(350, 250)
        self.webcam_view.setStyleSheet("background: #080D11; border-radius: 12px; color: #94A4AF;")
        camera_layout.addWidget(self.webcam_view, 1)
        self.camera_note = _label(
            "Live frames are processed locally and are not recorded.", "subtle"
        )
        camera_layout.addWidget(self.camera_note)
        grid.addWidget(camera_card, 0, 0, 2, 1)

        screen_card = _surface()
        screen_layout = QVBoxLayout(screen_card)
        screen_layout.setContentsMargins(16, 15, 16, 15)
        screen_layout.setSpacing(9)
        screen_title = QHBoxLayout()
        screen_title.addWidget(_label("GAZE ON DISPLAY", "eyebrow"))
        screen_title.addStretch(1)
        self.confidence_inline = _label("Confidence —", "muted")
        screen_title.addWidget(self.confidence_inline)
        screen_layout.addLayout(screen_title)
        self.monitor_preview = MonitorPreview(theme)
        self.monitor_preview.setMinimumHeight(225)
        screen_layout.addWidget(self.monitor_preview, 1)
        grid.addWidget(screen_card, 0, 1, 2, 1)

        self.fps_metric = MetricCard("PROCESSING", "—", "Frames per second", "↻", theme)
        self.latency_metric = MetricCard("LATENCY", "—", "Vision pipeline", "◷", theme)
        self.eyes_metric = MetricCard("EYE VISIBILITY", "—", "Both eyes contribute", "◉", theme)
        self.head_metric = MetricCard(
            "HEAD POSE", "—", "Approximate yaw · pitch · roll", "↗", theme
        )
        metrics = QHBoxLayout()
        metrics.setSpacing(13)
        for card in (self.fps_metric, self.latency_metric, self.eyes_metric, self.head_metric):
            metrics.addWidget(card, 1)
        grid.addLayout(metrics, 2, 0, 1, 2)
        root.addLayout(grid, 1)

        note = _surface(soft=True)
        note_layout = QHBoxLayout(note)
        note_layout.setContentsMargins(16, 12, 16, 12)
        note_layout.addWidget(_label("ⓘ", "eyebrow"))
        self.reliability_note = _label(
            "Confidence is a tracking-quality heuristic, not a probability or accuracy score. "
            "Run the independent test to measure screen error.",
            "muted",
        )
        self.reliability_note.setWordWrap(True)
        note_layout.addWidget(self.reliability_note, 1)
        self.recalibrate_button = QPushButton("Recalibrate")
        self.recalibrate_button.setObjectName("ghost")
        note_layout.addWidget(self.recalibrate_button)
        root.addWidget(note)

        self.stop_button.clicked.connect(self.stop_tracking.emit)
        self.pause_button.clicked.connect(self._toggle_pause)
        self.recalibrate_button.clicked.connect(self.start_calibration.emit)

    def _toggle_pause(self) -> None:
        self.is_paused = not self.is_paused
        self.pause_button.setText("Resume" if self.is_paused else "Pause")
        self.state_pill.set_text("Paused" if self.is_paused else "Tracking")
        self.state_pill.set_tone("amber" if self.is_paused else "good")
        self.pause_toggled.emit(self.is_paused)

    def reset_pause(self) -> None:
        self.is_paused = False
        self.pause_button.setText("Pause")

    def set_frame_pixmap(self, pixmap: QPixmap) -> None:
        self.latest_pixmap = pixmap
        self._refresh_preview()

    def clear_preview(self) -> None:
        self.latest_pixmap = None
        self.webcam_view.clear()
        self.webcam_view.setText("Camera preview will appear here")
        self.monitor_preview.set_gaze(None, 0.0)

    def _refresh_preview(self) -> None:
        if self.latest_pixmap is not None:
            scaled = self.latest_pixmap.scaled(
                self.webcam_view.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self.webcam_view.setPixmap(scaled)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._refresh_preview()

    def update_packet(self, packet) -> None:
        self.state_pill.set_text("Face detected" if packet.face_detected else "Searching")
        self.state_pill.set_tone("good" if packet.face_detected else "amber")
        self.face_status.setText(packet.reason)
        scale = float(packet.metadata.get("inference_scale", 1.0))
        resolution_note = (
            f"Adaptive inference · {scale * 100:.0f}% resolution"
            if scale < 0.995
            else "Inference at selected resolution"
        )
        self.fps_metric.set_value(f"{packet.fps:.0f}", resolution_note)
        self.latency_metric.set_value(f"{packet.latency_ms:.0f} ms", "Per-frame vision latency")
        self.eyes_metric.set_value(
            f"{packet.eye_confidence * 100:.0f}%",
            f"L {packet.left_eye_confidence * 100:.0f}% · R {packet.right_eye_confidence * 100:.0f}%",
        )
        if packet.head_pose_ypr is not None:
            yaw, pitch, roll = packet.head_pose_ypr
            self.head_metric.set_value(
                f"{yaw:+.0f}° · {pitch:+.0f}°", f"Yaw · pitch · roll {roll:+.0f}°"
            )
        else:
            self.head_metric.set_value("—", "Pose unavailable")
        self.confidence_inline.setText(f"Confidence {packet.confidence * 100:.0f}%")
        self.monitor_preview.set_gaze(packet.gaze, packet.confidence)
        if packet.gaze is None:
            self.reliability_note.setText(
                f"Gaze estimate hidden · {packet.reason or 'tracking confidence is below your threshold'}. "
                "Face the display and keep both eyes visible."
            )
        else:
            self.reliability_note.setText(
                "Confidence is a tracking-quality heuristic, not a probability or accuracy score. "
                "Use the independent test to measure screen error."
            )

    def set_theme(self, theme: str) -> None:
        self.theme = theme
        self.monitor_preview.set_theme(theme)
        self.state_pill.set_theme(theme)
        for card in (self.fps_metric, self.latency_metric, self.eyes_metric, self.head_metric):
            card.set_theme(theme)


class SettingsPage(QWidget):
    save_requested = Signal(object)
    scan_cameras = Signal()
    profile_selected = Signal(str)
    delete_profile = Signal(str)
    delete_all_data = Signal()

    def __init__(self, theme: str = "dark", parent=None) -> None:
        super().__init__(parent)
        self.theme = theme
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(16)
        outer.addWidget(
            PageHeader(
                "Preferences",
                "Make it yours.",
                "Tune the camera pipeline, monitor mapping, privacy, and local profiles.",
            )
        )
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.content = QWidget()
        content_layout = QVBoxLayout(self.content)
        content_layout.setContentsMargins(0, 0, 8, 8)
        content_layout.setSpacing(14)
        scroll.setWidget(self.content)
        outer.addWidget(scroll, 1)

        capture = _surface()
        capture_layout = QVBoxLayout(capture)
        capture_layout.setContentsMargins(20, 18, 20, 20)
        capture_layout.setSpacing(13)
        capture_layout.addWidget(_label("Capture & display", "sectionTitle"))
        capture_layout.addWidget(
            _label(
                "Choose the webcam and the monitor used for calibration and the live overlay.",
                "muted",
            )
        )
        form = QGridLayout()
        form.setHorizontalSpacing(22)
        form.setVerticalSpacing(12)
        self.camera_combo = QComboBox()
        for index in range(5):
            self.camera_combo.addItem(f"Camera {index}", index)
        self.scan_button = QPushButton("Rescan")
        self.scan_button.setObjectName("small")
        camera_row = QHBoxLayout()
        camera_row.addWidget(self.camera_combo, 1)
        camera_row.addWidget(self.scan_button)
        camera_widget = QWidget()
        camera_widget.setLayout(camera_row)
        self.resolution_combo = QComboBox()
        self.resolution_combo.addItem("1280 × 720 · recommended", (1280, 720))
        self.resolution_combo.addItem("960 × 540 · lighter", (960, 540))
        self.resolution_combo.addItem("640 × 480 · low power", (640, 480))
        self.fps_combo = QComboBox()
        for value in (15, 24, 30, 45, 60):
            self.fps_combo.addItem(f"{value} FPS", value)
        self.monitor_combo = QComboBox()
        form.addWidget(_label("Webcam", "muted"), 0, 0)
        form.addWidget(camera_widget, 0, 1)
        form.addWidget(_label("Camera resolution", "muted"), 1, 0)
        form.addWidget(self.resolution_combo, 1, 1)
        form.addWidget(_label("Processing target", "muted"), 2, 0)
        form.addWidget(self.fps_combo, 2, 1)
        form.addWidget(_label("Target monitor", "muted"), 3, 0)
        form.addWidget(self.monitor_combo, 3, 1)
        capture_layout.addLayout(form)
        content_layout.addWidget(capture)

        tracking = _surface()
        tracking_layout = QVBoxLayout(tracking)
        tracking_layout.setContentsMargins(20, 18, 20, 20)
        tracking_layout.setSpacing(14)
        tracking_layout.addWidget(_label("Tracking feel", "sectionTitle"))
        tracking_layout.addWidget(
            _label(
                "A lower confidence threshold shows more frames; a higher one is more conservative.",
                "muted",
            )
        )
        self.confidence_slider = QSlider(Qt.Orientation.Horizontal)
        self.confidence_slider.setRange(20, 85)
        self.confidence_value = _label("36%", "muted")
        self.smoothing_slider = QSlider(Qt.Orientation.Horizontal)
        self.smoothing_slider.setRange(0, 100)
        self.smoothing_value = _label("52%", "muted")
        self.size_slider = QSlider(Qt.Orientation.Horizontal)
        self.size_slider.setRange(8, 36)
        self.size_value = _label("18 px", "muted")
        self.color_combo = QComboBox()
        self.color_combo.addItem("Blue · #55A6FF", "#55A6FF")
        self.color_combo.addItem("Sky · #8FB7FF", "#8FB7FF")
        self.color_combo.addItem("Warm · #F4C47E", "#F4C47E")
        self.show_overlay = QCheckBox("Show the floating gaze indicator on the selected monitor")
        self.show_overlay.setChecked(True)
        self.show_trail = QCheckBox("Show a short gaze trail")
        self.show_trail.setChecked(True)
        track_form = QGridLayout()
        track_form.setHorizontalSpacing(22)
        track_form.setVerticalSpacing(12)
        for row, label, slider, value in (
            (0, "Minimum confidence", self.confidence_slider, self.confidence_value),
            (1, "Smoothing", self.smoothing_slider, self.smoothing_value),
            (2, "Indicator size", self.size_slider, self.size_value),
        ):
            track_form.addWidget(_label(label, "muted"), row, 0)
            track_form.addWidget(slider, row, 1)
            track_form.addWidget(value, row, 2)
        track_form.addWidget(_label("Indicator color", "muted"), 3, 0)
        track_form.addWidget(self.color_combo, 3, 1, 1, 2)
        tracking_layout.addLayout(track_form)
        check_row = QHBoxLayout()
        check_row.addWidget(self.show_overlay)
        check_row.addStretch(1)
        tracking_layout.addLayout(check_row)
        tracking_layout.addWidget(self.show_trail)
        self.confidence_slider.valueChanged.connect(
            lambda value: self.confidence_value.setText(f"{value}%")
        )
        self.smoothing_slider.valueChanged.connect(
            lambda value: self.smoothing_value.setText(f"{value}%")
        )
        self.size_slider.valueChanged.connect(lambda value: self.size_value.setText(f"{value} px"))
        content_layout.addWidget(tracking)

        profile = _surface()
        profile_layout = QVBoxLayout(profile)
        profile_layout.setContentsMargins(20, 18, 20, 20)
        profile_layout.setSpacing(12)
        profile_layout.addWidget(_label("Profiles & accuracy", "sectionTitle"))
        profile_layout.addWidget(
            _label(
                "Profiles contain only numeric features and monitor metadata. No face images are saved.",
                "muted",
            )
        )
        profiles_row = QHBoxLayout()
        self.profile_combo = QComboBox()
        self.profile_combo.setMinimumWidth(260)
        self.delete_profile_button = QPushButton("Delete selected")
        self.delete_profile_button.setObjectName("ghost")
        profiles_row.addWidget(self.profile_combo, 1)
        profiles_row.addWidget(self.delete_profile_button)
        profile_layout.addLayout(profiles_row)
        physical = QGridLayout()
        physical.setHorizontalSpacing(22)
        physical.setVerticalSpacing(10)
        self.diagonal_spin = QDoubleSpinBox()
        self.diagonal_spin.setRange(0, 120)
        self.diagonal_spin.setDecimals(1)
        self.diagonal_spin.setSingleStep(0.5)
        self.diagonal_spin.setSuffix(" in")
        self.diagonal_spin.setSpecialValueText("Not set")
        self.distance_spin = QDoubleSpinBox()
        self.distance_spin.setRange(0, 250)
        self.distance_spin.setDecimals(1)
        self.distance_spin.setSingleStep(1)
        self.distance_spin.setSuffix(" cm")
        self.distance_spin.setSpecialValueText("Not set")
        physical.addWidget(_label("Display diagonal · optional", "muted"), 0, 0)
        physical.addWidget(self.diagonal_spin, 0, 1)
        physical.addWidget(_label("Eye-to-screen distance · optional", "muted"), 1, 0)
        physical.addWidget(self.distance_spin, 1, 1)
        profile_layout.addLayout(physical)
        content_layout.addWidget(profile)

        privacy = _surface(soft=True)
        privacy_layout = QVBoxLayout(privacy)
        privacy_layout.setContentsMargins(20, 17, 20, 18)
        privacy_layout.setSpacing(11)
        privacy_layout.addWidget(_label("Privacy & startup", "sectionTitle"))
        privacy_copy = _label(
            "Camera access starts only for calibration, tracking, validation, or when you explicitly rescan devices. "
            "Images are processed on this device, held briefly in memory, and never uploaded or recorded.",
            "muted",
        )
        privacy_copy.setWordWrap(True)
        privacy_layout.addWidget(privacy_copy)
        options = QHBoxLayout()
        self.theme_combo = QComboBox()
        self.theme_combo.addItem("Dark", "dark")
        self.theme_combo.addItem("Light", "light")
        self.startup_check = QCheckBox("Launch GazePilot when I sign in to Windows")
        self.startup_check.setEnabled(sys.platform == "win32")
        options.addWidget(_label("Appearance", "muted"))
        options.addWidget(self.theme_combo)
        options.addSpacing(20)
        options.addWidget(self.startup_check)
        options.addStretch(1)
        privacy_layout.addLayout(options)
        content_layout.addWidget(privacy)

        button_row = QHBoxLayout()
        self.delete_all_button = QPushButton("Delete all calibration data")
        self.delete_all_button.setObjectName("ghost")
        self.save_button = QPushButton("Save preferences")
        self.save_button.setObjectName("primary")
        button_row.addWidget(self.delete_all_button)
        button_row.addStretch(1)
        button_row.addWidget(self.save_button)
        content_layout.addLayout(button_row)
        content_layout.addStretch(1)

        self.scan_button.clicked.connect(self.scan_cameras.emit)
        self.save_button.clicked.connect(self._save)
        self.profile_combo.currentIndexChanged.connect(self._profile_changed)
        self.delete_profile_button.clicked.connect(self._delete_profile)
        self.delete_all_button.clicked.connect(self.delete_all_data.emit)

    def load_data(
        self,
        settings: AppSettings,
        screens: list[tuple[str, str]],
        cameras: list[tuple[int, str]],
        profiles: list[CalibrationProfile],
    ) -> None:
        self.camera_combo.blockSignals(True)
        self.camera_combo.clear()
        camera_options = cameras or [(index, f"Camera {index} · not scanned") for index in range(5)]
        for index, label in camera_options:
            self.camera_combo.addItem(label, int(index))
        camera_index = self.camera_combo.findData(settings.camera_index)
        if camera_index < 0:
            self.camera_combo.addItem(f"Camera {settings.camera_index}", settings.camera_index)
            camera_index = self.camera_combo.count() - 1
        self.camera_combo.setCurrentIndex(camera_index)
        self.camera_combo.blockSignals(False)

        self.resolution_combo.setCurrentIndex(
            max(0, self.resolution_combo.findData((settings.camera_width, settings.camera_height)))
        )
        fps_index = self.fps_combo.findData(settings.processing_fps)
        self.fps_combo.setCurrentIndex(max(0, fps_index))
        self.monitor_combo.clear()
        for label, name in screens:
            self.monitor_combo.addItem(label, name)
        if settings.monitor_name:
            monitor_index = self.monitor_combo.findData(settings.monitor_name)
            if monitor_index >= 0:
                self.monitor_combo.setCurrentIndex(monitor_index)
        self.confidence_slider.setValue(round(settings.min_confidence * 100))
        self.smoothing_slider.setValue(round(settings.smoothing * 100))
        self.size_slider.setValue(settings.gaze_size)
        color_index = self.color_combo.findData(settings.gaze_color.upper())
        self.color_combo.setCurrentIndex(max(0, color_index))
        self.show_overlay.setChecked(settings.show_overlay)
        self.show_trail.setChecked(settings.show_trail)
        self.diagonal_spin.setValue(settings.screen_diagonal_inches)
        self.distance_spin.setValue(settings.eye_to_screen_cm)
        self.theme_combo.setCurrentIndex(max(0, self.theme_combo.findData(settings.theme)))
        self.startup_check.setChecked(settings.start_with_windows)

        self.profile_combo.blockSignals(True)
        self.profile_combo.clear()
        if not profiles:
            self.profile_combo.addItem("No saved profiles", "")
        else:
            for item in profiles:
                self.profile_combo.addItem(f"{item.name} · {item.created_at[:10]}", item.profile_id)
        selected = self.profile_combo.findData(settings.active_profile_id)
        self.profile_combo.setCurrentIndex(max(0, selected))
        self.profile_combo.blockSignals(False)
        self.delete_profile_button.setEnabled(bool(self.profile_combo.currentData()))

    def _profile_changed(self, _index: int) -> None:
        profile_id = self.profile_combo.currentData()
        self.delete_profile_button.setEnabled(bool(profile_id))
        if profile_id:
            self.profile_selected.emit(str(profile_id))

    def _delete_profile(self) -> None:
        profile_id = self.profile_combo.currentData()
        if profile_id:
            self.delete_profile.emit(str(profile_id))

    def _save(self) -> None:
        width, height = self.resolution_combo.currentData() or (1280, 720)
        settings = AppSettings(
            camera_index=int(self.camera_combo.currentData() or 0),
            camera_width=int(width),
            camera_height=int(height),
            processing_fps=int(self.fps_combo.currentData() or 24),
            min_confidence=self.confidence_slider.value() / 100.0,
            smoothing=self.smoothing_slider.value() / 100.0,
            gaze_size=self.size_slider.value(),
            gaze_color=str(self.color_combo.currentData() or "#55A6FF"),
            show_trail=self.show_trail.isChecked(),
            show_overlay=self.show_overlay.isChecked(),
            monitor_name=str(self.monitor_combo.currentData() or ""),
            theme=str(self.theme_combo.currentData() or "dark"),
            start_with_windows=self.startup_check.isChecked(),
            screen_diagonal_inches=float(self.diagonal_spin.value()),
            eye_to_screen_cm=float(self.distance_spin.value()),
            active_profile_id=str(self.profile_combo.currentData() or ""),
        )
        self.save_requested.emit(settings)


class ReportsPage(QWidget):
    run_validation = Signal()

    def __init__(self, theme: str = "dark", parent=None) -> None:
        super().__init__(parent)
        self.theme = theme
        root = _page_container(self)
        head = QHBoxLayout()
        head.addWidget(
            PageHeader(
                "Measurement",
                "Accuracy, measured.",
                "Independent targets are excluded from calibration. Results describe this session and setup only.",
            )
        )
        head.addStretch(1)
        self.validate_button = QPushButton("Run independent test")
        self.validate_button.setObjectName("primary")
        self.validate_button.clicked.connect(self.run_validation.emit)
        head.addWidget(self.validate_button, 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(head)

        self.empty_state = _surface(soft=True)
        empty_layout = QVBoxLayout(self.empty_state)
        empty_layout.setContentsMargins(22, 19, 22, 20)
        empty_layout.setSpacing(8)
        empty_layout.addWidget(_label("NO VALIDATION YET", "eyebrow"))
        empty_layout.addWidget(_label("Run a short, independent accuracy check.", "sectionTitle"))
        empty_copy = _label(
            "GazePilot will show new test locations that were not used for calibration, "
            "then report pixel error, valid sample rate, latency, and regional bias. No accuracy is estimated before you run it.",
            "muted",
        )
        empty_copy.setWordWrap(True)
        empty_layout.addWidget(empty_copy)
        root.addWidget(self.empty_state)

        self.report_content = QWidget()
        report_layout = QVBoxLayout(self.report_content)
        report_layout.setContentsMargins(0, 0, 0, 0)
        report_layout.setSpacing(14)
        cards = QHBoxLayout()
        self.mae_card = MetricCard("MEAN ERROR", "—", "Euclidean screen error", "◎", theme)
        self.median_card = MetricCard("MEDIAN ERROR", "—", "50th percentile", "◉", theme)
        self.p95_card = MetricCard("95TH PERCENTILE", "—", "Upper-tail error", "↗", theme)
        self.valid_card = MetricCard("VALID SAMPLE RATE", "—", "Usable test frames", "✓", theme)
        for card in (self.mae_card, self.median_card, self.p95_card, self.valid_card):
            cards.addWidget(card, 1)
        report_layout.addLayout(cards)

        second = QHBoxLayout()
        chart_card = _surface()
        chart_layout = QVBoxLayout(chart_card)
        chart_layout.setContentsMargins(18, 16, 18, 18)
        chart_layout.setSpacing(5)
        chart_layout.addWidget(_label("ERROR BY SCREEN REGION", "sectionTitle"))
        self.chart = ErrorRegionChart(theme)
        chart_layout.addWidget(self.chart)
        second.addWidget(chart_card, 3)
        summary_card = _surface(soft=True)
        summary_layout = QVBoxLayout(summary_card)
        summary_layout.setContentsMargins(18, 16, 18, 18)
        summary_layout.setSpacing(8)
        summary_layout.addWidget(_label("SESSION DETAILS", "sectionTitle"))
        self.report_date = _label("—", "muted")
        self.report_model = _label("Model · —", "muted")
        self.report_latency = _label("Latency · —", "muted")
        self.report_axes = _label("Horizontal / vertical · —", "muted")
        self.report_angular = _label("Angular error · not available", "muted")
        self.report_uncertainty = _label("Target-bootstrap 95% interval · unavailable", "muted")
        self.report_spread = _label("Within-target spread · —", "muted")
        self.report_note = _label("—", "subtle")
        self.report_note.setWordWrap(True)
        for label in (
            self.report_date,
            self.report_model,
            self.report_latency,
            self.report_axes,
            self.report_angular,
            self.report_uncertainty,
            self.report_spread,
            self.report_note,
        ):
            summary_layout.addWidget(label)
        summary_layout.addStretch(1)
        second.addWidget(summary_card, 2)
        report_layout.addLayout(second)
        self.point_table = QGridLayout()
        self.point_table.setHorizontalSpacing(15)
        self.point_table.setVerticalSpacing(8)
        table_card = _surface()
        table_layout = QVBoxLayout(table_card)
        table_layout.setContentsMargins(18, 15, 18, 17)
        table_layout.addWidget(_label("TEST TARGETS", "sectionTitle"))
        table_layout.addSpacing(8)
        table_layout.addLayout(self.point_table)
        report_layout.addWidget(table_card)
        root.addWidget(self.report_content, 1)
        self.report_content.hide()

    def show_report(self, report: ValidationReport) -> None:
        self.empty_state.hide()
        self.report_content.show()
        self.mae_card.set_value(_px(report.mean_absolute_error_px), "Mean Euclidean error · px")
        self.median_card.set_value(_px(report.median_error_px), "Median Euclidean error · px")
        self.p95_card.set_value(_px(report.percentile_95_error_px), "95th percentile · px")
        self.valid_card.set_value(
            f"{report.valid_sample_rate * 100:.0f}%", "Frames with usable gaze"
        )
        self.chart.set_values(report.region_errors)
        self.report_date.setText(f"Captured · {report.created_at.replace('T', ' ')[:19]} UTC")
        self.report_model.setText(f"Model · {report.calibration_model or 'not recorded'}")
        self.report_latency.setText(
            f"Latency · {_px(report.average_latency_ms, ' ms') if report.average_latency_ms is not None else '—'}"
        )
        self.report_axes.setText(
            f"Horizontal / vertical MAE · {_px(report.horizontal_mae_px)} / {_px(report.vertical_mae_px)}"
        )
        self.report_angular.setText(
            f"Median visual angle · {report.angular_median_error_deg:.2f}°"
            if report.angular_median_error_deg is not None
            else "Visual angle · enter screen size and viewing distance to estimate"
        )
        valid_targets = sum(point.euclidean_error_px is not None for point in report.points)
        if report.median_error_ci_95_px is not None:
            lower, upper = report.median_error_ci_95_px
            self.report_uncertainty.setText(
                f"95% target-bootstrap interval · {_px(lower)}–{_px(upper)} "
                f"across {valid_targets} valid targets"
            )
        else:
            self.report_uncertainty.setText(
                f"95% target-bootstrap interval · unavailable ({valid_targets}/3 valid targets needed)"
            )
        self.report_spread.setText(
            f"Median within-target spread · {_px(report.median_within_target_spread_px)}"
            if report.median_within_target_spread_px is not None
            else "Within-target spread · unavailable"
        )
        cv = _px(report.calibration_cv_median_error_px)
        base_note = (
            f"Calibration leave-one-target-out estimate: {cv}. This is separate from the independent test result."
            if report.calibration_cv_median_error_px is not None
            else "Test target estimates use the median of stable frames collected at each location."
        )
        base_note += (
            " The bootstrap interval resamples tested target locations; with only a few targets, "
            "it is an approximate session-specific uncertainty range, not a population guarantee. "
            "Within-target spread describes frame-to-frame variation, not absolute accuracy."
        )
        if report.candidate_model_results:
            ranked = sorted(
                report.candidate_model_results.items(),
                key=lambda item: (
                    item[1].get("median_error_px")
                    if item[1].get("median_error_px") is not None
                    else float("inf")
                ),
            )
            comparison = "Independent target medians · " + " · ".join(
                f"{name} {_px(metrics.get('median_error_px'))} "
                f"({metrics.get('valid_targets', 0)} targets)"
                for name, metrics in ranked
            )
            base_note += (
                "\n"
                + comparison
                + ". The model was not refit on these test targets; reported latency excludes the extra candidate-comparison work."
            )
        self.report_note.setText(base_note)
        while self.point_table.count():
            item = self.point_table.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()
        headers = (
            "Target",
            "Region",
            "Horizontal",
            "Vertical",
            "Total",
            "Frame spread",
            "Valid frames",
        )
        for col, text in enumerate(headers):
            label = _label(text, "muted")
            label.setStyleSheet("font-weight: 700; font-size: 11px;")
            self.point_table.addWidget(label, 0, col)
        for row, point in enumerate(report.points, 1):
            vals = (
                point.target_id,
                point.region.title(),
                _px(point.horizontal_error_px),
                _px(point.vertical_error_px),
                _px(point.euclidean_error_px),
                _px(point.within_target_spread_px),
                f"{point.valid_samples}/{point.total_frames}",
            )
            for col, text in enumerate(vals):
                label = _label(text, "muted" if col in (1, 6) else None)
                self.point_table.addWidget(label, row, col)

    def clear_report(self) -> None:
        self.report_content.hide()
        self.empty_state.show()
        self.mae_card.set_value("—", "Euclidean screen error")
        self.median_card.set_value("—", "50th percentile")
        self.p95_card.set_value("—", "Upper-tail error")
        self.valid_card.set_value("—", "Usable test frames")
        self.chart.set_values({})
        for label in (
            self.report_date,
            self.report_model,
            self.report_latency,
            self.report_axes,
            self.report_angular,
            self.report_uncertainty,
            self.report_spread,
            self.report_note,
        ):
            label.setText("—")
        while self.point_table.count():
            item = self.point_table.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

    def set_theme(self, theme: str) -> None:
        self.theme = theme
        self.chart.theme = theme
        self.chart.update()
        for card in (self.mae_card, self.median_card, self.p95_card, self.valid_card):
            card.set_theme(theme)


def _px(value: float | None, suffix: str = " px") -> str:
    return f"{value:.0f}{suffix}" if value is not None else "—"
