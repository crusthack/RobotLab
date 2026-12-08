"""ROS 2 sim bridge: MuJoCo plays the real arm and top camera, for testing ros_node.py without hardware.

    .venv/bin/python -m pick_place.ros_sim_bridge --ros-args -p seed:=0
    .venv/bin/python -m pick_place.ros_node --ros-args -p policy:=<student>.zip -p dry_run:=false
    ros2 topic pub --once /policy_runner/enable std_msgs/msg/Bool "{data: true}"

실물과 같은 토픽을 쓴다.
    발행  /joint_states (sensor_msgs/JointState, effort = 서보 actuator 힘)
          /vision/cube/pose (geometry_msgs/PoseStamped, header.stamp = 촬영 시각; SimTopCameraDetector의 주기·지연·잡음)
          /sim/result (std_msgs/String, 판정 결과 JSON, 회차가 끝날 때 한 번)
    구독  /joint_targets (sensor_msgs/JointState)

물리는 벽시계에 맞춰 20 Hz로 진행하고(한 번에 frame_skip 만큼), 정책 노드의 20 Hz 타이머와는 동기화하지 않는다.
실물처럼 두 루프가 따로 돈다. 판정(judge)은 이 브리지에서만 쓴다 (정책 노드는 실제 상태를 모른다).
"""

from __future__ import annotations

import json
import math
import sys
import time
from typing import Optional

import mujoco
import numpy as np

from .env import PickPlaceEnv
from .scene import GRIPPER, ROBOT_JOINT_NAMES


def main(argv: Optional[list[str]] = None) -> None:
    import rclpy
    from geometry_msgs.msg import PoseStamped
    from rclpy.duration import Duration
    from rclpy.node import Node
    from sensor_msgs.msg import JointState
    from std_msgs.msg import String

    class SimBridge(Node):
        def __init__(self) -> None:
            super().__init__("sim_bridge")
            self.declare_parameter("seed", 0)
            self.declare_parameter("randomize", False)
            seed = int(self.get_parameter("seed").value)
            self.env = PickPlaceEnv(observation_mode="student",
                                    randomize=bool(self.get_parameter("randomize").value))
            self.env.reset(seed=seed)
            s = self.env.scene
            self.targets = s.joint_positions()
            s.data.ctrl[s.actuator_ids] = self.targets
            self.done = False
            self.seed = seed
            self.joint_pub = self.create_publisher(JointState, "/joint_states", 10)   # 수업 드라이버처럼 reliable
            self.cube_pub = self.create_publisher(PoseStamped, "/vision/cube/pose", 10)
            self.result_pub = self.create_publisher(String, "/sim/result", 10)
            self.create_subscription(JointState, "/joint_targets", self._on_targets, 10)
            self.started = False
            self._last_wall = 0.0
            self.create_timer(self.env.control_dt, self._tick)
            first = self.env.cube_estimate()
            self._publish_cube(first.xyz[:2], first.yaw, 0.0)
            self.get_logger().info(f"sim bridge seed={seed} start_pose={np.round(self.env._start_pose, 3).tolist()}")

        def _ros_stamp(self, sim_time: float):
            """sim 시각 -> ROS 시각 (현재 sim 시각과의 차이만큼 과거)."""
            now = self.get_clock().now()
            delta = float(self.env.scene.data.time) - float(sim_time)
            return (now - Duration(seconds=max(delta, 0.0))).to_msg()

        def _publish_cube(self, xy, yaw: float, sim_time: float) -> None:
            msg = PoseStamped()
            msg.header.stamp = self._ros_stamp(sim_time)
            msg.header.frame_id = "base_link"
            msg.pose.position.x, msg.pose.position.y = float(xy[0]), float(xy[1])
            msg.pose.orientation.z = math.sin(0.5 * yaw)
            msg.pose.orientation.w = math.cos(0.5 * yaw)
            self.cube_pub.publish(msg)

        def _publish_joints(self) -> None:
            s = self.env.scene
            msg = JointState()
            msg.header.stamp = self.get_clock().now().to_msg()
            msg.name = list(ROBOT_JOINT_NAMES)
            msg.position = [float(v) for v in s.joint_positions()]
            msg.effort = [float(v) for v in s.data.actuator_force[s.actuator_ids]]
            self.joint_pub.publish(msg)

        def _on_targets(self, msg: JointState) -> None:
            index = {name: i for i, name in enumerate(msg.name)}
            self.targets = np.asarray([msg.position[index[n]] for n in ROBOT_JOINT_NAMES], dtype=np.float64)
            self.started = True

        def _tick(self) -> None:
            env, s = self.env, self.env.scene
            wall = time.monotonic()
            if self._last_wall and wall - self._last_wall > 0.2:
                self.get_logger().warn(f"bridge tick paused {1000 * (wall - self._last_wall):.0f} ms")
            self._last_wall = wall
            if self.done or not self.started:                # 첫 명령 전에는 정지 상태로 센서만 발행
                self._publish_joints()
                if not self.started:
                    estimate = env.cube_estimate()
                    self._publish_cube(estimate.xyz[:2], estimate.yaw, float(s.data.time))
                return
            s.data.ctrl[s.actuator_ids] = self.targets
            # 판정의 '완전 해제'는 그리퍼 닫기 명령이 아님을 요구한다. 관절 목표만 받으므로 목표가 열림 각도면 열기로 본다.
            env.controller.close_command = bool(self.targets[GRIPPER] < env.controller.cfg.gripper_open_rad - 1e-6)
            for _ in range(env._frame_skip):
                mujoco.mj_step(s.model, s.data)
            mujoco.mj_forward(s.model, s.data)
            env._contacts = s.contacts()
            result = env.judge.update(env._snapshot(env._contacts))
            detection = env.detector.detect(float(s.data.time))
            if detection is not None:
                self._publish_cube(detection.xy, detection.yaw, detection.time)
            self._publish_joints()
            if result.success or result.failure or result.timeout:
                self.done = True
                report = {"seed": self.seed, "success": bool(result.success), "reason": str(result.reason),
                          "stage": int(result.stage), "sim_time": round(float(s.data.time), 2)}
                self.result_pub.publish(String(data=json.dumps(report)))
                self.get_logger().info(f"episode finished: {report}")

    from rclpy.executors import ExternalShutdownException
    from rclpy.signals import SignalHandlerOptions

    # Ctrl+C를 KeyboardInterrupt로 받아, ROS가 닫히기 전에 정지 목표를 보낼 수 있게 한다.
    import signal

    def _interrupt(signum, frame):
        raise KeyboardInterrupt

    # 백그라운드로 실행되면 SIGINT가 무시된 채 시작되므로 직접 설치한다. SIGTERM도 같은 정리 경로를 탄다.
    signal.signal(signal.SIGINT, _interrupt)
    signal.signal(signal.SIGTERM, _interrupt)
    rclpy.init(args=argv if argv is not None else sys.argv, signal_handler_options=SignalHandlerOptions.NO)
    node = SimBridge()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
