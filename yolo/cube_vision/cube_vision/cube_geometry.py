"""yolo_vision YOLO 검출 -> 로봇 base_link 기준 큐브 xy, yaw (ROS import 없음).

yolo_vision 모델은 큐브를 Box 하나와 Box 중심점으로만 찾는다. 이 모듈은 그 결과에
프로젝트에 필요한 두 가지를 더한다.

xy  : YOLO Box 중심 픽셀 -> homography -> base_link xy (m).
      탑 카메라로는 높이를 알 수 없고, 비스듬히 보면 큐브 옆면까지 Box에 들어가 Box 중심이 큐브 중심에서
      조금 밀린다. 그래서 보정(cube_calibrate.py)도 같은 검출기로 한다: 큐브 중심을 알려진 xy에 놓고
      YOLO Box 중심을 여러 프레임 평균해 대응점을 만든다. 실행 때와 같은 방식으로 잰 점이라 이 밀림이
      보정에 함께 들어간다.
yaw : YOLO Box 안에서 HSV 색상으로 큐브 영역을 분할하고, 그 윤곽을 homography로 base_link 평면에
      옮긴 뒤 최소 외접 사각형(minAreaRect)의 변 방향으로 구한다. 큐브는 90도마다 같아 보이므로
      [-pi/4, pi/4)로 접는다 (시뮬레이션 controller.wrap_quarter와 같음). 옆면이 보이는 만큼
      사각형이 늘어나 yaw에 오차가 생기므로 실측으로 확인한다 (cube_calibrate.py --check).

출력은 시뮬레이션 perception의 CubeDetection과 같은 의미: base_link xy (m), yaw (rad, [-pi/4, pi/4)).
큐브를 잡아 들어 올린 동안의 검출은 높이가 달라 틀리지만, 그동안은 시뮬레이션과 같이
CubeTracker가 검출 대신 grasp point를 따라가므로 쓰이지 않는다.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import math
from pathlib import Path
from typing import Optional

import cv2
import numpy as np
import yaml

QUARTER_TURN = 0.5 * math.pi


def wrap_quarter(angle: float) -> float:
    """Wrap to [-pi/4, pi/4): 시뮬레이션 controller.wrap_quarter와 같다."""
    return float((angle + 0.25 * math.pi) % QUARTER_TURN - 0.25 * math.pi)


# ------------------------------------------------------------------ settings
@dataclass(frozen=True)
class CubePoseSettings:
    """cube_pose.yaml: 어느 클래스를 큐브로 쓰고, yaw를 어떻게 구하는지."""
    target_class: str
    size_m: float
    size_tolerance: float
    hsv_ranges: tuple            # ((low HSV), (high HSV)), ...  OpenCV HSV (H 0~179)
    box_margin_px: int
    min_area_px: float
    data: dict                   # 원본 (paths, calibration 등 도구용 항목)
    fallback_min_confidence: float = 0.5   # 가림 대체 위치를 낼 최소 YOLO 신뢰도 (occlusion_fallback)


def load_pose_settings(path, class_names=None) -> CubePoseSettings:
    path = Path(path).expanduser().resolve()
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    cube, segmentation = data["cube"], data["segmentation"]
    ranges = []
    for low, high in segmentation["hsv_ranges"]:
        low, high = tuple(int(v) for v in low), tuple(int(v) for v in high)
        if len(low) != 3 or len(high) != 3 or any(a > b for a, b in zip(low, high)):
            raise ValueError(f"{path}: hsv_ranges 항목은 [[H, S, V], [H, S, V]] (low <= high)여야 합니다.")
        ranges.append((low, high))
    if not ranges:
        raise ValueError(f"{path}: segmentation.hsv_ranges가 비어 있습니다.")
    settings = CubePoseSettings(
        target_class=str(data["target_class"]),
        size_m=float(cube["size_m"]),
        size_tolerance=float(cube["size_tolerance"]),
        hsv_ranges=tuple(ranges),
        box_margin_px=int(segmentation.get("box_margin_px", 4)),
        min_area_px=float(segmentation.get("min_area_px", 150)),
        data=data,
        fallback_min_confidence=float((data.get("occlusion_fallback") or {}).get("min_confidence", 0.5)),
    )
    if settings.size_m <= 0 or settings.size_tolerance <= 0:
        raise ValueError(f"{path}: cube.size_m, cube.size_tolerance는 양수여야 합니다.")
    if class_names is not None and settings.target_class not in set(class_names):
        raise ValueError(f"target_class '{settings.target_class}'가 YOLO 클래스 {sorted(class_names)}에 없습니다.")
    return settings


# ------------------------------------------------------------------ calibration
@dataclass
class BoardCalibration:
    """Pixel (output image, e.g. 640x480) -> base_link xy of the cube center."""
    homography: np.ndarray
    image_size: tuple[int, int]
    rms_error_m: float
    pixels: np.ndarray
    board_xy: np.ndarray

    def to_board(self, pixels: np.ndarray) -> np.ndarray:
        pixels = np.asarray(pixels, dtype=np.float64).reshape(-1, 2)
        homogeneous = np.hstack([pixels, np.ones((len(pixels), 1))]) @ self.homography.T
        return homogeneous[:, :2] / homogeneous[:, 2:3]

    def to_pixels(self, board_xy: np.ndarray) -> np.ndarray:
        """base_link xy -> pixel (homography 역변환). 보정 중 다음 놓을 위치를 화면에 표시할 때 쓴다."""
        board_xy = np.asarray(board_xy, dtype=np.float64).reshape(-1, 2)
        homogeneous = np.hstack([board_xy, np.ones((len(board_xy), 1))]) @ np.linalg.inv(self.homography).T
        return homogeneous[:, :2] / homogeneous[:, 2:3]

    def save(self, path: Path) -> None:
        data = {
            "description": "top camera pixel (YOLO box center) -> base_link xy (m) of the cube center",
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


def load_calibration(path, image_size=None) -> Optional[BoardCalibration]:
    """Board calibration, or None if it has not been made yet (pixel topics still work)."""
    path = Path(path).expanduser()
    return BoardCalibration.load(path, image_size) if path.is_file() else None


def fit_calibration(pixels: np.ndarray, board_xy: np.ndarray, image_size: tuple[int, int]) -> BoardCalibration:
    """Least-squares homography from >= 4 cube placements."""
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


# ------------------------------------------------------------------ 작업판 체커보드 (보정점을 mm 대신 칸으로)
@dataclass(frozen=True)
class BoardGrid:
    """작업판 체커보드: 한 칸 square_m, 빨간 점(칸 꼭짓점)이 base_link origin_xy_m.

    forward = 로봇에서 멀어지는 쪽(+x) 칸 수, left = 로봇 뒤에서 앞을 볼 때 왼쪽(+y) 칸 수 (음수면 오른쪽).
    """
    square_m: float = 0.060
    origin_xy_m: tuple = (0.270, 0.0)

    def corner_xy(self, forward: int, left: int) -> np.ndarray:
        return np.asarray(self.origin_xy_m, dtype=np.float64) + self.square_m * np.array([forward, left], dtype=np.float64)

    @staticmethod
    def describe(forward: int, left: int, korean: bool = False) -> str:
        if korean:
            parts = [f"앞으로 {forward}칸" if forward > 0 else f"뒤로 {-forward}칸" if forward < 0 else "",
                     f"왼쪽 {left}칸" if left > 0 else f"오른쪽 {-left}칸" if left < 0 else ""]
            parts = [p for p in parts if p]
            return "빨간 점 " + (", ".join(parts) + " 꼭짓점" if parts else "자리")
        parts = [f"{abs(forward)} {'fwd' if forward > 0 else 'back'}" if forward else "",
                 f"{abs(left)} {'left' if left > 0 else 'right'}" if left else ""]
        parts = [p for p in parts if p]
        return "red dot" + (" + " + ", ".join(parts) if parts else "")


def board_grid(settings: CubePoseSettings) -> BoardGrid:
    board = settings.data.get("board", {})
    return BoardGrid(float(board.get("square_m", 0.060)), tuple(float(v) for v in board.get("origin_xy_m", (0.270, 0.0))))


def calibration_targets(settings: CubePoseSettings) -> list[tuple[np.ndarray, str, str]]:
    """보정점 [(base_link xy, 화면 설명, 터미널 설명)]. calibration.points_cells(칸) 또는 points_m(m)."""
    calibration = settings.data["calibration"]
    if "points_cells" in calibration:
        grid = board_grid(settings)
        return [(grid.corner_xy(int(f), int(l)), grid.describe(int(f), int(l)), grid.describe(int(f), int(l), True))
                for f, l in calibration["points_cells"]]
    return [(np.asarray(p, dtype=np.float64), f"({p[0]*1000:.0f}, {p[1]*1000:.0f}) mm",
             f"base ({p[0]*1000:.0f}, {p[1]*1000:.0f}) mm") for p in calibration["points_m"]]


MIN_POINT_SEPARATION_PX = 12.0     # 다른 보정점인데 Box 중심이 이보다 가까우면 큐브를 옮기지 않은 것 (한 칸 ≈ 35 px)


def placement_problem(pixels: list, board_xy: list, pixel, target_xy, image_size, max_error_m: float) -> Optional[str]:
    """새 대응점이 의심스러우면 이유를, 괜찮으면 None을 돌려준다.

    - 이미 기록한 점과 픽셀이 거의 같다: 큐브를 옮기지 않았다.
    - 4점 이상 기록했으면 지금까지의 보정으로 새 점의 위치를 예측해, max_error_m보다 멀면 다른 꼭짓점에 놓은 것이다.
    """
    pixel = np.asarray(pixel, dtype=np.float64)
    for previous in pixels:
        if np.linalg.norm(pixel - np.asarray(previous)) < MIN_POINT_SEPARATION_PX:
            return "same pixel as an earlier point: cube not moved?"
    if len(pixels) >= 4:
        predicted = fit_calibration(np.asarray(pixels), np.asarray(board_xy), image_size).to_board(pixel)[0]
        error = float(np.linalg.norm(predicted - np.asarray(target_xy)))
        if error > max_error_m:
            return f"{error*1000:.0f} mm away from the expected corner: wrong corner?"
    return None


# ------------------------------------------------------------------ segmentation and pose
def segment_cube(frame: np.ndarray, bbox, settings: CubePoseSettings) -> Optional[np.ndarray]:
    """Largest HSV-matching contour inside the (padded) YOLO box, as (N, 2) frame pixels, or None."""
    height, width = frame.shape[:2]
    m = settings.box_margin_px
    x1, y1 = max(0, int(math.floor(bbox[0])) - m), max(0, int(math.floor(bbox[1])) - m)
    x2, y2 = min(width, int(math.ceil(bbox[2])) + m), min(height, int(math.ceil(bbox[3])) + m)
    if x2 - x1 < 3 or y2 - y1 < 3:
        return None
    hsv = cv2.cvtColor(frame[y1:y2, x1:x2], cv2.COLOR_BGR2HSV)
    mask = np.zeros(hsv.shape[:2], np.uint8)
    for low, high in settings.hsv_ranges:
        mask |= cv2.inRange(hsv, np.asarray(low, np.uint8), np.asarray(high, np.uint8))
    kernel = np.ones((3, 3), np.uint8)
    mask = cv2.morphologyEx(cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel), cv2.MORPH_CLOSE, kernel)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not contours:
        return None
    contour = max(contours, key=cv2.contourArea)
    if cv2.contourArea(contour) < settings.min_area_px:
        return None
    return contour.reshape(-1, 2).astype(np.float64) + [x1, y1]


@dataclass(frozen=True)
class CubePose:
    xy: np.ndarray               # base_link (m), YOLO Box 중심에서
    yaw: float                   # rad, [-pi/4, pi/4), 색상 분할 윤곽에서
    sides_m: tuple               # 윤곽 최소 외접 사각형 두 변 (m), 옆면이 보이면 한 변이 길어진다
    center_px: np.ndarray        # YOLO Box 중심 (픽셀)
    contour_px: np.ndarray       # 분할 윤곽 (픽셀), 화면 표시용. 가림 대체 위치면 비어 있다
    occluded: bool = False       # 색상 분할 없이 Box 중심 + 직전 yaw로 낸 가림 대체 위치


def _occluded_pose(xy, center_px, detection: dict, settings: CubePoseSettings, fallback_yaw: Optional[float],
                   reason: str) -> tuple[Optional[CubePose], str]:
    """YOLO가 큐브를 찾았지만 팔에 가려 색상 영역이 없거나 작을 때: Box 중심 xy와 직전 yaw.

    2026-12-18 01v2 실물: 그리퍼가 큐브 위에 머물면 YOLO는 큐브를 계속 찾는데 색상 영역이 13픽셀(기준 150)뿐이라
    pose를 버렸고, 정책은 오래된 위치만 보고 멈췄다. 시뮬레이션은 윗면 5점 중 3점이 보이면 검출하므로
    대체 위치가 학습 조건에 더 가깝다. 다만 Box가 보이는 부분만 감싸 xy가 몇 mm 밀릴 수 있다 (그 회차 약 7 mm).
    fallback_yaw가 None이면 (꺼짐 또는 아직 정상 검출 없음) 예전처럼 버린다.
    """
    if fallback_yaw is None:
        return None, reason
    confidence = float(detection.get("confidence") or 0.0)
    if confidence < settings.fallback_min_confidence:
        return None, f"{reason}; confidence {confidence:.2f} < {settings.fallback_min_confidence:.2f}"
    return CubePose(xy=xy, yaw=wrap_quarter(fallback_yaw), sides_m=(math.nan, math.nan), center_px=center_px,
                    contour_px=np.empty((0, 2)), occluded=True), "occluded"


def estimate_cube_pose(frame: np.ndarray, detection: dict, calibration: BoardCalibration,
                       settings: CubePoseSettings, fallback_yaw: Optional[float] = None) -> tuple[Optional[CubePose], str]:
    """yolo_vision detection (bbox, point) -> (CubePose, "ok"), (가림 대체 CubePose, "occluded") 또는 (None, 이유).

    fallback_yaw: 직전 정상 검출의 yaw. 주면 색상 영역이 없거나 작을 때(가림) Box 중심과 이 yaw로 낸다.
    """
    center_px = np.asarray(detection["point"], dtype=np.float64)
    xy = calibration.to_board(center_px)[0]
    contour = segment_cube(frame, detection["bbox"], settings)
    if contour is None:
        return _occluded_pose(xy, center_px, detection, settings, fallback_yaw,
                              "no color mask in box (check segmentation.hsv_ranges)")
    board = calibration.to_board(contour) * 1000.0           # mm: minAreaRect를 픽셀과 비슷한 크기로 계산
    rect = cv2.minAreaRect(board.astype(np.float32))
    corners = cv2.boxPoints(rect).astype(np.float64)
    edge = corners[1] - corners[0]
    sides = tuple(sorted(float(np.linalg.norm(corners[(i + 1) % 4] - corners[i])) / 1000.0 for i in (0, 1)))
    low, high = settings.size_m * (1 - settings.size_tolerance), settings.size_m * (1 + settings.size_tolerance)
    if sides[0] < low or sides[1] > high:
        reason = f"mask size {sides[0]*1000:.0f}x{sides[1]*1000:.0f} mm outside {low*1000:.0f}~{high*1000:.0f} mm"
        if sides[1] > high:                      # 너무 크면 가림이 아니라 다른 물체·옆면: 대체하지 않는다
            return None, reason
        return _occluded_pose(xy, center_px, detection, settings, fallback_yaw, reason)
    yaw = wrap_quarter(math.atan2(edge[1], edge[0]))
    return CubePose(xy=xy, yaw=yaw, sides_m=sides, center_px=center_px, contour_px=contour), "ok"


def format_pose(pose: Optional[CubePose], reason: str = "") -> str:
    if pose is None:
        return f"pose=none ({reason})" if reason else "pose=none"
    if pose.occluded:
        return (f"base=({pose.xy[0]*1000:.1f},{pose.xy[1]*1000:.1f})mm yaw={math.degrees(pose.yaw):+.1f}deg "
                "occluded (box center, last yaw)")
    return (f"base=({pose.xy[0]*1000:.1f},{pose.xy[1]*1000:.1f})mm yaw={math.degrees(pose.yaw):+.1f}deg "
            f"mask={pose.sides_m[0]*1000:.0f}x{pose.sides_m[1]*1000:.0f}mm")


def draw_cube_pose(image: np.ndarray, pose: Optional[CubePose], reason: str = "",
                   color=(0, 255, 255)) -> np.ndarray:
    """Draw the segmented outline, the yaw direction and the pose text on an output-size image (in place)."""
    if pose is not None and len(pose.contour_px):
        cv2.polylines(image, [np.rint(pose.contour_px).astype(np.int32).reshape(-1, 1, 2)], True, color, 1)
        u, v = pose.center_px
        # 이미지 위 yaw 방향 표시는 근사: 윤곽 사각형을 픽셀에서 다시 맞춘 방향
        (cx, cy), _, angle = cv2.minAreaRect(pose.contour_px.astype(np.float32))
        a = math.radians(angle)
        cv2.line(image, (int(cx), int(cy)), (int(cx + 30 * math.cos(a)), int(cy + 30 * math.sin(a))), color, 2)
        cv2.drawMarker(image, (int(u), int(v)), color, cv2.MARKER_TILTED_CROSS, 16, 2)
    elif pose is not None:                       # 가림 대체 위치: 윤곽 없이 Box 중심만
        u, v = pose.center_px
        cv2.drawMarker(image, (int(u), int(v)), (0, 165, 255), cv2.MARKER_TILTED_CROSS, 16, 2)
    cv2.putText(image, format_pose(pose, reason), (8, image.shape[0] - 12),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1, cv2.LINE_AA)
    return image
