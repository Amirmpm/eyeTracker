# Architecture

## Runtime boundaries

GazePilot is a local-first PySide6 application. The GUI creates explicit camera sessions; it does not access the webcam on startup. Each active session owns one `TrackingWorker` QThread, which owns its `cv2.VideoCapture` and MediaPipe Tasks Face Landmarker instance. Frames, landmarks, and predictions are passed to the GUI as short-lived in-memory `FramePacket` objects. No frame/image path is written to disk.

```text
Webcam
  └─ TrackingWorker (QThread)
       ├─ OpenCV capture + bounded FPS
       ├─ MediaPipe Tasks FaceLandmarker (478 landmarks / iris points)
       ├─ gaze_tracker.core.features (eyes, face, head-pose proxy)
       ├─ CalibrationModel.predict + AdaptiveSmoother
       └─ FramePacket signal → GUI preview / calibration / test / overlay

Calibration target flow → robust per-target summaries → held-target-out model comparison
  └─ numeric JSON profile (per-user app data)

Independent target flow → selected + candidate model predictions on held-out points
  └─ measured pixel errors / confidence coverage / latency → numeric JSON report
```

The vision layer does not import or call GUI code. The UI depends on stable records (`VisionResult`, `FramePacket`, `CalibrationPoint`, `CalibrationProfile`, `ValidationReport`) rather than on MediaPipe internals.

## Vision and feature pipeline

1. Camera frames are converted from BGR to RGB and passed to `FaceLandmarker.detect_for_video` with increasing monotonic timestamps.
2. The first face is used. The application reads the eye corners, upper/lower lids, iris centers, stable face-contour anchors, nose/chin, and mouth corners.
3. Each eye produces iris coordinates normalized by eye boundaries, lid aspect, center relative to the face, and a visibility/geometry quality weight. A low-quality eye contributes less; its iris coordinates are replaced with the weighted visible-eye estimate rather than allowed to produce a sudden outlier. Both-eye blinks invalidate the frame.
4. Approximate head yaw/pitch/roll comes from OpenCV `solvePnP` with a generic face model and approximate focal length. Laptop webcams usually do not expose calibrated camera intrinsics; these angles and face-scale distance cues are relative features, not physical measurements.
5. A 21-value vector combines weighted and per-eye iris positions, eyelid geometry, eye placement, head pose, face location/scale, and eye-quality weights. Non-finite vectors and frames with both eyes unavailable are excluded.
6. A heuristic quality score reflects eye visibility, face scale, and head pose. It is labelled as a tracking-confidence heuristic, never converted into an accuracy percentage.

The feature schema is versioned through the profile schema and model input dimension. When it changes, the profile schema should be bumped rather than silently reading incompatible vectors.

## Calibration and estimator selection

The 13 normalized target locations are distributed over the full monitor: a 3×3 edge/corner/center grid plus four intermediate positions. Each target accepts repeated stable frames after a settling interval. At least nine target groups must have eight stable frames apiece before fitting; the guided 13-point grid lets the user repeat weak points. Invalid frames (blink, absent face/iris, low quality) are omitted. The per-target summary uses a median vector after robust MAD-style outlier rejection.

Candidate estimators are:

- ordinary linear regression;
- standardized Ridge regression;
- degree-2 polynomial features followed by standardized Ridge;
- standardized RBF support-vector regression, wrapped for two outputs;
- a shallow, seeded multi-output Random Forest.

Model selection holds out a complete **target location** at a time (leave-one-target-out), not random adjacent frames. A small simplicity preference is used when models are within the pixel tolerance. The selected estimator is then refit on all calibration targets. Profiles store input features, targets, monitor metadata, and the selected model summary as JSON—not Python pickle—so loaded profiles are auditable and do not execute data.

A profile's calibration cross-validation error is a useful warning signal, but it is not an independent accuracy result. Independent validation uses eight different target coordinates after the model is fitted. It reports target-level bootstrap uncertainty for the median error and within-target frame spread; `scripts/summarize_reports.py` exports individual JSON results to CSV without pooling users or treating repeated sessions as independent samples.

## Coordinate and DPI handling

Model outputs are normalized to the selected monitor. At the Qt boundary, `ScreenMapping` translates normalized coordinates into the selected `QScreen.geometry()` logical coordinates, including negative origins for monitors left/above the primary display. Qt performs per-monitor DPI scaling; the report converts logical size to physical pixels using that screen's device-pixel ratio. Model targets remain normalized, so a DPI scale change by itself does not distort the fit.

Monitor identity, aspect ratio, and large geometry changes are checked before tracking/validation. A mismatch warns and recommends recalibration. The overlay is a separate transparent, topmost, click-through QWidget; it does not move the Windows pointer or synthesize input.

## Threading and failure handling

- Camera enumeration runs in its own QThread.
- Camera capture and inference run in `TrackingWorker`; the GUI consumes signals and remains responsive.
- Model comparison/refitting after calibration runs in `ModelFitWorker`.
- Camera, model-asset, landmark, and device failures are surfaced to the user; no fallback model invents a gaze point.
- Processing rate is bounded by the selected FPS setting and camera capture uses a small buffer to prefer recent frames.
- The EMA uses a velocity bypass for larger eye movements; low-confidence estimates do not update the gaze marker.

## Local storage and privacy

Settings: `%LOCALAPPDATA%/GazePilot/settings.json` on Windows. Profiles and reports are in `%LOCALAPPDATA%/GazePilot/profiles/` and `%LOCALAPPDATA%/GazePilot/reports/`, keeping calibration data in the non-roaming local profile area. Linux uses `$XDG_DATA_HOME/GazePilot` (or `~/.local/share/GazePilot`). Logs contain runtime errors and status only. Frames, face crops, and recordings are not persisted. Profiles can be individually deleted or cleared from Settings.

The model asset is downloaded only by the explicit source/build setup script. Runtime inference does not make network requests. The download script verifies a pinned SHA-256 before accepting the asset.
