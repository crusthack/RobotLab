#!/usr/bin/env python3
"""Top camera -> robot base_link calibration with the yolo_vision YOLO detector, and a live pose check.

    python3 cube_calibrate.py            # 보정: cube_pose.yaml calibration.points_cells(칸 꼭짓점) 순서대로 진행
    python3 cube_calibrate.py --check    # 확인: 큐브 base_link xy (mm), yaw, 색상 분할 윤곽을 실시간 표시

준비: 탑 카메라를 실제로 쓸 위치에 고정한다. 자로 잴 것은 없다. 보정점은 작업판 체커보드의 칸 꼭짓점이다
(cube_pose.yaml board, calibration.points_cells: 빨간 점에서 앞으로·왼쪽으로 몇 칸).
점마다: 큐브(target_class, 기본 cube1) 중심을 안내한 꼭짓점(네 칸이 만나는 점) 위에 놓고, 큐브 변을 칸 선에
나란히 둔 뒤(yaw 0) SPACE를 누르면 YOLO Box 중심을 calibration.frames 프레임 동안 모아 중앙값을 대응점으로 쓴다.
4점을 기록한 뒤부터는 다음 꼭짓점의 예상 위치를 화면에 원으로 그린다. 이미 기록한 점과 픽셀이 같거나(큐브를
옮기지 않음) 예상 위치에서 20 mm 넘게 벗어나면(다른 꼭짓점) 받지 않는다. F를 누르면 검사 없이 받는다.
RMS가 calibration.max_rms_m(3 mm)를 넘으면 저장하지 않는다 (--force로 저장).
실행 때(ROS 노드)와 같은 검출기·같은 점으로 재므로, 비스듬히 보여 Box 중심이 밀리는 만큼이 보정에 함께
들어간다 (cube_vision/cube_geometry.py 설명). 카메라를 움직이거나 해상도를 바꾸면 다시 보정한다.

결과: cube_pose.yaml paths.calibration (기본 cube_vision/config/top_camera_calibration.yaml).
ONESHOT은 calibration_path로 보정 파일을 직접 지정한다. 변경 후 카메라 노드를 다시 시작한다.
"""

from __future__ import annotations

import argparse
import math
import os
from pathlib import Path
import sys
import time

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "yolo_vision"))
sys.path.insert(0, str(ROOT / "cube_vision"))
from yolo_vision.vision_common import (
    draw_detections, load_config, load_model, open_source, predict, sample_frame,
)
from cube_vision.cube_geometry import (
    board_grid, calibration_residuals, calibration_targets, draw_cube_pose, estimate_cube_pose, fit_calibration, format_pose,
    load_calibration, load_pose_settings, placement_problem,
)
from calibration_view import DEFAULT_CONFIG, FullscreenView, window_closed

DEFAULT_CUBE_CONFIG = ROOT / "cube_vision/config/cube_pose.yaml"
WARN_RESIDUAL_M = 0.003
WRONG_CORNER_M = 0.020          # 예상 위치에서 이보다 멀면 다른 꼭짓점에 놓은 것으로 본다 (한 칸 60 mm)


def parse_arguments():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="yolo_vision vision.yaml (클래스·카메라·추론)")
    p.add_argument("--cube-config", type=Path, default=DEFAULT_CUBE_CONFIG)
    p.add_argument("--model", type=Path, help="기본: vision.yaml paths.model")
    p.add_argument("--calibration", type=Path, help="기본: cube_pose.yaml paths.calibration")
    p.add_argument("--check", action="store_true", help="보정하지 않고 저장된 보정으로 pose를 실시간 표시")
    p.add_argument("--force", action="store_true", help="RMS가 calibration.max_rms_m를 넘어도 저장")
    p.add_argument("--source")
    p.add_argument("--sensor-id", type=int)
    p.add_argument("--device")
    return p.parse_args()


class Detector:
    """Camera frame -> (output-size frame, yolo_vision detections, target detection or None)."""

    def __init__(self, args, config, settings):
        self.config, self.settings = config, settings
        if args.device is not None:
            config.data["inference"]["device"] = args.device
        model_path = args.model.expanduser().resolve() if args.model else config.path_for("model")
        self.model = load_model(model_path, config)
        self.capture = open_source(config, args.source, args.sensor_id)

    def read(self):
        ok, frame = self.capture.read()
        if not ok:
            raise RuntimeError("카메라 프레임을 읽을 수 없습니다.")
        frame = sample_frame(frame, self.config)
        detections = predict(self.model, frame, self.config)
        return frame, detections, detections.get(self.settings.target_class)

    def release(self):
        self.capture.release()


def record_center(detector, view, title, frames):
    """Median YOLO box center of the target over `frames` detections, or None if cancelled."""
    centers, last = [], None
    while len(centers) < frames:
        frame, detections, target = detector.read()
        if target is not None:
            centers.append(np.asarray(target["point"], dtype=np.float64))
            last = (frame, target)
        view.show(draw_detections(frame, detections, detector.config),
                  f"{title} | recording {len(centers)}/{frames}", "ESC: cancel this point")
        key = cv2.waitKey(1) & 0xff
        if window_closed(view.window) or key in (27, ord("q"), ord("Q")):
            return None
    spread = np.linalg.norm(np.std(centers, axis=0))
    return np.median(centers, axis=0), spread, last


def draw_guides(image, placements, target_xy, image_size):
    """기록한 점(초록 점)과, 4점 이상이면 지금 놓을 꼭짓점의 예상 위치(노란 원)."""
    for _, center, _ in placements:
        cv2.circle(image, tuple(int(round(v)) for v in center), 3, (0, 200, 0), -1)
    if len(placements) >= 4:
        calibration = fit_calibration(np.stack([c for _, c, _ in placements]),
                                      np.stack([b for b, _, _ in placements]), image_size)
        u, v = calibration.to_pixels(target_xy)[0]
        cv2.circle(image, (int(round(u)), int(round(v))), 9, (0, 255, 255), 2)
    return image


def collect_placements(detector, settings, targets, frames):
    """Returns list of (board_xy, center pixel, (frame, detection) for the pose check)."""
    placements = []
    name = settings.target_class
    image_size = detector.config.size
    message, announced = "", -1
    try:
        view = FullscreenView("Cube calibration (yolo_vision YOLO)")
        index = 0
        while index < len(targets):
            target_xy, label, label_ko = targets[index]
            if announced != index:
                print(f"[{index+1}/{len(targets)}] 큐브 중심을 {label_ko}에 놓고 변을 칸 선에 맞춘 뒤 SPACE")
                announced = index
            frame, detections, target = detector.read()
            title = f"[{index+1}/{len(targets)}] {name} center on corner: {label}, edges along grid lines"
            state = "detected" if target is not None else "NOT detected"
            image = draw_guides(draw_detections(frame, detections, detector.config), placements, target_xy, image_size)
            view.show(image, f"{title} | {name} {state}",
                      message or f"SPACE: record | F: record without check | N: skip | Q/ESC: finish "
                                 f"(accepted={len(placements)})")
            key = cv2.waitKey(1) & 0xff
            if window_closed(view.window) or key in (27, ord("q"), ord("Q")):
                break
            if key in (ord("n"), ord("N")):
                index, message = index + 1, ""
            elif key in (32, ord("f"), ord("F")):
                result = record_center(detector, view, title, frames)
                if result is None:
                    continue
                center, spread, last = result
                problem = None if key in (ord("f"), ord("F")) else placement_problem(
                    [c for _, c, _ in placements], [b for b, _, _ in placements], center, target_xy, image_size,
                    WRONG_CORNER_M)
                if problem:
                    message = f"NOT accepted: {problem} | SPACE: retry | F: accept anyway | N: skip"
                    print(f"  받지 않음: {problem} (픽셀 {center[0]:.1f}, {center[1]:.1f}). 위치를 확인하고 다시 SPACE")
                    continue
                placements.append((np.asarray(target_xy), center, last))
                print(f"  기록: pixel ({center[0]:.1f}, {center[1]:.1f}), spread {spread:.2f} px")
                index, message = index + 1, ""
    finally:
        cv2.destroyAllWindows()
    return placements


def calibrate(args, config, settings, output):
    targets = calibration_targets(settings)
    if len(targets) < 4:
        raise ValueError("calibration.points_cells(또는 points_m)에 4개 이상의 위치가 필요합니다.")
    frames = int(settings.data["calibration"].get("frames", 15))
    detector = Detector(args, config, settings)
    try:
        placements = collect_placements(detector, settings, targets, frames)
    finally:
        detector.release()
    if len(placements) < 4:
        print(f"대응점이 {len(placements)}개라 보정하지 않았습니다 (4개 이상 필요).")
        return
    board = np.stack([b for b, _, _ in placements])
    centers = np.stack([c for _, c, _ in placements])
    calibration = fit_calibration(centers, board, config.size)

    print("\npoint  board (mm)        residual  mask (mm)   yaw (deg, should be ~0)")
    for (target, _, (frame, detection)), residual in zip(placements, calibration_residuals(calibration)):
        pose, reason = estimate_cube_pose(frame, detection, calibration, settings)
        mask = f"{pose.sides_m[0]*1000:4.0f}x{pose.sides_m[1]*1000:<4.0f}" if pose else "   -     "
        yaw = f"{math.degrees(pose.yaw):+6.1f}" if pose else reason
        flag = "  <- check" if residual > WARN_RESIDUAL_M else ""
        print(f"       ({target[0]*1000:6.1f}, {target[1]*1000:6.1f})  {residual*1000:5.1f} mm  {mask}   {yaw}{flag}")
    print(f"RMS {calibration.rms_error_m*1000:.2f} mm over {len(placements)} points")
    if calibration.rms_error_m > WARN_RESIDUAL_M:
        print("Warning: 오차가 큽니다. 큐브를 표시 중심에 정확히 놓았는지, 카메라가 고정되었는지 확인하세요.")
    max_rms = float(settings.data["calibration"].get("max_rms_m", WARN_RESIDUAL_M))
    if calibration.rms_error_m > max_rms and not args.force:
        print(f"저장하지 않았습니다: RMS {calibration.rms_error_m*1000:.1f} mm > {max_rms*1000:.0f} mm. "
              "'<- check' 점의 큐브 위치를 확인하고 다시 실행하세요 (그래도 저장하려면 --force).")
        return
    calibration.save(output)
    print(f"Saved: {output}\nROS 노드에 반영하려면 colcon build를 다시 실행하세요.")


def check(args, config, settings, path):
    calibration = load_calibration(path, config.size)
    if calibration is None:
        raise FileNotFoundError(f"보정 파일이 없습니다: {path}. 먼저 python3 cube_calibrate.py 를 실행하세요.")
    print(f"Calibration: RMS {calibration.rms_error_m*1000:.1f} mm, {len(calibration.pixels)} points")
    grid = board_grid(settings)
    detector = Detector(args, config, settings)
    last_print = 0.0
    try:
        view = FullscreenView("Cube pose check")
        while True:
            frame, detections, target = detector.read()
            pose, reason = (estimate_cube_pose(frame, target, calibration, settings) if target is not None
                            else (None, "not detected"))
            image = draw_cube_pose(draw_detections(frame, detections, config), pose, reason)
            status = f"{settings.target_class}: {format_pose(pose, reason)}"
            if pose is not None:                       # 가장 가까운 칸 꼭짓점과의 차이 (꼭짓점에 놓고 확인)
                f, l = np.rint((pose.xy - np.asarray(grid.origin_xy_m)) / grid.square_m).astype(int)
                dx, dy = (pose.xy - grid.corner_xy(int(f), int(l))) * 1000
                status += f" | corner {grid.describe(int(f), int(l))}: dx {dx:+.1f} dy {dy:+.1f} mm"
            view.show(image, "Q/ESC: finish", status)
            if time.monotonic() - last_print >= 0.5:
                print(status, flush=True)
                last_print = time.monotonic()
            key = cv2.waitKey(1) & 0xff
            if window_closed(view.window) or key in (27, ord("q"), ord("Q")):
                break
    finally:
        detector.release()
        cv2.destroyAllWindows()


def main():
    os.environ["YOLO_AUTOINSTALL"] = "false"
    args = parse_arguments()
    config = load_config(args.config, ROOT)
    settings = load_pose_settings(args.cube_config, config.names.values())
    output = (args.calibration.expanduser().resolve() if args.calibration
              else (ROOT / settings.data["paths"]["calibration"]).resolve())
    if args.check:
        check(args, config, settings, output)
    else:
        calibrate(args, config, settings, output)


if __name__ == "__main__":
    main()
