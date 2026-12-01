"""Small, consistent dark/light design system for the desktop UI."""

from __future__ import annotations

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

PALETTES = {
    "dark": {
        "window": "#0B1015",
        "sidebar": "#0D1319",
        "surface": "#121A22",
        "surface2": "#18232D",
        "surface3": "#202D38",
        "border": "#253440",
        "text": "#F1F6F7",
        "muted": "#94A4AF",
        "subtle": "#687983",
        "accent": "#55A6FF",
        "accent_hover": "#7CBCFF",
        "accent_text": "#071A2B",
        "accent_dark": "#102844",
        "blue": "#8FB7FF",
        "amber": "#F4C47E",
        "red": "#F58D95",
        "chart": "#2D3B46",
    },
    "light": {
        "window": "#F2F5F6",
        "sidebar": "#F8FAFA",
        "surface": "#FFFFFF",
        "surface2": "#F3F7F7",
        "surface3": "#E7EEEE",
        "border": "#DCE5E7",
        "text": "#122029",
        "muted": "#657680",
        "subtle": "#8B9AA2",
        "accent": "#2376D2",
        "accent_hover": "#3989E3",
        "accent_text": "#FFFFFF",
        "accent_dark": "#E1EEFF",
        "blue": "#467AD1",
        "amber": "#B36D10",
        "red": "#C8505A",
        "chart": "#D7E2E5",
    },
}


def palette(theme: str) -> dict[str, str]:
    return PALETTES.get(theme, PALETTES["dark"])


def apply_theme(app: QApplication, theme: str) -> None:
    colors = palette(theme)
    app.setFont(QFont("Segoe UI", 10))
    app.setStyleSheet(
        f"""
        * {{
            font-family: "Segoe UI", "Inter", sans-serif;
            color: {colors["text"]};
        }}
        QMainWindow, QWidget#appRoot {{ background: {colors["window"]}; }}
        QWidget {{ background: transparent; font-size: 13px; }}
        QLabel {{ background: transparent; }}
        QLabel#pageTitle {{ font-size: 27px; font-weight: 650; letter-spacing: -0.4px; }}
        QLabel#sectionTitle {{ font-size: 16px; font-weight: 650; }}
        QLabel#eyebrow {{ color: {colors["accent"]}; font-size: 10px; font-weight: 700; letter-spacing: 1.4px; }}
        QLabel#muted {{ color: {colors["muted"]}; }}
        QLabel#subtle {{ color: {colors["subtle"]}; }}
        QFrame#sidebar {{ background: {colors["sidebar"]}; border-right: 1px solid {colors["border"]}; }}
        QFrame#surface {{ background: {colors["surface"]}; border: 1px solid {colors["border"]}; border-radius: 18px; }}
        QFrame#surfaceSoft {{ background: {colors["surface2"]}; border: 1px solid {colors["border"]}; border-radius: 16px; }}
        QFrame#divider {{ background: {colors["border"]}; border: 0; max-height: 1px; }}
        QPushButton {{
            background: {colors["surface2"]}; border: 1px solid {colors["border"]};
            border-radius: 10px; padding: 10px 14px; font-weight: 600;
        }}
        QPushButton:hover {{ background: {colors["surface3"]}; border-color: {colors["muted"]}; }}
        QPushButton:pressed {{ background: {colors["surface"]}; }}
        QPushButton:disabled {{ color: {colors["subtle"]}; background: {colors["surface2"]}; border-color: {colors["border"]}; }}
        QPushButton#primary {{ background: {colors["accent"]}; color: {colors["accent_text"]}; border: 0; padding: 12px 18px; }}
        QPushButton#primary:hover {{ background: {colors["accent_hover"]}; color: {colors["accent_text"]}; }}
        QPushButton#secondary {{ background: {colors["surface2"]}; }}
        QPushButton#ghost {{ background: transparent; border: 0; color: {colors["muted"]}; text-align: left; }}
        QPushButton#ghost:hover {{ color: {colors["text"]}; background: {colors["surface2"]}; }}
        QPushButton#navButton {{
            background: transparent; border: 0; border-radius: 10px; color: {colors["muted"]};
            text-align: left; padding: 11px 13px; font-weight: 550;
        }}
        QPushButton#navButton:hover {{ background: {colors["surface2"]}; color: {colors["text"]}; }}
        QPushButton#navButton[active="true"] {{ background: {colors["accent_dark"]}; color: {colors["accent"]}; font-weight: 700; }}
        QPushButton#small {{ padding: 7px 10px; border-radius: 8px; }}
        QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
            background: {colors["surface2"]}; border: 1px solid {colors["border"]};
            border-radius: 9px; padding: 9px 11px; selection-background-color: {colors["accent"]};
        }}
        QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{ border: 1px solid {colors["accent"]}; }}
        QComboBox::drop-down {{ border: 0; width: 26px; }}
        QComboBox QAbstractItemView {{ background: {colors["surface"]}; border: 1px solid {colors["border"]}; selection-background-color: {colors["surface3"]}; padding: 5px; }}
        QCheckBox {{ spacing: 9px; }}
        QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 5px; border: 1px solid {colors["border"]}; background: {colors["surface2"]}; }}
        QCheckBox::indicator:checked {{ background: {colors["accent"]}; border-color: {colors["accent"]}; }}
        QSlider::groove:horizontal {{ height: 5px; background: {colors["surface3"]}; border-radius: 3px; }}
        QSlider::sub-page:horizontal {{ background: {colors["accent"]}; border-radius: 3px; }}
        QSlider::handle:horizontal {{ width: 16px; margin: -6px 0; border-radius: 8px; background: {colors["text"]}; border: 2px solid {colors["accent"]}; }}
        QProgressBar {{ border: 0; border-radius: 4px; background: {colors["surface3"]}; text-align: center; height: 8px; color: transparent; }}
        QProgressBar::chunk {{ background: {colors["accent"]}; border-radius: 4px; }}
        QScrollArea {{ border: 0; background: transparent; }}
        QScrollBar:vertical {{ background: transparent; width: 9px; margin: 2px; }}
        QScrollBar::handle:vertical {{ background: {colors["surface3"]}; min-height: 24px; border-radius: 4px; }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
        QToolTip {{ background: {colors["surface"]}; color: {colors["text"]}; border: 1px solid {colors["border"]}; padding: 5px; }}
        """
    )
