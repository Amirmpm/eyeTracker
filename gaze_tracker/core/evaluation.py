"""Independent gaze-validation statistics and local report serialization."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

from gaze_tracker.config import reports_dir


@dataclass(slots=True)
class ValidationObservation:
    target_id: str
    target_x: float
    target_y: float
    predicted_points: list[tuple[float, float]] = field(default_factory=list)
    candidate_predictions: dict[str, list[tuple[float, float]]] = field(default_factory=dict)
    latencies_ms: list[float] = field(default_factory=list)
    total_frames: int = 0

    def add_frame(
        self,
        prediction: tuple[float, float] | None,
        latency_ms: float,
        valid: bool,
        candidate_predictions: dict[str, tuple[float, float]] | None = None,
    ) -> None:
        self.total_frames += 1
        if np.isfinite(latency_ms) and latency_ms >= 0:
            self.latencies_ms.append(float(latency_ms))
        if valid and prediction is not None:
            x, y = float(prediction[0]), float(prediction[1])
            if np.isfinite((x, y)).all():
                self.predicted_points.append((x, y))
        for name, candidate in (candidate_predictions or {}).items():
            cx, cy = float(candidate[0]), float(candidate[1])
            if np.isfinite((cx, cy)).all():
                self.candidate_predictions.setdefault(name, []).append((cx, cy))


@dataclass(slots=True)
class ValidationPointResult:
    target_id: str
    target_x: float
    target_y: float
    region: str
    predicted_x: float | None
    predicted_y: float | None
    signed_dx_px: float | None
    signed_dy_px: float | None
    horizontal_error_px: float | None
    vertical_error_px: float | None
    euclidean_error_px: float | None
    within_target_spread_px: float | None
    valid_samples: int
    total_frames: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class ValidationReport:
    created_at: str
    screen_width_px: int
    screen_height_px: int
    points: list[ValidationPointResult]
    mean_absolute_error_px: float | None
    root_mean_square_error_px: float | None
    median_error_px: float | None
    percentile_95_error_px: float | None
    horizontal_mae_px: float | None
    vertical_mae_px: float | None
    valid_sample_rate: float
    average_latency_ms: float | None
    angular_median_error_deg: float | None = None
    median_error_ci_95_px: tuple[float, float] | None = None
    median_within_target_spread_px: float | None = None
    region_errors: dict[str, dict[str, float | int | None]] = field(default_factory=dict)
    calibration_model: str = ""
    calibration_cv_median_error_px: float | None = None
    independent_of_calibration_targets: bool = True
    candidate_model_results: dict[str, dict[str, float | int | None]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "created_at": self.created_at,
            "screen_width_px": self.screen_width_px,
            "screen_height_px": self.screen_height_px,
            "points": [point.to_dict() for point in self.points],
            "mean_absolute_error_px": self.mean_absolute_error_px,
            "root_mean_square_error_px": self.root_mean_square_error_px,
            "median_error_px": self.median_error_px,
            "percentile_95_error_px": self.percentile_95_error_px,
            "horizontal_mae_px": self.horizontal_mae_px,
            "vertical_mae_px": self.vertical_mae_px,
            "valid_sample_rate": self.valid_sample_rate,
            "average_latency_ms": self.average_latency_ms,
            "angular_median_error_deg": self.angular_median_error_deg,
            "median_error_ci_95_px": list(self.median_error_ci_95_px)
            if self.median_error_ci_95_px is not None
            else None,
            "median_within_target_spread_px": self.median_within_target_spread_px,
            "region_errors": self.region_errors,
            "calibration_model": self.calibration_model,
            "calibration_cv_median_error_px": self.calibration_cv_median_error_px,
            "independent_of_calibration_targets": self.independent_of_calibration_targets,
            "candidate_model_results": self.candidate_model_results,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> ValidationReport:
        if raw.get("schema_version", 1) != 1:
            raise ValueError("Unsupported validation report version")
        width = int(raw.get("screen_width_px", 0))
        height = int(raw.get("screen_height_px", 0))
        point_rows = raw.get("points", [])
        if not (100 <= width <= 100000 and 100 <= height <= 100000):
            raise ValueError("Invalid report screen dimensions")
        if not isinstance(point_rows, list) or len(point_rows) > 256:
            raise ValueError("Invalid report point list")
        points = []
        for row in point_rows:
            if not isinstance(row, dict):
                continue
            points.append(
                ValidationPointResult(
                    target_id=str(row.get("target_id", "T"))[:80],
                    target_x=float(row.get("target_x", 0.0)),
                    target_y=float(row.get("target_y", 0.0)),
                    region=str(row.get("region", "interior"))[:20],
                    predicted_x=_safe_float(row.get("predicted_x")),
                    predicted_y=_safe_float(row.get("predicted_y")),
                    signed_dx_px=_safe_float(row.get("signed_dx_px")),
                    signed_dy_px=_safe_float(row.get("signed_dy_px")),
                    horizontal_error_px=_safe_float(row.get("horizontal_error_px")),
                    vertical_error_px=_safe_float(row.get("vertical_error_px")),
                    euclidean_error_px=_safe_float(row.get("euclidean_error_px")),
                    within_target_spread_px=_safe_float(row.get("within_target_spread_px")),
                    valid_samples=max(0, int(row.get("valid_samples", 0))),
                    total_frames=max(0, int(row.get("total_frames", 0))),
                )
            )
        raw_regions = raw.get("region_errors", {})
        regions = raw_regions if isinstance(raw_regions, dict) else {}
        raw_ci = raw.get("median_error_ci_95_px")
        median_error_ci: tuple[float, float] | None = None
        if isinstance(raw_ci, (list, tuple)) and len(raw_ci) == 2:
            lower, upper = _safe_float(raw_ci[0]), _safe_float(raw_ci[1])
            if lower is not None and upper is not None:
                lower = max(0.0, lower)
                median_error_ci = (lower, max(lower, upper))
        raw_candidates = raw.get("candidate_model_results", {})
        candidate_results: dict[str, dict[str, float | int | None]] = {}
        if isinstance(raw_candidates, dict):
            for name, metrics in raw_candidates.items():
                if not isinstance(metrics, dict):
                    continue
                candidate_results[str(name)[:64]] = {
                    "mean_error_px": _safe_float(metrics.get("mean_error_px")),
                    "rmse_px": _safe_float(metrics.get("rmse_px")),
                    "median_error_px": _safe_float(metrics.get("median_error_px")),
                    "p95_error_px": _safe_float(metrics.get("p95_error_px")),
                    "valid_targets": max(0, int(metrics.get("valid_targets", 0))),
                }
        return cls(
            created_at=str(raw.get("created_at", ""))[:64],
            screen_width_px=width,
            screen_height_px=height,
            points=points,
            mean_absolute_error_px=_safe_float(raw.get("mean_absolute_error_px")),
            root_mean_square_error_px=_safe_float(raw.get("root_mean_square_error_px")),
            median_error_px=_safe_float(raw.get("median_error_px")),
            percentile_95_error_px=_safe_float(raw.get("percentile_95_error_px")),
            horizontal_mae_px=_safe_float(raw.get("horizontal_mae_px")),
            vertical_mae_px=_safe_float(raw.get("vertical_mae_px")),
            valid_sample_rate=float(
                np.clip(_safe_float(raw.get("valid_sample_rate")) or 0.0, 0.0, 1.0)
            ),
            average_latency_ms=_safe_float(raw.get("average_latency_ms")),
            angular_median_error_deg=_safe_float(raw.get("angular_median_error_deg")),
            median_error_ci_95_px=median_error_ci,
            median_within_target_spread_px=_safe_float(raw.get("median_within_target_spread_px")),
            region_errors=regions,
            calibration_model=str(raw.get("calibration_model", ""))[:64],
            calibration_cv_median_error_px=_safe_float(raw.get("calibration_cv_median_error_px")),
            independent_of_calibration_targets=bool(
                raw.get("independent_of_calibration_targets", True)
            ),
            candidate_model_results=candidate_results,
        )


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if np.isfinite(result) else None


def target_region(x: float, y: float) -> str:
    """Coarse screen region used to make spatial bias visible in a report."""
    horizontal_edge = x < 0.20 or x > 0.80
    vertical_edge = y < 0.20 or y > 0.80
    if horizontal_edge and vertical_edge:
        return "corner"
    if horizontal_edge or vertical_edge:
        return "edge"
    if 0.38 <= x <= 0.62 and 0.38 <= y <= 0.62:
        return "center"
    return "interior"


def build_validation_report(
    observations: list[ValidationObservation],
    screen_size_px: tuple[int, int],
    *,
    average_latency_ms: float | None = None,
    screen_diagonal_inches: float | None = None,
    eye_to_screen_cm: float | None = None,
    calibration_model: str = "",
    calibration_cv_median_error_px: float | None = None,
) -> ValidationReport:
    width_px, height_px = int(screen_size_px[0]), int(screen_size_px[1])
    if width_px <= 0 or height_px <= 0:
        raise ValueError("Screen dimensions must be positive")
    point_results: list[ValidationPointResult] = []
    all_errors: list[float] = []
    all_abs_x: list[float] = []
    all_abs_y: list[float] = []
    all_target_spreads: list[float] = []
    all_valid = all_frames = 0
    latencies: list[float] = []

    for observation in observations:
        valid_count = len(observation.predicted_points)
        all_valid += valid_count
        all_frames += observation.total_frames
        latencies.extend(observation.latencies_ms)
        region = target_region(observation.target_x, observation.target_y)
        pred_x: float | None = None
        pred_y: float | None = None
        dx: float | None = None
        dy: float | None = None
        abs_x: float | None = None
        abs_y: float | None = None
        distance: float | None = None
        within_target_spread: float | None = None
        if valid_count:
            frame_predictions = np.asarray(observation.predicted_points, dtype=np.float64)
            predicted = np.median(frame_predictions, axis=0)
            radii = np.linalg.norm((frame_predictions - predicted) * (width_px, height_px), axis=1)
            within_target_spread = float(np.median(radii))
            all_target_spreads.append(within_target_spread)
            pred_x, pred_y = float(predicted[0]), float(predicted[1])
            dx = (pred_x - observation.target_x) * width_px
            dy = (pred_y - observation.target_y) * height_px
            abs_x, abs_y = abs(dx), abs(dy)
            distance = float(np.hypot(dx, dy))
            all_abs_x.append(abs_x)
            all_abs_y.append(abs_y)
            all_errors.append(distance)
        point_results.append(
            ValidationPointResult(
                target_id=observation.target_id,
                target_x=float(observation.target_x),
                target_y=float(observation.target_y),
                region=region,
                predicted_x=pred_x,
                predicted_y=pred_y,
                signed_dx_px=dx,
                signed_dy_px=dy,
                horizontal_error_px=abs_x,
                vertical_error_px=abs_y,
                euclidean_error_px=distance,
                within_target_spread_px=within_target_spread,
                valid_samples=valid_count,
                total_frames=observation.total_frames,
            )
        )

    candidate_errors: dict[str, list[float]] = {}
    for observation in observations:
        for name, predictions in observation.candidate_predictions.items():
            if predictions:
                predicted = np.median(np.asarray(predictions, dtype=np.float64), axis=0)
                dx = (float(predicted[0]) - observation.target_x) * width_px
                dy = (float(predicted[1]) - observation.target_y) * height_px
                candidate_errors.setdefault(name, []).append(float(np.hypot(dx, dy)))
    candidate_model_results: dict[str, dict[str, float | int | None]] = {}
    for name, values in candidate_errors.items():
        candidate_array = np.asarray(values, dtype=np.float64)
        candidate_model_results[name] = {
            "mean_error_px": float(np.mean(candidate_array)),
            "rmse_px": float(np.sqrt(np.mean(candidate_array**2))),
            "median_error_px": float(np.median(candidate_array)),
            "p95_error_px": float(np.percentile(candidate_array, 95)),
            "valid_targets": int(candidate_array.size),
        }

    errors = np.asarray(all_errors, dtype=np.float64)
    mean_error = float(np.mean(errors)) if errors.size else None
    rmse = float(np.sqrt(np.mean(errors**2))) if errors.size else None
    median = float(np.median(errors)) if errors.size else None
    p95 = float(np.percentile(errors, 95)) if errors.size else None
    median_error_ci: tuple[float, float] | None = None
    if errors.size >= 3:
        rng = np.random.default_rng(0x6A7E)
        bootstrap_indices = rng.integers(0, errors.size, size=(5000, errors.size))
        bootstrap_medians = np.median(errors[bootstrap_indices], axis=1)
        interval = np.percentile(bootstrap_medians, (2.5, 97.5))
        median_error_ci = (float(interval[0]), float(interval[1]))
    median_target_spread = float(np.median(all_target_spreads)) if all_target_spreads else None
    horizontal_mae = float(np.mean(all_abs_x)) if all_abs_x else None
    vertical_mae = float(np.mean(all_abs_y)) if all_abs_y else None
    valid_rate = float(all_valid / all_frames) if all_frames else 0.0
    mean_latency = (
        float(np.mean(latencies))
        if latencies
        else (float(average_latency_ms) if average_latency_ms is not None else None)
    )

    grouped: dict[str, list[float]] = {
        name: [] for name in ("center", "interior", "edge", "corner")
    }
    for point in point_results:
        if point.euclidean_error_px is not None:
            grouped[point.region].append(point.euclidean_error_px)
    region_errors: dict[str, dict[str, float | int | None]] = {}
    for region, values in grouped.items():
        region_errors[region] = {
            "mean_error_px": float(np.mean(values)) if values else None,
            "median_error_px": float(np.median(values)) if values else None,
            "valid_targets": len(values),
        }

    angular_median: float | None = None
    if (
        median is not None
        and screen_diagonal_inches is not None
        and eye_to_screen_cm is not None
        and screen_diagonal_inches > 0.0
        and eye_to_screen_cm > 0.0
    ):
        pixel_diagonal = float(np.hypot(width_px, height_px))
        error_inches = median * screen_diagonal_inches / pixel_diagonal
        distance_inches = eye_to_screen_cm / 2.54
        angular_median = float(np.degrees(2.0 * np.arctan2(error_inches / 2.0, distance_inches)))

    return ValidationReport(
        created_at=datetime.now(UTC).isoformat(timespec="seconds"),
        screen_width_px=width_px,
        screen_height_px=height_px,
        points=point_results,
        mean_absolute_error_px=mean_error,
        root_mean_square_error_px=rmse,
        median_error_px=median,
        percentile_95_error_px=p95,
        horizontal_mae_px=horizontal_mae,
        vertical_mae_px=vertical_mae,
        valid_sample_rate=valid_rate,
        average_latency_ms=mean_latency,
        angular_median_error_deg=angular_median,
        median_error_ci_95_px=median_error_ci,
        median_within_target_spread_px=median_target_spread,
        region_errors=region_errors,
        calibration_model=calibration_model,
        calibration_cv_median_error_px=calibration_cv_median_error_px,
        candidate_model_results=candidate_model_results,
    )


class ReportStore:
    def __init__(self, directory: Path | None = None) -> None:
        self.directory = directory or reports_dir()
        self.directory.mkdir(parents=True, exist_ok=True)

    def save(self, report: ValidationReport) -> Path:
        stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
        path = self.directory / f"validation-{stamp}.json"
        suffix = 1
        while path.exists():
            path = self.directory / f"validation-{stamp}-{suffix}.json"
            suffix += 1
        temp = path.with_suffix(".json.tmp")
        temp.write_text(
            json.dumps(report.to_dict(), indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )
        temp.replace(path)
        return path

    def load_latest(self) -> ValidationReport | None:
        candidates = sorted(
            self.directory.glob("validation-*.json"),
            key=lambda path: path.stat().st_mtime if path.exists() else 0,
            reverse=True,
        )
        for path in candidates:
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    return ValidationReport.from_dict(raw)
            except (OSError, json.JSONDecodeError, TypeError, ValueError):
                continue
        return None

    def delete_all(self) -> None:
        for path in self.directory.glob("validation-*.json"):
            path.unlink(missing_ok=True)
