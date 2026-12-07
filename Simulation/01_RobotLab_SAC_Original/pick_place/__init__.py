"""Team 13 term project: single-cube pick-and-place with SAC (MuJoCo)."""

ENVIRONMENT_VERSION = "pick_place_v2"   # v1: 관측이 실제 상태 대신 perception 추정값 사용
                                        # v2: 큐브 접촉 강성, grasp offset 여유 9 mm, 놓을 때 wrist_roll 고정
