"""Cube top-face geometry: corner ordering, pixel -> base_link homography, cube pose (no ROS imports).

꼭짓점 순서
    큐브는 90도마다 같아 보이므로 '몇 번 꼭짓점'이 원래 정해져 있지 않다. 라벨이 제각각이면 모델이
    점들을 중심 쪽으로 뭉개 예측하므로, 라벨링 도구가 클릭 순서와 상관없이 같은 규칙으로 정렬한다.
        1번 = 이미지에서 왼쪽 위에 가장 가까운 꼭짓점 (x + y 최소), 이후 화면 기준 시계 방향.
    큐브가 이미지에서 약 45도 돌아가 있으면 1번 후보가 둘이 되는 불연속이 남는다 (대칭 물체의 한계).
    그래서 학습 시 회전·좌우 반전 augmentation을 끈다 (yolo_finetune.py).

픽셀 -> base_link
    탑 카메라로는 높이를 알 수 없고, 큐브 윗면은 작업면보다 한 변(25 mm)만큼 높다. 작업면 표시로 구한
    homography를 쓰면 이미지 가장자리로 갈수록 큐브가 바깥으로 밀려 보이므로, 보정 자체를 '큐브 윗면
    높이의 평면'에서 한다: 큐브 중심을 알려진 xy에 놓고 윗면 꼭짓점을 찍어 대응점을 만든다
    (cube_calibrate.py). 그러면 같은 높이에 있는 윗면 꼭짓점은 이 homography로 바로 변환된다.
    큐브를 잡아 들어 올린 동안의 검출은 높이가 달라 틀리지만, 그동안은 시뮬레이션과 같이
    CubeTracker가 검출 대신 grasp point를 따라가므로 쓰이지 않는다.

출력은 시뮬레이션 perception의 CubeDetection과 같은 의미: base_link xy (m), yaw (rad, [-pi/4, pi/4)).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import math
from pathlib import Path
from typing import Optional

import numpy as np
import yaml

CORNER_COUNT = 4
QUARTER_TURN = 0.5 * math.pi


def wrap_quarter(angle: float) -> float:
    """Wrap to [-pi/4, pi/4): 시뮬레이션 controller.wrap_quarter와 같다."""
    return float((angle + 0.25 * math.pi) % QUARTER_TURN - 0.25 * math.pi)


# ------------------------------------------------------------------ corner ordering
def complete_parallelogram(points: np.ndarray) -> tuple[np.ndarray, int]:
    """Three known corners -> the missing fourth (a + c - b, b = corner between the other two).

    Returns (4th corner, index of b among the inputs).
    """
    points = np.asarray(points, dtype=np.float64)
    # distances[k] = k를 뺀 나머지 두 점 사이 거리. 그 두 점이 대각선이면 k가 사이 꼭짓점이다.
    distances = [np.linalg.norm(points[i] - points[j]) for i, j in ((1, 2), (0, 2), (0, 1))]
    middle = int(np.argmax(distances))
    others = [i for i in range(3) if i != middle]
    return points[others[0]] + points[others[1]] - points[middle], middle


def order_corners(points: np.ndarray) -> np.ndarray:
    """Four image points -> canonical order (1 = nearest the top-left, then clockwise on screen)."""
    points = np.asarray(points, dtype=np.float64).reshape(CORNER_COUNT, 2)
    center = points.mean(axis=0)
    # 이미지 좌표는 y가 아래로 증가하므로 atan2가 증가하는 방향이 화면에서 시계 방향이다.
    angles = np.arctan2(points[:, 1] - center[1], points[:, 0] - center[0])
    clockwise = points[np.argsort(angles)]
    start = int(np.argmin(clockwise[:, 0] + clockwise[:, 1]))
    return np.roll(clockwise, -start, axis=0)


def order_labeled_corners(points: list[Optional[tuple[float, float]]]) -> list[tuple[float, float, int]]:
    """Labeling: clicked corners (None = unknown, any click order) -> 4 x (x, y, visibility).

    4개를 모두 찍으면 그대로 정렬한다. 3개면 빠진 꼭짓점을 평행사변형으로 추정해 정렬 순서만 정하고,
    그 자리는 위치 미상(0, 0, 0)으로 남긴다. 2개 이하는 순서를 정할 수 없으므로 모두 위치 미상이다.
    """
    known = [np.asarray(p, dtype=np.float64) for p in points if p is not None]
    if len(known) < 3:
        return [(0.0, 0.0, 0)] * CORNER_COUNT
    if len(known) == 3:
        guess, _ = complete_parallelogram(np.stack(known))
        candidates = np.vstack([np.stack(known), guess[None]])
        guessed = 3
    else:
        candidates = np.stack(known[:CORNER_COUNT])
        guessed = -1
    ordered = order_corners(candidates)
    result = []
    for point in ordered:
        if guessed >= 0 and np.allclose(point, candidates[guessed]):
            result.append((0.0, 0.0, 0))
        else:
            result.append((float(point[0]), float(point[1]), 2))
    return result


# ------------------------------------------------------------------ calibration
@dataclass
class BoardCalibration:
    """Pixel (output image, e.g. 640x480) -> base_link xy on the cube top-face plane."""
    homography: np.ndarray
    image_size: tuple[int, int]
    rms_error_m: float
    pixels: np.ndarray
    board_xy: np.ndarray

    def to_board(self, pixels: np.ndarray) -> np.ndarray:
        pixels = np.asarray(pixels, dtype=np.float64).reshape(-1, 2)
        homogeneous = np.hstack([pixels, np.ones((len(pixels), 1))]) @ self.homography.T
        return homogeneous[:, :2] / homogeneous[:, 2:3]

    def save(self, path: Path) -> None:
        data = {
            "description": "top camera pixel -> base_link xy (m) on the cube top-face plane",
            "created": datetime.now().isoformat(timespec="seconds"),
            "image_size": [int(v) for v in self.image_size],
            "rms_error_m": float(self.rms_error_m),
            "homography": [[float(v) for v in row] for row in self.homography],
            "points": [{"pixel": [float(u), float(v)], "board_xy_m": [float(x), float(y)]}
                       for (u, v), (x, y) in zip(self.pixels, self.board_xy)],
        }
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")

    @classmethod
    def load(cls, path: Path, image_size: Optional[tuple[int, int]] = None) -> "BoardCalibration":
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        calibration = cls(
            homography=np.asarray(data["homography"], dtype=np.float64),
            image_size=tuple(int(v) for v in data["image_size"]),
            rms_error_m=float(data["rms_error_m"]),
            pixels=np.asarray([p["pixel"] for p in data["points"]], dtype=np.float64),
            board_xy=np.asarray([p["board_xy_m"] for p in data["points"]], dtype=np.float64),
        )
        if calibration.homography.shape != (3, 3):
            raise ValueError(f"homography must be 3x3: {path}")
        if image_size is not None and tuple(image_size) != calibration.image_size:
            raise ValueError(f"보정 영상 크기 {calibration.image_size}가 설정 {tuple(image_size)}와 다릅니다. 다시 보정하세요.")
        return calibration


def fit_calibration(pixels: np.ndarray, board_xy: np.ndarray, image_size: tuple[int, int]) -> BoardCalibration:
    """Least-squares homography from >= 4 cube placements (cube top-face centers)."""
    import cv2
    pixels = np.asarray(pixels, dtype=np.float64).reshape(-1, 2)
    board_xy = np.asarray(board_xy, dtype=np.float64).reshape(-1, 2)
    if len(pixels) < 4 or len(pixels) != len(board_xy):
        raise ValueError("보정에는 대응점이 4개 이상 필요합니다.")
    homography, _ = cv2.findHomography(pixels, board_xy, method=0)
    if homography is None:
        raise ValueError("homography를 구할 수 없습니다. 점이 한 줄로 놓이지 않게 고르게 배치하세요.")
    calibration = BoardCalibration(homography, tuple(image_size), 0.0, pixels, board_xy)
    residual = np.linalg.norm(calibration.to_board(pixels) - board_xy, axis=1)
    calibration.rms_error_m = float(np.sqrt(np.mean(residual ** 2)))
    return calibration


def calibration_residuals(calibration: BoardCalibration) -> np.ndarray:
    return np.linalg.norm(calibration.to_board(calibration.pixels) - calibration.board_xy, axis=1)


# ------------------------------------------------------------------ cube pose
@dataclass(frozen=True)
class CubePose:
    xy: np.ndarray          # base_link (m)
    yaw: float              # rad, [-pi/4, pi/4)
    corners_used: int
    edge_lengths_m: tuple


def cube_pose_from_corners(corners_xy: np.ndarray, visible: np.ndarray, size_m: float,
                           size_tolerance: float, min_corners: int = 3) -> Optional[CubePose]:
    """Ordered top-face corners in base_link (4, 2) + visibility mask -> center xy and yaw.

    4개: 중심 = 평균, yaw = 네 변 방향의 평균.  3개: 중심 = 빠진 꼭짓점 양옆 두 점의 중점(대각선),
    yaw = 남은 두 변.  변 길이가 큐브 크기와 크게 다르면 잘못된 검출로 보고 None.
    yaw는 90도 대칭이므로 각 변 각도의 4배를 평균해 구한다 (변마다 90도씩 다른 것이 상쇄됨).
    """
    corners_xy = np.asarray(corners_xy, dtype=np.float64).reshape(CORNER_COUNT, 2)
    visible = np.asarray(visible, dtype=bool).reshape(CORNER_COUNT)
    count = int(visible.sum())
    if count < max(3, int(min_corners)):
        return None
    if count == CORNER_COUNT:
        center = corners_xy.mean(axis=0)
    else:
        missing = int(np.flatnonzero(~visible)[0])
        center = 0.5 * (corners_xy[(missing + 1) % 4] + corners_xy[(missing + 3) % 4])
    edges = [corners_xy[(i + 1) % 4] - corners_xy[i] for i in range(4) if visible[i] and visible[(i + 1) % 4]]
    lengths = tuple(float(np.linalg.norm(e)) for e in edges)
    if not edges or any(abs(length - size_m) > size_tolerance * size_m for length in lengths):
        return None
    angles = np.asarray([math.atan2(e[1], e[0]) for e in edges])
    yaw = 0.25 * math.atan2(float(np.mean(np.sin(4 * angles))), float(np.mean(np.cos(4 * angles))))
    return CubePose(xy=center, yaw=wrap_quarter(yaw), corners_used=count, edge_lengths_m=lengths)
