"""Check one saved camera frame using the same YOLO and pose functions as the ROS node."""
import argparse
from pathlib import Path
import sys

import cv2

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / "week07_vision_control"), str(ROOT / "cube_vision")]
from week07_vision_control.vision_common import load_config, load_model, predict, sample_frame
from cube_vision.cube_geometry import estimate_cube_pose, format_pose, load_calibration, load_pose_settings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", type=Path, required=True)
    parser.add_argument("--model", type=Path)
    parser.add_argument("--config", type=Path, default=ROOT / "week07_vision_control/config/vision.yaml")
    parser.add_argument("--cube-config", type=Path, default=ROOT / "cube_vision/config/cube_pose.yaml")
    parser.add_argument("--calibration", type=Path, default=ROOT / "cube_vision/config/top_camera_calibration.yaml")
    parser.add_argument("--device")
    args = parser.parse_args()
    config = load_config(args.config, ROOT)
    if args.device:
        config.data["inference"]["device"] = args.device
    settings = load_pose_settings(args.cube_config, config.names.values())
    image = cv2.imread(str(args.image))
    if image is None:
        parser.error(f"Cannot read image: {args.image}")
    frame = sample_frame(image, config)
    detected = predict(load_model(args.model or config.path_for("model"), config), frame, config)
    print("YOLO classes:", ", ".join(detected) or "(none)", flush=True)
    target = detected.get(settings.target_class)
    if target is None:
        parser.exit(2, f"No YOLO detection for {settings.target_class}.\n")
    print("Target:", settings.target_class, "bbox:", target["bbox"])
    calibration = load_calibration(args.calibration, config.size)
    if calibration is None:
        parser.exit(3, "Target detected. Calibrate the board before requesting base_link pose.\n")
    pose, reason = estimate_cube_pose(frame, target, calibration, settings)
    print("Calibration RMS (mm):", round(1000 * calibration.rms_error_m, 2))
    print(format_pose(pose, reason))
    if pose is None:
        parser.exit(4)


if __name__ == "__main__":
    main()
