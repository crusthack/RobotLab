from pathlib import Path

import numpy as np
import pytest

from pick_place.perception import CubeDetection
from pick_place.recovery import RetryWindow, Withdrawal, empty_pick
from pick_place.runtime import PolicyRuntime

Z12 = Path(__file__).resolve().parents[1] / "candidates/z12"


def test_restart_requires_new_consistent_spawn_poses():
    w = RetryWindow(1., {"x": [.27, .33], "y": [-.06, .06]})

    def check(t, x):
        return w.observe(t + .03, CubeDetection(t, np.array([x, .01]), 0.))

    assert not check(.99, .3)
    for t in [1.02, 1.1, 1.2]:
        assert not check(t, .39)
    assert not check(1.3, .3)
    assert not check(1.3, .3)
    assert not check(1.4, .31)
    assert not check(1.48, .31)
    assert check(1.55, .311)


def test_empty_confirmation_and_stale_feedback():
    rt = PolicyRuntime(Z12 / "policies/policy_z12_router90.zip", placement_guard=True)
    q = np.array(rt.task["robot"]["ready_qpos"])
    rt.reset(0., q, CubeDetection(0., np.array([.3, 0.]), 0.))
    rt.pick.stage = "vertical"
    c = rt.controller
    c.close_command = True
    c.gripper_ctrl = -.1
    q[5] = -.034
    assert not empty_pick(rt, q, .2)
    q[5] = -.092
    assert not empty_pick(rt, q, 1.8)
    assert empty_pick(rt, q, .24)
    w = Withdrawal(.5, "empty_pick")
    for t in [.5, .55, .65]:
        np.testing.assert_array_equal(w.step(rt, t, q, .24, .5), q)
    with pytest.raises(RuntimeError, match="uncertain"):
        w.step(rt, .7, q, 1.8, .7)
    w = Withdrawal(1., "empty_pick")
    for t in [1., 1.05]:
        np.testing.assert_array_equal(w.step(rt, t, q, .24, t), q)
    target = w.step(rt, 1.11, q, .24, 1.11)
    np.testing.assert_array_equal(target[:5], q[:5])
    assert target[5] > q[5]
    q[5] = .6
    w.step(rt, 1.8, q, -.36, 1.8)
    assert w.motion.stage == "verify"


def test_simulated_empty_pick_rises_before_return():
    import mujoco
    from pick_place.env import PickPlaceEnv

    config = Z12 / "config/config.yaml"
    rt = PolicyRuntime(Z12 / "policies/policy_z12_router90.zip", config,
                       placement_guard=True, pick_clearance=True)
    env = PickPlaceEnv(config_path=config)
    try:
        env.reset(seed=0)
        s = env.scene
        first = env.cube_estimate()
        rt.reset(0., s.joint_positions(), CubeDetection(0., first.xyz[:2], first.yaw))
        recovery = None
        removed = False
        stages = []
        for i in range(200):
            t = i * .05
            q = s.joint_positions()
            load = env.controller.gripper_load()
            if recovery is None and empty_pick(rt, q, load):
                recovery = Withdrawal(t, "empty_pick")
            if recovery is not None:
                target = recovery.step(rt, t, q, load, t)
                stages.append(recovery.motion.stage)
                if recovery.motion.stage == "verify":
                    break
            else:
                out = rt.step(t, q, load, env.detector.detect(t) if i else None)
                if out.action[3] > 0 and not removed:
                    s.place_cube(np.array([.32, .11]), 0.)
                    removed = True
                target = out.joint_targets
            s.data.ctrl[s.actuator_ids] = target
            mujoco.mj_step(s.model, s.data, nstep=25)
            mujoco.mj_forward(s.model, s.data)
        assert removed and "rise" in stages and stages[-1] == "verify"
        assert rt.controller.grasp_point()[2] > .05
        assert q[5] >= rt.gripper_open - .05
    finally:
        env.close()


def test_low_lift_abort_sets_down_before_opening():
    rt = PolicyRuntime(Z12 / "policies/policy_z12_router90.zip", Z12 / "config/config.yaml",
                       placement_guard=True, pick_clearance=True)
    q = np.array(rt.task["robot"]["ready_qpos"])
    rt.reset(0., q, CubeDetection(0., np.array([.284, -.021]), 0.))
    c = rt.controller
    for z in (.045, .0222):
        q[:4], error = c.solve_ik(np.array([.2961, -.021, z]), 0.)
        assert error < .001
        rt._set_joints(q)
    q[5] = -.037
    rt.pick.stage = "vertical"
    rt.pick.anchor = np.array([.299, -.021, .010])
    c.close_command = c._grasped = True
    c.gripper_ctrl = -.10
    w = Withdrawal(0., "lift_timeout")
    for bad_load in (.24, 3.5):
        with pytest.raises(RuntimeError, match="set-down cancelled"):
            w.step(rt, 0., q, bad_load, 0.)
    for i in range(50):
        was_closed = c.close_command
        q = w.step(rt, i*.05, q, 1.76 if was_closed else -.36, i*.05)
        if was_closed and not c.close_command:
            assert c.grasp_point()[2] <= .0135
        if c.close_command:
            q[5] = -.037  # simulated cube blocks the fingers
        if w.motion.stage == "verify":
            break
    assert w.motion.stage == "verify" and not c.close_command
    assert c.grasp_point()[2] > .05
