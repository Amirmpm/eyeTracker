from __future__ import annotations

import numpy as np
import pytest

from gaze_tracker.core.calibration import (
    CalibrationError,
    CalibrationModel,
    CalibrationPoint,
    CalibrationProfile,
    ProfileStore,
    robust_feature_summary,
)


def _synthetic_points(seed: int = 12) -> list[CalibrationPoint]:
    rng = np.random.default_rng(seed)
    targets = [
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
    ]
    points = []
    for index, (x, y) in enumerate(targets):
        point = CalibrationPoint(f"P{index + 1:02d}", x, y)
        for _ in range(14):
            feature = rng.normal(0.0, 0.02, 21)
            feature[0] = x + rng.normal(0.0, 0.008)
            feature[1] = y + rng.normal(0.0, 0.008)
            point.add(feature, 0.9)
        points.append(point)
    return points


def test_robust_feature_summary_rejects_a_large_frame_outlier() -> None:
    rng = np.random.default_rng(4)
    samples = rng.normal(0.0, 0.01, (20, 21))
    samples[-1] += 2.0
    median, retained = robust_feature_summary(samples)
    assert retained.sum() < len(samples)
    assert not retained[-1]
    assert np.max(np.abs(median)) < 0.02


def test_model_selection_uses_grouped_held_out_targets_and_predicts() -> None:
    points = _synthetic_points()
    model = CalibrationModel(points, (1920, 1080)).fit()
    assert model.model_name in {"linear", "ridge", "poly2_ridge", "svr_rbf", "random_forest"}
    assert model.valid_point_count == 13
    assert len(model.scores) >= 3
    assert len(model.cv_predictions) == 13
    prediction = model.predict(points[4].features[3])
    candidate_predictions = model.predict_candidates(points[4].features[3])
    assert prediction is not None
    assert model.model_name in candidate_predictions
    assert set(candidate_predictions) >= {score.name for score in model.scores}
    assert abs(prediction[0] - 0.5) < 0.06
    assert abs(prediction[1] - 0.5) < 0.06
    assert model.selected_score is not None
    assert model.selected_score.mean_error_px >= 0
    assert 0 <= model.calibration_quality_score <= 100


def test_model_requires_nine_well_sampled_targets() -> None:
    points = _synthetic_points()[:8]
    with pytest.raises(CalibrationError, match="At least 9"):
        CalibrationModel(points, (1920, 1080)).fit()


def test_each_calibration_target_needs_eight_stable_samples() -> None:
    points = _synthetic_points()[:9]
    points[-1].features = points[-1].features[:7]
    with pytest.raises(CalibrationError, match="At least 9"):
        CalibrationModel(points, (1920, 1080)).fit()


def test_profile_store_round_trip_contains_only_numeric_samples(tmp_path) -> None:
    profile = CalibrationProfile.create(
        name="Desk profile",
        screen_name="DISPLAY1",
        logical_width=1920,
        logical_height=1080,
        device_pixel_ratio=1.25,
        points=_synthetic_points()[:3],
    )
    profile.cv_model_scores = [
        {
            "name": "ridge",
            "median_error_px": 12.5,
            "mean_error_px": 15.0,
            "p95_error_px": 29.0,
            "complexity_rank": 1,
        }
    ]
    store = ProfileStore(tmp_path)
    saved = store.save(profile)
    loaded = store.load(profile.profile_id)
    assert loaded.name == "Desk profile"
    assert loaded.screen_name == "DISPLAY1"
    assert loaded.device_pixel_ratio == 1.25
    assert len(loaded.points) == 3
    assert loaded.points[0].features[0] == profile.points[0].features[0]
    assert loaded.cv_model_scores[0]["name"] == "ridge"
    text = saved.read_text(encoding="utf-8")
    assert "image" not in text.lower()
    assert "pickle" not in text.lower()


def test_profile_rejects_nonfinite_samples_on_load() -> None:
    raw = {
        "schema_version": 1,
        "profile_id": "0123456789abcdef",
        "name": "bad",
        "created_at": "2026-11-30T00:00:00+00:00",
        "screen_name": "DISPLAY1",
        "logical_width": 1920,
        "logical_height": 1080,
        "device_pixel_ratio": 1.0,
        "points": [
            {
                "point_id": "P01",
                "target_x": 0.5,
                "target_y": 0.5,
                "features": [[0.1, float("nan")]],
                "confidences": [0.9],
            }
        ],
    }
    profile = CalibrationProfile.from_dict(raw)
    assert profile.points[0].features == []
    assert profile.points[0].confidences == []
