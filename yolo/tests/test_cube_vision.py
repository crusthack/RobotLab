"""Tests for calibration and the week7-detection -> cube pose layer (no camera, ROS or Ultralytics needed).

    cd yolo && python3 -m pytest -q tests
"""

from __future__ import annotations

import math
from pathlib import Path
import sys

import cv2
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "week07_vision_control"))
sys.path.insert(0, str(ROOT / "cube_vision"))

from cube_vision.cube_geometry import (  # noqa: E402
    BoardCalibration, BoardGrid, calibration_targets, placement_problem, draw_cube_pose, estimate_cube_pose, fit_calibration, load_calibration, load_pose_settings,
    segment_cube, wrap_quarter,
)
from week07_vision_control.vision_common import load_config  # noqa: E402

WEEK7_CONFIG = ROOT / "week07_vision_control/config/vision.yaml"
CUBE_CONFIG = ROOT / "cube_vision/config/cube_pose.yaml"
SIZE = 0.025
GREEN = (40, 200, 40)          # BGR, inside the default HSV range
BOARD = np.array([[0.27, -0.06], [0.33, -0.06], [0.33, 0.06], [0.27, 0.06], [0.30, 0.0], [0.39, 0.0]])

# A synthetic top camera: board (m) -> 640x480 pixels, slightly tilted (perspective), ~2.4 px/mm.
TRUE_H_INV = np.array([[0.0, -2400.0, 320.0], [-2400.0, 0.0, 1000.0], [0.05, 0.02, 1.0]])


def to_pixels(board_xy):
    p = np.asarray(board_xy, dtype=np.float64).reshape(-1, 2)
    q = np.hstack([p, np.ones((len(p), 1))]) @ TRUE_H_INV.T
    return q[:, :2] / q[:, 2:3]


def square(center, yaw, size=SIZE):
    half = size / 2
    local = np.array([[-half, -half], [half, -half], [half, half], [-half, half]])
    c, s = math.cos(yaw), math.sin(yaw)
    return np.asarray(center) + local @ np.array([[c, s], [-s, c]])


def render(center, yaw, size=SIZE, color=GREEN):
    """Gray board image with one cube top face drawn, and the week7 detection (bbox, box center) for it."""
    image = np.full((480, 640, 3), 120, np.uint8)
    polygon = np.rint(to_pixels(square(center, yaw, size))).astype(np.int32)
    cv2.fillPoly(image, [polygon], color)
    x, y, w, h = cv2.boundingRect(polygon)
    bbox = np.array([x, y, x + w, y + h], dtype=np.float64)
    return image, {"bbox": bbox, "point": (bbox[:2] + bbox[2:]) / 2, "confidence": 0.9, "keypoint_confidence": None}


@pytest.fixture(scope="module")
def config():
    return load_config(WEEK7_CONFIG, ROOT)


@pytest.fixture(scope="module")
def settings(config):
    return load_pose_settings(CUBE_CONFIG, config.names.values())


@pytest.fixture(scope="module")
def calibration():
    return fit_calibration(to_pixels(BOARD), BOARD, (640, 480))


# ------------------------------------------------------------------ settings
def test_week7_config_and_target_class(config, settings):
    assert config.contract()["kpt_shape"] == [1, 3]
    assert settings.target_class == "cube1"
    assert config.classes[list(config.names.values()).index("cube1")]["point_mode"] == "box_center"
    assert config.path_for("model") == (ROOT / "week07_vision_control/models/vision_pose_best.pt").resolve()


def test_unknown_target_class_is_rejected(tmp_path):
    text = CUBE_CONFIG.read_text(encoding="utf-8").replace("target_class: cube1", "target_class: cube")
    (tmp_path / "cube_pose.yaml").write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="target_class"):
        load_pose_settings(tmp_path / "cube_pose.yaml", ["cube1", "cube2", "tip"])


@pytest.mark.parametrize("angle,expected", [(0.1, 0.1), (math.pi / 2 + 0.1, 0.1), (math.pi / 4, -math.pi / 4)])
def test_wrap_quarter(angle, expected):
    assert wrap_quarter(angle) == pytest.approx(expected)


# ------------------------------------------------------------------ calibration
def test_fit_calibration_recovers_homography(tmp_path, calibration):
    assert calibration.rms_error_m < 1e-6
    probe = np.array([[0.31, 0.02], [0.41, -0.02]])
    np.testing.assert_allclose(calibration.to_board(to_pixels(probe)), probe, atol=1e-6)
    calibration.save(tmp_path / "calib.yaml")
    loaded = load_calibration(tmp_path / "calib.yaml", (640, 480))
    np.testing.assert_allclose(loaded.homography, calibration.homography)
    with pytest.raises(ValueError):
        BoardCalibration.load(tmp_path / "calib.yaml", (1280, 720))
    assert load_calibration(tmp_path / "missing.yaml", (640, 480)) is None


def test_to_pixels_inverts_to_board(calibration):
    probe = np.array([[0.31, 0.02], [0.40, -0.03]])
    np.testing.assert_allclose(calibration.to_pixels(probe), to_pixels(probe), atol=1e-3)


# ------------------------------------------------------------------ 칸 꼭짓점 보정점
def test_grid_corners_cover_start_range_and_goal(settings):
    targets = calibration_targets(settings)
    xy = np.stack([t[0] for t in targets])
    assert len(targets) == 9
    np.testing.assert_allclose(sorted(set(np.round(xy[:, 0], 6))), [0.27, 0.33, 0.39])
    np.testing.assert_allclose(sorted(set(np.round(xy[:, 1], 6))), [-0.06, 0.0, 0.06])
    assert all(t[1].isascii() for t in targets)            # OpenCV 화면 글자는 ASCII만 그려진다


def test_grid_description():
    grid = BoardGrid()
    np.testing.assert_allclose(grid.corner_xy(2, 0), [0.39, 0.0])          # 목표 중심
    assert grid.describe(1, -1) == "red dot + 1 fwd, 1 right"
    assert grid.describe(0, 0) == "red dot"
    assert grid.describe(2, 1, korean=True) == "빨간 점 앞으로 2칸, 왼쪽 1칸 꼭짓점"


def test_placement_problem_catches_unmoved_cube_and_wrong_corner():
    corners = [BoardGrid().corner_xy(f, l) for f, l in ((0, 1), (0, -1), (2, -1), (2, 1))]
    pixels = [to_pixels(c)[0] for c in corners]
    assert "not moved" in placement_problem(pixels[:1], corners[:1], pixels[0] + 2, corners[1], (640, 480), 0.02)
    target = BoardGrid().corner_xy(1, 0)
    assert placement_problem(pixels, corners, to_pixels(target)[0], target, (640, 480), 0.02) is None
    wrong = BoardGrid().corner_xy(1, 1)                                    # 한 칸 옆에 놓음
    assert "wrong corner" in placement_problem(pixels, corners, to_pixels(wrong)[0], target, (640, 480), 0.02)



# ------------------------------------------------------------------ pose from a week7 detection
@pytest.mark.parametrize("yaw_deg", [0, 12, 30, 44, -20, -40, 75])
def test_pose_from_box_center_and_color_mask(yaw_deg, calibration, settings):
    center = (0.31, 0.03)
    image, detection = render(center, math.radians(yaw_deg))
    pose, reason = estimate_cube_pose(image, detection, calibration, settings)
    assert reason == "ok"
    np.testing.assert_allclose(pose.xy, center, atol=0.001)
    assert math.degrees(wrap_quarter(pose.yaw - math.radians(yaw_deg))) == pytest.approx(0, abs=2.0)
    assert -math.pi / 4 <= pose.yaw < math.pi / 4
    assert all(abs(side - SIZE) < 0.003 for side in pose.sides_m)
    draw_cube_pose(image, pose, reason)          # smoke: drawing must not fail


def test_no_color_in_box_is_rejected(calibration, settings):
    image, detection = render((0.30, 0.0), 0.2, color=(200, 60, 60))      # blue cube in a green-only range
    assert segment_cube(image, detection["bbox"], settings) is None
    pose, reason = estimate_cube_pose(image, detection, calibration, settings)
    assert pose is None and "hsv" in reason


def test_wrong_size_is_rejected(calibration, settings):
    image, detection = render((0.30, 0.0), 0.2, size=0.05)
    pose, reason = estimate_cube_pose(image, detection, calibration, settings)
    assert pose is None and "size" in reason
