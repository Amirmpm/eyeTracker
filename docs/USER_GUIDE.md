# User guide

## Set up and privacy

GazePilot requests the webcam only when a calibration, live tracking, or validation session starts, or when you explicitly press **Rescan** in Settings. Rescanning briefly opens candidate devices to check them. Windows may show its camera privacy indicator or ask permission. Image processing happens on the device. Frames remain transient in memory and camera images are not saved. Settings, numeric calibration features, optional validation reports, and limited runtime error/status logs are stored under your local (non-roaming) GazePilot application-data directory. Settings, profile, and report JSON files are not encrypted by GazePilot, so protect access to your Windows account/device.

If you are using a source checkout, install the requirements and run `python scripts/download_model.py` once. The Windows installer and portable archive are intended to bundle this model and work without a Python install or runtime model download.

## Choose camera and monitor

1. Open **Settings**.
2. Select the webcam. **Rescan** probes camera indices 0–5 and may briefly activate each camera. Stop an active session before scanning.
3. Choose a capture size. Use 1280×720 when available; 960×540 or 640×480 can help on a low-power laptop.
4. Choose the monitor where you will calibrate and see the gaze marker. Calibration profiles are associated with a monitor and its display geometry.
5. Optional: enter the monitor's physical diagonal and your approximate eye-to-screen distance. These are used only for angular-error estimation.
6. Save preferences.

## Calibrate

1. Choose **Overview → Start calibration**.
2. Sit at your usual distance, center your face comfortably in the camera view, and keep normal glasses/contacts in place.
3. Choose **Begin calibration**. Follow each dot with your eyes. Keep your head relaxed; do not try to hold your eyes unnaturally wide.
4. The app collects stable frames and rejects blinks and poor-quality frames. If a point is poor, use **Repeat this point** or **Previous** to redo it. At least nine target locations need eight or more stable frames each; the guided grid contains thirteen locations.
5. At the end, review the point counts and repeat any weak location. Save a profile name. Model fitting runs in the background.
6. The fitted model and calibration cross-validation estimate are shown separately from independent accuracy.

Aim for a clear face, even lighting, no bright reflection on glasses, and a steady webcam. If many points collect fewer than eight stable frames, repeat after correcting the lighting or camera position.

## Live tracking

Choose **Start tracking**. The live page shows the unrecorded webcam preview, face/eye quality, FPS, processing latency, approximate head pose, confidence heuristic, and a normalized monitor view. If enabled, a floating click-through dot appears on the selected monitor. It is an overlay only and does not move the mouse pointer.

- **Pause** stops gaze inference and hides the point; the camera device stays open until you stop the session.
- **Stop tracking** closes the camera session and removes the overlay.
- Low confidence, a blink, lost face, or poor eye visibility hides the marker. Face the monitor and wait for stable tracking rather than trusting a hidden estimate.
- Use **Recalibrate** if the camera, monitor, lighting, or seating position changed significantly.

## Measure accuracy

After calibration, open **Accuracy report → Run independent test**. Follow the eight new targets. The report gives the actual pixel error measured on those targets for this session, valid-frame rate, latency, regional error, within-target spread, and (when at least three targets are valid) a target-bootstrap interval for the median error. Missing estimates remain visible as low test coverage. Enter physical monitor size and eye distance in Settings if you want an approximate angle in degrees.

The uncertainty interval is conditional on the small set of fixed test locations; it is not a guarantee for other locations, sessions, or users. Within-target spread is frame variation, not absolute accuracy. The calibration model's held-out target estimate is not the same as this independent report. Neither is a universal accuracy guarantee.

## Manage profiles and data

Settings lists saved local calibration profiles. Select another profile to load it, delete one profile, or choose **Delete all calibration data** to remove all saved profiles and validation reports. The profile file stores numeric feature samples and monitor metadata only—not images or video.

The dark theme is the default; a light theme is available. On Windows, **Launch GazePilot when I sign in** writes/removes a per-user startup entry and does not require administrator rights.

## Troubleshooting

- **Camera cannot open:** close other video-call/recording applications, check Windows Settings → Privacy & security → Camera, then rescan. Some webcams expose only one working index.
- **Model missing:** source builds need `python scripts/download_model.py`; the Windows package is expected to include it.
- **Face/eyes not found:** improve front lighting, remove glare, move slightly closer, avoid cropping the forehead/chin, and make sure the camera is not blocked.
- **Frequent low confidence:** reduce strong head turns, hold a stable distance, clean the camera lens, or lower the confidence threshold slightly. A lower threshold trades conservative coverage for more estimates.
- **Indicator not at the correct monitor:** confirm the selected display, re-run calibration after a monitor/DPI/aspect change, and verify Windows display scaling. GazePilot uses Qt logical geometry and monitor DPI ratio.
- **Profile warns about a changed monitor:** recalibrate on the selected display. Using an old profile is possible only after explicit confirmation and may be inaccurate.
