# Known limitations

- GazePilot is a **webcam-based approximation**, not a commercial infrared eye tracker, medical device, or validated assistive-technology input device. It has not been independently benchmarked on a real participant cohort.
- No accuracy claim is made until a user runs the independent test. Calibration cross-validation is a fit diagnostic and can be optimistic.
- Ordinary webcams do not generally expose calibrated intrinsics. `solvePnP` head pose uses a generic face template and approximate focal length. Face scale is only a relative distance-change proxy; no physical camera-to-face distance is claimed.
- The landmark model returns eye/iris landmarks, not a physically measured pupil center or corneal reflection. Glass glare, dark lighting, small faces, eye shape, eyelid occlusion, and camera placement can reduce performance.
- One face is processed. Multi-person selection, eye-specific per-user anatomical corrections, automatic camera-intrinsic calibration, GPU acceleration, and longitudinal adaptation are not implemented.
- The test uses eight screen locations and estimates one median gaze point per location. It is useful for checking large spatial bias but is not a lab-grade benchmark protocol or a full continuous-use evaluation.
- Calibration is tied to the user's camera, sitting posture, monitor, and viewing geometry. Large changes require recalibration. Multiple monitors are selectable, but each needs its own calibration profile.
- The visible gaze dot is a click-through overlay. It does not move the system cursor, click, or provide dwell-based interaction.
- The UI and source have core automated tests, but this Linux sandbox lacks a system `libGL` needed by the installed Qt/OpenCV GUI wheels and has no webcam/Windows session. The GUI, installer, Windows DPI behavior, camera initialization, shutdown, and packaged runtime remain to be tested on supported Windows hardware.
- The `.exe` installer and portable archive are produced by the Windows GitHub Actions workflow; no release files are present in this source branch until that workflow is run.
