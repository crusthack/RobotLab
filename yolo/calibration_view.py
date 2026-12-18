"""Camera calibration window and display scaling from RobotLab."""
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
import cv2
import numpy as np

DEFAULT_CONFIG = Path(__file__).resolve().parent / "yolo_vision/config/vision.yaml"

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
    def __init__(self, window="RobotLab · Camera capture"):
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
