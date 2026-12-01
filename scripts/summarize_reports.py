#!/usr/bin/env python3
"""Export local GazePilot validation reports as a portable CSV summary.

This is a per-report summary tool, not a cross-user benchmark or a replacement
for the independent target-level results. It reads only JSON validation reports
and does not access the camera or calibration feature samples.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import TextIO

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gaze_tracker.config import reports_dir  # noqa: E402
from gaze_tracker.core.evaluation import ValidationReport  # noqa: E402

COLUMNS = (
    "file",
    "created_at_utc",
    "model",
    "screen_width_px",
    "screen_height_px",
    "valid_targets",
    "valid_sample_rate",
    "mean_error_px",
    "rmse_error_px",
    "median_error_px",
    "median_error_ci_95_low_px",
    "median_error_ci_95_high_px",
    "p95_error_px",
    "median_within_target_spread_px",
    "angular_median_error_deg",
    "average_latency_ms",
    "candidate_model_results_json",
)


def _format(value: float | int | None) -> str:
    return "" if value is None else f"{value:.4f}" if isinstance(value, float) else str(value)


def _paths_from_arguments(paths: list[Path], directory: Path | None) -> list[Path]:
    candidates = [directory] if directory is not None else paths
    if not candidates:
        candidates = [reports_dir()]
    result: list[Path] = []
    seen: set[Path] = set()
    for candidate in candidates:
        expanded = (
            sorted(candidate.glob("validation-*.json")) if candidate.is_dir() else [candidate]
        )
        for path in expanded:
            normalized = path.resolve()
            if normalized not in seen:
                result.append(path)
                seen.add(normalized)
    return result


def _load_report(path: Path) -> ValidationReport:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("report root must be a JSON object")
    return ValidationReport.from_dict(raw)


def _row(path: Path, report: ValidationReport) -> dict[str, str]:
    interval = report.median_error_ci_95_px
    valid_targets = sum(point.euclidean_error_px is not None for point in report.points)
    values: dict[str, str] = {
        "file": path.name,
        "created_at_utc": report.created_at,
        "model": report.calibration_model,
        "screen_width_px": str(report.screen_width_px),
        "screen_height_px": str(report.screen_height_px),
        "valid_targets": str(valid_targets),
        "valid_sample_rate": _format(report.valid_sample_rate),
        "mean_error_px": _format(report.mean_absolute_error_px),
        "rmse_error_px": _format(report.root_mean_square_error_px),
        "median_error_px": _format(report.median_error_px),
        "median_error_ci_95_low_px": _format(interval[0] if interval is not None else None),
        "median_error_ci_95_high_px": _format(interval[1] if interval is not None else None),
        "p95_error_px": _format(report.percentile_95_error_px),
        "median_within_target_spread_px": _format(report.median_within_target_spread_px),
        "angular_median_error_deg": _format(report.angular_median_error_deg),
        "average_latency_ms": _format(report.average_latency_ms),
        "candidate_model_results_json": json.dumps(
            report.candidate_model_results, sort_keys=True, separators=(",", ":")
        ),
    }
    return values


def export_reports(paths: list[Path], output: TextIO) -> int:
    writer = csv.DictWriter(output, fieldnames=COLUMNS, lineterminator="\n")
    writer.writeheader()
    valid_count = 0
    for path in paths:
        try:
            report = _load_report(path)
        except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
            print(f"Skipping {path}: {exc}", file=sys.stderr)
            continue
        writer.writerow(_row(path, report))
        valid_count += 1
    return valid_count


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Summarize GazePilot JSON validation reports as CSV."
    )
    parser.add_argument(
        "reports",
        nargs="*",
        type=Path,
        help="report JSON files or directories; defaults to the local reports folder",
    )
    parser.add_argument(
        "--directory",
        type=Path,
        help="read validation-*.json from this directory (takes precedence over positional paths)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="write CSV to this file instead of standard output",
    )
    args = parser.parse_args(argv)
    paths = _paths_from_arguments(args.reports, args.directory)
    if args.output is None:
        count = export_reports(paths, sys.stdout)
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("w", encoding="utf-8", newline="") as stream:
            count = export_reports(paths, stream)
    if count == 0:
        print("No readable validation reports found.", file=sys.stderr)
        return 1
    print(f"Exported {count} validation report(s).", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
