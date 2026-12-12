"""Seeded actor and placement test. No ROS recovery or physical robot."""

from collections import Counter
import numpy as np
import mujoco
from pick_place.env import PickPlaceEnv
from pick_place.runtime import PolicyRuntime
from pick_place.perception import CubeDetection

env = PickPlaceEnv(config_path="candidates/z12/config/config.yaml")
rt = PolicyRuntime(
    "candidates/z12/policies/policy_z12_router90.zip",
    "candidates/z12/config/config.yaml",
    placement_guard=True,
    pick_clearance=True,
)
rt.field.pick_x_mm = 3.0
rt.center_release = True
rt.finish_outside_goal = True
results = Counter()
print("seed center_steps status final_error_mm floor_samples_in_transport")
for seed in range(20):
    env.reset(seed=seed)
    s = env.scene
    first = env.cube_estimate()
    rt.reset(0.0, s.joint_positions(), CubeDetection(0.0, first.xyz[:2], first.yaw))
    rt.pick.allow_slow_lift = True
    rt.pick.stable_lift = True
    rt.pick.progress_grace = True
    status = "running"
    floor_samples = 0
    moves = 0
    for i in range(601):
        t = i * 0.05
        try:
            out = rt.step(
                t,
                s.joint_positions(),
                env.controller.gripper_load(),
                env.detector.detect(t) if i else None,
            )
        except RuntimeError as err:
            status = str(err).replace(" ", "_")
            break
        moves += int(any(rt.center_shift))
        if out.status != "running":
            status = out.status
            break
        if rt.pick.stage == "transport":
            floor_samples += int(s.contacts().cube_floor)
        s.data.ctrl[s.actuator_ids] = out.joint_targets
        mujoco.mj_step(s.model, s.data, nstep=25)
        mujoco.mj_forward(s.model, s.data)
    results[status] += 1
    print(
        seed,
        moves,
        status,
        round(np.linalg.norm(s.cube_position()[:2] - rt.goal_center) * 1000, 1),
        floor_samples,
        flush=True,
    )
print(dict(results))
