"""Placement regression tests, including the actual z12 policy and simulated feedback."""
from pathlib import Path

import mujoco
import numpy as np
import pytest

from pick_place.env import PickPlaceEnv
from pick_place.perception import CubeDetection
from pick_place.placement import Placement
from pick_place.runtime import PolicyRuntime

Z12 = Path(__file__).resolve().parents[1] / "candidates/z12"
GOAL = np.array([.39, 0.])
SCALE = np.array([.008, .008, .006])


def tick(p, t, x, z, close=True, opened=False, held=False):
    return p.command(t, np.array([1., .01, -1., 1. if close else -1.]), "lower",
                     np.array([x, 0., z]), held, opened, GOAL, SCALE)


def lifted():
    p = Placement()
    tick(p, 0., .3, .012, held=True)
    tick(p, .1, .3, .04, held=True)
    return p


def test_approach_limits_and_opening_timeout():
    p = lifted()
    cmd = tick(p, .2, .38, .017, held=True)
    np.testing.assert_allclose(cmd[:3] * SCALE, [.003, 0., -.002])
    np.testing.assert_array_equal(tick(p, .3, .39, .012, False), [0, 0, 0, -1])
    with pytest.raises(RuntimeError, match="did not open"):
        tick(p, 2., .39, .012)


def test_no_lock_on_empty_grip_or_unlifted_cube():
    p = Placement()
    tick(p, 0., .3, .012, held=True)
    tick(p, .1, .39, .012, False)
    assert p.stage is None
    assert tick(p, .2, .39, .012)[3] > 0


def test_reject_regrasp_and_loss_of_clearance():
    p = lifted()
    tick(p, .2, .39, .012, False)
    assert tick(p, .3, .39, .012, opened=True)[2] > 0
    assert tick(p, .4, .39, .055, opened=True)[0] < 0
    with pytest.raises(RuntimeError, match="lost vertical"):
        tick(p, .5, .38, .030, opened=True)


def test_camera_checks_and_reset():
    rt = PolicyRuntime(Z12 / "policies/policy_z12_router90.zip", placement_guard=True)
    q = np.array(rt.task["robot"]["ready_qpos"])
    d = CubeDetection(0., GOAL.copy(), 0.)
    rt.reset(0., q, d)
    assert rt._placement_reason(q) == "awaiting_lift"
    rt.placement.stage = "verify"
    assert rt._placement_reason(q) == "inside"
    rt.step(.6, q, 0., None)
    assert rt.placement.reason == "stale_camera"
    rt.reset(1., q, d)
    assert rt.placement.stage is None and not rt.placement.lifted


def test_z12_release_through_camera_verification():
    config = Z12 / "config/config.yaml"
    rt = PolicyRuntime(Z12 / "policies/policy_z12_router90.zip", config, placement_guard=True)
    env = PickPlaceEnv(config_path=config)
    try:
        env.reset(seed=0)
        s = env.scene
        first = env.cube_estimate()
        rt.reset(0., s.joint_positions(), CubeDetection(0., first.xyz[:2], first.yaw))
        stages = []
        for i in range(601):
            t = i * .05
            last = rt._targets.copy()
            out = rt.step(t, s.joint_positions(), env.controller.gripper_load(),
                          env.detector.detect(t) if i else None)
            if out.status != "running":
                break
            if rt.placement.stage:
                if not stages or stages[-1] != rt.phase:
                    stages.append(rt.phase)
                assert out.action[3] < 0
                assert out.joint_targets[4] == last[4]
                if rt.phase in ("opening", "verify"):
                    np.testing.assert_array_equal(out.joint_targets[:5], last[:5])
            s.data.ctrl[s.actuator_ids] = out.joint_targets
            mujoco.mj_step(s.model, s.data, nstep=25)
            mujoco.mj_forward(s.model, s.data)
        assert stages == ["opening", "rise", "clear_view", "verify"]
        assert out.status == "success" and rt._success.elapsed >= 2. - 1e-9
    finally:
        env.close()


def test_pick_bias_is_observation_only_until_first_grasp(monkeypatch):
    rt = PolicyRuntime(Z12 / "policies/policy_z12_router90.zip", placement_guard=True)
    q = np.array(rt.task["robot"]["ready_qpos"])
    d = CubeDetection(0., np.array([.30, .01]), 0.)
    rt.field.pick_x_mm = 3.
    rt.reset(0., q, d)
    observed = []
    build = rt.field.builder.build

    def capture(**kw):
        observed.append(kw["cube_xyz"].copy())
        return build(**kw)

    monkeypatch.setattr(rt.field.builder, "build", capture)
    for i, held in enumerate([False, True, False]):
        monkeypatch.setattr(rt.controller, "grasp_estimate", lambda: held)
        rt.step(.05 * (i+1), q, 0., None)
        delta = observed[-1] - rt.cube_estimate.xyz
        np.testing.assert_allclose(delta, [.003 if i == 0 else 0., 0., 0.], atol=1e-9)
    rt.reset(1., q, d)
    assert not rt.field.picked


def test_clearance_at_full_reach_does_not_push_forward():
    p = lifted()
    tick(p, .2, .394, .022, False)
    tick(p, .8, .394, .0203, False, opened=True)
    for t, z in ((1.4, .0189), (2.4, .0219), (2.9, .0244)):
        cmd = tick(p, t, .392, z, False, opened=True)
        assert p.stage == "rise"
        np.testing.assert_array_equal(cmd, [0., 0., 1., -1.])
    with pytest.raises(RuntimeError, match="vertical clearance not reached"):
        tick(p, 3.9, .392, .0244, False, opened=True)


@pytest.mark.parametrize("xy", [[.388, -.013], [.410, .002]])
def test_confirmed_miss_is_not_success(xy):
    rt = PolicyRuntime(Z12 / "policies/policy_z12_router90.zip", placement_guard=True)
    rt.finish_outside_goal = True
    q = np.array(rt.task["robot"]["ready_qpos"])
    def observation(t):
        return CubeDetection(t, np.array(xy), 0.)

    rt.reset(0., q, observation(0.))
    for i in range(1, 46):
        t = i * .05
        assert rt.step(t, q, 0., observation(t)).status == "running"
    rt.placement.stage = "verify"
    for i in range(46, 75):
        t = i * .05
        assert rt.step(t, q, 0., observation(t)).status == "running"
    assert rt.step(4.4, q, 0., None).status == "running"
    assert rt._outside.elapsed == 0.
    for i in range(90, 130):
        t = i * .05
        assert rt.step(t, q, 0., observation(t)).status == "running"
    assert rt.step(6.5, q, 0., observation(6.5)).status == "outside_goal"
    assert rt._success.elapsed == 0.
    rt.reset(7., q, observation(7.))
    assert rt._outside.elapsed == 0.
