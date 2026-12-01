# GazePilot

**Local webcam gaze tracking for Windows desktop displays.** GazePilot combines refined facial/iris landmarks, relative eye geometry, approximate head pose, and a per-person calibration model. It shows a click-through gaze indicator on the selected monitor and includes a separate test flow that measures screen error on target locations excluded from calibration.

> **Engineering status:** Windows Actions run [46570595879](https://github.com/Amirmpm/eyeTracker/actions/runs/46570595879) passed source checks, the offscreen UI smoke test, the new pose/preview/calibration regressions, frozen-runtime health checks, portable-archive checks, and silent installer/uninstaller checks. It uploaded a verified CI artifact, but no public GitHub Release has been published and camera-based end-to-end testing is still open. The combined Actions artifact is 310,994,517 bytes (about 311 MB), not the requested ~2 MB; a standalone offline package must include the Python, Qt, vision runtimes, and landmark model. See [Windows release status](docs/WINDOWS_RELEASE.md). The Linux development sandbox has no webcam or system OpenGL runtime, and no measured accuracy claim is made.

## What it does

- Dark-first PySide6 desktop UI with overview, live tracking, preferences, and measured-accuracy report pages.
- MediaPipe **Tasks** Face Landmarker inference runs locally; no cloud calls are made during tracking.
- Feature extraction combines iris position relative to each eye, eyelid aspect, eye position, face position/scale, and approximate yaw/pitch/roll. A clearer eye can contribute when its partner is occluded; blinks and invalid frames are rejected.
- Guided 13-point calibration covers the corners, edges, center, and intermediate display regions. Fitting requires at least nine target locations with eight or more stable samples each. It collects multiple frames, rejects unstable/outlier samples, supports revisiting/repeating points, and stores feature vectors—not images.
- Candidate linear, Ridge, second-order polynomial Ridge, RBF-SVR, and Random Forest models are compared with leave-one-calibration-target-out cross-validation. The held-out calibration score is clearly identified as a fit diagnostic, not independent accuracy.
- Eight additional test locations are used for independent validation. All calibration candidates are also compared on these held-out locations; the test results are reported but do not refit the selected model. Reports include Euclidean MAE/RMSE/median/95th-percentile error, horizontal/vertical and regional error, valid sample rate, processing latency, within-target spread, and a target-bootstrap interval for the median error (when at least three test targets have usable estimates). The interval is a rough, session-specific uncertainty range over the fixed test locations—not a population or future-performance guarantee. Optional screen diagonal and eye-to-screen distance enable an approximate angular-error calculation.
- Normalized monitor coordinates are mapped through Qt's per-monitor logical geometry and device-pixel ratio, including monitors with negative desktop origins. The overlay is visual only; it does not move or capture the OS pointer.
- Settings include camera, resolution, processing rate, confidence threshold, smoothing, indicator color/size/trail, monitor, light/dark theme, local profile management, optional physical measurements, and Windows sign-in startup.
- Calibration profiles and reports are JSON in the user's application-data directory. Webcam images are kept in memory only and are not saved.

## Technology research and selection

The goal was a maintainable, offline-capable desktop stack with an explicit path from landmarks to measurable display error:

| Area | Choice | Rationale and caveat |
| --- | --- | --- |
| Face/eye landmarks | MediaPipe Tasks **Face Landmarker** | Current Tasks API is used rather than the deprecated legacy `mp.solutions.face_mesh` API. The packaged task bundle provides refined facial landmarks including iris points. Model asset is pinned by SHA-256 and included by the Windows build. |
| Eye/head features | NumPy + OpenCV | Iris-in-eye coordinates, eyelid geometry, eye visibility, face scale/position, and `solvePnP`-based approximate head pose are combined. Consumer webcams usually do not provide calibrated intrinsics, so pose and distance cues are approximate, not metrology. |
| Personalized mapping | scikit-learn | Several estimators are compared with each calibration target held out as a group. Frames from one fixation are aggregated before model selection to reduce temporal leakage. A separate post-fit test remains the accuracy measurement. |
| Desktop UI | PySide6 / Qt Widgets | Native desktop windows, fullscreen flows, per-monitor screen geometry, and a small dependency surface. PySide6's LGPL/GPL/commercial licensing terms must be reviewed for the intended redistribution model. |
| Windows packaging | PyInstaller on Windows + Inno Setup | PyInstaller creates a self-contained onedir portable build; Inno Setup wraps it with Start Menu/Desktop shortcuts and an uninstaller. Packaging is done on Windows because PyInstaller is not a reliable cross-compiler for Windows from Linux. |

References:

- [MediaPipe Face Landmarker documentation](https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker)
- [MediaPipe Tasks Python package](https://pypi.org/project/mediapipe/)
- [OpenCV `solvePnP` pose estimation](https://docs.opencv.org/4.x/d5/d1f/calib3d_solvePnP.html)
- [scikit-learn grouped cross-validation](https://scikit-learn.org/stable/modules/cross_validation.html#cross-validation-iterators-for-grouped-data)
- [Qt for Python / PySide6](https://doc.qt.io/qtforpython-6/)
- [PyInstaller](https://pyinstaller.org/en/stable/)
- [Inno Setup](https://jrsoftware.org/isinfo.php)

The selected dependency set is pinned in `requirements.txt` and `pyproject.toml`. A development dependency-resolution check was run on CPython 3.11 in this sandbox; see [release and platform verification](docs/WINDOWS_RELEASE.md) for the Windows status. Notices and model attribution are in [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).

## Quick start from source

Requires 64-bit Python 3.11, a webcam, and the local Face Landmarker model asset. Normal operation is offline; the one-time model setup below downloads the published model and verifies its checksum.

### Windows PowerShell

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
python scripts\download_model.py
python -m gaze_tracker
```

On Linux/macOS, activate `.venv` with the platform's normal command and use the same `pip install`, model setup, and `python -m gaze_tracker` commands. On minimal Linux systems, Qt/OpenCV may also need the system OpenGL runtime (`libGL`) installed.

To confirm installed packages and model integrity:

```powershell
python -m gaze_tracker.app --healthcheck
```

## First session

1. Open **Settings**, choose the webcam and the monitor where the gaze marker should appear. Rescan cameras if the list is stale.
2. Sit in your normal position with your normal glasses on. Avoid strong reflections, keep both eyes in view, and use steady, comfortable lighting.
3. Choose **Start calibration**. Follow each of the 13 targets with your eyes, not by leaning toward the screen. You may repeat a point or go back to a previous one.
4. Save the local profile. The selected model and grouped cross-validation result describe the calibration fit only.
5. Choose **Start tracking** for the floating indicator, or **Accuracy report → Run independent test** to measure results on eight different target locations.
6. Recalibrate after moving the webcam, changing monitor/aspect ratio, changing seating distance substantially, or seeing persistent low-confidence frames.

Detailed steps are in [`docs/USER_GUIDE.md`](docs/USER_GUIDE.md).

## Tests and development

```bash
python -m pytest -q
ruff check .
ruff format --check .
```

The automated tests cover robust sample filtering, calibration model selection and persistence, head/eye feature validity, coordinate/DPI transforms, temporal smoothing, independent-report statistics, uncertainty intervals, and CSV export. To summarize saved reports without uploading data, run `python scripts/summarize_reports.py --output validation-summary.csv`. Tests do **not** replace webcam, monitor, or real-user accuracy testing.

## Windows release

Build on a Windows 10/11 x64 machine with Python 3.11 and Inno Setup installed:

```powershell
.\scripts\build_windows.ps1
```

Outputs are written to `dist/`:

- `GazePilot-Setup-0.1.0-win-x64.exe`
- `GazePilot-portable-0.1.0-win-x64.zip`
- `SHA256SUMS.txt`

The GitHub Actions workflow `.github/workflows/build-windows.yml` runs source checks and an offscreen Qt window smoke test, builds the Windows app, checks the frozen runtime/model, smoke-tests silent installation and uninstallation, and uploads artifacts. Pushing a `v*` version tag also creates a GitHub Release with installer, portable archive, and checksums. This repository has **not** published a release from the current branch. See [`docs/WINDOWS_RELEASE.md`](docs/WINDOWS_RELEASE.md) for what remains to verify on real Windows hardware.

## Architecture

```text
gaze_tracker/
  app.py                 Entry point, packaged resources, logging, health check
  config.py              Settings and per-user data paths
  core/
    vision.py            MediaPipe Tasks inference (camera-thread owned)
    features.py          Eye/iris, face, and approximate head-pose features
    worker.py            Camera/vision, model-fit, and camera-scan threads
    calibration.py       Outlier filtering, model comparison, JSON profile store
    filtering.py         Confidence-aware adaptive EMA
    screen.py            Normalized-to-monitor/DPI coordinate mapping
    evaluation.py        Independent test metrics and local report store
  ui/
    main_window.py       App shell, camera/session/profile orchestration
    pages.py             Overview, live view, settings, accuracy report
    flows.py             Fullscreen calibration/test targets and click-through overlay
    widgets.py, styles.py Design system and visualizations
scripts/                 Model verification, icon generation, Windows build
installer/               Inno Setup definition and version resource
models/                  Model download/checksum notice; binary added at build time
tests/                   Automated core tests
```

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md), [`docs/ACCURACY.md`](docs/ACCURACY.md), and [`docs/KNOWN_LIMITATIONS.md`](docs/KNOWN_LIMITATIONS.md).
