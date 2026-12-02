"""Tests for corner labeling, calibration and cube pose (no camera, ROS or Ultralytics needed).

    cd yolo && python3 -m pytest -q tests
"""

from __future__ import annotations

import math
from pathlib import Path
import sys
from types import SimpleNamespace

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "cube_vision"))

from cube_vision.cube_geometry import (  # noqa: E402
    BoardCalibration, complete_parallelogram, cube_pose_from_corners, fit_calibration,
    order_corners, order_labeled_corners, wrap_quarter,
)
from cube_vision.vision_common import attach_cube_poses, extract_detections, load_config  # noqa: E402
import yolo_dataset_tool as tool  # noqa: E402

CONFIG_PATH = ROOT / "cube_vision/config/vision.yaml"
SIZE = 0.025


def square(center, yaw, size=SIZE):
    """Corners of a square (counter-clockwise in a right-handed frame)."""
    half = size / 2
    local = np.array([[-half, -half], [half, -half], [half, half], [-half, half]])
    c, s = math.cos(yaw), math.sin(yaw)
    return np.asarray(center) + local @ np.array([[c, s], [-s, c]])


def screen_area(points):
    """Shoelace sum: positive = clockwise on screen (image y grows downward)."""
    p = np.asarray(points)
    return float(np.sum(p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1]))


@pytest.fixture(scope="module")
def config():
    return load_config(CONFIG_PATH, ROOT)


# A synthetic top camera: board (m) -> 640x480 pixels, slightly tilted (perspective).
TRUE_H_INV = np.array([[0.0, -2400.0, 320.0], [-2400.0, 0.0, 1000.0], [0.05, 0.02, 1.0]])


def to_pixels(board_xy):
    p = np.hstack([np.asarray(board_xy).reshape(-1, 2), np.ones((len(np.asarray(board_xy).reshape(-1, 2)), 1))])
    q = p @ TRUE_H_INV.T
    return q[:, :2] / q[:, 2:3]


# ------------------------------------------------------------------ corner ordering
@pytest.mark.parametrize("yaw_deg", [0, 10, 30, 44, -20, 80])
def test_order_corners_is_canonical_regardless_of_click_order(yaw_deg):
    corners = square((320, 240), math.radians(yaw_deg), size=100)
    expected = order_corners(corners)
    for permutation in ([2, 0, 3, 1], [3, 2, 1, 0], [1, 3, 0, 2]):
        np.testing.assert_allclose(order_corners(corners[permutation]), expected)
    assert np.argmin(expected.sum(axis=1)) == 0          # 1번 = 왼쪽 위에 가장 가까운 점
    assert screen_area(expected) > 0                      # 화면 기준 시계 방향


def test_complete_parallelogram_finds_missing_corner():
    corners = square((0, 0), 0.3, size=10)
    guess, middle = complete_parallelogram(corners[[0, 1, 2]])
    np.testing.assert_allclose(guess, corners[3], atol=1e-9)
    assert middle == 1


def test_labeled_corners_with_three_known_marks_the_missing_slot_unknown():
    corners = order_corners(square((300, 200), math.radians(25), size=80))
    clicks = [tuple(corners[2]), None, tuple(corners[0]), tuple(corners[3])]    # 2번 꼭짓점이 가려짐
    result = order_labeled_corners(clicks)
    assert [v for _, _, v in result] == [2, 0, 2, 2]
    np.testing.assert_allclose([result[i][:2] for i in (0, 2, 3)], corners[[0, 2, 3]])


def test_labeled_corners_with_two_known_are_all_unknown():
    assert order_labeled_corners([(1.0, 2.0), None, (3.0, 4.0), None]) == [(0.0, 0.0, 0)] * 4


# ------------------------------------------------------------------ calibration and pose
def test_fit_calibration_recovers_homography(tmp_path):
    board = np.array([[0.27, -0.06], [0.33, -0.06], [0.33, 0.06], [0.27, 0.06], [0.30, 0.0], [0.39, 0.0]])
    calibration = fit_calibration(to_pixels(board), board, (640, 480))
    assert calibration.rms_error_m < 1e-6
    probe = np.array([[0.31, 0.02], [0.41, -0.02]])
    np.testing.assert_allclose(calibration.to_board(to_pixels(probe)), probe, atol=1e-6)
    calibration.save(tmp_path / "calib.yaml")
    loaded = BoardCalibration.load(tmp_path / "calib.yaml", (640, 480))
    np.testing.assert_allclose(loaded.homography, calibration.homography)
    with pytest.raises(ValueError):
        BoardCalibration.load(tmp_path / "calib.yaml", (1280, 720))


@pytest.mark.parametrize("yaw_deg,expected_deg", [(20, 20), (50, -40), (-30, -30), (90, 0), (44, 44)])
def test_cube_pose_from_four_corners(yaw_deg, expected_deg):
    corners = square((0.30, 0.02), math.radians(yaw_deg))
    pose = cube_pose_from_corners(corners, np.ones(4, bool), SIZE, 0.3)
    np.testing.assert_allclose(pose.xy, [0.30, 0.02], atol=1e-9)
    assert math.degrees(pose.yaw) == pytest.approx(expected_deg, abs=1e-6)


def test_cube_pose_from_three_corners_and_rejections():
    corners = square((0.35, -0.01), math.radians(15))
    for missing in range(4):
        visible = np.ones(4, bool)
        visible[missing] = False
        pose = cube_pose_from_corners(corners, visible, SIZE, 0.3)
        np.testing.assert_allclose(pose.xy, [0.35, -0.01], atol=1e-9)
        assert math.degrees(pose.yaw) == pytest.approx(15, abs=1e-6)
    two = np.array([True, True, False, False])
    assert cube_pose_from_corners(corners, two, SIZE, 0.3) is None
    big = square((0.35, -0.01), 0.0, size=0.05)
    assert cube_pose_from_corners(big, np.ones(4, bool), SIZE, 0.3) is None


def test_end_to_end_pixels_to_pose_matches_board_yaw():
    """Image-ordered corners through the homography give the board-frame yaw (sign included)."""
    board = np.array([[0.27, -0.06], [0.33, -0.06], [0.33, 0.06], [0.27, 0.06], [0.30, 0.0], [0.39, 0.0]])
    calibration = fit_calibration(to_pixels(board), board, (640, 480))
    for yaw_deg in (-35, -10, 0, 12, 33):
        truth = square((0.31, 0.03), math.radians(yaw_deg))
        pixels = order_corners(to_pixels(truth))
        pose = cube_pose_from_corners(calibration.to_board(pixels), np.ones(4, bool), SIZE, 0.3)
        np.testing.assert_allclose(pose.xy, [0.31, 0.03], atol=1e-6)
        assert math.degrees(wrap_quarter(pose.yaw - math.radians(yaw_deg))) == pytest.approx(0, abs=1e-4)


# ------------------------------------------------------------------ config, labels, split
def test_config_uses_four_keypoints(config):
    assert config.kpt_shape == [4, 3]
    assert config.contract()["kpt_shape"] == [4, 3]
    assert [config.point_count(i) for i in range(len(config.classes))] == [4, 1]


def test_annotation_session_writes_valid_labels(config):
    session = tool.AnnotationSession(config)
    corners = square((900, 500), math.radians(30), size=120)
    session.boxes[0] = (820, 420, 160, 160)
    assert session.advance()
    for slot, point in enumerate(corners[[2, 0, 3]]):                  # 순서 없이 3개 클릭
        session.points[0][slot] = tuple(point)
        assert session.advance()
    assert session.advance(absent=True)                                # 4번째는 위치 미상
    session.boxes[1] = (1200, 300, 80, 80)
    assert session.advance()
    session.points[1][0] = (1240.0, 330.0)
    assert session.advance() and session.done

    annotations = session.annotations((1080, 1920, 3))
    text = "".join(tool.yolo_pose_label(a, 1920, 1080) for a in annotations)
    tool.validate_label_text(text, config)
    cube_line, tip_line = [line.split() for line in text.splitlines()]
    assert len(cube_line) == len(tip_line) == 5 + 3 * 4
    assert [int(cube_line[7 + 3 * i]) for i in range(4)].count(0) == 1
    assert [int(tip_line[7 + 3 * i]) for i in range(4)] == [2, 0, 0, 0]


def test_absent_class_skips_its_point_stages_and_back_returns(config):
    session = tool.AnnotationSession(config)
    assert session.advance(absent=True)                                # cube 없음 -> 점 단계 건너뜀
    assert session.current == (1, "box", 0)
    session.back()
    assert session.current == (0, "box", 0)


def test_validate_rejects_old_one_keypoint_labels(config):
    with pytest.raises(ValueError):
        tool.validate_label_text("0 0.5 0.5 0.1 0.1 0.5 0.5 2\n", config)


def test_split_by_session_keeps_sessions_together():
    samples = [Path(f"s{s}{tool.SESSION_SEPARATOR}{i:03d}.jpg") for s in range(5) for i in range(10)]
    val, mode = tool.split_samples(samples, 0.2, seed=7)
    assert mode == "session"
    sessions = {name.split(tool.SESSION_SEPARATOR)[0] for name in val}
    assert len(val) == 10 * len(sessions) and 0 < len(sessions) < 5
    single = [Path(f"s0{tool.SESSION_SEPARATOR}{i:03d}.jpg") for i in range(10)]
    val, mode = tool.split_samples(single, 0.2, seed=7)
    assert mode == "frame" and len(val) == 2


# ------------------------------------------------------------------ inference post-processing
class FakeBoxes(SimpleNamespace):
    def __len__(self):                       # Ultralytics Boxes supports len()
        return len(self.xyxy)


def fake_result(boxes, classes, confidences, keypoints, keypoint_conf):
    return SimpleNamespace(
        boxes=FakeBoxes(xyxy=np.asarray(boxes, float), conf=np.asarray(confidences, float),
                        cls=np.asarray(classes, float)),
        keypoints=SimpleNamespace(xy=np.asarray(keypoints, float), conf=np.asarray(keypoint_conf, float)),
    )


def test_extract_and_attach_pose(config):
    board = np.array([[0.27, -0.06], [0.33, -0.06], [0.33, 0.06], [0.27, 0.06], [0.30, 0.0], [0.39, 0.0]])
    calibration = fit_calibration(to_pixels(board), board, (640, 480))
    pixels = order_corners(to_pixels(square((0.30, 0.01), math.radians(18))))
    tip = np.vstack([[100.0, 100.0], np.zeros((3, 2))])
    result = fake_result(
        boxes=[[pixels[:, 0].min() - 5, pixels[:, 1].min() - 5, pixels[:, 0].max() + 5, pixels[:, 1].max() + 5],
               [90, 90, 110, 110]],
        classes=[0, 1], confidences=[0.9, 0.8],
        keypoints=[pixels, tip], keypoint_conf=[[0.9, 0.9, 0.1, 0.9], [0.9, 0.0, 0.0, 0.0]],
    )
    detections = attach_cube_poses(extract_detections(result, config), config, calibration)
    cube = detections["cube"]
    assert cube["pose"].corners_used == 3
    np.testing.assert_allclose(cube["pose"].xy, [0.30, 0.01], atol=1e-6)
    assert math.degrees(cube["pose"].yaw) == pytest.approx(18, abs=1e-4)
    np.testing.assert_allclose(detections["tip"]["point"], [100, 100])

    weak = fake_result(boxes=result.boxes.xyxy[:1], classes=[0], confidences=[0.9],
                       keypoints=[pixels], keypoint_conf=[[0.9, 0.1, 0.1, 0.9]])
    assert "cube" not in extract_detections(weak, config)             # 꼭짓점 2개 -> 검출 안 함
