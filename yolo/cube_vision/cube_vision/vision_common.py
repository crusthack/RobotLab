"""Shared settings, image geometry, and prediction selection (no ROS imports)."""

from __future__ import annotations

from dataclasses import dataclass
import json
import math
from pathlib import Path
import re

import cv2
import numpy as np
import yaml

from .cube_geometry import CORNER_COUNT, BoardCalibration, cube_pose_from_corners

POINT_COUNTS = {"box_center": 1, "manual": 1, "corners": CORNER_COUNT}


@dataclass
class VisionConfig:
    path: Path
    root: Path
    data: dict

    @property
    def classes(self):
        return self.data["classes"]

    @property
    def names(self):
        return {index: item["name"] for index, item in enumerate(self.classes)}

    def point_count(self, index):
        """Keypoints this class actually uses (the rest are stored as unknown)."""
        return POINT_COUNTS[self.classes[index]["point_mode"]]

    @property
    def keypoint_count(self):
        """Ultralytics kpt_shape[0]: one keypoint count shared by every class."""
        return max(self.point_count(i) for i in range(len(self.classes)))

    @property
    def kpt_shape(self):
        return [self.keypoint_count, 3]

    @property
    def size(self):
        camera = self.data["camera"]
        return int(camera["output_width"]), int(camera["output_height"])

    def resolve(self, value):
        path = Path(value).expanduser()
        return (path if path.is_absolute() else self.root / path).resolve()

    def path_for(self, key):
        return self.resolve(self.data["paths"][key])

    def contract(self):
        return {
            "classes": self.classes,
            "kpt_shape": self.kpt_shape,
            "image_size": list(self.size),
        }


def load_config(path, root=None):
    path = Path(path).expanduser().resolve()
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not data.get("classes"):
        raise ValueError("vision.yaml에 classes 목록이 필요합니다.")
    names = []
    for item in data["classes"]:
        name = item.get("name", "")
        if not re.fullmatch(r"[a-z][a-z0-9_]*", name):
            raise ValueError("클래스 이름은 영문 소문자로 시작하는 소문자/숫자/_ 문자열이어야 합니다.")
        if item.get("point_mode") not in POINT_COUNTS:
            raise ValueError(f"{name}: point_mode는 {', '.join(POINT_COUNTS)} 중 하나여야 합니다.")
        names.append(name)
    if len(names) != len(set(names)):
        raise ValueError("클래스 이름이 중복되었습니다.")
    for key in ("capture_width", "capture_height", "output_width", "output_height", "framerate", "publish_hz"):
        if float(data["camera"][key]) <= 0:
            raise ValueError(f"camera.{key}는 양수여야 합니다.")
    if not 0 < float(data["training"]["validation_ratio"]) < 1:
        raise ValueError("validation_ratio는 0과 1 사이여야 합니다.")
    for key in ("confidence", "keypoint_confidence", "iou"):
        if not 0 <= float(data["inference"][key]) <= 1:
            raise ValueError(f"inference.{key}는 [0, 1] 범위여야 합니다.")
    if any(item["point_mode"] == "corners" for item in data["classes"]):
        cube = data.get("cube") or {}
        if float(cube.get("size_m", 0)) <= 0 or not 0 < float(cube.get("size_tolerance", 0)) < 1:
            raise ValueError("corners 클래스에는 cube.size_m(양수)와 cube.size_tolerance(0~1)가 필요합니다.")
    # Installed ROS nodes pass their share directory explicitly; scripts pass yolo/.
    return VisionConfig(path, Path(root).resolve() if root else path.parents[2], data)


def write_contract(path, config):
    Path(path).write_text(
        json.dumps(config.contract(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def check_contract(path, config):
    path = Path(path)
    if not path.is_file():
        raise ValueError(f"설정 기록이 없습니다: {path}. 새 데이터셋을 수집하거나 학습을 먼저 수행하세요.")
    if json.loads(path.read_text(encoding="utf-8")) != config.contract():
        raise ValueError("클래스 순서/이름/점 기준/영상 규격이 다릅니다. 별도의 데이터셋과 모델을 사용하세요.")


def model_contract_path(model_path):
    return Path(model_path).with_suffix(".vision.json")


def validate_model(model, config):
    names = model.names
    names = {int(k): str(v) for k, v in names.items()} if isinstance(names, dict) else dict(enumerate(names))
    if names != config.names or model.task != "pose":
        raise ValueError(f"모델 클래스/Pose 유형이 설정과 다릅니다: {names}; expected={config.names}")
    backend = model.model
    if isinstance(backend, (str, Path)):
        backend = getattr(getattr(model, "predictor", None), "model", None)
    shape = getattr(backend, "kpt_shape", None)
    if shape is None:
        shape = getattr(backend, "yaml", {}).get("kpt_shape", [])
    if list(shape) != config.kpt_shape:
        raise ValueError(f"모델 Keypoint 수 {list(shape)}가 설정 {config.kpt_shape}와 다릅니다.")


def load_model(path, config):
    import os
    os.environ["YOLO_AUTOINSTALL"] = "false"
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"학습 모델이 없습니다: {path}. yolo_finetune.py를 먼저 실행하세요.")
    check_contract(model_contract_path(path), config)
    from ultralytics import YOLO
    model = YOLO(str(path), task="pose")
    # Exported models expose metadata only after predict() initializes the backend.
    if path.suffix == ".pt":
        validate_model(model, config)
    return model


def sample_frame(frame, config):
    """Use exactly the same stretched image geometry for labels and inference."""
    return cv2.resize(frame, config.size, interpolation=cv2.INTER_AREA)


def csi_pipeline(config, sensor_id=None):
    c = config.data["camera"]
    sensor_id = c["sensor_id"] if sensor_id is None else sensor_id
    return (
        f"nvarguscamerasrc sensor-id={sensor_id} ! "
        "video/x-raw(memory:NVMM), "
        f"width={c['capture_width']}, height={c['capture_height']}, "
        f"framerate={c['framerate']}/1, format=NV12 ! "
        "nvvidconv flip-method=0 ! video/x-raw, format=BGRx ! "
        "videoconvert ! video/x-raw, format=BGR ! "
        "appsink max-buffers=1 drop=true sync=false"
    )


def open_source(config, source=None, sensor_id=None):
    source = str(source if source is not None else config.data["camera"]["source"])
    if source.lower() == "csi":
        capture = cv2.VideoCapture(csi_pipeline(config, sensor_id), cv2.CAP_GSTREAMER)
    elif source.isdigit():
        capture = cv2.VideoCapture(int(source))
        for prop, key in ((cv2.CAP_PROP_FRAME_WIDTH, "capture_width"),
                          (cv2.CAP_PROP_FRAME_HEIGHT, "capture_height"),
                          (cv2.CAP_PROP_FPS, "framerate")):
            capture.set(prop, config.data["camera"][key])
    else:
        capture = cv2.VideoCapture(source)
    if not capture.isOpened():
        capture.release()
        raise RuntimeError(f"영상 입력을 열 수 없습니다: {source}. CSI/GStreamer와 장치 점유를 확인하세요.")
    return capture


def as_numpy(value):
    if value is None:
        return np.empty((0,))
    if hasattr(value, "detach"):
        value = value.detach().cpu()
    return np.asarray(value)


def extract_detections(result, config):
    """One instance per class (highest box confidence that passes the thresholds).

    detection = {bbox, confidence, point, keypoints (K, 2), keypoint_conf (K,), keypoint_confidence}
      box_center : point = Box 중심
      manual     : point = 첫 Keypoint (신뢰도 미달이면 이 후보를 버림)
      corners    : point = 신뢰도를 넘은 꼭짓점들의 평균 (최소 cube.min_corners개 필요)
    """
    if result.boxes is None or len(result.boxes) == 0:
        return {}
    boxes = as_numpy(result.boxes.xyxy)
    confidence = as_numpy(result.boxes.conf)
    classes = as_numpy(result.boxes.cls).astype(int)
    keypoints = getattr(result, "keypoints", None)
    count = config.keypoint_count
    points = as_numpy(keypoints.xy) if keypoints is not None else np.empty((0, count, 2))
    point_conf = as_numpy(keypoints.conf) if keypoints is not None and keypoints.conf is not None \
        else np.ones(points.shape[:2])
    settings = config.data["inference"]
    min_corners = int((config.data.get("cube") or {}).get("min_corners", 3))
    detections = {}
    width, height = config.size
    for class_id, item in enumerate(config.classes):
        mode = item["point_mode"]
        candidates = sorted(np.flatnonzero(classes == class_id), key=lambda i: confidence[i], reverse=True)
        for index in candidates:
            bbox = boxes[index].astype(float)
            if not np.isfinite(bbox).all() or not math.isfinite(float(confidence[index])):
                continue
            if confidence[index] < settings["confidence"] or bbox[2] <= bbox[0] or bbox[3] <= bbox[1]:
                continue
            has_points = points.ndim == 3 and index < len(points) and points.shape[1] >= config.point_count(class_id)
            kpts = points[index].astype(float) if has_points else np.zeros((count, 2))
            kconf = point_conf[index].astype(float) if has_points else np.zeros(count)
            point, keypoint_confidence = (bbox[:2] + bbox[2:]) / 2, None
            if mode == "manual":
                if not has_points or not math.isfinite(kconf[0]) or kconf[0] < settings["keypoint_confidence"]:
                    continue
                point, keypoint_confidence = kpts[0], float(kconf[0])
            elif mode == "corners":
                if not has_points:
                    continue
                good = np.isfinite(kconf[:CORNER_COUNT]) & (kconf[:CORNER_COUNT] >= settings["keypoint_confidence"])
                if int(good.sum()) < min_corners:
                    continue
                point = kpts[:CORNER_COUNT][good].mean(axis=0)
                keypoint_confidence = float(kconf[:CORNER_COUNT][good].min())
            if not np.isfinite(point).all() or not (0 <= point[0] < width and 0 <= point[1] < height):
                continue
            detections[item["name"]] = {
                "bbox": bbox, "point": point,
                "confidence": float(confidence[index]),
                "keypoint_confidence": keypoint_confidence,
                "keypoints": kpts, "keypoint_conf": kconf,
            }
            break
    return detections


def load_calibration(config, path=None):
    """Board calibration or None if it has not been made yet (pixel output still works)."""
    path = Path(path).expanduser() if path else config.path_for("calibration")
    if not path.is_file():
        return None
    return BoardCalibration.load(path, config.size)


def attach_cube_poses(detections, config, calibration):
    """Add detection["pose"] (CubePose in base_link, or None) to every corners class."""
    if calibration is None:
        return detections
    cube = config.data["cube"]
    threshold = config.data["inference"]["keypoint_confidence"]
    for item in config.classes:
        detection = detections.get(item["name"])
        if item["point_mode"] != "corners" or detection is None:
            continue
        corners = detection["keypoints"][:CORNER_COUNT]
        visible = np.isfinite(detection["keypoint_conf"][:CORNER_COUNT]) & \
            (detection["keypoint_conf"][:CORNER_COUNT] >= threshold)
        detection["pose"] = cube_pose_from_corners(
            calibration.to_board(corners), visible, float(cube["size_m"]),
            float(cube["size_tolerance"]), int(cube.get("min_corners", 3)))
    return detections


def predict(model, frame, config):
    s = config.data["inference"]
    result = model.predict(
        source=frame, imgsz=config.data["training"]["imgsz"],
        conf=s["confidence"], iou=s["iou"], device=s["device"],
        max_det=s["max_detections"], verbose=False,
    )[0]
    validate_model(model, config)
    return extract_detections(result, config)


def class_color(index):
    return ((0, 220, 0), (255, 120, 0), (0, 210, 255), (220, 0, 220))[index % 4]


def draw_detections(frame, detections, config):
    display = frame.copy()
    sx, sy = frame.shape[1] / config.size[0], frame.shape[0] / config.size[1]
    threshold = config.data["inference"]["keypoint_confidence"]
    for index, item in enumerate(config.classes):
        detection = detections.get(item["name"])
        if detection is None:
            continue
        bbox = detection["bbox"] * np.array([sx, sy, sx, sy])
        x1, y1, x2, y2 = np.rint(bbox).astype(int)
        color = class_color(index)
        cv2.rectangle(display, (x1, y1), (x2, y2), color, 2)
        if item["point_mode"] == "corners":
            for number, (point, conf) in enumerate(zip(detection["keypoints"][:CORNER_COUNT],
                                                       detection["keypoint_conf"][:CORNER_COUNT]), start=1):
                if not (math.isfinite(conf) and conf >= threshold):
                    continue
                u, v = np.rint(point * [sx, sy]).astype(int)
                cv2.circle(display, (u, v), 5, color, -1)
                cv2.putText(display, str(number), (u + 6, v - 6), cv2.FONT_HERSHEY_SIMPLEX, .6, color, 2)
            pose = detection.get("pose")
            if pose is not None:
                text = f"x={pose.xy[0]*1000:.1f} y={pose.xy[1]*1000:.1f} mm yaw={math.degrees(pose.yaw):+.1f}"
                cv2.putText(display, text, (x1, max(20, y1 - 10)), cv2.FONT_HERSHEY_SIMPLEX, .7, color, 2)
        u, v = np.rint(detection["point"] * [sx, sy]).astype(int)
        cv2.drawMarker(display, (u, v), color, cv2.MARKER_CROSS, 22, 2)
    return display
