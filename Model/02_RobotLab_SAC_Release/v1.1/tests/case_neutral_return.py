"""Exercise both directions of the z12 neutral waypoint path with driver velocity limits."""
from pathlib import Path

import mujoco
import numpy as np

from pick_place.env import PickPlaceEnv
from pick_place.scene import GRIPPER


def test_open_neutral_roundtrip():
    config = Path(__file__).resolve().parents[1] / "candidates/z12/config/config.yaml"
    env = PickPlaceEnv(config_path=config)
    try:
        import yaml
        task = yaml.safe_load(config.read_text())["task"]
        s = env.scene
        s.place_cube(np.asarray(task["goal"]["center_xy"]), 0.)
        ready = np.array(task["robot"]["ready_qpos"])
        neutral = s.model.qpos0[s.qpos_addr].copy()
        neutral[GRIPPER] = task["gripper"]["open_rad"]
        np.testing.assert_allclose(neutral, [0., 0., 0., 0., 0., .60])
        max_step = np.array([1., 1., 1., 1.5, 2., 2.]) * .01
        for start, end in ((ready, neutral), (neutral, ready)):
            s.set_robot(start)
            mujoco.mj_forward(s.model, s.data)
            cmd = start.copy()
            for _ in range(400):
                cmd += np.clip(end - cmd, -max_step, max_step)
                s.data.ctrl[s.actuator_ids] = cmd
                mujoco.mj_step(s.model, s.data, nstep=5)
                mujoco.mj_forward(s.model, s.data)
                contacts = s.contacts()
                assert not contacts.robot_floor and not contacts.cube_robot
                assert env.controller.grasp_point()[2] >= .035
            assert np.max(np.abs(s.joint_positions() - end)) < np.radians(2)
    finally:
        env.close()
