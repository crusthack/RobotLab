"""Action -> grasp-point target -> IK -> joint/gripper commands.

이 모듈은 MuJoCo 모델을 '기구학 계산기'로만 사용하므로 실물 로봇에서도
같은 코드로 관절 목표를 계산할 수 있다 (관절 읽기값을 data.qpos에 넣고 apply 호출).

Action (4D, [-1, 1]):
    [0:3]  grasp point XYZ 이동 요청 (base_link, action_scale_m 배)
    [3]    > 0 이면 그리퍼 닫기, <= 0 이면 열기

정책이 다루지 않는 자유도는 규칙으로 정한다.
    wrist_flex : IK의 2순위 목표(null-space)로 접근축 기울기를 target_tilt_deg에 맞춤
    wrist_roll : 그리퍼가 열려 있는 동안 관측된 큐브 yaw에 jaw 방향을 정렬, 닫히면 고정
"""

from __future__ import annotations

from dataclasses import dataclass, field

import mujoco
import numpy as np

from .scene import ELBOW, GRIPPER, LIFT, PAN, WRIST_FLEX, WRIST_ROLL, Scene

IK_JOINTS = (PAN, LIFT, ELBOW, WRIST_FLEX)
QUARTER_TURN = 0.5 * np.pi


def wrap_quarter(angle: float) -> float:
    """Wrap to [-pi/4, pi/4): a cube looks the same every 90 degrees."""
    return float((angle + 0.25 * np.pi) % QUARTER_TURN - 0.25 * np.pi)


@dataclass
class ControlConfig:
    action_scale_m: np.ndarray
    workspace_low: np.ndarray
    workspace_high: np.ndarray
    grasp_center_offset: np.ndarray
    target_tilt_deg: float
    orientation_weight: float
    ik_iterations: int
    ik_damping: float
    max_joint_delta_rad: float
    max_accepted_ik_error_m: float
    gripper_open_rad: float
    gripper_closed_rad: float
    gripper_max_delta_rad: float
    grasp_detect_margin_rad: float
    roll_tracking: bool = True

    @classmethod
    def from_config(cls, task: dict) -> "ControlConfig":
        control, gripper, workspace = task["control"], task["gripper"], task["workspace"]
        return cls(
            action_scale_m=np.asarray(control["action_scale_m"], dtype=np.float64),
            workspace_low=np.asarray([workspace[a][0] for a in ("eef_x", "eef_y", "eef_z")]),
            workspace_high=np.asarray([workspace[a][1] for a in ("eef_x", "eef_y", "eef_z")]),
            grasp_center_offset=np.asarray(control["grasp_center_offset_local_m"], dtype=np.float64),
            target_tilt_deg=float(control["target_tilt_deg"]),
            orientation_weight=float(control["orientation_weight"]),
            ik_iterations=int(control["ik_iterations"]),
            ik_damping=float(control["ik_damping"]),
            max_joint_delta_rad=float(control["max_joint_delta_rad"]),
            max_accepted_ik_error_m=float(control["max_accepted_ik_error_m"]),
            gripper_open_rad=float(gripper["open_rad"]),
            gripper_closed_rad=float(gripper["closed_rad"]),
            gripper_max_delta_rad=float(gripper["max_delta_rad"]),
            grasp_detect_margin_rad=float(gripper["grasp_detect_margin_rad"]),
            roll_tracking=bool(control.get("roll_tracking", True)),
        )


@dataclass
class ControlInfo:
    target_xyz: np.ndarray = field(default_factory=lambda: np.zeros(3))
    ik_error: float = 0.0
    ik_rejected: bool = False
    gripper_close_command: bool = False


class ArmController:
    def __init__(self, scene: Scene, config: ControlConfig) -> None:
        self.scene = scene
        self.cfg = config
        self._ik = mujoco.MjData(scene.model)
        self._ik_qpos = scene.qpos_addr[list(IK_JOINTS)]
        self._ik_dofs = scene.dof_addr[list(IK_JOINTS)]
        self._ik_range = scene.joint_range[list(IK_JOINTS)]
        self._roll_range = scene.joint_range[WRIST_ROLL]
        self._eef_body = int(scene.model.site_bodyid[scene.eef_site])
        self._approach_local, self._closing_local = self._gripper_axes()
        self.gripper_ctrl = 0.0
        self.roll_target = 0.0
        self.close_command = False

    # ------------------------------------------------------------- geometry
    def _gripper_axes(self) -> tuple[np.ndarray, np.ndarray]:
        """Approach / jaw-closing axes in the `gripperframe` local frame.

        approach : wrist_roll anchor -> gripperframe (손목에서 손끝 방향)
        closing  : 그리퍼를 열 때 moving fingertip이 이동하는 방향 (approach 성분 제거)
        """
        m, d, s = self.scene.model, self._ik, self.scene
        tips = []
        for angle in (0.1, 0.6):
            d.qpos[:] = m.qpos0
            d.qpos[s.qpos_addr[GRIPPER]] = angle
            mujoco.mj_kinematics(m, d)
            rotation = d.site_xmat[s.eef_site].reshape(3, 3)
            tips.append(rotation.T @ (d.site_xpos[s.tip_site] - d.site_xpos[s.eef_site]))
            anchor = d.xanchor[s.joint_ids[WRIST_ROLL]]
            approach = rotation.T @ (d.site_xpos[s.eef_site] - anchor)
        approach /= np.linalg.norm(approach)
        closing = tips[1] - tips[0]
        closing -= approach * float(closing @ approach)
        return approach, closing / np.linalg.norm(closing)

    def grasp_point(self, data: mujoco.MjData | None = None) -> np.ndarray:
        """Point between the jaws that the policy moves (base frame)."""
        d = data if data is not None else self.scene.data
        rotation = d.site_xmat[self.scene.eef_site].reshape(3, 3)
        world = d.site_xpos[self.scene.eef_site] + rotation @ self.cfg.grasp_center_offset
        return self.scene.to_base(world)

    def approach_axis(self) -> np.ndarray:
        rotation = self.scene.data.site_xmat[self.scene.eef_site].reshape(3, 3)
        return self.scene.base_rotation().T @ (rotation @ self._approach_local)

    def gripper_opening(self) -> float:
        """0 = closed command angle, 1 = open command angle."""
        q = float(self.scene.data.qpos[self.scene.qpos_addr[GRIPPER]])
        lo, hi = self.cfg.gripper_closed_rad, self.cfg.gripper_open_rad
        return float(np.clip((q - lo) / (hi - lo), 0.0, 1.0))

    def gripper_fully_open(self, tolerance_rad: float = 0.05) -> bool:
        q = float(self.scene.data.qpos[self.scene.qpos_addr[GRIPPER]])
        return (not self.close_command) and q >= self.cfg.gripper_open_rad - tolerance_rad

    def grasp_estimate(self) -> bool:
        """실물에서도 얻을 수 있는 파지 추정: 닫기 명령인데 jaw가 끝까지 닫히지 못함."""
        q = float(self.scene.data.qpos[self.scene.qpos_addr[GRIPPER]])
        return self.close_command and q > self.cfg.gripper_closed_rad + self.cfg.grasp_detect_margin_rad

    # ------------------------------------------------------------- lifecycle
    def reset(self, qpos: np.ndarray) -> None:
        self.gripper_ctrl = float(qpos[GRIPPER])
        self.roll_target = float(qpos[WRIST_ROLL])
        self.close_command = False

    def apply(self, action: np.ndarray, cube_yaw: float) -> ControlInfo:
        """Write actuator targets into scene.data.ctrl for one control step."""
        cfg, s = self.cfg, self.scene
        action = np.clip(np.asarray(action, dtype=np.float64), -1.0, 1.0)
        info = ControlInfo()

        # Gripper: binary command, rate-limited servo target.
        self.close_command = bool(action[3] > 0.0)
        info.gripper_close_command = self.close_command
        goal = cfg.gripper_closed_rad if self.close_command else cfg.gripper_open_rad
        self.gripper_ctrl += float(np.clip(goal - self.gripper_ctrl,
                                           -cfg.gripper_max_delta_rad, cfg.gripper_max_delta_rad))

        # Wrist roll: track cube yaw only while the gripper is open.
        if cfg.roll_tracking and not self.close_command:
            desired = self._aligned_roll(cube_yaw)
            self.roll_target += float(np.clip(desired - self.roll_target,
                                              -cfg.max_joint_delta_rad, cfg.max_joint_delta_rad))

        # Position: IK with step back-off as in week12.
        current = self.grasp_point()
        target = np.clip(current + action[:3] * cfg.action_scale_m, cfg.workspace_low, cfg.workspace_high)
        info.target_xyz = target
        joints_now = s.data.qpos[self._ik_qpos].copy()
        accepted = joints_now
        info.ik_rejected, info.ik_error = True, float("inf")
        for scale in (1.0, 0.5, 0.25, 0.125):
            solution, error = self.solve_ik(current + scale * (target - current), self.roll_target)
            info.ik_error = min(info.ik_error, error)
            if error <= cfg.max_accepted_ik_error_m:
                accepted = np.clip(solution, joints_now - cfg.max_joint_delta_rad,
                                   joints_now + cfg.max_joint_delta_rad)
                info.ik_rejected, info.ik_error = False, error
                break

        s.data.ctrl[s.actuator_ids[list(IK_JOINTS)]] = accepted
        s.data.ctrl[s.actuator_ids[WRIST_ROLL]] = self.roll_target
        s.data.ctrl[s.actuator_ids[GRIPPER]] = self.gripper_ctrl
        return info

    # ------------------------------------------------------------- IK
    def solve_ik(self, target_base: np.ndarray, roll: float,
                 seed_qpos: np.ndarray | None = None) -> tuple[np.ndarray, float]:
        """Position first; approach-axis tilt as a null-space secondary goal.

        Returns (pan, lift, elbow, wrist_flex) and the position error in meters.
        """
        m, s, d, cfg = self.scene.model, self.scene, self._ik, self.cfg
        d.qpos[:] = s.data.qpos if seed_qpos is None else seed_qpos
        d.qvel[:] = 0.0
        d.qpos[s.qpos_addr[WRIST_ROLL]] = roll
        q = d.qpos[self._ik_qpos].copy()
        target = s.to_world(target_base)
        base_rotation = s.base_rotation()
        up = base_rotation[:, 2]
        tilt = np.deg2rad(cfg.target_tilt_deg)
        jacp = np.zeros((3, m.nv))
        jacr = np.zeros((3, m.nv))
        eye3, eye4 = np.eye(3), np.eye(4)
        error_norm = float("inf")
        for _ in range(cfg.ik_iterations):
            d.qpos[self._ik_qpos] = q
            mujoco.mj_kinematics(m, d)
            mujoco.mj_comPos(m, d)
            rotation = d.site_xmat[s.eef_site].reshape(3, 3)
            point = d.site_xpos[s.eef_site] + rotation @ cfg.grasp_center_offset
            position_error = target - point
            error_norm = float(np.linalg.norm(position_error))

            # Desired approach axis: tilted outward in the arm plane (pan axis -> target).
            radial = target - d.xanchor[s.joint_ids[PAN]]
            radial -= up * float(radial @ up)
            radial /= max(float(np.linalg.norm(radial)), 1.0e-9)
            desired_axis = np.sin(tilt) * radial - np.cos(tilt) * up
            axis_error = np.cross(rotation @ self._approach_local, desired_axis)

            mujoco.mj_jac(m, d, jacp, jacr, point, self._eef_body)
            jp, jr = jacp[:, self._ik_dofs], jacr[:, self._ik_dofs]
            jp_pinv = jp.T @ np.linalg.solve(jp @ jp.T + cfg.ik_damping ** 2 * eye3, eye3)
            dq = jp_pinv @ position_error
            null = eye4 - jp_pinv @ jp
            jr_null = jr @ null
            dq += cfg.orientation_weight * null @ (
                jr_null.T @ np.linalg.solve(jr_null @ jr_null.T + 0.05 ** 2 * eye3, axis_error - jr @ dq)
            )
            q = np.clip(q + np.clip(dq, -0.12, 0.12), self._ik_range[:, 0], self._ik_range[:, 1])
        return q, error_norm

    def _aligned_roll(self, cube_yaw: float) -> float:
        """wrist_roll that puts the jaw-closing axis on a cube face normal."""
        s = self.scene
        rotation = s.data.site_xmat[s.eef_site].reshape(3, 3)
        closing = s.base_rotation().T @ (rotation @ self._closing_local)
        if np.hypot(closing[0], closing[1]) < 0.2:
            return self.roll_target
        roll_axis = s.base_rotation().T @ s.data.xaxis[s.joint_ids[WRIST_ROLL]]
        gain = float(roll_axis[2])  # rotation about the roll axis turns XY angles by gain*delta
        if abs(gain) < 0.3:
            return self.roll_target
        error = wrap_quarter(cube_yaw - np.arctan2(closing[1], closing[0]))
        current = float(s.data.qpos[s.qpos_addr[WRIST_ROLL]])
        candidates = [current + (error + k * QUARTER_TURN) / gain for k in range(-3, 4)]
        feasible = [c for c in candidates if self._roll_range[0] <= c <= self._roll_range[1]]
        if not feasible:
            return self.roll_target
        return min(feasible, key=lambda c: abs(c - current))
