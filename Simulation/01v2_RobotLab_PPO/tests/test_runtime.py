"""PolicyRuntime (실물 실행)이 시뮬레이션 환경과 같은 관측·관절 목표를 내는지 확인.

환경을 '실물 로봇'처럼 써서 관절각·그리퍼 부하·카메라 검출만 runtime에 넘기고, runtime이 낸 행동으로 환경을 진행한다.
"""

import numpy as np
import pytest

from pick_place.env import PickPlaceEnv
from pick_place.perception import CubeDetection
from pick_place.runtime import PolicyRuntime


class _RandomPolicy:
    """큐브 쪽으로 움직이며 잡음을 섞는 시험용 행동 (집기 근처의 접촉·부하까지 지나가게)."""

    def __init__(self):
        self.rng, self.count = np.random.default_rng(0), 0

    def predict(self, observation, deterministic=True):
        self.count += 1
        relative = observation[-36:][22:25] * 0.10                   # cube_minus_grasp_point
        action = np.zeros(5)
        action[:3] = np.clip(relative / 0.008, -1, 1) + self.rng.normal(0, 0.2, 3)
        action[3] = self.rng.normal(0, 0.5)
        action[4] = 1.0 if self.count > 40 else -1.0
        return np.clip(action, -1, 1).astype(np.float32), None


class _RecordingDetector:
    def __init__(self, detector):
        self.detector, self.last = detector, None

    def detect(self, now):
        self.last = self.detector.detect(now)
        return self.last

    def __getattr__(self, name):
        return getattr(self.detector, name)


@pytest.mark.parametrize("seed, dynamics", [(0, {}), (3, {"sag_rad_per_nm": 0.14}),
                                            (4, {"sag_rad_per_nm": 0.1, "command_delay_steps": 2})])
def test_runtime_matches_the_simulation_step_for_step(seed, dynamics):
    env = PickPlaceEnv()
    env.set_fixed_dynamics(**dynamics)
    runtime = PolicyRuntime(None, policy=_RandomPolicy())
    env_obs, _ = env.reset(seed=seed)
    env.detector = _RecordingDetector(env.detector)
    first = env.cube_estimate()
    runtime.reset(0.0, env.scene.joint_positions(), CubeDetection(time=0.0, xy=first.xyz[:2], yaw=first.yaw))
    detection = None
    for _ in range(120):
        out = runtime.step(float(env.scene.data.time), env.scene.joint_positions(), env.controller.gripper_load(), detection)
        np.testing.assert_allclose(out.observation, env_obs, atol=1e-5)
        env_obs, _, terminated, truncated, _ = env.step(out.action)
        np.testing.assert_allclose(out.joint_targets, env.controller.commanded_joints(), atol=1e-9)
        detection = env.detector.last
        if terminated or truncated:
            break


def test_runtime_refuses_a_closed_gripper():
    env = PickPlaceEnv()
    runtime = PolicyRuntime(None, policy=_RandomPolicy())
    env.reset(seed=0)
    q = env.scene.joint_positions()
    q[5] = -0.1
    with pytest.raises(RuntimeError, match="gripper must start open"):
        runtime.reset(0.0, q, CubeDetection(time=0.0, xy=np.array([0.3, 0.0]), yaw=0.0))


def test_perceived_success_holds_the_last_target():
    env = PickPlaceEnv()
    runtime = PolicyRuntime(None, policy=_RandomPolicy())
    env.reset(seed=0)
    q, goal = env.scene.joint_positions(), runtime.goal_center
    runtime.reset(0.0, q, CubeDetection(time=0.0, xy=goal.copy(), yaw=0.0))
    status, t = "running", 0.0
    while status == "running" and t < 5.0:
        t += 0.05
        runtime.policy.count = 0                                     # 그리퍼를 계속 연다
        status = runtime.step(t, q, 0.0, CubeDetection(time=t - 0.05, xy=goal.copy(), yaw=0.0)).status
    assert status == "success" and t == pytest.approx(2.0, abs=0.06)
    held = runtime.step(t + 0.05, q, 0.0, None)
    assert held.status == "success" and not held.action.any()
