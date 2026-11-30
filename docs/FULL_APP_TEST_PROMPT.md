# Copy/paste prompt for an external Windows QA agent

You are the QA agent for **GazePilot**, a local webcam-based desktop gaze-tracking app. Test the current code on Windows and return reproducible findings. **Do not change source files, commit, publish, or create a release.** Your role is testing only.

## Test environment and safety

1. Check out commit `8921d08a8c7f8a5453024c2b27b5a23c74130dd2` from branch `arena/25b9fb75-eyetracker`, then report the exact commit SHA. This is the source revision used to build the current CI artifact.
2. Use 64-bit Windows 10 or 11 and CPython 3.11. Record Windows build, Python version, display resolution/scaling, camera model, and whether the app was run from source or the packaged CI artifact.
3. The attached screenshot shows the fullscreen calibration introduction (“Give your screen a moment of focus…”, 13 points). The user reports that the app freezes there. Reproduce this first and identify the exact action/state where progress stops.
4. Protect privacy: never save or upload webcam frames or face recordings. Screenshots/video must show only the app UI; crop or blur any live camera preview or personal information. Do not post logs containing personal paths publicly.

## Setup and baseline

From a clean checkout, create a Python 3.11 virtual environment, install `requirements-dev.txt`, and run:

```powershell
python -m pip check
python scripts\download_model.py
python -m gaze_tracker.app --healthcheck
python -m pytest -q
python scripts\smoke_ui.py
```

Record each command’s exit code and relevant output. Launch source mode with `python -m gaze_tracker`. If the health check fails, stop and report the exact missing dependency/model error before attempting the functional tests.

The current GitHub Actions artifact is `GazePilot-Windows-x64` from run [46524701602](https://github.com/Amirmpm/eyeTracker/actions/runs/46524701602), built from commit `8921d08`. CI passed its frozen-runtime, portable-archive, and silent installer/uninstaller checks, but this does not replace your webcam and end-to-end QA. Test this exact artifact separately from source mode; older artifacts may contain stale or unverified code. The combined Actions archive is 311,002,096 bytes and expires on 2026-12-30; record the actual on-disk sizes of the installer, portable ZIP, extracted folder, executable, and model. Do not publish or call it a public release. The requested ~2 MB *standalone* release is not achievable with the bundled Python, Qt, OpenCV, MediaPipe, scikit-learn, and model; report sizes rather than stripping runtime dependencies.

## Required functional tests

### A. Calibration freeze reproduction

1. Open the app, choose a working camera, and start calibration.
2. On the intro screen shown in the screenshot, wait up to 60 seconds and test the expected start/continue interaction. Record whether a target appears, the visible progress, and whether the window accepts mouse/keyboard input.
3. If it advances, follow all 13 targets in order while seated normally. Stay on each target until accepted; allow natural blinking and do not lean toward the monitor. Record target index, elapsed time, acceptance/rejection messages, and whether the UI remains responsive.
4. Test repeat/previous-target controls, cancel/back, completion, model fitting, save, and return to the main window. Try one intentionally unstable fixation to verify the app explains rejection rather than hanging.
5. Close and reopen the app; confirm the profile remains available and can be selected/recovered. Delete a test profile and confirm the UI remains consistent.

### B. Settings and tracking

Check these options one at a time, save, leave the page, reopen Settings, and confirm the values persist and visibly affect behavior where applicable. Confirm the new default/accent color is blue, and that an old `#66E2C2` mint setting migrates to blue:

- camera selection and Rescan;
- capture resolution and processing rate;
- confidence threshold and smoothing;
- indicator color, size, trail, and selected monitor;
- light/dark theme and Windows sign-in startup setting (verify the stored toggle without enabling startup permanently).

Start tracking with the calibrated profile. Verify live status/preview, pause, resume, stop, monitor selection, and clean worker shutdown. Also check a no-camera or busy-camera error if safe to do so; it should explain recovery without freezing the UI.

### C. Independent validation and report export

Run the separate eight-location validation without changing the saved calibration. Verify progress, report generation, stale-report clearing/re-run behavior, persistence after restart, and CSV export using `scripts\summarize_reports.py`. Confirm the report distinguishes independent test results from calibration fit diagnostics and does not overstate accuracy.

### D. Exit and data handling

Close during idle, tracking, and any cancellable flow. Note hangs/timeouts, orphan camera use, or worker threads left running. Confirm only settings/profile/report data and limited runtime logs persist; no image/video file is written. For Windows logs, inspect `%LOCALAPPDATA%\GazePilot\logs\GazePilot.log` locally and redact usernames or private paths from the report.

## Return format

Return a concise test report with:

- environment and exact commit SHA;
- a PASS / FAIL / BLOCKED table for each command and test section above;
- numbered reproduction steps for every failure, expected vs. observed result, time to failure, and whether it reproduces on each run;
- exact exception/traceback and relevant redacted log excerpt for crashes/freezes;
- screenshots cropped to the app UI only, if needed to show the failure;
- source-mode vs. packaged-artifact differences and measured sizes;
- the three highest-priority bugs, without proposing unverified fixes.

Do not claim calibration accuracy from a successful UI run; this is a functional test, not an independent accuracy study.