"""Face-landmark feature engineering for person-specific gaze calibration.

The feature vector deliberately combines iris-in-eye coordinates, eyelid
geometry, eye placement, face scale/position, and an approximate head pose. It
is not a universal gaze model: the calibrated mapping is personalized to the
user, camera, and selected monitor.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

try:
    import cv2
except ImportError:  # pragma: no cover - exercised by dependency diagnostics
    cv2 = None  # type: ignore[assignment]


@dataclass(frozen=True, slots=True)
class EyeGeometry:
    iris_u: float
    iris_v: float
    aspect: float
    center_x: float
    center_y: float
    quality: float


# MediaPipe Face Landmarker / Face Mesh topology indices. The task model returns
# 478 landmarks; 468–477 are the refined iris landmarks.
_EYES = (
    # corner A, corner B, upper lid, lower lid, iris center
    (33, 133, 159, 145, 468),
    (362, 263, 386, 374, 473),
)
_POSE_LANDMARKS = (1, 152, 33, 263, 61, 291)
# Approximate facial anchor points in OpenCV camera coordinates: +x right,
# +y down, and +z away from the camera. Keeping the model in this coordinate
# convention makes a frontal face solve to an approximately identity rotation;
# the older y-up/z-toward-camera model introduced a 180-degree baseline flip.
_POSE_MODEL_POINTS = np.asarray(
    [
        (0.0, 0.0, 0.0),
        (0.0, 330.0, 65.0),
        (-225.0, -170.0, 135.0),
        (225.0, -170.0, 135.0),
        (-150.0, 150.0, 125.0),
        (150.0, 150.0, 125.0),
    ],
    dtype=np.float64,
)
_POSE_MAX_ANGLE_DEGREES = np.asarray((85.0, 85.0, 60.0), dtype=np.float64)
_POSE_MAX_REPROJECTION_ERROR_RATIO = 0.08


def _clip(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return float(np.clip(value, low, high))


def _eye_geometry(
    points: np.ndarray, indices: tuple[int, ...], face: tuple[float, ...]
) -> EyeGeometry:
    corner_a, corner_b, upper, lower, iris = indices
    a = points[corner_a, :2]
    b = points[corner_b, :2]
    top = points[upper, :2]
    bottom = points[lower, :2]
    pupil = points[iris, :2]

    width = float(np.linalg.norm(b - a))
    eye_height = float(np.linalg.norm(bottom - top))
    if width <= 1e-6 or eye_height <= 1e-6:
        return EyeGeometry(0.5, 0.5, 0.0, 0.5, 0.5, 0.0)

    left_x = min(float(a[0]), float(b[0]))
    upper_y = min(float(top[1]), float(bottom[1]))
    iris_u = (float(pupil[0]) - left_x) / width
    iris_v = (float(pupil[1]) - upper_y) / eye_height
    aspect = eye_height / width
    center_x = (float((a[0] + b[0]) * 0.5) - face[0]) / max(face[2], 1e-6)
    center_y = (float((top[1] + bottom[1]) * 0.5) - face[1]) / max(face[3], 1e-6)

    # Landmark coordinates are normalized to the full image. Gently reduce the
    # contribution of an eye when its iris is outside the eyelid contour or its
    # shape is implausible. A single usable eye can still support a low-confidence
    # prediction; a blink in both eyes invalidates the frame entirely.
    quality = 1.0
    if iris_u < -0.12 or iris_u > 1.12 or iris_v < -0.65 or iris_v > 1.65:
        quality *= 0.18
    if aspect < 0.115:
        quality *= 0.12
    elif aspect > 0.78:
        quality *= 0.35
    if not np.isfinite((iris_u, iris_v, aspect, center_x, center_y)).all():
        quality = 0.0
    return EyeGeometry(
        iris_u=float(np.clip(iris_u, -0.25, 1.25)),
        iris_v=float(np.clip(iris_v, -0.75, 1.75)),
        aspect=float(np.clip(aspect, 0.0, 1.0)),
        center_x=float(center_x),
        center_y=float(center_y),
        quality=_clip(quality),
    )


def estimate_head_pose(
    landmarks: np.ndarray, image_width: int, image_height: int
) -> tuple[float, float, float] | None:
    """Estimate yaw, pitch, roll in degrees using approximate camera intrinsics.

    Most laptop webcams do not expose calibrated intrinsics. The returned pose
    is consequently a relative head-motion cue, not a metrology-grade pose or
    distance measurement.
    """
    if cv2 is None or len(landmarks) <= max(_POSE_LANDMARKS):
        return None
    image_points = landmarks[np.asarray(_POSE_LANDMARKS), :2].astype(np.float64).copy()
    image_points[:, 0] *= image_width
    image_points[:, 1] *= image_height
    focal = float(image_width) * 1.15
    camera_matrix = np.asarray(
        [
            [focal, 0.0, image_width / 2.0],
            [0.0, focal, image_height / 2.0],
            [0.0, 0.0, 1.0],
        ],
        dtype=np.float64,
    )
    try:
        ok, rotation_vector, translation_vector = cv2.solvePnP(
            _POSE_MODEL_POINTS,
            image_points,
            camera_matrix,
            np.zeros((4, 1), dtype=np.float64),
            flags=cv2.SOLVEPNP_ITERATIVE,
        )
        if not ok:
            return None
        rotation, _ = cv2.Rodrigues(rotation_vector)
        translation = np.asarray(translation_vector, dtype=np.float64).reshape(3)
        camera_points = (_POSE_MODEL_POINTS @ rotation.T) + translation
        if not np.isfinite(camera_points).all() or np.any(camera_points[:, 2] <= 1e-3):
            return None

        projected_points, _ = cv2.projectPoints(
            _POSE_MODEL_POINTS,
            rotation_vector,
            translation_vector,
            camera_matrix,
            np.zeros((4, 1), dtype=np.float64),
        )
        reprojection_errors = np.linalg.norm(projected_points.reshape(-1, 2) - image_points, axis=1)
        max_error = max(image_width, image_height) * _POSE_MAX_REPROJECTION_ERROR_RATIO
        if (
            not np.isfinite(reprojection_errors).all()
            or float(np.sqrt(np.mean(np.square(reprojection_errors)))) > max_error
        ):
            return None

        singular = math.sqrt(rotation[0, 0] ** 2 + rotation[1, 0] ** 2)
        if singular > 1e-6:
            pitch = math.atan2(rotation[2, 1], rotation[2, 2])
            yaw = math.atan2(-rotation[2, 0], singular)
            roll = math.atan2(rotation[1, 0], rotation[0, 0])
        else:
            pitch = math.atan2(-rotation[1, 2], rotation[1, 1])
            yaw = math.atan2(-rotation[2, 0], singular)
            roll = 0.0
        pose_array = np.asarray(
            tuple(math.degrees(value) for value in (yaw, pitch, roll)), dtype=np.float64
        )
        if not np.isfinite(pose_array).all() or np.any(
            np.abs(pose_array) > _POSE_MAX_ANGLE_DEGREES
        ):
            return None
        return tuple(float(value) for value in pose_array)
    except (cv2.error, ValueError, np.linalg.LinAlgError):
        return None


def extract_gaze_features(
    landmarks: np.ndarray, image_width: int, image_height: int
) -> tuple[np.ndarray | None, dict[str, object]]:
    """Return a finite 21D feature vector and human-readable quality metadata."""
    points = np.asarray(landmarks, dtype=np.float64)
    if points.ndim != 2 or points.shape[1] < 2 or points.shape[0] < 478:
        return None, {"reason": "Iris landmarks are unavailable", "blink": False}
    if image_width < 2 or image_height < 2 or not np.isfinite(points[:, :2]).all():
        return None, {"reason": "Invalid frame geometry", "blink": False}

    # Use the stable facial contour rather than an image-wide box; the face scale
    # feature is also a useful proxy for distance changes after calibration.
    contour_ids = np.asarray([10, 152, 234, 454, 127, 356], dtype=int)
    contour = points[contour_ids, :2]
    x0, y0 = np.min(contour, axis=0)
    x1, y1 = np.max(contour, axis=0)
    face_w = float(max(x1 - x0, 1e-6))
    face_h = float(max(y1 - y0, 1e-6))
    face = (float(x0), float(y0), face_w, face_h)
    face_cx, face_cy = float((x0 + x1) * 0.5), float((y0 + y1) * 0.5)

    left, right = [_eye_geometry(points, eye_ids, face) for eye_ids in _EYES]
    blinking = left.aspect < 0.115 and right.aspect < 0.115
    qualities = np.asarray([left.quality, right.quality], dtype=np.float64)
    iris_values = np.asarray(
        [[left.iris_u, left.iris_v], [right.iris_u, right.iris_v]], dtype=np.float64
    )
    if float(qualities.sum()) > 1e-6:
        combined = np.average(iris_values, axis=0, weights=qualities)
    else:
        combined = np.asarray([0.5, 0.5], dtype=np.float64)

    # If one eye is occluded or closed, replace its unstable iris coordinates
    # with the visible eye's estimate and retain its low quality weight. This
    # avoids large jumps while preserving a meaningful contribution from the
    # other eye.
    usable = qualities >= 0.18
    normalized_iris = iris_values.copy()
    for index in range(2):
        if not usable[index]:
            normalized_iris[index] = combined

    pose = estimate_head_pose(points, image_width, image_height)
    pose_values = np.zeros(3, dtype=np.float64)
    # An unavailable/implausible pose should not be treated as neutral. Keep a
    # low quality score so strict confidence settings can distinguish it from a
    # valid frontal estimate.
    pose_quality = 0.20
    if pose is not None:
        pose_values = np.asarray(pose, dtype=np.float64)
        yaw, pitch, roll = np.abs(pose_values)
        pose_quality = _clip(
            1.0
            - max(
                (yaw - 25.0) / 55.0,
                (pitch - 22.0) / 50.0,
                (roll - 28.0) / 70.0,
            )
        )
        pose_quality = max(0.20, pose_quality)

    # Confidence is a quality heuristic, not a calibrated probability. An eye
    # disappearing reduces confidence but does not hard-fail when its partner is
    # still visible.
    eye_quality = float((qualities.max() + 0.35 * qualities.min()) / 1.35)
    face_quality = _clip(face_w / 0.18) * _clip(face_h / 0.22)
    if face_w > 0.82 or face_h > 0.92:
        face_quality *= 0.75
    confidence = _clip(0.48 * eye_quality + 0.27 * face_quality + 0.25 * pose_quality)
    if blinking:
        confidence = min(confidence, 0.15)

    feature_vector = np.asarray(
        [
            combined[0],
            combined[1],
            normalized_iris[0, 0],
            normalized_iris[0, 1],
            normalized_iris[1, 0],
            normalized_iris[1, 1],
            left.aspect,
            right.aspect,
            left.center_x,
            left.center_y,
            right.center_x,
            right.center_y,
            pose_values[0] / 55.0,
            pose_values[1] / 50.0,
            pose_values[2] / 60.0,
            (face_cx - 0.5) * 2.0,
            (face_cy - 0.5) * 2.0,
            face_w,
            face_h,
            qualities[0],
            qualities[1],
        ],
        dtype=np.float64,
    )
    if not np.isfinite(feature_vector).all():
        return None, {"reason": "Unstable facial landmarks", "blink": blinking}

    if blinking:
        reason = "Blink detected"
    elif qualities.max() < 0.18:
        reason = "Eyes are not clearly visible"
    elif face_quality < 0.35:
        reason = "Move a little closer to the camera"
    elif pose_quality < 0.48:
        reason = "Face the screen more directly"
    elif min(qualities) < 0.18:
        reason = "One eye is less visible; using the clearer eye"
    else:
        reason = "Stable"

    box = (float(x0), float(y0), float(face_w), float(face_h))
    metadata: dict[str, object] = {
        "reason": reason,
        "blink": blinking,
        "confidence": confidence,
        "eye_confidence": eye_quality,
        "left_eye_confidence": float(qualities[0]),
        "right_eye_confidence": float(qualities[1]),
        "head_pose_ypr": tuple(float(value) for value in pose_values) if pose is not None else None,
        "face_box": box,
        "face_scale": face_w,
    }
    return feature_vector, metadata


def excessive_head_motion(previous: np.ndarray, current: np.ndarray) -> bool:
    """Detect a large one-frame pose/position/scale jump during target sampling."""
    old = np.asarray(previous, dtype=np.float64).reshape(-1)
    new = np.asarray(current, dtype=np.float64).reshape(-1)
    if (
        old.size < 19
        or new.size < 19
        or not np.isfinite(old[:19]).all()
        or not np.isfinite(new[:19]).all()
    ):
        return True
    pose_jump = float(np.max(np.abs(new[12:15] - old[12:15])))
    face_shift = float(np.linalg.norm(new[15:17] - old[15:17]))
    face_scale_jump = float(abs(new[17] - old[17]) + abs(new[18] - old[18]))
    return pose_jump > 0.14 or face_shift > 0.075 or face_scale_jump > 0.045
