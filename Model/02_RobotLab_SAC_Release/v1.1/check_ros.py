"""Offline ROS regression. Run from a staged profile with a private ROS domain."""

import os

if os.environ.get("ROS_LOCALHOST_ONLY") != "1" or not os.environ.get("ROS_DOMAIN_ID"):
    raise SystemExit("Set ROS_LOCALHOST_ONLY=1 and an isolated ROS_DOMAIN_ID")
from pick_place import ros_node
from pick_place.perception import CubeDetection
from sensor_msgs.msg import JointState
from types import SimpleNamespace
import rclpy, numpy as np


def spin(n):
    assert n.dry_run and n.recover_empty and n.return_neutral
    statuses = []
    n._publish_status = statuses.append
    t = 100.0
    n._now = lambda: t

    def sample(q, effort=36):
        m = JointState(
            name=n.joint_names,
            position=list((q - n.offsets) / n.signs),
            effort=[0.0] * 5 + [float(effort)],
        )
        m.header.stamp.sec = int(t)
        m.header.stamp.nanosec = int((t - int(t)) * 1e9)
        n._on_joints(m)
        n._last_frame = t

    def tick(q, dt=0.06, detect=False, effort=36):
        nonlocal t
        t += dt
        sample(q, effort)
        if detect:
            n._latest_detection = CubeDetection(t, np.array([0.29, 0.01]), 0.0)
            n._last_detection_now = t
        n._tick()

    def start():
        n._latest_detection = None
        n._last_detection_now = -np.inf
        sample(n._ready)
        n._on_enable(SimpleNamespace(data=True))
        assert n._running

    start()
    tick(n._ready)
    tick(n._ready, 2.6)
    assert not n._running and statuses[-1] == "not_visible", statuses
    start()
    tick(n._ready)
    for i in range(3):
        tick(n._ready, detect=True)
    assert n._running and n._retried and n._return_started is None, statuses
    tick(n._ready, 1.2)
    assert n._return_started is not None
    tick(n._ready)
    assert not n._running and statuses[-1] == "not_visible", statuses
    sample(n._ready)
    n._latest_detection = CubeDetection(t, np.array([0.29, 0.01]), 0.0)
    n._last_detection_now = t
    n._on_enable(SimpleNamespace(data=True))
    q = n._ready.copy()
    q[5] = -0.092
    rt = n.runtime
    rt.pick.stage = "vertical"
    rt.controller.close_command = True
    rt.controller.gripper_ctrl = -0.1
    for i in range(3):
        tick(q, effort=24)
    assert n._withdraw and not n._withdraw.confirming
    for i in range(2):
        tick(n._ready)
    for i in range(3):
        tick(n._ready, detect=True)
    assert n._retried and n._running
    assert n.runtime.pick.stable_lift
    # Reproduce a low lift timeout on attempt 2.
    q = n._ready.copy()
    c = rt.controller
    for z in (0.045, 0.0222):
        q[:4], _ = c.solve_ik(np.array([0.2961, -0.021, z]), 0.0)
        rt._set_joints(q)
    q[5] = -0.037
    rt.pick.stage = "vertical"
    rt.pick.anchor = np.array([0.299, -0.021, 0.010])
    rt.pick.started = t - 4.1
    rt.pick.height = 0.035
    c.close_command = c._grasped = True
    c.gripper_ctrl = -0.10
    rt.field.infer = lambda **kw: np.array([0.2, 0.3, 0.46, 1.0])
    goals = []
    n._publish_targets = lambda target: goals.append(target.copy())
    for i in range(50):
        tick(q, effort=176 if c.close_command else -36)
        if not n._running:
            break
        q = goals[-1].copy()
        if c.close_command:
            q[5] = -0.037
    assert (
        statuses[-1] == "lift_timeout" and not n._running and not n._to_neutral
    ), statuses
    for outcome in ("empty_pick", "outside_goal", "unverified", "timeout", "success"):
        n._running = True
        n._retried = True
        import time

        n._begin_return(outcome, time.monotonic())
        tick(n._ready)
        assert n._to_neutral == (outcome == "success")
        if outcome == "success":
            tick(n._neutral)
        assert not n._running and statuses[-1] == outcome

    # A release deadline must never turn into success or a low lateral sweep.
    from pick_place.placement import ClearanceTimeout

    def deadline(*args):
        raise ClearanceTimeout("simulated release deadline")

    rt.step = deadline
    for height, expected in ((0.045, True), (0.021, False)):
        sample(n._ready)
        n._latest_detection = CubeDetection(t, np.array([0.29, 0.01]), 0.0)
        n._last_detection_now = t
        n._on_enable(SimpleNamespace(data=True))
        rt.placement.stage = "rise"
        q = n._ready.copy()
        q[:4], _ = c.solve_ik(np.array([0.2961, -0.021, height]), 0.0)
        rt._set_joints(q)
        tick(q)
        assert (n._return_started is not None) == expected, statuses
        if expected:
            tick(n._ready)
            assert statuses[-1] == "clearance_timeout" and not n._to_neutral
        else:
            assert statuses[-1].startswith("stopped:")
    start()
    count = len(goals)
    t += 0.4
    n._joint_received = t
    n._tick()
    assert not n._running and len(goals) == count and "stale" in statuses[-1]
    start()
    n._on_enable(SimpleNamespace(data=False))
    count = len(goals)
    tick(n._ready)
    assert (
        not n._running and len(goals) == count and statuses[-1] == "stopped: operator"
    )
    print("PASS", sorted(set(statuses)))


rclpy.spin = spin
args = [
    "test",
    "--ros-args",
    "--params-file",
    "robot_params.yaml",
    "-p",
    "policy:=policies/policy_z12_router90.zip",
]
args += ["-p", "pick_x_mm:=3.0"]
for (
    flag
) in "dry_run stable_profile pick_clearance return_neutral return_after_miss release_reacquire center_release recover_empty result_return lift_progress_grace".split():
    args += ["-p", flag + ":=true"]
ros_node.main(args)
