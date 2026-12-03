"""Reward functions for the comparison experiment (baseline vs. shaped).

환경은 매 step마다 아래 사전을 넘긴다. 좌표는 모두 base_link, 단위 m.

    step = {
        "before": {"grasp_xyz", "cube_xyz", "goal_xyz"},   # 행동 직전
        "after":  {"grasp_xyz", "cube_xyz", "goal_xyz"},   # 물리 계산 직후
        "action": np.ndarray (4,),
        "judge":  JudgeResult.as_dict()  (grasped, lifted, carried, in_goal, released,
                                          resting, hold_time, bottom_height, stage,
                                          success, failure, timeout, reason)
        "robot_floor_contact": bool,
        "ik_rejected": bool,
    }

config.yaml의 reward.type으로 함수를 고른다. 계수는 이 파일에서 조정한다.
비교실험은 학습 step·seed·평가 seed를 같게 두고 reward.type만 바꿔서 진행한다.
"""

from __future__ import annotations

from typing import Callable

import numpy as np

RewardFunction = Callable[[dict], tuple[float, dict]]


def _distance(a, b) -> float:
    return float(np.linalg.norm(np.asarray(a) - np.asarray(b)))


# --------------------------------------------------------------------- baseline
BASELINE = {
    "reach": 1.0,
    "place": 1.0,
    "success": 10.0,
    "failure": -5.0,
}


def baseline_reward(step: dict) -> tuple[float, dict]:
    """거리 기반 기본 보상: 손-큐브 거리 + 큐브-목표 거리 + 성공/실패."""
    after, judge = step["after"], step["judge"]
    terms = {
        "reach": -BASELINE["reach"] * _distance(after["grasp_xyz"], after["cube_xyz"]),
        "place": -BASELINE["place"] * _distance(after["cube_xyz"][:2], after["goal_xyz"][:2]),
        "success": BASELINE["success"] * float(judge["success"]),
        "failure": BASELINE["failure"] * float(judge["failure"]),
    }
    return float(sum(terms.values())), terms


# --------------------------------------------------------------------- shaped
SHAPED = {
    "reach": 0.25,          # 접근: 0 ~ 0.25
    "grasp": 0.35,          # 파지 중 기본값
    "lift": 0.15,           # 파지 + 높이
    "carry": 0.25,          # 지금 들어 올린 채 목표 위로
    "place": 0.90,          # 목표 안에 해제·정지
    "hold_per_s": 0.05,     # 유지 시간에 비례한 추가 보상 (2 s에서 place 단계값 1.0)
    # 단계값에서 이 값을 빼서 매 step 보상을 0 이하로 만든다. 양수면 '오래 버티기' 자체가 이득이 되어
    # 목표 위에서 들고 버티는 정책으로 수렴했다 (shaped_s13: 성공 경로 가치 66 vs 들고 버티기 55).
    # 0 이하이면 버티는 동안 손해가 쌓이므로 빨리 성공해 에피소드를 끝내는 쪽이 이득이다.
    "step_offset": 1.0,
    "success": 100.0,
    # 매 step 보상이 최저 -1 이므로 아무것도 안 할 때 가치가 약 -1/(1-gamma) = -100.
    # 실패 패널티가 이보다 작으면 큐브를 일부러 작업 영역 밖으로 보내 에피소드를 끝내는 게 이득이 된다.
    "failure": -100.0,
    "floor_contact": -0.1,  # 단계값 차이(0.1~0.4)와 비교될 크기. 파지 때 잠깐 닿는 것은 허용 범위
    "ik_rejected": -0.05,   # 도달할 수 없는 목표를 계속 명령 (shaped_s13: 에피소드당 300~500 step)
    "lift_target_m": 0.03,
    "lift_min_m": 0.005,    # '지금 들고 있음' 기준 = config judge.lift_height_m
}


def shaped_reward(step: dict) -> tuple[float, dict]:
    """단계형 보상: 현재 상태가 도달한 가장 높은 단계 값 - step_offset을 매 step 지급.

    단계 보너스를 '한 번 주고 끝'이 아니라 현재 상태의 단계값으로 주므로
    그리퍼를 열고 닫기만 반복해 점수를 쌓는 행동이 이득이 없다.
    carry 단계는 judge의 lifted(한 번 들면 계속 True인 래치)가 아니라 '지금' 들고 있는지로 판단한다.
    래치를 쓰면 한 번 들었다 내린 뒤 바닥에서 끌고 다녀도 carry 보상을 받는다.
    """
    after, judge = step["after"], step["judge"]
    k = SHAPED
    reach_distance = _distance(after["grasp_xyz"], after["cube_xyz"])
    goal_distance = _distance(after["cube_xyz"][:2], after["goal_xyz"][:2])
    height = float(np.clip(judge["bottom_height"] / k["lift_target_m"], 0.0, 1.0))
    lifted_now = bool(judge["grasped"] and judge["bottom_height"] >= k["lift_min_m"])

    stage_values = {"reach": k["reach"] * (1.0 - np.tanh(10.0 * reach_distance))}
    if judge["grasped"]:
        stage_values["grasp"] = k["grasp"]
        stage_values["lift"] = k["grasp"] + k["lift"] * height
        if lifted_now:
            stage_values["carry"] = (k["grasp"] + k["lift"] * height
                                     + k["carry"] * (1.0 - np.tanh(10.0 * goal_distance)))
    if judge["in_goal"] and judge["released"] and judge["resting"] and judge["carried"]:
        stage_values["place"] = k["place"] + k["hold_per_s"] * judge["hold_time"]
    best = max(stage_values, key=stage_values.get)

    terms = {
        f"stage_{best}": float(stage_values[best]),
        "step_offset": -k["step_offset"],
        "success": k["success"] * float(judge["success"]),
        "failure": k["failure"] * float(judge["failure"]),
        "floor_contact": k["floor_contact"] * float(step["robot_floor_contact"]),
        "ik_rejected": k["ik_rejected"] * float(step["ik_rejected"]),
    }
    return float(sum(terms.values())), terms


REWARD_FUNCTIONS: dict[str, RewardFunction] = {
    "baseline": baseline_reward,
    "shaped": shaped_reward,
}


def get_reward_function(name: str) -> RewardFunction:
    try:
        return REWARD_FUNCTIONS[name]
    except KeyError:
        raise ValueError(f"unknown reward type {name!r}; choose from {sorted(REWARD_FUNCTIONS)}") from None
