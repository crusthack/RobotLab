"""Policy observation vector.

원칙: 실물에서도 얻을 수 있는 값만 넣는다.
    - 관절각·그리퍼각   : 서보 읽기값
    - grasp point 위치  : 관절각 + 기구학 (controller.grasp_point)
    - 큐브 xyz·yaw      : 실물은 Top 카메라 검출 + base_link 변환으로 대체
    - 파지 추정         : 그리퍼 명령/각도로 계산 (MuJoCo 접촉 정보는 쓰지 않음)
"""

from __future__ import annotations

from gymnasium import spaces
import numpy as np


OBSERVATION_GROUP_SIZES = {
    "joint_positions": 6,           # pan, lift, elbow, wrist_flex, wrist_roll, gripper
    "grasp_point_xyz": 3,
    "gripper_opening": 1,
    "cube_xyz": 3,
    "cube_yaw_sin_cos_4x": 2,       # 90도 대칭이므로 4*yaw
    "cube_minus_grasp_point": 3,
    "goal_minus_cube_xy": 2,
    "cube_bottom_height": 1,
    "grasp_estimate": 1,
    "previous_action": 4,
}
OBSERVATION_SIZE = sum(OBSERVATION_GROUP_SIZES.values())

RELATIVE_SCALE_M = 0.10     # 상대 위치 정규화 (10 cm -> 1.0)
GOAL_SCALE_M = 0.20
HEIGHT_SCALE_M = 0.08


class ObservationBuilder:
    def __init__(self, joint_ranges: np.ndarray, workspace: dict, goal_center_xy: np.ndarray) -> None:
        self.joint_ranges = np.asarray(joint_ranges, dtype=np.float64)
        self.point_low = np.asarray([workspace[a][0] for a in ("eef_x", "eef_y", "eef_z")])
        self.point_high = np.asarray([workspace[a][1] for a in ("eef_x", "eef_y", "eef_z")])
        self.goal_center_xy = np.asarray(goal_center_xy, dtype=np.float64)
        self.space = spaces.Box(low=-1.0, high=1.0, shape=(OBSERVATION_SIZE,), dtype=np.float32)

    @staticmethod
    def _normalize(value, low, high) -> np.ndarray:
        return 2.0 * (np.asarray(value) - low) / np.maximum(high - low, 1.0e-9) - 1.0

    def build(
        self,
        *,
        joint_qpos: np.ndarray,
        grasp_point: np.ndarray,
        gripper_opening: float,
        cube_xyz: np.ndarray,
        cube_yaw: float,
        cube_bottom_height: float,
        grasp_estimate: bool,
        previous_action: np.ndarray,
    ) -> np.ndarray:
        cube_xyz = np.asarray(cube_xyz, dtype=np.float64)
        grasp_point = np.asarray(grasp_point, dtype=np.float64)
        vector = np.concatenate((
            self._normalize(joint_qpos, self.joint_ranges[:, 0], self.joint_ranges[:, 1]),
            self._normalize(grasp_point, self.point_low, self.point_high),
            [2.0 * gripper_opening - 1.0],
            self._normalize(cube_xyz, self.point_low, self.point_high),
            [np.sin(4.0 * cube_yaw), np.cos(4.0 * cube_yaw)],
            (cube_xyz - grasp_point) / RELATIVE_SCALE_M,
            (self.goal_center_xy - cube_xyz[:2]) / GOAL_SCALE_M,
            [cube_bottom_height / HEIGHT_SCALE_M],
            [1.0 if grasp_estimate else -1.0],
            np.asarray(previous_action, dtype=np.float64),
        ))
        if vector.shape != (OBSERVATION_SIZE,):
            raise RuntimeError(f"unexpected observation shape {vector.shape}")
        if not np.all(np.isfinite(vector)):
            raise RuntimeError("observation contains NaN or infinity")
        return np.clip(vector, -1.0, 1.0).astype(np.float32)
