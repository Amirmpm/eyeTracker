# Face Landmarker model asset

The desktop bundle expects `face_landmarker.task` in this directory. The binary
is intentionally not committed to this source repository. At build/development
time, run `python scripts/download_model.py`; it downloads the published MediaPipe
Face Landmarker task from Google's model bucket and verifies its pinned SHA-256
before making the file available to the application.

- Upstream model: [MediaPipe Face Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker)
- Upstream model URL: `https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task`
- SHA-256: `64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff`
- Model bundle size: approximately 3.8 MB
- The upstream model package is distributed under Apache License 2.0; see
  [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md) and the upstream notice.

No model downloads or external requests are made by GazePilot during normal
operation. A Windows installer and portable bundle include the verified file.
