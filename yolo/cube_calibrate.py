#!/usr/bin/env python3
"""Top camera -> robot base_link calibration on the cube top-face plane.

    python3 cube_calibrate.py                 # vision.yaml calibration.points_m 순서대로 진행
    python3 cube_calibrate.py --output other.yaml

준비: 작업판에 calibration.points_m 위치(base_link xy)를 표시한다. 탑 카메라는 실제로 쓸 위치에 고정한다.
점마다: 큐브 중심을 표시 위에 놓고 SPACE로 화면을 멈춘 뒤 큐브 윗면 꼭짓점 4개를 아무 순서로 클릭,
SPACE로 확정한다. 윗면 중심(4점 평균)과 표시 xy가 대응점이 되어 큐브 윗면 높이 평면의 homography를
최소제곱으로 구한다 (cube_geometry 모듈 설명 참고). 카메라를 움직이거나 해상도를 바꾸면 다시 보정한다.

결과: config paths.calibration (기본 cube_vision/config/top_camera_calibration.yaml).
ROS 노드는 설치된 share 폴더의 파일을 읽으므로, 보정 후 colcon build를 다시 한다.
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path
import sys

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "cube_vision"))
from cube_vision.cube_geometry import (
    calibration_residuals, cube_pose_from_corners, fit_calibration, order_corners,
)
from cube_vision.vision_common import load_config, open_source
from yolo_dataset_tool import DEFAULT_CONFIG, FullscreenView, window_closed

WARN_RESIDUAL_M = 0.003


def parse_arguments():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    p.add_argument("--output", type=Path, help="기본: config paths.calibration")
    p.add_argument("--source")
    p.add_argument("--sensor-id", type=int)
    return p.parse_args()


def click_corners(frame, view, title):
    """Click four top-face corners on a frozen frame. Returns (4, 2) source pixels or None."""
    clicks = []

    def mouse(event, x, y, flags, userdata):
        point = view.transform.to_source(x, y)
        if event == cv2.EVENT_LBUTTONDOWN and point is not None and len(clicks) < 4:
            clicks.append(point)

    cv2.setMouseCallback(view.window, mouse)
    try:
        while True:
            display = frame.copy()
            if len(clicks) == 4:
                for number, (u, v) in enumerate(order_corners(np.asarray(clicks)), start=1):
                    cv2.drawMarker(display, (int(u), int(v)), (0, 255, 0), cv2.MARKER_CROSS, 24, 2)
                    cv2.putText(display, str(number), (int(u)+8, int(v)-8), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 255, 0), 2)
                center = np.mean(clicks, axis=0).astype(int)
                cv2.drawMarker(display, tuple(center), (0, 0, 255), cv2.MARKER_TILTED_CROSS, 24, 2)
            else:
                for u, v in clicks:
                    cv2.circle(display, (int(u), int(v)), 6, (0, 255, 255), 2)
            prompt = (f"{title} | click TOP-FACE CORNER {len(clicks)+1}/4 (any order)" if len(clicks) < 4
                      else f"{title} | SPACE: accept")
            view.show(display, prompt, "BACKSPACE: undo click | ESC: back to live view")
            key = cv2.waitKey(20) & 0xff
            if window_closed(view.window) or key in (27, ord("q"), ord("Q")):
                return None
            if key in (8, 127) and clicks:
                clicks.pop()
            elif key == 32 and len(clicks) == 4:
                return np.asarray(clicks, dtype=np.float64)
    finally:
        cv2.setMouseCallback(view.window, lambda *args: None)


def collect_placements(args, config, targets):
    """Returns list of (board_xy, corners in output-image pixels (4, 2))."""
    capture = open_source(config, args.source, args.sensor_id)
    placements = []
    try:
        view = FullscreenView("Cube calibration")
        index = 0
        while index < len(targets):
            x, y = targets[index]
            ok, frame = capture.read()
            if not ok:
                raise RuntimeError("카메라 프레임을 읽을 수 없습니다.")
            title = f"[{index+1}/{len(targets)}] cube center at base ({x*1000:.0f}, {y*1000:.0f}) mm"
            view.show(frame, f"{title} | SPACE: freeze", f"N: skip this point | Q/ESC: finish (accepted={len(placements)})")
            key = cv2.waitKey(20) & 0xff
            if window_closed(view.window) or key in (27, ord("q"), ord("Q")):
                break
            if key in (ord("n"), ord("N")):
                index += 1
            elif key == 32:
                corners = click_corners(frame.copy(), view, title)
                if corners is None:
                    continue
                # 라벨·추론과 같은 출력 영상(예: 640x480) 픽셀로 맞춘다 (sample_frame의 늘림과 동일).
                scale = np.asarray(config.size, dtype=np.float64) / [frame.shape[1], frame.shape[0]]
                placements.append((np.asarray([x, y]), order_corners(corners * scale)))
                print(f"Accepted {title}")
                index += 1
    finally:
        capture.release()
        cv2.destroyAllWindows()
    return placements


def main():
    args = parse_arguments()
    config = load_config(args.config, ROOT)
    targets = [tuple(map(float, p)) for p in config.data["calibration"]["points_m"]]
    if len(targets) < 4:
        raise ValueError("calibration.points_m에 4개 이상의 위치가 필요합니다.")
    placements = collect_placements(args, config, targets)
    if len(placements) < 4:
        print(f"대응점이 {len(placements)}개라 보정하지 않았습니다 (4개 이상 필요).")
        return
    board = np.stack([b for b, _ in placements])
    centers = np.stack([c.mean(axis=0) for _, c in placements])
    calibration = fit_calibration(centers, board, config.size)

    cube = config.data["cube"]
    print("\npoint  board (mm)        residual  edge (mm)  yaw (deg)")
    for (target, corners), residual in zip(placements, calibration_residuals(calibration)):
        pose = cube_pose_from_corners(calibration.to_board(corners), np.ones(4, bool), float(cube["size_m"]), 1.0)
        edge = np.mean(pose.edge_lengths_m) * 1000 if pose else float("nan")
        yaw = math.degrees(pose.yaw) if pose else float("nan")
        flag = "  <- check" if residual > WARN_RESIDUAL_M else ""
        print(f"       ({target[0]*1000:6.1f}, {target[1]*1000:6.1f})  {residual*1000:5.1f} mm  {edge:6.1f}    {yaw:+6.1f}{flag}")
    print(f"RMS {calibration.rms_error_m*1000:.2f} mm over {len(placements)} points "
          f"(edge should be about {float(cube['size_m'])*1000:.0f} mm)")
    if calibration.rms_error_m > WARN_RESIDUAL_M:
        print("Warning: 오차가 큽니다. 큐브를 표시 중심에 정확히 놓았는지, 윗면 꼭짓점을 찍었는지 확인하세요.")

    output = args.output.expanduser().resolve() if args.output else config.path_for("calibration")
    calibration.save(output)
    print(f"Saved: {output}\nROS 노드에 반영하려면 colcon build를 다시 실행하세요.")


if __name__ == "__main__":
    main()
