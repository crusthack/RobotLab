"""02 deployment. Keep lift correction local to a confirmed, closed grasp."""
from pathlib import Path

import numpy as np
import pytest

from pick_place.direct_actor import PHASES
from pick_place.perception import CubeDetection
from pick_place.runtime import PolicyRuntime


POLICY = Path(__file__).resolve().parents[1] / "candidates/z12/policies/policy_z12_router90.zip"


@pytest.mark.parametrize("enabled", [False, True])
def test_hold_x_only_in_confirmed_lift(monkeypatch, enabled):
    rt = PolicyRuntime(POLICY, hold_lift_x=enabled, sag_comp_gain=0.3, sag_comp_max_rad=0.10)
    q = np.array(rt.task["robot"]["ready_qpos"])
    det = CubeDetection(0., np.array([.27, 0.]), 0.)
    rt.reset(0., q, det)

    action = np.array([-.18, .05, .55, .9])
    held = True
    phase = "lift"

    def prediction(**kwargs):
        rt.field.actor.frames.memory.mode = PHASES.index(phase)
        return action

    monkeypatch.setattr(rt.field, "infer", prediction)
    monkeypatch.setattr(rt.controller, "grasp_estimate", lambda: held)
    tick = 0

    def step():
        nonlocal tick
        tick += 1
        result = rt.step(tick * .05, q, 0., None)
        np.testing.assert_array_equal(result.action[1:], action[1:])
        np.testing.assert_array_equal(rt._previous_action, result.action)
        assert rt.phase == phase
        assert rt.raw_dx_m == pytest.approx(-.18 * .008)
        assert rt.controller.cfg.sag_comp_gain == .3
        return result.action[0]

    assert step() == (0. if enabled else -.18)
    anchor = rt.controller.grasp_point()[0]
    q[1] += .005
    dx = step()
    x_error = anchor - rt.controller.grasp_point()[0]
    assert abs(x_error) > 1e-6
    assert dx == pytest.approx(np.clip(x_error / .008, -1, 1) if enabled else -.18)
    q[1] += .20
    assert abs(step()) == (1. if enabled else .18)
    held = False
    assert step() == -.18 and rt.lift_x_m is None
    held = True
    assert step() == (0. if enabled else -.18)
    action[3] = -.9
    assert step() == -.18 and rt.lift_x_m is None
    action[3] = .9
    assert step() == (0. if enabled else -.18)
    phase = "carry"
    assert step() == -.18 and rt.lift_x_m is None
    phase = "lift"
    assert step() == (0. if enabled else -.18)
    rt.reset(0., q, det)
    assert rt.lift_x_m is None and rt.phase == "idle"
