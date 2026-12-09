#!/usr/bin/env python3
"""Top camera -> robot base_link calibration with the week7 YOLO detector, and a live pose check.

    python3 cube_calibrate.py            # 보정: cube_pose.yaml calibration.points_m 순서대로 진행
    python3 cube_calibrate.py --check    # 확인: 큐브 base_link xy (mm), yaw, 색상 분할 윤곽을 실시간 표시

준비: 작업판에 calibration.points_m 위치(base_link xy)를 표시한다. 탑 카메라는 실제로 쓸 위치에 고정한다.
점마다: 큐브(target_class, 기본 cube1) 중심을 표시 위에 놓고, 변을 base_link x축에 나란히 둔 뒤(yaw 0)
SPACE를 누르면 YOLO Box 중심을 calibration.frames 프레임 동안 모아 중앙값을 대응점으로 쓴다.
실행 때(ROS 노드)와 같은 검출기·같은 점으로 재므로, 비스듬히 보여 Box 중심이 밀리는 만큼이 보정에 함께
들어간다 (cube_vision/cube_geometry.py 설명). 카메라를 움직이거나 해상도를 바꾸면 다시 보정한다.

결과: cube_pose.yaml paths.calibration (기본 cube_vision/config/top_camera_calibration.yaml).
ROS 노드는 설치된 share 폴더의 파일을 읽으므로, 보정 후 colcon build를 다시 한다.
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
sys.path.insert(0, str(ROOT / "week07_vision_control"))
sys.path.insert(0, str(ROOT / "cube_vision"))
from week07_vision_control.vision_common import (
    draw_detections, load_config, load_model, open_source, predict, sample_frame,
)
from cube_vision.cube_geometry import (
    calibration_residuals, draw_cube_pose, estimate_cube_pose, fit_calibration, format_pose, load_calibration,
    load_pose_settings,
)
from yolo_dataset_tool import DEFAULT_CONFIG, FullscreenView, window_closed

DEFAULT_CUBE_CONFIG = ROOT / "cube_vision/config/cube_pose.yaml"
WARN_RESIDUAL_M = 0.003


def parse_arguments():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="week7 vision.yaml (클래스·카메라·추론)")
    p.add_argument("--cube-config", type=Path, default=DEFAULT_CUBE_CONFIG)
    p.add_argument("--model", type=Path, help="기본: vision.yaml paths.model")
    p.add_argument("--calibration", type=Path, help="기본: cube_pose.yaml paths.calibration")
    p.add_argument("--check", action="store_true", help="보정하지 않고 저장된 보정으로 pose를 실시간 표시")
    p.add_argument("--source")
    p.add_argument("--sensor-id", type=int)
    p.add_argument("--device")
    return p.parse_args()


class Detector:
    """Camera frame -> (output-size frame, week7 detections, target detection or None)."""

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


def collect_placements(detector, settings, targets, frames):
    """Returns list of (board_xy, center pixel, (frame, detection) for the pose check)."""
    placements = []
    name = settings.target_class
    try:
        view = FullscreenView("Cube calibration (week7 YOLO)")
        index = 0
        while index < len(targets):
            x, y = targets[index]
            frame, detections, target = detector.read()
            title = f"[{index+1}/{len(targets)}] {name} center at base ({x*1000:.0f}, {y*1000:.0f}) mm, edges along x"
            state = "detected" if target is not None else "NOT detected"
            view.show(draw_detections(frame, detections, detector.config), f"{title} | {name} {state} | SPACE: record",
                      f"N: skip this point | Q/ESC: finish (accepted={len(placements)})")
            key = cv2.waitKey(1) & 0xff
            if window_closed(view.window) or key in (27, ord("q"), ord("Q")):
                break
            if key in (ord("n"), ord("N")):
                index += 1
            elif key == 32:
                result = record_center(detector, view, title, frames)
                if result is None:
                    continue
                center, spread, last = result
                placements.append((np.asarray([x, y]), center, last))
                print(f"Accepted {title}: pixel ({center[0]:.1f}, {center[1]:.1f}), spread {spread:.2f} px")
                index += 1
    finally:
        cv2.destroyAllWindows()
    return placements


def calibrate(args, config, settings, output):
    targets = [tuple(map(float, p)) for p in settings.data["calibration"]["points_m"]]
    if len(targets) < 4:
        raise ValueError("calibration.points_m에 4개 이상의 위치가 필요합니다.")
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
    calibration.save(output)
    print(f"Saved: {output}\nROS 노드에 반영하려면 colcon build를 다시 실행하세요.")


def check(args, config, settings, path):
    calibration = load_calibration(path, config.size)
    if calibration is None:
        raise FileNotFoundError(f"보정 파일이 없습니다: {path}. 먼저 python3 cube_calibrate.py 를 실행하세요.")
    print(f"Calibration: RMS {calibration.rms_error_m*1000:.1f} mm, {len(calibration.pixels)} points")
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
