"""Threaded webcam capture, landmark inference, prediction, and camera probing."""

from __future__ import annotations

import sys
import threading
import time
from collections import deque
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from gaze_tracker.config import AppSettings
from gaze_tracker.core.calibration import CalibrationModel, CalibrationProfile
from gaze_tracker.core.data import FramePacket
from gaze_tracker.core.filtering import AdaptiveResolutionController, AdaptiveSmoother
from gaze_tracker.core.vision import VisionEngine, VisionInitializationError


def _camera_backends(cv2: object) -> list[int]:
    if sys.platform == "win32":
        return [cv2.CAP_DSHOW, cv2.CAP_MSMF, cv2.CAP_ANY]  # type: ignore[attr-defined]
    return [cv2.CAP_ANY]  # type: ignore[attr-defined]


def _open_camera(cv2: object, index: int):
    for backend in _camera_backends(cv2):
        capture = cv2.VideoCapture(index, backend)  # type: ignore[attr-defined]
        if capture.isOpened():
            return capture
        capture.release()
    return cv2.VideoCapture(index)  # type: ignore[attr-defined]


class TrackingWorker(QThread):
    """Runs camera and computer vision away from the UI thread."""

    frame_ready = Signal(object)
    camera_ready = Signal(str)
    error = Signal(str)
    state_changed = Signal(str)

    def __init__(
        self,
        camera_index: int,
        model_path: Path,
        settings: AppSettings,
        calibration_model: CalibrationModel | None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.model_path = Path(model_path)
        self._settings = replace(settings)
        self._camera_index = int(camera_index)
        self._model = calibration_model
        self._lock = threading.RLock()
        self._paused = False
        self._evaluation_mode = False
        self._frame_id = 0
        self._smoother = AdaptiveSmoother(settings.smoothing)

    def update_settings(self, settings: AppSettings) -> None:
        with self._lock:
            self._settings = replace(settings)

    def replace_model(self, model: CalibrationModel | None) -> None:
        with self._lock:
            self._model = model
            self._smoother.reset()

    def set_paused(self, paused: bool) -> None:
        with self._lock:
            self._paused = bool(paused)
            if paused:
                self._smoother.reset()
        self.state_changed.emit("paused" if paused else "tracking")

    def set_evaluation_mode(self, enabled: bool) -> None:
        with self._lock:
            self._evaluation_mode = bool(enabled)

    def request_stop(self) -> None:
        self.requestInterruption()

    def run(self) -> None:  # noqa: C901 - keeps camera lifetime explicit in one method
        capture = None
        engine = None
        try:
            import cv2

            engine = VisionEngine(self.model_path)
            capture = _open_camera(cv2, self._camera_index)
            if not capture.isOpened():
                raise RuntimeError(
                    f"Camera {self._camera_index} could not be opened. Check the webcam, "
                    "Windows camera privacy permission, and other apps using the camera."
                )
            with self._lock:
                settings = replace(self._settings)
            capture.set(cv2.CAP_PROP_FRAME_WIDTH, settings.camera_width)
            capture.set(cv2.CAP_PROP_FRAME_HEIGHT, settings.camera_height)
            capture.set(cv2.CAP_PROP_FPS, settings.processing_fps)
            try:
                capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            except cv2.error:
                pass
            actual_width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH) or settings.camera_width)
            actual_height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT) or settings.camera_height)
            self.camera_ready.emit(
                f"Camera {self._camera_index} connected · {actual_width} × {actual_height}"
            )
            self.state_changed.emit("tracking")

            recent_times: deque[float] = deque(maxlen=36)
            resolution_controller = AdaptiveResolutionController(minimum_scale=0.50)
            inference_scale = 1.0
            last_timestamp_ms = 0
            last_successful_gaze = time.monotonic()
            failed_reads = 0
            while not self.isInterruptionRequested():
                with self._lock:
                    settings = replace(self._settings)
                    model = self._model
                    paused = self._paused
                    evaluation_mode = self._evaluation_mode
                self._smoother.configure(settings.smoothing)
                loop_started = time.perf_counter()
                ok, frame = capture.read()
                if not ok or frame is None:
                    failed_reads += 1
                    if failed_reads >= 12:
                        raise RuntimeError(
                            "The camera stopped returning frames. Reconnect it and retry."
                        )
                    time.sleep(0.03)
                    continue
                failed_reads = 0
                self._frame_id += 1
                captured_at = time.monotonic()
                now_ms = max(int(captured_at * 1000), last_timestamp_ms + 1)
                last_timestamp_ms = now_ms

                if paused:
                    # Capture continues only to keep camera/device state stable;
                    # no face detection or gaze prediction is performed.
                    time.sleep(max(0.002, 1.0 / max(settings.processing_fps, 1)))
                    continue

                processing_started = time.perf_counter()
                frame_height, frame_width = frame.shape[:2]
                minimum_scale = max(480.0 / frame_width, 360.0 / frame_height)
                effective_scale = max(inference_scale, min(minimum_scale, 1.0))
                if effective_scale < 0.995:
                    processing_frame = cv2.resize(
                        frame,
                        (
                            max(1, round(frame_width * effective_scale)),
                            max(1, round(frame_height * effective_scale)),
                        ),
                        interpolation=cv2.INTER_AREA,
                    )
                else:
                    processing_frame = frame
                result = engine.process(processing_frame, now_ms)
                gaze = None
                if (
                    model is not None
                    and result.features is not None
                    and not result.blink
                    and result.confidence >= settings.min_confidence
                ):
                    raw = model.predict(result.features)
                    if raw is not None:
                        gaze = self._smoother.update(raw, result.confidence, captured_at)
                        last_successful_gaze = captured_at
                if gaze is None and captured_at - last_successful_gaze > 0.65:
                    self._smoother.reset()

                latency_ms = (time.perf_counter() - processing_started) * 1000.0
                inference_scale = resolution_controller.update(latency_ms, settings.processing_fps)
                candidate_gazes = {}
                candidate_started = time.perf_counter()
                if model is not None and result.features is not None and evaluation_mode:
                    candidate_gazes = model.predict_candidates(result.features)
                candidate_evaluation_ms = (time.perf_counter() - candidate_started) * 1000.0
                recent_times.append(time.perf_counter())
                if len(recent_times) > 1:
                    span = recent_times[-1] - recent_times[0]
                    fps = (len(recent_times) - 1) / span if span > 1e-6 else 0.0
                else:
                    fps = 0.0
                packet = FramePacket(
                    frame_id=self._frame_id,
                    image=frame,
                    features=result.features,
                    confidence=result.confidence,
                    eye_confidence=result.eye_confidence,
                    left_eye_confidence=result.left_eye_confidence,
                    right_eye_confidence=result.right_eye_confidence,
                    face_detected=result.face_detected,
                    blink=result.blink,
                    reason=result.reason,
                    fps=float(fps),
                    latency_ms=float(latency_ms),
                    gaze=gaze,
                    head_pose_ypr=result.head_pose_ypr,
                    face_box=result.face_box,
                    created_at=captured_at,
                    metadata={
                        "inference_scale": effective_scale,
                        "adaptive_resolution": effective_scale < 0.995,
                        "candidate_gazes": candidate_gazes,
                        "candidate_evaluation_ms": candidate_evaluation_ms,
                    },
                )
                self.frame_ready.emit(packet)

                target_period = 1.0 / max(settings.processing_fps, 1)
                remaining = target_period - (time.perf_counter() - loop_started)
                if remaining > 0:
                    time.sleep(remaining)
        except VisionInitializationError as exc:
            self.error.emit(str(exc))
        except Exception as exc:
            self.error.emit(str(exc))
        finally:
            if engine is not None:
                try:
                    engine.close()
                except Exception:
                    pass
            if capture is not None:
                try:
                    capture.release()
                except Exception:
                    pass
            self.state_changed.emit("stopped")


class ModelFitWorker(QThread):
    """Train/compare calibration estimators without blocking the GUI thread."""

    completed = Signal(object, object)
    failed = Signal(str)

    def __init__(
        self,
        profile: CalibrationProfile,
        screen_size_px: tuple[int, int],
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.profile = profile
        self.screen_size_px = screen_size_px

    def run(self) -> None:
        try:
            model = CalibrationModel(self.profile.points, self.screen_size_px).fit()
            model.fill_profile_summary(self.profile)
            self.completed.emit(self.profile, model)
        except Exception as exc:
            self.failed.emit(str(exc))


class CameraScanWorker(QThread):
    """Enumerate a small range of webcam indices without blocking the GUI."""

    completed = Signal(object)
    failed = Signal(str)

    def __init__(self, limit: int = 6, parent=None) -> None:
        super().__init__(parent)
        self.limit = max(1, min(int(limit), 16))

    def run(self) -> None:
        devices: list[tuple[int, str]] = []
        try:
            import cv2

            for index in range(self.limit):
                if self.isInterruptionRequested():
                    break
                capture = _open_camera(cv2, index)
                try:
                    if capture.isOpened():
                        ok, frame = capture.read()
                        if ok and frame is not None:
                            height, width = frame.shape[:2]
                            devices.append((index, f"Camera {index} · {width} × {height}"))
                finally:
                    capture.release()
            self.completed.emit(devices)
        except Exception as exc:
            self.failed.emit(f"Camera scan failed: {exc}")
