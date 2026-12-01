"""Distraction-free calibration/validation flows and the click-through gaze layer."""

from __future__ import annotations

import math
import time
from collections import deque

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QComboBox, QPushButton, QWidget

from gaze_tracker.core.calibration import CalibrationPoint
from gaze_tracker.core.evaluation import ValidationObservation
from gaze_tracker.core.features import excessive_head_motion
from gaze_tracker.core.screen import ScreenMapping
from gaze_tracker.ui.styles import palette

CALIBRATION_TARGETS: tuple[tuple[float, float], ...] = (
    (0.06, 0.06),
    (0.50, 0.06),
    (0.94, 0.06),
    (0.06, 0.50),
    (0.50, 0.50),
    (0.94, 0.50),
    (0.06, 0.94),
    (0.50, 0.94),
    (0.94, 0.94),
    (0.25, 0.25),
    (0.75, 0.25),
    (0.25, 0.75),
    (0.75, 0.75),
)

# These locations are deliberately different from the 13 calibration points.
VALIDATION_TARGETS: tuple[tuple[float, float], ...] = (
    (0.16, 0.50),
    (0.84, 0.50),
    (0.50, 0.16),
    (0.50, 0.84),
    (0.34, 0.34),
    (0.66, 0.34),
    (0.34, 0.66),
    (0.66, 0.66),
)


class GazeOverlay(QWidget):
    """Transparent topmost overlay; it never moves or hijacks the OS pointer."""

    def __init__(
        self,
        mapping: ScreenMapping,
        *,
        color: str = "#55A6FF",
        size: int = 18,
        show_trail: bool = True,
        minimum_confidence: float = 0.36,
        theme: str = "dark",
        parent=None,
    ) -> None:
        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        try:
            flags |= Qt.WindowType.WindowTransparentForInput
        except AttributeError:  # pragma: no cover - Qt platform variation
            pass
        super().__init__(parent, flags)
        self.mapping = mapping
        self.color = QColor(color)
        self.dot_size = int(size)
        self.show_trail = bool(show_trail)
        self.minimum_confidence = float(minimum_confidence)
        self.theme = theme
        self.point: tuple[float, float] | None = None
        self.confidence = 0.0
        self.face_detected = False
        self.points: deque[tuple[float, float]] = deque(maxlen=24)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setGeometry(mapping.x, mapping.y, mapping.width, mapping.height)
        self.setWindowTitle("GazePilot gaze indicator")

    def update_settings(
        self, *, color: str, size: int, show_trail: bool, minimum_confidence: float
    ) -> None:
        self.color = QColor(color)
        self.dot_size = int(size)
        self.show_trail = bool(show_trail)
        self.minimum_confidence = float(minimum_confidence)
        self.update()

    def update_gaze(
        self,
        point: tuple[float, float] | None,
        confidence: float,
        face_detected: bool,
    ) -> None:
        self.point = point
        self.confidence = float(confidence)
        self.face_detected = bool(face_detected)
        reliable = point is not None and confidence >= self.minimum_confidence
        if reliable:
            x = float(np.clip(point[0], 0.0, 1.0)) * max(self.width() - 1, 0)
            y = float(np.clip(point[1], 0.0, 1.0)) * max(self.height() - 1, 0)
            self.points.append((x, y))
        else:
            # Do not leave a stale trail on screen when the current estimate is
            # invalid, occluded, or below the user's confidence threshold.
            self.points.clear()
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.show_trail and len(self.points) > 1:
            trail = list(self.points)
            for index in range(1, len(trail)):
                strength = int(24 + 108 * index / max(len(trail) - 1, 1))
                pen = QPen(
                    QColor(self.color.red(), self.color.green(), self.color.blue(), strength)
                )
                pen.setWidthF(max(1.2, self.dot_size * 0.12))
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                painter.setPen(pen)
                painter.drawLine(QPointF(*trail[index - 1]), QPointF(*trail[index]))
        if self.point is not None and self.confidence >= self.minimum_confidence:
            x = float(np.clip(self.point[0], 0.0, 1.0)) * max(self.width() - 1, 0)
            y = float(np.clip(self.point[1], 0.0, 1.0)) * max(self.height() - 1, 0)
            radius = self.dot_size / 2.0
            painter.setPen(
                QPen(QColor(self.color.red(), self.color.green(), self.color.blue(), 205), 2)
            )
            painter.setBrush(QColor(self.color.red(), self.color.green(), self.color.blue(), 28))
            painter.drawEllipse(QPointF(x, y), radius * 1.8, radius * 1.8)
            painter.setPen(QPen(QColor(8, 19, 21, 180), 1))
            painter.setBrush(self.color)
            painter.drawEllipse(QPointF(x, y), radius, radius)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(245, 255, 252, 190))
            painter.drawEllipse(
                QPointF(x - radius * 0.26, y - radius * 0.26),
                max(1.3, radius * 0.18),
                max(1.3, radius * 0.18),
            )
        else:
            colors = palette(self.theme)
            badge = QRectF(24, 24, 285, 38)
            border_color = QColor(colors["amber"])
            border_color.setAlpha(110)
            badge_color = QColor(colors["window"])
            badge_color.setAlpha(218)
            painter.setPen(QPen(border_color, 1))
            painter.setBrush(badge_color)
            painter.drawRoundedRect(badge, 13, 13)
            painter.setPen(QColor(colors["amber"]))
            painter.setFont(QFont("Segoe UI", 9, QFont.Weight.DemiBold))
            status = (
                "LOW CONFIDENCE · MARKER HIDDEN"
                if self.face_detected
                else "FACE NOT DETECTED · MARKER HIDDEN"
            )
            painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, status)
        painter.end()


class CalibrationWindow(QWidget):
    completed = Signal(object)
    cancelled = Signal()

    def __init__(
        self,
        mapping: ScreenMapping,
        theme: str = "dark",
        parent=None,
        *,
        confidence_threshold: float = 0.36,
    ) -> None:
        super().__init__(parent)
        self.mapping = mapping
        self.theme = theme
        self.confidence_threshold = float(confidence_threshold)
        self.index = -1
        self.is_complete = False
        self._started = False
        self._reviewing_single = False
        self._point_started = 0.0
        self._finished_at = 0.0
        self._samples: list[list[float]] = []
        self._confidences: list[float] = []
        self._records: dict[int, CalibrationPoint] = {}
        self._last_frame_id = -1
        self._last_packet = None
        self._last_motion_vector: np.ndarray | None = None
        self._reason = "Look directly at the dot. Keep your head relaxed."
        self._closed = False

        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.setStyleSheet("background: #091014; color: #F1F6F7;")
        # These controls are positioned over the fullscreen canvas, so they must
        # be actual children of this window rather than hidden top-level widgets.
        self.start_button = QPushButton("Begin calibration", self)
        self.start_button.setObjectName("primary")
        self.start_button.clicked.connect(self.begin)
        self.repeat_button = QPushButton("Repeat this point", self)
        self.repeat_button.clicked.connect(self.repeat_current)
        self.previous_button = QPushButton("← Previous", self)
        self.previous_button.clicked.connect(self.previous_point)
        self.cancel_button = QPushButton("Cancel", self)
        self.cancel_button.clicked.connect(self.cancel)
        self.continue_button = QPushButton("Fit calibration", self)
        self.continue_button.setObjectName("primary")
        self.continue_button.clicked.connect(self.finish)
        self.review_combo = QComboBox(self)
        self.review_combo.setStyleSheet(
            "QComboBox { background: #15232B; color: #EAF3F4; border: 1px solid #31434A; "
            "border-radius: 9px; padding: 9px 12px; }"
        )
        self.repeat_selected_button = QPushButton("Repeat selected point", self)
        self.repeat_selected_button.clicked.connect(self._repeat_selected)
        self.repeat_button.hide()
        self.previous_button.hide()
        self.continue_button.hide()
        self.review_combo.hide()
        self.repeat_selected_button.hide()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(16)
        self._layout_buttons()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.setGeometry(self.mapping.x, self.mapping.y, self.mapping.width, self.mapping.height)
        self._layout_buttons()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._layout_buttons()

    def _layout_buttons(self) -> None:
        w, h = max(self.width(), 640), max(self.height(), 480)
        self.cancel_button.setGeometry(w - 112, 25, 84, 36)
        self.start_button.setGeometry(w // 2 - 108, int(h * 0.69), 216, 48)
        self.continue_button.setGeometry(w // 2 - 108, int(h * 0.72), 216, 48)
        self.review_combo.setGeometry(w // 2 - 235, int(h * 0.62), 270, 40)
        self.repeat_selected_button.setGeometry(w // 2 + 45, int(h * 0.62), 190, 40)
        self.previous_button.setGeometry(28, h - 63, 120, 38)
        self.repeat_button.setGeometry(w - 185, h - 63, 157, 38)

    def begin(self) -> None:
        if self._started:
            return
        self._started = True
        self.setCursor(Qt.CursorShape.BlankCursor)
        self.start_button.hide()
        self.repeat_button.show()
        self.previous_button.show()
        self._start_point(0)

    def _start_point(self, index: int) -> None:
        self.index = index
        self._samples = []
        self._confidences = []
        self._last_frame_id = -1
        self._last_motion_vector = None
        self._point_started = time.monotonic()
        self._finished_at = 0.0
        self._reason = "Look at the dot and keep a relaxed, steady posture."
        self.is_complete = False
        self.continue_button.hide()
        self.review_combo.hide()
        self.repeat_selected_button.hide()
        self.repeat_button.show()
        self.previous_button.show()
        self.update()

    def repeat_current(self) -> None:
        if self._started and 0 <= self.index < len(CALIBRATION_TARGETS):
            self._start_point(self.index)

    def previous_point(self) -> None:
        if self._started and self.index > 0:
            self._start_point(self.index - 1)

    def _repeat_selected(self) -> None:
        selected = self.review_combo.currentData()
        if selected is None:
            return
        self._reviewing_single = True
        self._start_point(int(selected))

    def _show_review_controls(self) -> None:
        self.repeat_button.hide()
        self.previous_button.hide()
        self.continue_button.show()
        self.review_combo.clear()
        for index in range(len(CALIBRATION_TARGETS)):
            record = self._records.get(index)
            count = len(record.features) if record is not None else 0
            self.review_combo.addItem(f"P{index + 1:02d} · {count} stable frames", index)
        weakest = min(
            range(len(CALIBRATION_TARGETS)),
            key=lambda index: len(self._records[index].features) if index in self._records else 0,
        )
        self.review_combo.setCurrentIndex(self.review_combo.findData(weakest))
        self.review_combo.show()
        self.repeat_selected_button.show()

    def on_frame(self, packet) -> None:
        self._last_packet = packet
        if not self._started or self.is_complete or self.index < 0 or self._finished_at:
            return
        if packet.frame_id == self._last_frame_id:
            return
        self._last_frame_id = packet.frame_id
        elapsed_ms = (time.monotonic() - self._point_started) * 1000.0
        if elapsed_ms < 420:
            return
        if (
            packet.features is not None
            and packet.face_detected
            and not packet.blink
            and packet.confidence >= self.confidence_threshold
            # Eye visibility is an independent landmark-quality gate; the
            # overall confidence setting is passed through from user settings.
            and packet.eye_confidence >= 0.25
        ):
            features = np.asarray(packet.features, dtype=np.float64)
            moved = self._last_motion_vector is not None and excessive_head_motion(
                self._last_motion_vector, features
            )
            self._last_motion_vector = features.copy()
            if moved:
                self._reason = "Head moved quickly · hold steady while this point captures"
            else:
                self._samples.append(features.tolist())
                self._confidences.append(float(packet.confidence))
                self._reason = "Stable sample captured"
        else:
            self._last_motion_vector = None
            self._reason = packet.reason or "Hold steady and keep your eyes open"
        self.update()

    def _tick(self) -> None:
        if self._started and 0 <= self.index < len(CALIBRATION_TARGETS) and not self.is_complete:
            elapsed_ms = (time.monotonic() - self._point_started) * 1000.0
            if not self._finished_at and elapsed_ms >= 1600 and len(self._samples) >= 28:
                self._complete_point()
            elif not self._finished_at and elapsed_ms >= 4100:
                self._complete_point()
            elif self._finished_at and time.monotonic() - self._finished_at >= 0.52:
                self._advance()
        self.update()

    def _complete_point(self) -> None:
        target_x, target_y = CALIBRATION_TARGETS[self.index]
        point = CalibrationPoint(
            point_id=f"P{self.index + 1:02d}",
            target_x=target_x,
            target_y=target_y,
            features=list(self._samples),
            confidences=list(self._confidences),
        )
        self._records[self.index] = point
        self._finished_at = time.monotonic()
        if len(self._samples) >= 8:
            self._reason = f"Point saved · {len(self._samples)} stable frames"
        else:
            self._reason = (
                f"Low sample count · {len(self._samples)} frames; you can repeat this point"
            )
        self.update()

    def _advance(self) -> None:
        if self._reviewing_single:
            self._reviewing_single = False
            self.is_complete = True
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self._reason = "Point updated. Review another point or fit the calibration model."
            self._show_review_controls()
            self.update()
            return
        if self.index + 1 < len(CALIBRATION_TARGETS):
            self._start_point(self.index + 1)
        else:
            self.is_complete = True
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self._reason = "Review the collected points, then continue to model selection."
            self._show_review_controls()
            self.update()

    def collected_points(self) -> list[CalibrationPoint]:
        return [self._records[index] for index in sorted(self._records)]

    def finish(self) -> None:
        if not self._closed:
            self._closed = True
            self.timer.stop()
            self.completed.emit(self.collected_points())
            self.close()

    def cancel(self) -> None:
        if not self._closed:
            self._closed = True
            self.timer.stop()
            self.cancelled.emit()
            self.close()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.cancel()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        background = QLinearGradient(0, 0, self.width(), self.height())
        background.setColorAt(0, QColor("#0A1116"))
        background.setColorAt(0.56, QColor("#0C141A"))
        background.setColorAt(1, QColor("#0E1D2C"))
        painter.fillRect(self.rect(), background)
        painter.setPen(QColor("#55A6FF"))
        painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        painter.drawText(30, 42, "GAZEPILOT   /   GUIDED CALIBRATION")
        painter.setPen(QColor("#7E909A"))
        painter.setFont(QFont("Segoe UI", 9))
        painter.drawText(self.width() - 210, 42, "ESC  ·  CANCEL SESSION")

        progress = (self.index + 1) / len(CALIBRATION_TARGETS) if self.index >= 0 else 0.0
        track = QRectF(30, 63, self.width() - 60, 3)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#22323A"))
        painter.drawRoundedRect(track, 1.5, 1.5)
        painter.setBrush(QColor("#55A6FF"))
        painter.drawRoundedRect(
            QRectF(track.left(), track.top(), track.width() * progress, track.height()), 1.5, 1.5
        )

        if not self._started:
            self._draw_intro(painter)
        elif self.is_complete:
            self._draw_complete(painter)
        else:
            self._draw_target(painter)
        painter.end()

    def _draw_intro(self, painter: QPainter) -> None:
        center_x, center_y = self.width() / 2, self.height() * 0.43
        painter.setPen(QColor("#55A6FF"))
        painter.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        painter.drawText(
            QRectF(0, center_y - 144, self.width(), 22),
            Qt.AlignmentFlag.AlignCenter,
            "13 POINTS  ·  ABOUT 30 SECONDS",
        )
        painter.setPen(QColor("#F1F6F7"))
        painter.setFont(QFont("Segoe UI", 28, QFont.Weight.DemiBold))
        painter.drawText(
            QRectF(0, center_y - 108, self.width(), 48),
            Qt.AlignmentFlag.AlignCenter,
            "Give your screen a moment of focus.",
        )
        painter.setPen(QColor("#94A4AF"))
        painter.setFont(QFont("Segoe UI", 12))
        painter.drawText(
            QRectF(self.width() * 0.2, center_y - 55, self.width() * 0.6, 58),
            Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
            "Sit comfortably, keep your usual glasses on, and follow each dot with your eyes. Keep your head relaxed; the webcam stays on this device.",
        )
        self._draw_target_at(painter, QPointF(center_x, center_y + 48), 0.55)
        painter.setPen(QColor("#71838D"))
        painter.setFont(QFont("Segoe UI", 10))
        painter.drawText(
            QRectF(0, center_y + 112, self.width(), 26),
            Qt.AlignmentFlag.AlignCenter,
            "Blink naturally between targets · avoid leaning toward the screen",
        )

    def _draw_complete(self, painter: QPainter) -> None:
        center_y = self.height() * 0.43
        painter.setPen(QColor("#55A6FF"))
        painter.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        painter.drawText(
            QRectF(0, center_y - 106, self.width(), 22),
            Qt.AlignmentFlag.AlignCenter,
            "CALIBRATION SAMPLES CAPTURED",
        )
        painter.setPen(QColor("#F1F6F7"))
        painter.setFont(QFont("Segoe UI", 27, QFont.Weight.DemiBold))
        painter.drawText(
            QRectF(0, center_y - 69, self.width(), 46),
            Qt.AlignmentFlag.AlignCenter,
            "Your personal mapping is ready to be fitted.",
        )
        counts = [len(point.features) for point in self.collected_points()]
        good = sum(count >= 8 for count in counts)
        painter.setPen(QColor("#94A4AF"))
        painter.setFont(QFont("Segoe UI", 12))
        painter.drawText(
            QRectF(0, center_y - 13, self.width(), 30),
            Qt.AlignmentFlag.AlignCenter,
            f"{good} of 13 points have at least 8 stable frames · review and repeat any point before continuing",
        )
        painter.setPen(QColor("#55A6FF"))
        painter.setFont(QFont("Segoe UI", 11, QFont.Weight.DemiBold))
        painter.drawText(
            QRectF(0, center_y + 38, self.width(), 26),
            Qt.AlignmentFlag.AlignCenter,
            "Calibration cross-validation is a fit diagnostic, not an accuracy guarantee.",
        )

    def _draw_target(self, painter: QPainter) -> None:
        target_x, target_y = CALIBRATION_TARGETS[self.index]
        center = QPointF(target_x * self.width(), target_y * self.height())
        elapsed = max(0.0, time.monotonic() - self._point_started)
        pulse = 0.5 + 0.5 * math.sin(elapsed * 4.0)
        self._draw_target_at(painter, center, pulse)

        painter.setPen(QColor("#55A6FF"))
        painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        painter.drawText(
            QRectF(0, 91, self.width(), 18),
            Qt.AlignmentFlag.AlignCenter,
            f"POINT {self.index + 1:02d}  /  {len(CALIBRATION_TARGETS)}",
        )
        collected = min(len(self._samples), 28)
        painter.setPen(QColor("#F1F6F7"))
        painter.setFont(QFont("Segoe UI", 11, QFont.Weight.DemiBold))
        status_text = "Collecting a steady sample" if not self._finished_at else "Point saved"
        painter.drawText(
            QRectF(0, self.height() - 120, self.width(), 22),
            Qt.AlignmentFlag.AlignCenter,
            f"{status_text}  ·  {collected:02d} / 28 usable frames",
        )
        painter.setPen(QColor("#94A4AF"))
        painter.setFont(QFont("Segoe UI", 10))
        painter.drawText(
            QRectF(self.width() * 0.18, self.height() - 94, self.width() * 0.64, 24),
            Qt.AlignmentFlag.AlignCenter,
            self._reason,
        )
        if self._finished_at and len(self._samples) < 8:
            painter.setPen(QColor("#F4C47E"))
            painter.drawText(
                QRectF(0, self.height() - 69, self.width(), 20),
                Qt.AlignmentFlag.AlignCenter,
                "Consider repeating this point with your face centered and eyes unobstructed.",
            )

    @staticmethod
    def _draw_target_at(painter: QPainter, center: QPointF, pulse: float) -> None:
        radius = 17 + 2.5 * pulse
        painter.setPen(QPen(QColor(85, 166, 255, int(38 + 42 * pulse)), 2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(center, radius + 14 + 4 * pulse, radius + 14 + 4 * pulse)
        painter.setPen(QPen(QColor("#55A6FF"), 2))
        painter.drawEllipse(center, radius, radius)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#55A6FF"))
        painter.drawEllipse(center, 4.6, 4.6)


class ValidationWindow(QWidget):
    completed = Signal(object)
    cancelled = Signal()

    def __init__(
        self,
        mapping: ScreenMapping,
        *,
        confidence_threshold: float,
        theme: str = "dark",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.mapping = mapping
        self.confidence_threshold = float(confidence_threshold)
        self.theme = theme
        self.index = -1
        self.started = False
        self.done = False
        self._closed = False
        self._point_started = 0.0
        self._last_frame_id = -1
        self._observations: list[ValidationObservation] = []
        self._current: ValidationObservation | None = None
        self._accepted_in_current = 0
        self._reason = "This check uses new target locations, not calibration samples."
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.setStyleSheet("background: #091014; color: #F1F6F7;")
        self.start_button = QPushButton("Start accuracy check", self)
        self.start_button.setObjectName("primary")
        self.start_button.clicked.connect(self.begin)
        self.finish_button = QPushButton("View measured results", self)
        self.finish_button.setObjectName("primary")
        self.finish_button.clicked.connect(self.finish)
        self.cancel_button = QPushButton("Cancel", self)
        self.cancel_button.clicked.connect(self.cancel)
        self.finish_button.hide()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(16)
        self._layout_buttons()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.setGeometry(self.mapping.x, self.mapping.y, self.mapping.width, self.mapping.height)
        self._layout_buttons()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._layout_buttons()

    def _layout_buttons(self) -> None:
        w, h = max(self.width(), 640), max(self.height(), 480)
        self.cancel_button.setGeometry(w - 112, 25, 84, 36)
        self.start_button.setGeometry(w // 2 - 115, int(h * 0.69), 230, 48)
        self.finish_button.setGeometry(w // 2 - 115, int(h * 0.69), 230, 48)

    def begin(self) -> None:
        if not self.started:
            self.started = True
            self.setCursor(Qt.CursorShape.BlankCursor)
            self.start_button.hide()
            self._start_target(0)

    def _start_target(self, index: int) -> None:
        self.index = index
        target_x, target_y = VALIDATION_TARGETS[index]
        self._current = ValidationObservation(f"T{index + 1:02d}", target_x, target_y)
        self._accepted_in_current = 0
        self._last_frame_id = -1
        self._point_started = time.monotonic()
        self._reason = "Look at the target; the first moments are for settling."
        self.update()

    def on_frame(self, packet) -> None:
        if not self.started or self.done or self._current is None:
            return
        if packet.frame_id == self._last_frame_id:
            return
        self._last_frame_id = packet.frame_id
        elapsed = time.monotonic() - self._point_started
        if elapsed < 0.42:
            return
        frame_usable = (
            packet.features is not None
            and packet.face_detected
            and not packet.blink
            and packet.confidence >= self.confidence_threshold
        )
        valid = frame_usable and packet.gaze is not None
        candidate_gazes = packet.metadata.get("candidate_gazes", {})
        self._current.add_frame(
            packet.gaze,
            packet.latency_ms,
            valid,
            candidate_gazes if frame_usable and isinstance(candidate_gazes, dict) else None,
        )
        if valid:
            self._accepted_in_current += 1
            self._reason = "Stable estimate recorded"
        else:
            self._reason = packet.reason or "Estimate below confidence threshold"
        self.update()

    def _tick(self) -> None:
        if self.started and not self.done and self.index >= 0:
            if time.monotonic() - self._point_started >= 1.9:
                if self._current is not None:
                    self._observations.append(self._current)
                if self.index + 1 < len(VALIDATION_TARGETS):
                    self._start_target(self.index + 1)
                else:
                    self.done = True
                    self.setCursor(Qt.CursorShape.ArrowCursor)
                    self.finish_button.show()
                    self._reason = "All independent test targets are complete."
        self.update()

    def finish(self) -> None:
        if not self._closed:
            self._closed = True
            self.timer.stop()
            self.completed.emit(self._observations)
            self.close()

    def cancel(self) -> None:
        if not self._closed:
            self._closed = True
            self.timer.stop()
            self.cancelled.emit()
            self.close()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.cancel()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        gradient = QLinearGradient(0, 0, self.width(), self.height())
        gradient.setColorAt(0, QColor("#0A1116"))
        gradient.setColorAt(0.58, QColor("#0C141A"))
        gradient.setColorAt(1, QColor("#0E1D2C"))
        painter.fillRect(self.rect(), gradient)
        painter.setPen(QColor("#8FB7FF"))
        painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        painter.drawText(30, 42, "GAZEPILOT   /   INDEPENDENT ACCURACY CHECK")
        painter.setPen(QColor("#7E909A"))
        painter.setFont(QFont("Segoe UI", 9))
        painter.drawText(self.width() - 210, 42, "ESC  ·  CANCEL SESSION")
        progress = (self.index + 1) / len(VALIDATION_TARGETS) if self.index >= 0 else 0.0
        bar = QRectF(30, 63, self.width() - 60, 3)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#22323A"))
        painter.drawRoundedRect(bar, 1.5, 1.5)
        painter.setBrush(QColor("#8FB7FF"))
        painter.drawRoundedRect(
            QRectF(bar.left(), bar.top(), bar.width() * progress, bar.height()), 1.5, 1.5
        )
        if not self.started:
            self._draw_intro(painter)
        elif self.done:
            self._draw_complete(painter)
        else:
            self._draw_active(painter)
        painter.end()

    def _draw_intro(self, painter: QPainter) -> None:
        center_y = self.height() * 0.43
        painter.setPen(QColor("#8FB7FF"))
        painter.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        painter.drawText(
            QRectF(0, center_y - 132, self.width(), 22),
            Qt.AlignmentFlag.AlignCenter,
            "8 NEW LOCATIONS  ·  INDEPENDENT OF CALIBRATION",
        )
        painter.setPen(QColor("#F1F6F7"))
        painter.setFont(QFont("Segoe UI", 28, QFont.Weight.DemiBold))
        painter.drawText(
            QRectF(0, center_y - 92, self.width(), 48),
            Qt.AlignmentFlag.AlignCenter,
            "Now measure the mapping, not the fit.",
        )
        painter.setPen(QColor("#94A4AF"))
        painter.setFont(QFont("Segoe UI", 12))
        painter.drawText(
            QRectF(self.width() * 0.2, center_y - 37, self.width() * 0.6, 54),
            Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
            "Look at each target as it appears. GazePilot compares stable estimates with the known location and reports errors without claiming a universal accuracy score.",
        )
        self._draw_dot(painter, QPointF(self.width() / 2, center_y + 50), 0.56)

    def _draw_complete(self, painter: QPainter) -> None:
        center_y = self.height() * 0.43
        painter.setPen(QColor("#8FB7FF"))
        painter.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        painter.drawText(
            QRectF(0, center_y - 90, self.width(), 22),
            Qt.AlignmentFlag.AlignCenter,
            "VALIDATION SAMPLES CAPTURED",
        )
        painter.setPen(QColor("#F1F6F7"))
        painter.setFont(QFont("Segoe UI", 27, QFont.Weight.DemiBold))
        painter.drawText(
            QRectF(0, center_y - 52, self.width(), 44),
            Qt.AlignmentFlag.AlignCenter,
            "Your measured results are ready.",
        )
        valid = sum(len(item.predicted_points) > 0 for item in self._observations)
        painter.setPen(QColor("#94A4AF"))
        painter.setFont(QFont("Segoe UI", 12))
        painter.drawText(
            QRectF(0, center_y + 3, self.width(), 28),
            Qt.AlignmentFlag.AlignCenter,
            f"{valid} of {len(VALIDATION_TARGETS)} targets had at least one reliable estimate",
        )
        painter.setPen(QColor("#71838D"))
        painter.setFont(QFont("Segoe UI", 10))
        painter.drawText(
            QRectF(0, center_y + 44, self.width(), 24),
            Qt.AlignmentFlag.AlignCenter,
            "The report includes invalid-frame rate and regional error where samples are available.",
        )

    def _draw_active(self, painter: QPainter) -> None:
        x, y = VALIDATION_TARGETS[self.index]
        center = QPointF(x * self.width(), y * self.height())
        pulse = 0.5 + 0.5 * math.sin((time.monotonic() - self._point_started) * 3.7)
        self._draw_dot(painter, center, pulse)
        painter.setPen(QColor("#8FB7FF"))
        painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        painter.drawText(
            QRectF(0, 91, self.width(), 18),
            Qt.AlignmentFlag.AlignCenter,
            f"TEST TARGET {self.index + 1:02d}  /  {len(VALIDATION_TARGETS)}",
        )
        painter.setPen(QColor("#F1F6F7"))
        painter.setFont(QFont("Segoe UI", 11, QFont.Weight.DemiBold))
        painter.drawText(
            QRectF(0, self.height() - 110, self.width(), 23),
            Qt.AlignmentFlag.AlignCenter,
            f"Reliable frames · {self._accepted_in_current:02d}",
        )
        painter.setPen(QColor("#94A4AF"))
        painter.setFont(QFont("Segoe UI", 10))
        painter.drawText(
            QRectF(self.width() * 0.18, self.height() - 82, self.width() * 0.64, 23),
            Qt.AlignmentFlag.AlignCenter,
            self._reason,
        )

    @staticmethod
    def _draw_dot(painter: QPainter, center: QPointF, pulse: float) -> None:
        radius = 17 + 2.5 * pulse
        painter.setPen(QPen(QColor(143, 183, 255, int(38 + 42 * pulse)), 2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(center, radius + 15 + 4 * pulse, radius + 15 + 4 * pulse)
        painter.setPen(QPen(QColor("#8FB7FF"), 2))
        painter.drawEllipse(center, radius, radius)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#8FB7FF"))
        painter.drawEllipse(center, 4.6, 4.6)
