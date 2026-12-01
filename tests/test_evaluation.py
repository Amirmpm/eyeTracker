from __future__ import annotations

import csv
import math
import os
import subprocess
import sys
from io import StringIO
from pathlib import Path

import pytest

from gaze_tracker.core.evaluation import (
    ReportStore,
    ValidationObservation,
    build_validation_report,
    target_region,
)
from scripts.summarize_reports import export_reports


def test_independent_report_metrics_and_region_breakdown() -> None:
    center = ValidationObservation("T01", 0.50, 0.50)
    center.add_frame((0.51, 0.52), 20.0, True, {"ridge": (0.51, 0.52), "linear": (0.52, 0.53)})
    center.add_frame((0.49, 0.48), 22.0, True, {"ridge": (0.49, 0.48), "linear": (0.50, 0.50)})
    center.add_frame(None, 30.0, False, {"ridge": (0.50, 0.50), "linear": (0.55, 0.50)})

    corner = ValidationObservation("T02", 0.10, 0.10)
    corner.add_frame((0.11, 0.12), 24.0, True, {"ridge": (0.11, 0.12), "linear": (0.12, 0.13)})
    corner.add_frame(None, 34.0, False)

    report = build_validation_report(
        [center, corner],
        (1000, 800),
        calibration_model="ridge",
        calibration_cv_median_error_px=8.0,
    )
    assert report.independent_of_calibration_targets is True
    assert report.valid_sample_rate == 0.6
    assert report.median_error_px is not None
    assert report.mean_absolute_error_px is not None
    assert report.horizontal_mae_px == pytest.approx(5.0)
    assert report.vertical_mae_px == pytest.approx(8.0)
    assert report.region_errors["center"]["valid_targets"] == 1
    assert report.region_errors["corner"]["valid_targets"] == 1
    assert report.calibration_model == "ridge"
    assert report.calibration_cv_median_error_px == 8.0
    assert report.candidate_model_results["ridge"]["valid_targets"] == 2
    assert (
        report.candidate_model_results["linear"]["median_error_px"]
        > report.candidate_model_results["ridge"]["median_error_px"]
    )


def test_target_bootstrap_interval_and_within_target_spread_are_reported() -> None:
    observations = []
    target_errors = (10.0, 20.0, 40.0)
    for index, error_px in enumerate(target_errors):
        target_x = 0.2 + index * 0.25
        target_y = 0.35 + index * 0.1
        observation = ValidationObservation(f"T{index + 1:02d}", target_x, target_y)
        center = target_x + error_px / 1000.0
        for offset in (-0.005, 0.0, 0.005):
            observation.add_frame((center + offset, target_y), 20.0, True)
        observations.append(observation)

    report = build_validation_report(observations, (1000, 800))
    assert report.median_error_px == pytest.approx(20.0)
    assert report.median_error_ci_95_px is not None
    lower, upper = report.median_error_ci_95_px
    assert 0.0 <= lower <= report.median_error_px <= upper
    assert report.median_within_target_spread_px == pytest.approx(5.0)
    assert report.points[0].within_target_spread_px == pytest.approx(5.0)

    restored = type(report).from_dict(report.to_dict())
    assert restored.median_error_ci_95_px == pytest.approx(report.median_error_ci_95_px)
    assert restored.median_within_target_spread_px == pytest.approx(5.0)


def test_bootstrap_interval_is_omitted_when_fewer_than_three_targets_are_valid() -> None:
    observations = [
        ValidationObservation("T01", 0.4, 0.4),
        ValidationObservation("T02", 0.6, 0.6),
    ]
    for item in observations:
        item.add_frame((item.target_x + 0.01, item.target_y), 18.0, True)
    report = build_validation_report(observations, (1000, 800))
    assert report.median_error_ci_95_px is None


def test_angular_error_requires_manual_physical_inputs() -> None:
    item = ValidationObservation("T", 0.5, 0.5)
    item.add_frame((0.52, 0.50), 10.0, True)
    without_measurement = build_validation_report([item], (1920, 1080))
    with_measurement = build_validation_report(
        [item],
        (1920, 1080),
        screen_diagonal_inches=24.0,
        eye_to_screen_cm=60.0,
    )
    assert without_measurement.angular_median_error_deg is None
    assert with_measurement.angular_median_error_deg is not None
    assert with_measurement.angular_median_error_deg > 0
    assert math.isfinite(with_measurement.angular_median_error_deg)


def test_region_classification() -> None:
    assert target_region(0.5, 0.5) == "center"
    assert target_region(0.1, 0.5) == "edge"
    assert target_region(0.05, 0.08) == "corner"
    assert target_region(0.3, 0.3) == "interior"


def test_report_store_round_trip_and_latest_report(tmp_path) -> None:
    observation = ValidationObservation("T01", 0.5, 0.5)
    observation.add_frame((0.51, 0.52), 18.0, True, {"ridge": (0.51, 0.52), "linear": (0.52, 0.52)})
    report = build_validation_report([observation], (1920, 1080), calibration_model="ridge")
    store = ReportStore(tmp_path)
    store.save(report)
    restored = store.load_latest()
    assert restored is not None
    assert restored.calibration_model == "ridge"
    assert restored.points[0].target_id == "T01"
    assert restored.median_error_px == pytest.approx(report.median_error_px)
    assert "ridge" in restored.candidate_model_results


def test_summary_script_bootstraps_repository_imports_from_another_directory(tmp_path) -> None:
    observation = ValidationObservation("T01", 0.5, 0.5)
    observation.add_frame((0.51, 0.52), 18.0, True)
    report_path = ReportStore(tmp_path / "reports").save(
        build_validation_report([observation], (1280, 720))
    )
    output_path = tmp_path / "validation-summary.csv"
    script = Path(__file__).resolve().parents[1] / "scripts" / "summarize_reports.py"
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)

    result = subprocess.run(
        [sys.executable, str(script), str(report_path), "--output", str(output_path)],
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert "Exported 1 validation report" in result.stderr
    assert output_path.read_text(encoding="utf-8").startswith("file,created_at_utc,model,")


def test_report_summary_script_exports_reproducible_metrics_to_csv(tmp_path) -> None:
    observations = []
    for index, offset in enumerate((0.01, 0.02, 0.04)):
        target_x = 0.2 + index * 0.2
        observation = ValidationObservation(f"T{index + 1:02d}", target_x, 0.5)
        observation.add_frame((target_x + offset, 0.5), 18.0, True)
        observations.append(observation)
    report = build_validation_report(observations, (1000, 800), calibration_model="ridge")
    path = ReportStore(tmp_path).save(report)

    output = StringIO()
    assert export_reports([path], output) == 1
    rows = list(csv.DictReader(StringIO(output.getvalue())))
    assert rows[0]["model"] == "ridge"
    assert rows[0]["valid_targets"] == "3"
    assert rows[0]["median_error_ci_95_low_px"]
    assert rows[0]["median_error_ci_95_high_px"]
    assert rows[0]["candidate_model_results_json"] == "{}"
