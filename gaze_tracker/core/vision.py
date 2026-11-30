"""MediaPipe Tasks Face Landmarker inference and eye/head feature extraction."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from gaze_tracker.core.data import VisionResult
from gaze_tracker.core.features import extract_gaze_features


class VisionInitializationError(RuntimeError):
    """Raised when the local landmark model or required runtime is unavailable."""


class VisionEngine:
    """One-face, CPU-capable MediaPipe Tasks processor owned by the camera thread."""

    def __init__(self, model_path: Path) -> None:
        self.model_path = Path(model_path)
        if not self.model_path.is_file():
            raise VisionInitializationError(
                "The bundled Face Landmarker model is missing. For a source checkout, "
                "run `python scripts/download_model.py`; packaged builds include it."
            )
        try:
            import mediapipe as mp
        except ImportError as exc:  # pragma: no cover - dependency diagnostic
            raise VisionInitializationError(
                "MediaPipe is not installed. Install the project dependencies first."
            ) from exc

        try:
            options = mp.tasks.vision.FaceLandmarkerOptions(
                base_options=mp.tasks.BaseOptions(model_asset_path=str(self.model_path)),
                running_mode=mp.tasks.vision.RunningMode.VIDEO,
                num_faces=1,
                min_face_detection_confidence=0.55,
                min_face_presence_confidence=0.55,
                min_tracking_confidence=0.55,
                output_face_blendshapes=False,
                output_facial_transformation_matrixes=False,
            )
            self._mp = mp
            self._landmarker = mp.tasks.vision.FaceLandmarker.create_from_options(options)
        except Exception as exc:
            raise VisionInitializationError(
                f"The local Face Landmarker model could not be initialized: {exc}"
            ) from exc
        self._last_timestamp_ms = -1

    def process(self, frame_bgr: np.ndarray, timestamp_ms: int) -> VisionResult:
        import cv2

        if frame_bgr is None or frame_bgr.ndim != 3 or frame_bgr.shape[2] != 3:
            return VisionResult(None, 0.0, 0.0, 0.0, 0.0, False, False, "Invalid camera frame")
        height, width = frame_bgr.shape[:2]
        if width < 64 or height < 64:
            return VisionResult(None, 0.0, 0.0, 0.0, 0.0, False, False, "Camera frame is too small")

        timestamp_ms = max(int(timestamp_ms), self._last_timestamp_ms + 1)
        self._last_timestamp_ms = timestamp_ms
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        mp_image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
        result = self._landmarker.detect_for_video(mp_image, timestamp_ms)
        if not result.face_landmarks:
            return VisionResult(
                features=None,
                confidence=0.0,
                eye_confidence=0.0,
                left_eye_confidence=0.0,
                right_eye_confidence=0.0,
                face_detected=False,
                blink=False,
                reason="No face detected",
            )

        landmarks = result.face_landmarks[0]
        points = np.asarray(
            [[landmark.x, landmark.y, getattr(landmark, "z", 0.0)] for landmark in landmarks],
            dtype=np.float64,
        )
        features, metadata = extract_gaze_features(points, width, height)
        confidence = float(metadata.get("confidence", 0.0))
        eye_confidence = float(metadata.get("eye_confidence", 0.0))
        blink = bool(metadata.get("blink", False))
        if blink or eye_confidence < 0.18:
            features = None
        return VisionResult(
            features=features,
            confidence=confidence,
            eye_confidence=eye_confidence,
            left_eye_confidence=float(metadata.get("left_eye_confidence", 0.0)),
            right_eye_confidence=float(metadata.get("right_eye_confidence", 0.0)),
            face_detected=True,
            blink=blink,
            reason=str(metadata.get("reason", "Stable")),
            head_pose_ypr=metadata.get("head_pose_ypr"),  # type: ignore[arg-type]
            face_box=metadata.get("face_box"),  # type: ignore[arg-type]
        )

    def close(self) -> None:
        if getattr(self, "_landmarker", None) is not None:
            self._landmarker.close()
            self._landmarker = None
