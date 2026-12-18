#!/usr/bin/env python3
"""ROS node: yolo_vision YOLO detector + cube base_link pose.

yolo_vision.yolo_object_detector를 그대로 이어받아 yolo_vision 토픽을 모두 내고
(/vision/<class>/pixel, detected, confidence, bbox, /vision/debug_image), 추론을 한 번 더 하지 않고
같은 결과로 target_class(기본 cube1)의 위치를 추가로 낸다.

    /vision/cube/pose (PoseStamped, frame_id=base_link)
        position.x/y = 큐브 중심 (m, YOLO Box 중심 + homography). position.z는 측정값이 아니라 0.
        orientation = yaw (z축 회전, [-45, 45) deg로 접은 값, Box 안 색상 분할 윤곽에서).
        header.stamp = 영상의 촬영 시각 (제어 쪽에서 지연(age)을 계산).
    큐브가 안 보이거나, 색상 분할이 실패하거나, 크기가 맞지 않거나, 보정 파일이 없으면 pose를 보내지 않는다
    (마지막 값을 이어 쓰지 않음).

    occlusion_fallback:=true (기본 false): YOLO가 큐브를 찾았는데 팔에 가려 색상 영역이 없거나 작으면,
    Box 중심 xy와 직전 정상 검출의 yaw로 pose를 보낸다 (cube_pose.yaml occlusion_fallback.min_confidence 이상일 때).
    01v2 실물에서 그리퍼가 큐브 위에 머물 때 검출이 끊겨 정책이 멈춘 문제 대응. 정상 검출이 한 번도 없었으면 보내지 않는다.
"""

import math
import os
from pathlib import Path
import time

from ament_index_python.packages import get_package_share_directory
from geometry_msgs.msg import PoseStamped
import rclpy
from yolo_vision.vision_common import draw_detections, predict, sample_frame
from yolo_vision.yolo_object_detector import YoloObjectDetector

from .cube_geometry import draw_cube_pose, estimate_cube_pose, format_pose, load_calibration, load_pose_settings


class CubePoseDetector(YoloObjectDetector):
    def __init__(self):
        super().__init__()          # yolo_vision: config_path, model_path, 모델, yolo_vision 토픽, /top_cam 구독
        share = Path(get_package_share_directory("cube_vision"))
        self.declare_parameter("cube_config_path", str(share / "config/cube_pose.yaml"))
        self.declare_parameter("calibration_path", str(share / "config/top_camera_calibration.yaml"))
        self.declare_parameter("pose_topic", "/vision/cube/pose")
        self.declare_parameter("occlusion_fallback", False)
        self._settings = load_pose_settings(self.get_parameter("cube_config_path").value,
                                            self._config.names.values())
        calibration_path = self.get_parameter("calibration_path").value
        self._calibration = load_calibration(calibration_path, self._config.size)
        if self._calibration is None:
            self.get_logger().warning(f"No calibration at {calibration_path}: yolo_vision pixel topics only (no pose)")
        else:
            self.get_logger().info(f"Calibration RMS {self._calibration.rms_error_m*1000:.1f} mm: {calibration_path}")
        self._occlusion_fallback = bool(self.get_parameter("occlusion_fallback").value)
        self._last_yaw = None                 # 직전 정상(색상 분할 성공) 검출의 yaw
        if self._occlusion_fallback:
            self.get_logger().warning("occlusion_fallback on: occluded cube -> box center + last yaw "
                                      f"(confidence >= {self._settings.fallback_min_confidence:.2f})")
        pose_topic = self.get_parameter("pose_topic").value
        self._pose_publisher = self.create_publisher(PoseStamped, pose_topic, 10)
        self.get_logger().info(f"Cube pose: class '{self._settings.target_class}' -> {pose_topic}")

    def _publish_pose(self, image, pose):
        message = PoseStamped()
        message.header.stamp = image.header.stamp
        message.header.frame_id = "base_link"
        message.pose.position.x, message.pose.position.y = map(float, pose.xy)
        message.pose.orientation.z = math.sin(0.5 * pose.yaw)
        message.pose.orientation.w = math.cos(0.5 * pose.yaw)
        self._pose_publisher.publish(message)

    def _on_image(self, image):
        try:
            frame = sample_frame(self._bridge.imgmsg_to_cv2(image, desired_encoding="bgr8"), self._config)
            detections = predict(self._model, frame, self._config)
            self._publish_detections(image, detections)
            target = detections.get(self._settings.target_class)
            pose, reason = None, "not detected"
            if target is not None and self._calibration is None:
                reason = "no calibration"
            elif target is not None:
                pose, reason = estimate_cube_pose(frame, target, self._calibration, self._settings,
                                                  self._last_yaw if self._occlusion_fallback else None)
                if pose is not None and not pose.occluded:
                    self._last_yaw = pose.yaw
            if pose is not None:
                self._publish_pose(image, pose)
            debug_image = draw_cube_pose(draw_detections(frame, detections, self._config), pose, reason)
            debug = self._bridge.cv2_to_imgmsg(debug_image, encoding="bgr8")
            debug.header = image.header
            self._debug_publisher.publish(debug)
            if time.monotonic() - self._last_log >= 2:
                self.get_logger().info("Detected: " + (", ".join(detections) or "none") + " | "
                                       + format_pose(pose, reason))
                self._last_log = time.monotonic()
        except Exception as exc:
            self._publish_detections(image, {})
            if time.monotonic() - self._last_error >= 2:
                self.get_logger().error(f"YOLO inference failed: {exc}")
                self._last_error = time.monotonic()


def main(args=None):
    os.environ["YOLO_AUTOINSTALL"] = "false"
    rclpy.init(args=args)
    node = None
    try:
        node = CubePoseDetector()
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        if node is not None:
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
