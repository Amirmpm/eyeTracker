from __future__ import annotations

import numpy as np

from gaze_tracker.app import EXPECTED_MODEL_SHA256, _healthcheck_line
from gaze_tracker.config import AppSettings, SettingsStore
from gaze_tracker.core.features import excessive_head_motion, extract_gaze_features
from scripts.download_model import EXPECTED_SHA256


def _landmarks() -> np.ndarray:
    points = np.full((478, 3), 0.5, dtype=np.float64)
    points[:, 2] = 0.0
    # Face contour and the six head-pose anchors.
    points[10] = (0.50, 0.19, 0.0)
    points[152] = (0.50, 0.83, 0.0)
    points[234] = (0.25, 0.50, 0.0)
    points[454] = (0.75, 0.50, 0.0)
    points[127] = (0.30, 0.31, 0.0)
    points[356] = (0.70, 0.31, 0.0)
    points[1] = (0.50, 0.55, 0.0)
    points[61] = (0.43, 0.68, 0.0)
    points[291] = (0.57, 0.68, 0.0)
    # Eye 1: corners, lids, iris.
    points[33] = (0.37, 0.42, 0.0)
    points[133] = (0.45, 0.42, 0.0)
    points[159] = (0.41, 0.40, 0.0)
    points[145] = (0.41, 0.44, 0.0)
    points[468] = (0.41, 0.42, 0.0)
    # Eye 2.
    points[362] = (0.55, 0.42, 0.0)
    points[263] = (0.63, 0.42, 0.0)
    points[386] = (0.59, 0.40, 0.0)
    points[374] = (0.59, 0.44, 0.0)
    points[473] = (0.59, 0.42, 0.0)
    return points


def test_feature_extractor_combines_iris_face_and_pose_features() -> None:
    features, metadata = extract_gaze_features(_landmarks(), 1280, 720)
    assert features is not None
    assert features.shape == (21,)
    assert np.isfinite(features).all()
    assert metadata["blink"] is False
    assert metadata["eye_confidence"] > 0.9
    assert metadata["confidence"] > 0.85
    assert metadata["head_pose_ypr"] is not None
    assert max(abs(angle) for angle in metadata["head_pose_ypr"]) < 5.0
    assert metadata["face_box"] is not None


def test_blink_invalidates_frame_and_one_eye_can_remain_usable() -> None:
    landmarks = _landmarks()
    landmarks[159, 1] = 0.419
    landmarks[145, 1] = 0.421
    landmarks[386, 1] = 0.419
    landmarks[374, 1] = 0.421
    features, metadata = extract_gaze_features(landmarks, 1280, 720)
    assert metadata["blink"] is True
    # The feature extractor returns values for diagnostics; the vision engine
    # rejects both-eye blinks before calibration or prediction.
    assert features is not None

    one_eye = _landmarks()
    one_eye[468, 0] = 0.95
    one_eye[468, 1] = 0.95
    features, metadata = extract_gaze_features(one_eye, 1280, 720)
    assert features is not None
    assert metadata["left_eye_confidence"] < metadata["right_eye_confidence"]
    assert metadata["confidence"] > 0.0


def test_excessive_head_motion_gate_detects_large_pose_jump() -> None:
    previous = np.zeros(21)
    current = previous.copy()
    current[12] = 0.20
    assert excessive_head_motion(previous, current)
    current = previous.copy()
    current[15] = 0.10
    assert excessive_head_motion(previous, current)
    assert not excessive_head_motion(previous, previous.copy())


def test_settings_store_validates_values_and_round_trips(tmp_path) -> None:
    settings = AppSettings.from_mapping(
        {
            "camera_index": 2,
            "camera_width": 1920,
            "camera_height": 1080,
            "processing_fps": 30,
            "min_confidence": 0.55,
            "smoothing": 0.7,
            "theme": "light",
            "gaze_color": "#8FB7FF",
        }
    )
    store = SettingsStore(tmp_path / "settings.json")
    store.save(settings)
    restored = store.load()
    assert restored.camera_index == 2
    assert restored.theme == "light"
    assert restored.gaze_color == "#8FB7FF"
    assert restored.smoothing == 0.7

    safe = AppSettings.from_mapping(
        {"camera_index": -1, "theme": "ultraviolet", "gaze_color": "red"}
    )
    assert safe.camera_index == 0
    assert safe.theme == "dark"
    assert safe.gaze_color == "#55A6FF"

    legacy = AppSettings.from_mapping({"gaze_color": "#66E2C2"})
    assert legacy.gaze_color == "#55A6FF"


def test_runtime_and_download_script_share_the_pinned_model_checksum() -> None:
    assert EXPECTED_MODEL_SHA256 == EXPECTED_SHA256
    assert len(EXPECTED_MODEL_SHA256) == 64


def test_healthcheck_diagnostics_are_written_without_console(monkeypatch, tmp_path) -> None:
    import sys

    diagnostic_path = tmp_path / "healthcheck.txt"
    monkeypatch.setenv("GAZEPILOT_HEALTHCHECK_LOG", str(diagnostic_path))
    monkeypatch.setattr(sys, "stdout", None)

    _healthcheck_line("health check message")

    assert diagnostic_path.read_text(encoding="utf-8") == "health check message\n"


def test_windows_data_directory_uses_nonroaming_local_app_data(tmp_path, monkeypatch) -> None:
    import gaze_tracker.config as config

    monkeypatch.setattr(config.sys, "platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
    assert config.data_root() == tmp_path / "Local" / "GazePilot"
