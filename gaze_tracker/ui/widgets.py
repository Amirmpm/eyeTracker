"""Reusable design-system widgets and small custom-painted visualizations."""

from __future__ import annotations

from collections import deque

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from gaze_tracker.ui.styles import palette


class BrandMark(QWidget):
    def __init__(self, size: int = 38, theme: str = "dark", parent=None) -> None:
        super().__init__(parent)
        self.theme = theme
        self.setFixedSize(size, size)

    def set_theme(self, theme: str) -> None:
        self.theme = theme
        self.update()

    def paintEvent(self, _event) -> None:
        p = palette(self.theme)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(p["surface2"]))
        painter.drawRoundedRect(rect, rect.width() * 0.31, rect.width() * 0.31)
        eye = QRectF(
            rect.left() + rect.width() * 0.17,
            rect.top() + rect.height() * 0.28,
            rect.width() * 0.66,
            rect.height() * 0.44,
        )
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(
            QPen(
                QColor(p["text"]),
                max(1.4, rect.width() * 0.055),
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
            )
        )
        painter.drawArc(eye, 30 * 16, 120 * 16)
        painter.drawArc(eye, 210 * 16, 120 * 16)
        center = rect.center()
        radius = rect.width() * 0.15
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(p["accent"]))
        painter.drawEllipse(center, radius, radius)
        painter.setBrush(QColor(p["window"]))
        painter.drawEllipse(center, radius * 0.42, radius * 0.42)
        painter.end()


class StatusPill(QFrame):
    def __init__(
        self, label: str = "—", tone: str = "muted", theme: str = "dark", parent=None
    ) -> None:
        super().__init__(parent)
        self.theme = theme
        self._tone = tone
        self.setObjectName("statusPill")
        self.dot = QLabel("●")
        self.text = QLabel(label)
        self.dot.setFixedWidth(12)
        self.text.setObjectName("pillText")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 5, 11, 5)
        layout.setSpacing(5)
        layout.addWidget(self.dot)
        layout.addWidget(self.text)
        self.set_tone(tone)

    def set_text(self, label: str) -> None:
        self.text.setText(label)

    def set_tone(self, tone: str) -> None:
        self._tone = tone
        colors = palette(self.theme)
        color = colors.get(tone, colors["muted"])
        self.dot.setStyleSheet(f"color: {color}; font-size: 9px;")
        self.setStyleSheet(
            f"QFrame#statusPill {{ background: {colors['surface2']}; border: 1px solid {colors['border']}; border-radius: 12px; }}"
            f"QLabel#pillText {{ color: {colors['muted'] if tone == 'muted' else color}; font-size: 11px; font-weight: 600; }}"
        )

    def set_theme(self, theme: str) -> None:
        self.theme = theme
        self.set_tone(self._tone)


class MetricCard(QFrame):
    def __init__(
        self,
        title: str,
        value: str = "—",
        detail: str = "",
        icon: str = "•",
        theme: str = "dark",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("surface")
        self.theme = theme
        self.title_label = QLabel(title)
        self.title_label.setObjectName("muted")
        self.value_label = QLabel(value)
        self.value_label.setStyleSheet("font-size: 25px; font-weight: 700; letter-spacing: -0.4px;")
        self.detail_label = QLabel(detail)
        self.detail_label.setObjectName("subtle")
        self.detail_label.setWordWrap(True)
        self.icon_label = QLabel(icon)
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        colors = palette(theme)
        self.icon_label.setFixedSize(31, 31)
        self.icon_label.setStyleSheet(
            f"background: {colors['surface2']}; color: {colors['accent']}; border-radius: 10px; font-weight: 700; font-size: 15px;"
        )
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 8)
        top.addWidget(self.title_label)
        top.addStretch(1)
        top.addWidget(self.icon_label)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 17)
        layout.setSpacing(2)
        layout.addLayout(top)
        layout.addWidget(self.value_label)
        layout.addWidget(self.detail_label)

    def set_value(self, value: str, detail: str | None = None) -> None:
        self.value_label.setText(value)
        if detail is not None:
            self.detail_label.setText(detail)

    def set_theme(self, theme: str) -> None:
        colors = palette(theme)
        self.icon_label.setStyleSheet(
            f"background: {colors['surface2']}; color: {colors['accent']}; border-radius: 10px; font-weight: 700; font-size: 15px;"
        )


class PageHeader(QWidget):
    def __init__(self, eyebrow: str, title: str, subtitle: str = "", parent=None) -> None:
        super().__init__(parent)
        self.eyebrow_label = QLabel(eyebrow.upper())
        self.eyebrow_label.setObjectName("eyebrow")
        self.title_label = QLabel(title)
        self.title_label.setObjectName("pageTitle")
        self.subtitle_label = QLabel(subtitle)
        self.subtitle_label.setObjectName("muted")
        self.subtitle_label.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(7)
        layout.addWidget(self.eyebrow_label)
        layout.addWidget(self.title_label)
        if subtitle:
            layout.addWidget(self.subtitle_label)


class MonitorPreview(QWidget):
    """Stylized monitor view that never implies accuracy without samples."""

    def __init__(self, theme: str = "dark", parent=None) -> None:
        super().__init__(parent)
        self.theme = theme
        self.point: tuple[float, float] | None = None
        self.confidence = 0.0
        self.trail: deque[tuple[float, float]] = deque(maxlen=24)
        self.setMinimumHeight(205)
        self.setMinimumWidth(250)

    def set_gaze(self, point: tuple[float, float] | None, confidence: float) -> None:
        self.point = point
        self.confidence = float(confidence)
        if point is not None and confidence >= 0.35:
            self.trail.append(point)
        self.update()

    def set_theme(self, theme: str) -> None:
        self.theme = theme
        self.update()

    def paintEvent(self, _event) -> None:
        colors = palette(self.theme)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        outer = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.setPen(QPen(QColor(colors["border"]), 1))
        painter.setBrush(QColor(colors["surface2"]))
        painter.drawRoundedRect(outer, 16, 16)
        available = outer.adjusted(20, 18, -20, -32)
        screen_ratio = 16 / 10
        if available.width() / max(available.height(), 1) > screen_ratio:
            height = available.height()
            width = height * screen_ratio
        else:
            width = available.width()
            height = width / screen_ratio
        rect = QRectF(
            available.center().x() - width / 2, available.center().y() - height / 2, width, height
        )
        painter.setPen(QPen(QColor(colors["border"]), 1))
        painter.setBrush(QColor(colors["window"]))
        painter.drawRoundedRect(rect, 9, 9)
        painter.save()
        clip = QPainterPath()
        clip.addRoundedRect(rect.adjusted(1, 1, -1, -1), 8, 8)
        painter.setClipPath(clip)
        painter.setPen(QPen(QColor(colors["border"]), 1, Qt.PenStyle.DotLine))
        for fraction in (0.25, 0.5, 0.75):
            x = rect.left() + rect.width() * fraction
            y = rect.top() + rect.height() * fraction
            painter.drawLine(QPointF(x, rect.top()), QPointF(x, rect.bottom()))
            painter.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
        if self.point is not None and self.confidence >= 0.35:
            for index, item in enumerate(self.trail):
                alpha = int(22 + 90 * (index + 1) / max(len(self.trail), 1))
                x = rect.left() + item[0] * rect.width()
                y = rect.top() + item[1] * rect.height()
                painter.setPen(Qt.PenStyle.NoPen)
                trail_color = QColor(colors["accent"])
                trail_color.setAlpha(alpha)
                painter.setBrush(trail_color)
                painter.drawEllipse(QPointF(x, y), 3.2, 3.2)
            x = rect.left() + self.point[0] * rect.width()
            y = rect.top() + self.point[1] * rect.height()
            outline_color = QColor(colors["accent"])
            outline_color.setAlpha(130)
            painter.setPen(QPen(outline_color, 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(x, y), 12, 12)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(colors["accent"]))
            painter.drawEllipse(QPointF(x, y), 5, 5)
        else:
            painter.setPen(QColor(colors["muted"]))
            painter.setFont(QFont("Segoe UI", 10, QFont.Weight.DemiBold))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "Awaiting calibrated gaze")
        painter.restore()
        painter.setPen(QColor(colors["muted"]))
        painter.setFont(QFont("Segoe UI", 9))
        painter.drawText(
            QRectF(0, outer.bottom() - 28, self.width(), 22),
            Qt.AlignmentFlag.AlignCenter,
            "Selected monitor · normalized display coordinates",
        )
        painter.end()


class ErrorRegionChart(QWidget):
    """Compact region-by-region validation error chart."""

    def __init__(self, theme: str = "dark", parent=None) -> None:
        super().__init__(parent)
        self.theme = theme
        self.values: dict[str, float | None] = {}
        self.setMinimumHeight(205)

    def set_values(self, values: dict[str, dict[str, float | int | None]]) -> None:
        self.values = {
            key: value.get("mean_error_px")  # type: ignore[dict-item]
            for key, value in values.items()
        }
        self.update()

    def paintEvent(self, _event) -> None:
        colors = palette(self.theme)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        names = [
            ("center", "Center"),
            ("interior", "Interior"),
            ("edge", "Edges"),
            ("corner", "Corners"),
        ]
        padding_left, padding_right = 78, 38
        row_height = max(37, (self.height() - 24) / len(names))
        valid_values = [float(value) for value in self.values.values() if value is not None]
        maximum = max(valid_values, default=1.0)
        maximum = max(maximum, 1.0)
        for index, (key, label) in enumerate(names):
            y = 13 + index * row_height
            painter.setPen(QColor(colors["muted"]))
            painter.setFont(QFont("Segoe UI", 9, QFont.Weight.DemiBold))
            painter.drawText(
                QRectF(0, y, padding_left - 12, 22),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                label,
            )
            bar = QRectF(padding_left, y + 4, self.width() - padding_left - padding_right, 13)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(colors["chart"]))
            painter.drawRoundedRect(bar, 6, 6)
            value = self.values.get(key)
            if value is not None:
                fill_width = bar.width() * min(float(value) / maximum, 1.0)
                painter.setBrush(
                    QColor(colors["accent"] if key in {"center", "interior"} else colors["blue"])
                )
                painter.drawRoundedRect(
                    QRectF(bar.left(), bar.top(), max(fill_width, 5), bar.height()), 6, 6
                )
                painter.setPen(QColor(colors["text"]))
                painter.setFont(QFont("Segoe UI", 9, QFont.Weight.DemiBold))
                painter.drawText(
                    QRectF(bar.right() + 8, y, padding_right, 22),
                    Qt.AlignmentFlag.AlignVCenter,
                    f"{float(value):.0f}px",
                )
            else:
                painter.setPen(QColor(colors["subtle"]))
                painter.setFont(QFont("Segoe UI", 9))
                painter.drawText(
                    QRectF(bar.right() + 8, y, padding_right, 22),
                    Qt.AlignmentFlag.AlignVCenter,
                    "—",
                )
        painter.end()
