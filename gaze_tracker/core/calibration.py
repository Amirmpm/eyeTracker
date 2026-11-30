"""Robust, person-specific calibration and JSON-only profile persistence.

Model selection uses leave-one-calibration-target-out validation. Frames from a
target are aggregated first, so adjacent frames from the same fixation never
leak into both the fitting and held-out folds. This estimate is still only a
calibration diagnostic; the separate validation workflow measures gaze on new
screen locations after fitting.
"""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

from gaze_tracker.config import profiles_dir


class CalibrationError(ValueError):
    """Raised when collected calibration data cannot support a stable model."""


def robust_feature_summary(
    samples: list[list[float]] | np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Return a median feature vector and a boolean mask of retained samples.

    A per-point robust z-score rejects large frame-level excursions (e.g. a
    quick head movement) without requiring a covariance inverse on a small set
    of highly correlated features.
    """
    values = np.asarray(samples, dtype=np.float64)
    if values.ndim != 2 or values.shape[0] == 0:
        raise ValueError("Expected a non-empty two-dimensional sample matrix")
    if not np.isfinite(values).all():
        finite_rows = np.isfinite(values).all(axis=1)
        values = values[finite_rows]
        if values.shape[0] == 0:
            raise ValueError("All calibration features are non-finite")
    if values.shape[0] < 6:
        return np.median(values, axis=0), np.ones(values.shape[0], dtype=bool)

    center = np.median(values, axis=0)
    mad = np.median(np.abs(values - center), axis=0)
    std = np.std(values, axis=0)
    scale = np.maximum(1.4826 * mad, np.maximum(std * 0.12, 1e-3))
    z = np.abs(values - center) / scale
    row_score = np.quantile(z, 0.90, axis=1)
    retained = row_score <= 4.5
    # Avoid turning a naturally variable user's calibration into a tiny sample.
    if int(retained.sum()) < max(4, int(np.ceil(values.shape[0] * 0.5))):
        retained = row_score <= max(6.0, float(np.quantile(row_score, 0.75)))
    if not retained.any():
        retained[np.argmin(row_score)] = True
    return np.median(values[retained], axis=0), retained


@dataclass(slots=True)
class CalibrationPoint:
    point_id: str
    target_x: float
    target_y: float
    features: list[list[float]] = field(default_factory=list)
    confidences: list[float] = field(default_factory=list)

    def add(self, feature: np.ndarray, confidence: float) -> None:
        row = np.asarray(feature, dtype=np.float64).reshape(-1)
        if np.isfinite(row).all():
            self.features.append(row.tolist())
            self.confidences.append(float(np.clip(confidence, 0.0, 1.0)))

    def to_dict(self) -> dict[str, Any]:
        return {
            "point_id": self.point_id,
            "target_x": float(self.target_x),
            "target_y": float(self.target_y),
            "features": self.features,
            "confidences": self.confidences,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> CalibrationPoint:
        point_id = str(raw.get("point_id", "point"))[:80]
        try:
            x = float(raw["target_x"])
            y = float(raw["target_y"])
        except (KeyError, TypeError, ValueError) as exc:
            raise CalibrationError("A calibration point has invalid target coordinates") from exc
        if not (-0.1 <= x <= 1.1 and -0.1 <= y <= 1.1):
            raise CalibrationError("Calibration target is outside the monitor bounds")
        raw_features = raw.get("features", [])
        raw_confidences = raw.get("confidences", [])
        if not isinstance(raw_features, list) or len(raw_features) > 10000:
            raise CalibrationError("Calibration sample list is invalid or too large")
        features: list[list[float]] = []
        for row in raw_features:
            arr = np.asarray(row, dtype=np.float64).reshape(-1)
            if arr.size > 512 or not np.isfinite(arr).all():
                continue
            features.append(arr.tolist())
        confidences = []
        if isinstance(raw_confidences, list):
            for value in raw_confidences[: len(features)]:
                try:
                    confidence = float(value)
                except (TypeError, ValueError):
                    confidence = 0.0
                confidences.append(float(np.clip(confidence, 0.0, 1.0)))
        if len(confidences) < len(features):
            confidences.extend([0.0] * (len(features) - len(confidences)))
        return cls(point_id, x, y, features, confidences)


@dataclass(slots=True)
class CalibrationProfile:
    profile_id: str
    name: str
    created_at: str
    screen_name: str
    logical_width: int
    logical_height: int
    device_pixel_ratio: float
    points: list[CalibrationPoint]
    model_name: str = ""
    cv_median_error_px: float | None = None
    cv_mean_error_px: float | None = None
    quality_score: float | None = None
    cv_model_scores: list[dict[str, float | int | str]] = field(default_factory=list)

    @classmethod
    def create(
        cls,
        *,
        name: str,
        screen_name: str,
        logical_width: int,
        logical_height: int,
        device_pixel_ratio: float,
        points: list[CalibrationPoint],
    ) -> CalibrationProfile:
        return cls(
            profile_id=uuid.uuid4().hex,
            name=name.strip()[:100] or "My calibration",
            created_at=datetime.now(UTC).isoformat(timespec="seconds"),
            screen_name=screen_name[:256],
            logical_width=int(logical_width),
            logical_height=int(logical_height),
            device_pixel_ratio=float(device_pixel_ratio),
            points=points,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "profile_id": self.profile_id,
            "name": self.name,
            "created_at": self.created_at,
            "screen_name": self.screen_name,
            "logical_width": int(self.logical_width),
            "logical_height": int(self.logical_height),
            "device_pixel_ratio": float(self.device_pixel_ratio),
            "points": [point.to_dict() for point in self.points],
            "model_name": self.model_name,
            "cv_median_error_px": self.cv_median_error_px,
            "cv_mean_error_px": self.cv_mean_error_px,
            "quality_score": self.quality_score,
            "cv_model_scores": self.cv_model_scores,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> CalibrationProfile:
        if raw.get("schema_version", 1) != 1:
            raise CalibrationError("This calibration profile uses an unsupported schema")
        point_data = raw.get("points", [])
        if not isinstance(point_data, list) or len(point_data) > 128:
            raise CalibrationError("Calibration profile has an invalid point list")
        try:
            width = int(raw["logical_width"])
            height = int(raw["logical_height"])
            ratio = float(raw.get("device_pixel_ratio", 1.0))
        except (KeyError, TypeError, ValueError) as exc:
            raise CalibrationError("Calibration profile has invalid monitor dimensions") from exc
        if not (100 <= width <= 30000 and 100 <= height <= 30000 and 0.5 <= ratio <= 8):
            raise CalibrationError("Calibration profile monitor dimensions are not plausible")
        profile_id = str(raw.get("profile_id", ""))
        if not re.fullmatch(r"[a-fA-F0-9]{8,80}", profile_id):
            raise CalibrationError("Calibration profile identifier is invalid")
        raw_scores = raw.get("cv_model_scores", [])
        cv_scores: list[dict[str, float | int | str]] = []
        if isinstance(raw_scores, list):
            for item in raw_scores[:16]:
                if not isinstance(item, dict):
                    continue
                name = str(item.get("name", ""))[:64]
                if name:
                    cv_scores.append(
                        {
                            "name": name,
                            "median_error_px": _optional_float(item.get("median_error_px")) or 0.0,
                            "mean_error_px": _optional_float(item.get("mean_error_px")) or 0.0,
                            "p95_error_px": _optional_float(item.get("p95_error_px")) or 0.0,
                            "complexity_rank": int(item.get("complexity_rank", 0)),
                        }
                    )
        return cls(
            profile_id=profile_id,
            name=str(raw.get("name", "My calibration"))[:100],
            created_at=str(raw.get("created_at", ""))[:64],
            screen_name=str(raw.get("screen_name", ""))[:256],
            logical_width=width,
            logical_height=height,
            device_pixel_ratio=ratio,
            points=[CalibrationPoint.from_dict(point) for point in point_data],
            model_name=str(raw.get("model_name", ""))[:64],
            cv_median_error_px=_optional_float(raw.get("cv_median_error_px")),
            cv_mean_error_px=_optional_float(raw.get("cv_mean_error_px")),
            quality_score=_optional_float(raw.get("quality_score")),
            cv_model_scores=cv_scores,
        )


def _optional_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if np.isfinite(result) else None


@dataclass(frozen=True, slots=True)
class ModelScore:
    name: str
    median_error_px: float
    mean_error_px: float
    p95_error_px: float
    complexity_rank: int

    @property
    def selection_score(self) -> float:
        return self.median_error_px + 0.20 * self.mean_error_px + 0.05 * self.p95_error_px

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "median_error_px": self.median_error_px,
            "mean_error_px": self.mean_error_px,
            "p95_error_px": self.p95_error_px,
            "complexity_rank": self.complexity_rank,
        }


class CalibrationModel:
    """Model selection and final fitting for a single monitor/user profile."""

    MIN_POINTS = 9
    MIN_SAMPLES_PER_POINT = 8

    def __init__(
        self,
        points: list[CalibrationPoint],
        screen_size_px: tuple[int, int],
    ) -> None:
        self.points = points
        self.screen_size_px = (int(screen_size_px[0]), int(screen_size_px[1]))
        self.estimator: Any = None
        self.candidate_estimators: dict[str, Any] = {}
        self.model_name = ""
        self.scores: list[ModelScore] = []
        self.cv_predictions: list[tuple[float, float] | None] = []
        self.valid_point_count = 0
        self.valid_frame_count = 0
        self.total_frame_count = 0
        self.sample_quality = 0.0
        self.feature_dimension: int | None = None

    @staticmethod
    def _candidates() -> list[tuple[str, int, Any]]:
        try:
            from sklearn.ensemble import RandomForestRegressor
            from sklearn.linear_model import LinearRegression, Ridge
            from sklearn.multioutput import MultiOutputRegressor
            from sklearn.pipeline import Pipeline
            from sklearn.preprocessing import PolynomialFeatures, StandardScaler
            from sklearn.svm import SVR
        except ImportError as exc:  # pragma: no cover - dependency diagnostic
            raise CalibrationError("Install scikit-learn to train calibration models") from exc

        return [
            (
                "linear",
                0,
                Pipeline([("scale", StandardScaler()), ("regressor", LinearRegression())]),
            ),
            (
                "ridge",
                1,
                Pipeline([("scale", StandardScaler()), ("regressor", Ridge(alpha=2.5))]),
            ),
            (
                "poly2_ridge",
                2,
                Pipeline(
                    [
                        ("poly", PolynomialFeatures(degree=2, include_bias=False)),
                        ("scale", StandardScaler()),
                        ("regressor", Ridge(alpha=12.0)),
                    ]
                ),
            ),
            (
                "svr_rbf",
                3,
                Pipeline(
                    [
                        ("scale", StandardScaler()),
                        (
                            "regressor",
                            MultiOutputRegressor(SVR(C=2.5, epsilon=0.018, gamma="scale")),
                        ),
                    ]
                ),
            ),
            (
                "random_forest",
                4,
                RandomForestRegressor(
                    n_estimators=120,
                    max_depth=4,
                    min_samples_leaf=2,
                    max_features=0.9,
                    random_state=29,
                    n_jobs=1,
                ),
            ),
        ]

    def _aggregate(self) -> tuple[np.ndarray, np.ndarray, list[CalibrationPoint], float]:
        rows: list[np.ndarray] = []
        targets: list[tuple[float, float]] = []
        used_points: list[CalibrationPoint] = []
        accepted = total = 0
        per_point_quality: list[float] = []
        expected_dimension: int | None = None

        for point in self.points:
            total += len(point.features)
            if len(point.features) < self.MIN_SAMPLES_PER_POINT:
                continue
            matrix = np.asarray(point.features, dtype=np.float64)
            if matrix.ndim != 2 or not np.isfinite(matrix).all():
                continue
            if expected_dimension is None:
                expected_dimension = matrix.shape[1]
            if matrix.shape[1] != expected_dimension:
                continue
            summary, keep = robust_feature_summary(matrix)
            if not np.isfinite(summary).all():
                continue
            rows.append(summary)
            targets.append((float(point.target_x), float(point.target_y)))
            used_points.append(point)
            accepted += int(keep.sum())
            per_point_quality.append(float(keep.mean()))

        self.valid_point_count = len(rows)
        self.valid_frame_count = accepted
        self.total_frame_count = total
        self.sample_quality = float(np.mean(per_point_quality)) if per_point_quality else 0.0
        if not rows:
            raise CalibrationError("No calibration target has enough stable samples")
        self.feature_dimension = int(rows[0].size)
        return (
            np.vstack(rows),
            np.asarray(targets, dtype=np.float64),
            used_points,
            self.sample_quality,
        )

    def fit(self) -> CalibrationModel:
        width_px, height_px = self.screen_size_px
        if width_px <= 0 or height_px <= 0:
            raise CalibrationError("Monitor size must be positive")
        X, y, _used, _quality = self._aggregate()
        if len(X) < self.MIN_POINTS:
            raise CalibrationError(
                f"At least {self.MIN_POINTS} usable calibration points are needed; "
                f"only {len(X)} currently have enough stable samples."
            )

        candidates = self._candidates()
        candidate_scores: list[ModelScore] = []
        candidate_predictions: dict[str, list[tuple[float, float] | None]] = {}
        pixel_scale = np.asarray([width_px, height_px], dtype=np.float64)
        n_points = len(X)

        # Leave-one-target-out, not random frame splits: each test target is
        # completely absent from that fold's training set.
        for name, rank, prototype in candidates:
            fold_errors: list[float] = []
            predictions: list[tuple[float, float] | None] = [None] * n_points
            for held_out in range(n_points):
                train_indices = np.asarray([idx for idx in range(n_points) if idx != held_out])
                try:
                    from sklearn.base import clone

                    model = clone(prototype)
                    model.fit(X[train_indices], y[train_indices])
                    predicted = np.asarray(model.predict(X[[held_out]])[0], dtype=np.float64)
                    if predicted.shape != (2,) or not np.isfinite(predicted).all():
                        continue
                    predictions[held_out] = (float(predicted[0]), float(predicted[1]))
                    fold_errors.append(
                        float(np.linalg.norm((predicted - y[held_out]) * pixel_scale))
                    )
                except (ValueError, ArithmeticError, np.linalg.LinAlgError):
                    predictions[held_out] = None
            if len(fold_errors) < max(4, n_points // 2):
                continue
            candidate_scores.append(
                ModelScore(
                    name=name,
                    median_error_px=float(np.median(fold_errors)),
                    mean_error_px=float(np.mean(fold_errors)),
                    p95_error_px=float(np.percentile(fold_errors, 95)),
                    complexity_rank=rank,
                )
            )
            candidate_predictions[name] = predictions

        if not candidate_scores:
            raise CalibrationError("No calibration model could be validated")
        candidate_scores.sort(key=lambda score: score.selection_score)
        best = candidate_scores[0]
        # Favor a simpler estimator whenever its leave-one-target-out estimate is
        # within a small pixel tolerance of the numerical winner.
        tolerance = max(2.0, best.median_error_px * 0.05)
        eligible = [
            score
            for score in candidate_scores
            if score.selection_score <= best.selection_score + tolerance
        ]
        chosen = min(eligible, key=lambda score: (score.complexity_rank, score.selection_score))
        from sklearn.base import clone

        for name, _rank, prototype in candidates:
            try:
                self.candidate_estimators[name] = clone(prototype).fit(X, y)
            except (ValueError, ArithmeticError, np.linalg.LinAlgError):
                continue
        if chosen.name not in self.candidate_estimators:
            raise CalibrationError("The selected calibration model could not be fitted")
        self.estimator = self.candidate_estimators[chosen.name]
        self.model_name = chosen.name
        self.scores = candidate_scores
        self.cv_predictions = candidate_predictions[chosen.name]
        return self

    def predict(self, features: np.ndarray | list[float]) -> tuple[float, float] | None:
        if self.estimator is None:
            raise CalibrationError("Calibration model has not been fitted")
        values = np.asarray(features, dtype=np.float64).reshape(1, -1)
        if values.shape[1] != self.feature_dimension or not np.isfinite(values).all():
            return None
        result = np.asarray(self.estimator.predict(values)[0], dtype=np.float64)
        if result.shape != (2,) or not np.isfinite(result).all():
            return None
        return float(result[0]), float(result[1])

    def predict_candidates(
        self, features: np.ndarray | list[float]
    ) -> dict[str, tuple[float, float]]:
        """Predict with every calibration candidate for independent comparison."""
        values = np.asarray(features, dtype=np.float64).reshape(1, -1)
        if (
            values.shape[1] != self.feature_dimension
            or not np.isfinite(values).all()
            or not self.candidate_estimators
        ):
            return {}
        result: dict[str, tuple[float, float]] = {}
        for name, estimator in self.candidate_estimators.items():
            try:
                prediction = np.asarray(estimator.predict(values)[0], dtype=np.float64)
            except (ValueError, ArithmeticError, np.linalg.LinAlgError):
                continue
            if prediction.shape == (2,) and np.isfinite(prediction).all():
                result[name] = (float(prediction[0]), float(prediction[1]))
        return result

    @property
    def selected_score(self) -> ModelScore | None:
        return next((score for score in self.scores if score.name == self.model_name), None)

    @property
    def calibration_quality_score(self) -> float:
        coverage = min(self.valid_point_count / 13.0, 1.0)
        score = self.selected_score
        if score is None:
            return round(100.0 * (0.65 * coverage + 0.35 * self.sample_quality), 1)
        diagonal = max(float(np.hypot(*self.screen_size_px)), 1.0)
        cv_factor = 1.0 - min(score.median_error_px / (0.20 * diagonal), 1.0)
        return round(100.0 * (0.45 * coverage + 0.35 * self.sample_quality + 0.20 * cv_factor), 1)

    def fill_profile_summary(self, profile: CalibrationProfile) -> CalibrationProfile:
        score = self.selected_score
        profile.model_name = self.model_name
        profile.cv_median_error_px = score.median_error_px if score else None
        profile.cv_mean_error_px = score.mean_error_px if score else None
        profile.quality_score = self.calibration_quality_score
        profile.cv_model_scores = [item.to_dict() for item in self.scores]
        return profile


class ProfileStore:
    """Profiles are plain JSON with feature vectors only; no executable pickle."""

    def __init__(self, directory: Path | None = None) -> None:
        self.directory = directory or profiles_dir()
        self.directory.mkdir(parents=True, exist_ok=True)

    def _path(self, profile_id: str) -> Path:
        if not re.fullmatch(r"[a-fA-F0-9]{8,80}", profile_id):
            raise ValueError("Invalid profile id")
        return self.directory / f"{profile_id}.json"

    def save(self, profile: CalibrationProfile) -> Path:
        path = self._path(profile.profile_id)
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(
            json.dumps(profile.to_dict(), indent=2, ensure_ascii=False, allow_nan=False) + "\n",
            encoding="utf-8",
        )
        temporary.replace(path)
        return path

    def load(self, profile_id: str) -> CalibrationProfile:
        raw = json.loads(self._path(profile_id).read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise CalibrationError("Calibration profile is not a JSON object")
        return CalibrationProfile.from_dict(raw)

    def list_profiles(self) -> list[CalibrationProfile]:
        result: list[CalibrationProfile] = []
        for path in self.directory.glob("*.json"):
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    result.append(CalibrationProfile.from_dict(raw))
            except (OSError, json.JSONDecodeError, CalibrationError, ValueError):
                continue
        return sorted(result, key=lambda profile: profile.created_at, reverse=True)

    def delete(self, profile_id: str) -> None:
        try:
            self._path(profile_id).unlink(missing_ok=True)
        except OSError as exc:
            raise OSError(f"Could not remove calibration profile: {exc}") from exc

    def delete_all(self) -> None:
        for path in self.directory.glob("*.json"):
            path.unlink(missing_ok=True)
        for path in self.directory.glob("*.json.tmp"):
            path.unlink(missing_ok=True)
