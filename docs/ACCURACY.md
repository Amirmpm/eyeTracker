# Accuracy and validation

GazePilot does not advertise a fixed webcam accuracy. A consumer webcam, unknown camera intrinsics, face/eye visibility, monitor geometry, seating position, and calibration quality all affect results. Accuracy must be measured for the current person and setup.

## Two different numbers

### Calibration cross-validation (fit diagnostic)

Calibration frames are first grouped by target and aggregated. Candidate regressors are compared with leave-one-calibration-target-out folds. The reported error is in physical screen pixels, using the selected monitor's dimensions and DPI ratio. Each fold tests a target location that the model in that fold did not train on. However, the same 13-point calibration set is still used for model selection, so this is **not** independent test accuracy and can be optimistic.

### Independent test (measured result)

After calibration, the application presents eight targets not present in the calibration grid:

```text
(0.16, 0.50)  (0.84, 0.50)  (0.50, 0.16)  (0.50, 0.84)
(0.34, 0.34)  (0.66, 0.34)  (0.34, 0.66)  (0.66, 0.66)
```

For each location, stable gaze estimates are collected after a settling interval and reduced to their median coordinate. The known test location is compared with that predicted coordinate. Global error summaries and the bootstrap interval use these target-level medians, so each valid location contributes one value rather than treating adjacent video frames as independent observations. No target is silently dropped from the coverage denominator; targets without a usable estimate remain visible in the report as missing.

During this validation-only mode, all calibration candidate estimators (linear, Ridge, polynomial Ridge, RBF-SVR, and Random Forest) predict the same held-out target frames. The report compares their independent-target median errors. These predictions do not change/refit the selected estimator; otherwise the same targets would no longer be an independent report for the selected model.

The report includes:

- Euclidean mean error (MAE), root mean square error (RMSE), median, and 95th percentile in physical pixels;
- horizontal and vertical mean absolute error;
- error by coarse center/interior/edge/corner region and by target;
- usable gaze-frame rate, average selected-model processing latency (excluding extra candidate-comparison work), and within-target frame-to-frame spread;
- a deterministic 95% bootstrap interval for the median target error, resampling valid target locations (shown only when at least three locations have usable estimates);
- model name and the separate calibration cross-validation result.

The bootstrap interval describes uncertainty across the valid target locations in this one session. With only eight fixed target locations, it is a rough, session-specific interval—not a guarantee about future frames, other screen locations, other users, or other sessions. Within-target spread measures temporal variation around each target's median estimate; it is not absolute accuracy. The test locations are fixed rather than randomly sampled. Do not choose or tune a model from these candidate test scores and then continue to describe the same test as independent; if the test results drive a model change, run a fresh independent test.

A validation report describes one session. It is not a population benchmark and does not establish a clinical, accessibility, or universal performance level.

## Exporting session summaries

`scripts/summarize_reports.py` exports saved JSON reports to CSV for local repeatability review:

```bash
python scripts/summarize_reports.py --directory /path/to/GazePilot/reports --output validation-summary.csv
```

With no paths or `--directory`, it reads the current user's GazePilot reports directory and writes CSV to standard output. The script lists each report separately; it does not pool people or treat repeated sessions as independent samples.

## Angular error

Angular error is optional. It is only calculated when the user supplies both a physical monitor diagonal and an eye-to-screen distance in Settings. The conversion estimates a physical error length using display diagonal and pixel diagonal, then computes the visual angle. Incorrect measurements, display scaling, or a non-native resolution will affect the result; the UI does not infer these physical values from an uncalibrated webcam.

## Interpreting tracking confidence

The live percentage is a quality heuristic based on eye visibility, face size, and approximate head pose. It is **not** the probability that the predicted point is correct. When the frame is unreliable or falls below the configured threshold, the overlay hides the point and shows a low-confidence status instead of displaying a precise-looking guess.

## Recommended repeatability procedure

1. Use the same webcam, monitor, camera height, room lighting, seating distance, and normal glasses for calibration and validation.
2. Run one independent test and keep its report.
3. Repeat calibration and the independent test after moving the camera, changing monitors/aspect ratio, changing seat distance materially, or changing strong lighting/reflections.
4. Compare multiple reports from the same setup. Do not compare cross-person results as if they were equivalent.
5. For research use, predefine participants/conditions and analyze per-person error distributions; this application is not a controlled laboratory apparatus.
