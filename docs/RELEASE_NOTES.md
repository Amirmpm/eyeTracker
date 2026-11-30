# Release notes

## 0.1.0 — initial engineering build

- Modular PySide6 application shell with overview, live tracking, settings, and accuracy report views.
- Local MediaPipe Tasks Face Landmarker pipeline and 21-dimensional eye/face/head-pose feature extraction.
- Guided 13-point per-person calibration; fitting requires at least nine usable target groups with eight or more stable frames each. Robust frame/outlier filtering, point review/repeat, five regressor candidates, grouped leave-one-target-out model comparison, and JSON-only profile persistence.
- Independent eight-target validation with pixel/error/coverage/latency reporting, target-bootstrap uncertainty, within-target spread, candidate-model comparison, optional user-measured visual angle, and a CSV report-summary tool.
- Adaptive smoothing, low-confidence marker suppression, multi-monitor normalized coordinate mapping, and click-through overlay.
- Local privacy-first settings/profile storage, camera selection, theme, monitor selection, startup preference, and delete-data control.
- Core automated tests, source docs, model checksum setup, and Windows PyInstaller/Inno Setup build workflow.

### Verification status

Source-level/core checks were run on CPython 3.11 in the Arena Linux workspace. A webcam was not available. The installed Qt/OpenCV GUI libraries require a system `libGL` that is absent from this workspace, and Windows packaging cannot be executed here. The Windows installer, actual camera behavior, monitor/DPI overlay, and user accuracy remain unverified. No accuracy claim is made and no GitHub Release has been published by this change.
