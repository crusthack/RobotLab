"""01 Student Best preparation. No arguments: offline calculation only.

--check reads joint states. --move is the only mode that publishes targets.
This program never enables torque. Close policy nodes before moving.
"""
import argparse
from pathlib import Path
import time

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parent
MODEL = ROOT / "Model/01_RobotLab_SAC_Curriculum"
TOLERANCE = np.deg2rad(2)
MAX_AGE = 0.15
TIMEOUT = 8.0


def read_yaml(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def vector(values):
    v = np.asarray(values, dtype=float)
    if v.shape != (6,) or not np.isfinite(v).all():
        raise ValueError("관절 6개의 유효한 숫자가 필요합니다")
    return v


def ready_target(task, params, driver):
    names = params["joint_names"]
    if names != driver["joint_names"] or len(set(names)) != 6 or names[-1] != "gripper":
        raise ValueError("정책과 드라이버 관절 이름 및 순서 확인")
    ready = vector(task["robot"]["ready_qpos"]).copy()
    ready[-1] = task["gripper"]["open_rad"]
    signs = vector(params["joint_signs"])
    if not np.all(np.abs(signs) == 1):
        raise ValueError("joint_signs는 +1 또는 -1만 허용")
    target = vector((ready - vector(params["joint_offsets"])) / signs)
    limits = np.array([driver["limit_rad"][n] for n in names], dtype=float)
    if not np.all((limits[:, 0] <= target) & (target <= limits[:, 1])):
        raise ValueError("목표가 드라이버 관절 한계 밖입니다")
    return names, ready, target


def positions(names, msg):
    if len(msg.name) != len(msg.position) or len(set(msg.name)) != len(msg.name):
        raise ValueError("잘못된 관절 메시지")
    values = dict(zip(msg.name, msg.position))
    return vector([values[n] for n in names])


def observe(names, target, move):
    import rclpy
    from rclpy.qos import qos_profile_sensor_data
    from sensor_msgs.msg import JointState
    from std_msgs.msg import String

    rclpy.init()
    node = rclpy.create_node("student_ready_pose")
    state = None
    running = False

    def receive(msg):
        nonlocal state
        state = (time.monotonic(), positions(names, msg))

    def status(msg):
        nonlocal running
        running |= msg.data.startswith("running")

    node.create_subscription(JointState, "/joint_states", receive, qos_profile_sensor_data)
    node.create_subscription(String, "/policy_runner/status", status, 10)
    try:
        pub = node.create_publisher(JointState, "/joint_targets", 1) if move else None
        command = JointState()
        command.name = names
        command.position = target.tolist()
        end = time.monotonic() + 1.5
        while time.monotonic() < end:
            rclpy.spin_once(node, timeout_sec=0.05)
        deadline = time.monotonic() + TIMEOUT
        while True:
            now = time.monotonic()
            if state is None or now - state[0] > MAX_AGE or node.count_publishers("/joint_states") != 1:
                raise RuntimeError("관절 데이터 누락, 지연 또는 발행자 중복")
            if move and (running or node.count_publishers("/policy_runner/status") or
                         node.count_publishers("/joint_targets") != 1 or pub.get_subscription_count() != 1):
                raise RuntimeError("정책을 종료하고 드라이버 한 개만 연결하세요")
            error = state[1] - target
            reached = np.max(np.abs(error)) <= TOLERANCE
            if reached or not move or now >= deadline:
                for name, deg in zip(names, np.rad2deg(error)):
                    print(f"{name:16s} 실측 - 목표 {deg:+.2f}°")
                print("READY_POSE OK" if reached else "READY_POSE NOT REACHED")
                return 0 if reached else 2
            command.header.stamp = node.get_clock().now().to_msg()
            pub.publish(command)
            next_tick = now + 0.05
            while (remaining := next_tick - time.monotonic()) > 0:
                rclpy.spin_once(node, timeout_sec=remaining)
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--check", action="store_true", help="관절 상태만 수신")
    modes.add_argument("--move", action="store_true", help="실제 준비 자세 목표 발행")
    args = parser.parse_args()
    names, ready, target = ready_target(
        read_yaml(MODEL / "config.yaml")["task"],
        read_yaml(MODEL / "robot_params.yaml")["/**"]["ros__parameters"],
        read_yaml(ROOT / "driver/so101_driver/config/joints.yaml"))
    print("관절              정책 rad     드라이버 rad")
    for name, q, real in zip(names, ready, target):
        print(f"{name:16s} {q:8.4f}   {real:9.4f}")
    if not (args.check or args.move):
        print("계산만 완료했습니다. ROS 명령을 보내지 않았습니다.")
        return 0
    return observe(names, target, args.move)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, KeyError, RuntimeError, OSError) as exc:
        raise SystemExit(f"준비 자세 중단: {exc}")
