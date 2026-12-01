"""Application settings and private local-data paths.

Only small JSON configuration/profile data is written to disk. Camera frames are
never persisted by this module or by the tracking pipeline.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

APP_NAME = "GazePilot"
APP_ID = "com.gazepilot.desktop"


def data_root() -> Path:
    """Return the platform-appropriate per-user application data directory."""
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    path = base / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def profiles_dir() -> Path:
    path = data_root() / "profiles"
    path.mkdir(parents=True, exist_ok=True)
    return path


def reports_dir() -> Path:
    path = data_root() / "reports"
    path.mkdir(parents=True, exist_ok=True)
    return path


def logs_dir() -> Path:
    path = data_root() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _number(value: Any, default: float, minimum: float, maximum: float) -> float:
    try:
        converted = float(value)
    except (TypeError, ValueError):
        return default
    if not (minimum <= converted <= maximum):
        return default
    return converted


def _integer(value: Any, default: int, minimum: int, maximum: int) -> int:
    try:
        converted = int(value)
    except (TypeError, ValueError):
        return default
    return converted if minimum <= converted <= maximum else default


@dataclass(slots=True)
class AppSettings:
    camera_index: int = 0
    camera_width: int = 1280
    camera_height: int = 720
    processing_fps: int = 24
    min_confidence: float = 0.36
    smoothing: float = 0.52
    gaze_size: int = 18
    gaze_color: str = "#55A6FF"
    show_trail: bool = True
    show_overlay: bool = True
    monitor_name: str = ""
    theme: str = "dark"
    start_with_windows: bool = False
    screen_diagonal_inches: float = 0.0
    eye_to_screen_cm: float = 0.0
    active_profile_id: str = ""

    @classmethod
    def from_mapping(cls, values: dict[str, Any] | None) -> AppSettings:
        values = values or {}
        defaults = cls()
        color = values.get("gaze_color", defaults.gaze_color)
        if not isinstance(color, str) or len(color) != 7 or not color.startswith("#"):
            color = defaults.gaze_color
        try:
            int(color[1:], 16)
        except ValueError:
            color = defaults.gaze_color
        if color.upper() == "#66E2C2":
            color = defaults.gaze_color
        theme = values.get("theme", defaults.theme)
        if theme not in {"dark", "light"}:
            theme = defaults.theme
        return cls(
            camera_index=_integer(values.get("camera_index"), 0, 0, 32),
            camera_width=_integer(values.get("camera_width"), 1280, 320, 3840),
            camera_height=_integer(values.get("camera_height"), 720, 240, 2160),
            processing_fps=_integer(values.get("processing_fps"), 24, 10, 60),
            min_confidence=_number(values.get("min_confidence"), 0.36, 0.20, 0.85),
            smoothing=_number(values.get("smoothing"), 0.52, 0.0, 1.0),
            gaze_size=_integer(values.get("gaze_size"), 18, 8, 40),
            gaze_color=color,
            show_trail=bool(values.get("show_trail", defaults.show_trail)),
            show_overlay=bool(values.get("show_overlay", defaults.show_overlay)),
            monitor_name=str(values.get("monitor_name", ""))[:256],
            theme=theme,
            start_with_windows=bool(values.get("start_with_windows", False)),
            screen_diagonal_inches=_number(values.get("screen_diagonal_inches"), 0.0, 0.0, 120.0),
            eye_to_screen_cm=_number(values.get("eye_to_screen_cm"), 0.0, 0.0, 250.0),
            active_profile_id=str(values.get("active_profile_id", ""))[:80],
        )


class SettingsStore:
    """Small atomic JSON settings store; malformed files fall back to defaults."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or data_root() / "settings.json"

    def load(self) -> AppSettings:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, TypeError):
            return AppSettings()
        if not isinstance(raw, dict):
            return AppSettings()
        return AppSettings.from_mapping(raw)

    def save(self, settings: AppSettings) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".json.tmp")
        temporary.write_text(
            json.dumps(asdict(settings), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        temporary.replace(self.path)


def apply_startup_setting(enabled: bool) -> tuple[bool, str]:
    """Enable/disable a per-user Windows startup entry, without admin privileges."""
    if sys.platform != "win32":
        if enabled:
            return False, "Automatic sign-in launch is supported on Windows only."
        return True, ""
    try:
        import winreg

        key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                executable = Path(sys.executable)
                if getattr(sys, "frozen", False):
                    command = f'"{executable}" --minimized'
                else:
                    entry = Path(sys.argv[0]).resolve()
                    command = f'"{executable}" "{entry}" --minimized'
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, command)
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
        return True, ""
    except OSError as exc:
        return False, f"Windows could not update the per-user startup entry: {exc}"
