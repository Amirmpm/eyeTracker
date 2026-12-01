from __future__ import annotations

import cv2
import numpy as np

from gaze_tracker.core.features import estimate_head_pose

# Frontal face anchors in the same camera coordinate system as their 2D
# projection: +x right, +y down, and +z away from the camera. Keep this fixture
# independent of the production model points so it catches axis-convention
# regressions in estimate_head_pose.
_FRONTAL_FACE_POINTS = np.asarray(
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
_FACE_LANDMARK_IDS = (1, 152, 33, 263, 61, 291)
_IMAGE_WIDTH = 1280
_IMAGE_HEIGHT = 720


def _projected_face_landmarks(rotation_vector: np.ndarray) -> np.ndarray:
    focal = _IMAGE_WIDTH * 1.15
    camera_matrix = np.asarray(
        [
            [focal, 0.0, _IMAGE_WIDTH / 2.0],
            [0.0, focal, _IMAGE_HEIGHT / 2.0],
            [0.0, 0.0, 1.0],
        ],
        dtype=np.float64,
    )
    image_points, _ = cv2.projectPoints(
        _FRONTAL_FACE_POINTS,
        np.asarray(rotation_vector, dtype=np.float64).reshape(3, 1),
        np.asarray([[0.0], [0.0], [1500.0]], dtype=np.float64),
        camera_matrix,
        np.zeros((4, 1), dtype=np.float64),
    )
    landmarks = np.zeros((478, 3), dtype=np.float64)
    landmarks[np.asarray(_FACE_LANDMARK_IDS), :2] = image_points.reshape(-1, 2) / np.asarray(
        [_IMAGE_WIDTH, _IMAGE_HEIGHT], dtype=np.float64
    )
    return landmarks


def test_frontal_face_pose_is_near_zero_not_a_180_degree_flip() -> None:
    pose = estimate_head_pose(_projected_face_landmarks(np.zeros(3)), _IMAGE_WIDTH, _IMAGE_HEIGHT)

    assert pose is not None
    assert max(abs(angle) for angle in pose) < 1.0


def test_small_head_turn_produces_a_plausible_pose() -> None:
    rotation_vector = np.deg2rad(np.asarray([10.0, -8.0, 5.0]))
    pose = estimate_head_pose(
        _projected_face_landmarks(rotation_vector), _IMAGE_WIDTH, _IMAGE_HEIGHT
    )

    assert pose is not None
    assert np.isfinite(pose).all()
    assert max(abs(angle) for angle in pose) < 20.0


def test_implausible_large_roll_is_rejected() -> None:
    rotation_vector = np.deg2rad(np.asarray([0.0, 0.0, 120.0]))

    assert (
        estimate_head_pose(_projected_face_landmarks(rotation_vector), _IMAGE_WIDTH, _IMAGE_HEIGHT)
        is None
    )
