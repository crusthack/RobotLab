#!/usr/bin/env python3
"""Collect and label top-camera images for the cube YOLO Pose model (week7 도구를 프로젝트용으로 확장).

    python3 yolo_dataset_tool.py                  # 촬영·라벨링 (Q/ESC로 끝내면 train/val 자동 분할)
    python3 yolo_dataset_tool.py --prepare-only   # 저장된 데이터만 다시 분할

라벨링 순서 (vision.yaml의 classes 순서): 클래스마다 Box를 그리고,
  corners 클래스(cube)는 윗면 꼭짓점 4개를 아무 순서로 클릭 -> 도구가 정해진 순서로 정렬해 저장
  manual 클래스(tip)는 점 1개 클릭
보이지 않는 꼭짓점은 N(위치 미상). 꼭짓점을 3개만 알아도 나머지 순서는 정해지고, 2개 이하면 모두 미상.

train/val은 촬영 세션(이 도구를 한 번 실행한 단위) 단위로 나눈다. 같은 세션의 비슷한 프레임이
양쪽에 섞이면 val 점수가 실제보다 좋게 나오기 때문이다. 세션이 하나뿐이면 프레임 단위로 나누고 경고한다.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import random
import re
import shutil
import subprocess
import sys
import time

import cv2
import numpy as np
import yaml

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "cube_vision"))
from cube_vision.cube_geometry import order_labeled_corners
from cube_vision.vision_common import (
    check_contract, class_color, load_config, open_source, sample_frame, write_contract,
)

DEFAULT_CONFIG = ROOT / "cube_vision/config/vision.yaml"
SESSION_SEPARATOR = "__"
UNKNOWN = (0.0, 0.0, 0)


@dataclass(frozen=True)
class PoseAnnotation:
    class_id: int
    roi: tuple                  # x, y, w, h (pixels of the frozen frame)
    keypoints: tuple            # keypoint_count x (x, y, visibility)


def roi_center(roi):
    x, y, width, height = roi
    return x + width / 2, y + height / 2


def clipped_roi(start, end, shape):
    height, width = shape[:2]
    x1, x2 = sorted((max(0, min(width - 1, start[0])), max(0, min(width - 1, end[0]))))
    y1, y2 = sorted((max(0, min(height - 1, start[1])), max(0, min(height - 1, end[1]))))
    return x1, y1, x2 - x1, y2 - y1


def expand_roi_to_include_points(roi, points, width, height):
    x1, y1, w, h = roi
    x2, y2 = x1 + w, y1 + h
    for px, py, visibility in points:
        if visibility:
            x1, y1 = max(0, min(x1, int(px) - 4)), max(0, min(y1, int(py) - 4))
            x2, y2 = min(width, max(x2, int(px) + 4)), min(height, max(y2, int(py) + 4))
    return x1, y1, x2 - x1, y2 - y1


def validate_label_text(text, config):
    count = config.keypoint_count
    seen = []
    for line in text.splitlines():
        if not line.strip():
            continue
        values = line.split()
        if len(values) != 5 + 3 * count:
            raise ValueError(f"YOLO Pose 라벨은 {5 + 3 * count}개 값(Keypoint {count}개)이어야 합니다. "
                             "다른 설정의 라벨과 섞지 마세요.")
        class_id = int(values[0])
        numbers = np.asarray([float(v) for v in values[1:]])
        if class_id not in config.names:
            raise ValueError("클래스 ID가 올바르지 않습니다.")
        if not np.isfinite(numbers).all():
            raise ValueError("라벨 값은 유한해야 합니다.")
        cx, cy, w, h = numbers[:4]
        points = numbers[4:].reshape(count, 3)
        if np.any(numbers[:4] < 0) or np.any(numbers[:4] > 1) or np.any(points[:, :2] < 0) or np.any(points[:, :2] > 1):
            raise ValueError("라벨 좌표는 [0, 1] 범위여야 합니다.")
        if w <= 0 or h <= 0 or cx - w/2 < -1e-7 or cx + w/2 > 1+1e-7 or cy - h/2 < -1e-7 or cy + h/2 > 1+1e-7:
            raise ValueError("Box 범위가 올바르지 않습니다.")
        for px, py, visibility in points:
            if visibility not in (0, 1, 2):
                raise ValueError("visibility는 0, 1, 2 중 하나여야 합니다.")
            if visibility == 0 and (px != 0 or py != 0):
                raise ValueError("위치 미상 Keypoint는 0 0 0으로 저장합니다.")
        if np.any(points[config.point_count(class_id):, 2] != 0):
            raise ValueError(f"{config.names[class_id]}는 Keypoint {config.point_count(class_id)}개만 씁니다.")
        seen.append(class_id)
    if seen != sorted(set(seen)):
        raise ValueError("클래스당 객체 한 개를 ID 순서대로 기록해야 합니다.")


def yolo_pose_label(annotation, width, height):
    x, y, w, h = annotation.roi
    fields = [f"{(x+w/2)/width:.8f}", f"{(y+h/2)/height:.8f}", f"{w/width:.8f}", f"{h/height:.8f}"]
    for px, py, visibility in annotation.keypoints:
        fields += [f"{px/width:.8f}", f"{py/height:.8f}", str(int(visibility))]
    return f"{annotation.class_id} " + " ".join(fields) + "\n"


class AnnotationSession:
    """Box/click stages generated from class settings, including absent objects and unknown points."""

    def __init__(self, config):
        self.config = config
        self.stages = []                    # (class index, "box" | "point", point slot)
        for index in range(len(config.classes)):
            self.stages.append((index, "box", 0))
            if config.classes[index]["point_mode"] != "box_center":
                self.stages += [(index, "point", slot) for slot in range(config.point_count(index))]
        self.step = 0
        self.boxes = [None] * len(config.classes)
        # 클릭한 점 (None = 아직 입력 안 함 또는 N으로 위치 미상)
        self.points = [[None] * config.point_count(i) for i in range(len(config.classes))]

    @property
    def done(self):
        return self.step >= len(self.stages)

    @property
    def current(self):
        return self.stages[self.step]

    def reset_current(self):
        index, kind, slot = self.current
        if kind == "box":
            self.boxes[index] = None
            self.points[index] = [None] * len(self.points[index])
        else:
            self.points[index][slot] = None

    def back(self):
        self.step = max(0, self.step - 1)
        while self.step > 0:
            index, kind, _ = self.current
            if kind == "point" and self.boxes[index] is None:   # 없는 객체로 건너뛴 점 단계
                self.step -= 1
            else:
                break

    def advance(self, absent=False):
        index, kind, slot = self.current
        if kind == "box":
            if absent:
                self.boxes[index] = None
                self.points[index] = [None] * len(self.points[index])
                self.step += 1
                while not self.done and self.current[0] == index:
                    self.step += 1
                return True
            if self.boxes[index] is None:
                return False
        else:
            if absent:
                self.points[index][slot] = None
            elif self.points[index][slot] is None:
                return False
        self.step += 1
        return True

    def class_keypoints(self, index):
        """Keypoints of one class, padded to the shared keypoint count."""
        mode = self.config.classes[index]["point_mode"]
        count = self.config.keypoint_count
        if mode == "box_center":
            points = [(*roi_center(self.boxes[index]), 2)]
        elif mode == "manual":
            point = self.points[index][0]
            points = [(*point, 2) if point is not None else UNKNOWN]
        else:
            points = order_labeled_corners(self.points[index])
        return tuple(points) + (UNKNOWN,) * (count - len(points))

    def annotations(self, shape):
        result = []
        height, width = shape[:2]
        for index, box in enumerate(self.boxes):
            if box is None:
                continue
            keypoints = self.class_keypoints(index)
            box = expand_roi_to_include_points(box, keypoints, width, height)
            result.append(PoseAnnotation(index, box, keypoints))
        return result


@dataclass(frozen=True)
class ViewTransform:
    source_width: int
    source_height: int
    width: int
    height: int

    @property
    def geometry(self):
        scale = min(self.width / self.source_width, self.height / self.source_height)
        w, h = round(self.source_width * scale), round(self.source_height * scale)
        return (self.width - w)//2, (self.height - h)//2, w, h

    def to_source(self, x, y, clamp=False):
        left, top, w, h = self.geometry
        if not clamp and not (left <= x < left+w and top <= y < top+h):
            return None
        return (
            max(0, min(self.source_width-1, int((x-left)*self.source_width/w))),
            max(0, min(self.source_height-1, int((y-top)*self.source_height/h))),
        )

    def render(self, frame):
        canvas = np.zeros((self.height, self.width, 3), np.uint8)
        left, top, w, h = self.geometry
        canvas[top:top+h, left:left+w] = cv2.resize(frame, (w, h))
        return canvas


def desktop_size():
    try:
        result = subprocess.run(["xrandr", "--listmonitors"], capture_output=True, text=True, timeout=3, check=True)
        monitors = sorted(result.stdout.splitlines()[1:], key=lambda line: "*" not in line)
        for line in monitors:
            match = re.search(r"(\d+)/\d+x(\d+)/\d+\+", line)
            if match:
                return tuple(map(int, match.groups()))
    except (OSError, subprocess.SubprocessError):
        pass
    return 1280, 720


def window_closed(window):
    try:
        visible = cv2.getWindowProperty(window, cv2.WND_PROP_VISIBLE)
        return visible == 0 if visible >= 0 else cv2.getWindowProperty(window, cv2.WND_PROP_FULLSCREEN) < 0
    except cv2.error:
        return True


class FullscreenView:
    def __init__(self, window="Cube dataset"):
        self.window = window
        width, height = desktop_size()
        cv2.namedWindow(window, cv2.WINDOW_NORMAL | cv2.WINDOW_FREERATIO)
        cv2.resizeWindow(window, width, height)
        cv2.imshow(window, np.zeros((height, width, 3), np.uint8))
        cv2.setWindowProperty(window, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
        cv2.waitKey(30)
        self.transform = ViewTransform(640, 480, width, height)

    def show(self, frame, prompt, detail=""):
        self.transform = ViewTransform(frame.shape[1], frame.shape[0], self.transform.width, self.transform.height)
        canvas = self.transform.render(frame)
        for y, text in ((27, prompt), (54, detail)):
            cv2.putText(canvas, text, (12, y), cv2.FONT_HERSHEY_SIMPLEX, .6, (0, 0, 0), 4)
            cv2.putText(canvas, text, (12, y), cv2.FONT_HERSHEY_SIMPLEX, .6, (0, 255, 255), 1)
        cv2.imshow(self.window, canvas)




def stage_prompt(session, config):
    index, kind, slot = session.current
    name, mode = config.names[index], config.classes[index]["point_mode"]
    if kind == "box":
        what = "drag BOX"
    elif mode == "corners":
        what = f"click TOP-FACE CORNER {slot+1}/4 (any order)"
    else:
        what = "click POINT"
    return f"{session.step+1}/{len(session.stages)} {name}: {what} | SPACE: next/save | N: absent/unknown"


def annotate_frame(frame, view, config):
    session = AnnotationSession(config)
    drag = {"start": None, "end": None}

    def mouse(event, x, y, flags, userdata):
        point = view.transform.to_source(x, y, clamp=drag["start"] is not None)
        if point is None or session.done:
            return
        index, kind, slot = session.current
        if kind == "box":
            if event == cv2.EVENT_LBUTTONDOWN:
                session.reset_current()
                drag["start"] = drag["end"] = point
            elif event == cv2.EVENT_MOUSEMOVE and drag["start"] is not None:
                drag["end"] = point
            elif event == cv2.EVENT_LBUTTONUP and drag["start"] is not None:
                box = clipped_roi(drag["start"], point, frame.shape)
                if box[2] > 2 and box[3] > 2:
                    session.boxes[index] = box
                drag["start"] = drag["end"] = None
        elif event == cv2.EVENT_LBUTTONDOWN:
            session.points[index][slot] = tuple(map(float, point))

    cv2.setMouseCallback(view.window, mouse)
    try:
        while not session.done:
            display = frame.copy()
            for a in session.annotations(frame.shape):
                x, y, w, h = a.roi
                color = class_color(a.class_id)
                cv2.rectangle(display, (x, y), (x+w, y+h), color, 2)
                numbered = config.classes[a.class_id]["point_mode"] == "corners"
                for number, (px, py, visibility) in enumerate(a.keypoints, start=1):
                    if not visibility:
                        continue
                    cv2.drawMarker(display, (int(px), int(py)), color, cv2.MARKER_CROSS, 20, 2)
                    if numbered:     # 정렬된 번호: 라벨러가 순서 규칙이 적용된 결과를 확인
                        cv2.putText(display, str(number), (int(px)+8, int(py)-8),
                                    cv2.FONT_HERSHEY_SIMPLEX, 1.0, color, 2)
            for index, clicks in enumerate(session.points):     # 정렬 전 클릭 (3개 미만일 때도 보이게)
                for point in clicks:
                    if point is not None:
                        cv2.circle(display, (int(point[0]), int(point[1])), 6, class_color(index), 2)
            if drag["start"] is not None:
                cv2.rectangle(display, drag["start"], drag["end"], (0, 255, 255), 2)
            view.show(display, stage_prompt(session, config), "BACKSPACE: previous | R: redo | ESC: cancel")
            key = cv2.waitKey(20) & 0xff
            if window_closed(view.window) or key in (27, ord("q"), ord("Q")):
                return None
            if key in (8, 127):
                session.back()
                drag["start"] = drag["end"] = None
            elif key in (ord("r"), ord("R")):
                session.reset_current()
                drag["start"] = drag["end"] = None
            elif key in (ord("n"), ord("N")):
                session.advance(absent=True)
                drag["start"] = drag["end"] = None
            elif key == 32 and drag["start"] is None:
                session.advance()
        return session.annotations(frame.shape)
    finally:
        cv2.setMouseCallback(view.window, lambda *args: None)


def ensure_dataset(root, config):
    root.mkdir(parents=True, exist_ok=True)
    metadata = root / "vision.json"
    if metadata.exists():
        check_contract(metadata, config)
    elif any((root / "raw/images").glob("*.jpg")):
        raise ValueError("기존 데이터에 기준점 설정 기록이 없습니다. --dataset-dir로 새 폴더를 지정하세요.")
    else:
        write_contract(metadata, config)


def valid_samples(root):
    images = sorted((root / "raw/images").glob("*.jpg"))
    missing = [p.name for p in images if not (root / "raw/labels" / (p.stem+".txt")).is_file()]
    if missing:
        raise ValueError(f"라벨이 없는 이미지가 있습니다: {missing[:5]}")
    return images


def session_of(image):
    """Capture session of a sample (file name prefix), 'legacy' for files without one."""
    return image.stem.split(SESSION_SEPARATOR)[0] if SESSION_SEPARATOR in image.stem else "legacy"


def save_sample(frame, text, root, config, session):
    validate_label_text(text, config)
    ensure_dataset(root, config)
    for folder in ("raw/images", "raw/labels"):
        (root / folder).mkdir(parents=True, exist_ok=True)
    stem = f"{session}{SESSION_SEPARATOR}" + time.strftime("%H%M%S") + f"_{time.time_ns()%1_000_000_000:09d}"
    image, label = root / "raw/images" / (stem+".jpg"), root / "raw/labels" / (stem+".txt")
    if not cv2.imwrite(str(image), sample_frame(frame, config)):
        raise RuntimeError(f"이미지 저장 실패: {image}")
    try:
        label.write_text(text, encoding="utf-8")
    except Exception:
        image.unlink(missing_ok=True)
        raise
    return image


def delete_latest_sample(root):
    samples = valid_samples(root)
    if not samples:
        return None
    latest = max(samples, key=lambda p: p.stat().st_mtime_ns)
    latest.unlink()
    (root / "raw/labels" / (latest.stem+".txt")).unlink()
    return latest


def split_samples(samples, ratio, seed):
    """Validation file names: whole sessions until ~ratio of the samples, frame split if one session."""
    rng = random.Random(seed)
    if len(samples) < 2:
        return set(), "single"
    sessions = sorted({session_of(p) for p in samples})
    if len(sessions) < 2:
        shuffled = samples.copy()
        rng.shuffle(shuffled)
        count = max(1, min(len(samples)-1, round(len(samples)*ratio)))
        return {p.name for p in shuffled[:count]}, "frame"
    rng.shuffle(sessions)
    by_session = {s: [p.name for p in samples if session_of(p) == s] for s in sessions}
    target = ratio * len(samples)
    val = set()
    for session in sessions[:-1]:                  # 마지막 세션 하나는 반드시 train에 남김
        if val and len(val) + len(by_session[session]) / 2 > target:
            break
        val |= set(by_session[session])
    return val, "session"


def prepare_dataset(root, config):
    ensure_dataset(root, config)
    samples = valid_samples(root)
    if not samples:
        raise ValueError("학습용 이미지가 없습니다. 먼저 데이터를 수집하세요.")
    for image in samples:
        validate_label_text((root / "raw/labels" / (image.stem+".txt")).read_text(encoding="utf-8"), config)
    val, mode = split_samples(samples, config.data["training"]["validation_ratio"], config.data["training"]["seed"])
    if mode == "frame":
        print("Warning: 촬영 세션이 하나뿐이라 프레임 단위로 나눕니다. 비슷한 프레임이 train/val에 섞여 "
              "val 점수가 실제보다 좋게 나올 수 있으니, 다른 날·조명으로 세션을 더 촬영하세요.")
    for kind in ("images", "labels"):
        for split in ("train", "val"):
            directory = root / kind / split
            directory.mkdir(parents=True, exist_ok=True)
            for old in directory.iterdir():
                if old.is_file() and old.suffix in (".jpg", ".txt", ".cache"):
                    old.unlink()
    for image in samples:
        split = "val" if image.name in val else "train"
        shutil.copy2(image, root / "images" / split / image.name)
        label = root / "raw/labels" / (image.stem+".txt")
        shutil.copy2(label, root / "labels" / split / label.name)
    # Ultralytics may cache sibling labels/train.cache and labels/val.cache.
    for split in ("train", "val"):
        (root / "labels" / (split+".cache")).unlink(missing_ok=True)
    # 좌우 반전은 학습에서 끄지만(fliplr=0), Ultralytics가 Keypoint 수와 같은 길이를 요구한다.
    data = {"path": root.resolve().as_posix(), "train": "images/train", "val": "images/val",
            "kpt_shape": config.kpt_shape, "flip_idx": list(range(config.keypoint_count)),
            "names": config.names}
    (root / "dataset.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return len(samples)-len(val), len(val)


def collect(args, root, config):
    ensure_dataset(root, config)
    session = time.strftime("s%Y%m%d_%H%M%S")
    capture = open_source(config, args.source, args.sensor_id)
    try:
        view = FullscreenView()
        while True:
            ok, frame = capture.read()
            if not ok:
                source = str(args.source or config.data["camera"]["source"])
                if source.lower() != "csi" and not source.isdigit():
                    break
                raise RuntimeError("카메라 프레임을 읽을 수 없습니다.")
            view.show(frame, "SPACE: freeze/label | U: delete latest | Q/ESC: finish",
                      f"session={session} saved={len(valid_samples(root))}")
            key = cv2.waitKey(20) & 0xff
            if window_closed(view.window) or key in (27, ord("q"), ord("Q")):
                break
            if key in (ord("u"), ord("U")):
                print(f"Deleted: {delete_latest_sample(root)}")
            elif key == 32:
                frozen = frame.copy()
                annotations = annotate_frame(frozen, view, config)
                if annotations is not None:
                    h, w = frozen.shape[:2]
                    text = "".join(yolo_pose_label(a, w, h) for a in annotations)
                    print(f"Saved: {save_sample(frozen, text, root, config, session).name}")
    finally:
        capture.release()
        cv2.destroyAllWindows()


def parse_arguments():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--dataset-dir", type=Path)
    parser.add_argument("--source")
    parser.add_argument("--sensor-id", type=int)
    parser.add_argument("--prepare-only", action="store_true")
    return parser.parse_args()


def main():
    args = parse_arguments()
    config = load_config(args.config, ROOT)
    root = args.dataset_dir.expanduser().resolve() if args.dataset_dir else config.path_for("dataset")
    if not args.prepare_only:
        collect(args, root, config)
        if not valid_samples(root):
            print("저장한 이미지가 없어 정상 종료합니다.")
            return
    train, val = prepare_dataset(root, config)
    print(f"Dataset: {root / 'dataset.yaml'} | train={train}, val={val}")


if __name__ == "__main__":
    main()
