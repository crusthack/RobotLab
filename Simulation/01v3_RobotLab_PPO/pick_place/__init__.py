"""RobotLab: single-cube pick-and-place with asymmetric PPO (MuJoCo)."""

import os

# 환경 프로세스 여러 개가 3x3 선형대수마다 BLAS 스레드를 띄우면 서로 경합해 느려진다 (실측 약 1.7배 차이).
# numpy를 불러오기 전에 정해야 하므로 패키지 초기화에서 설정한다. 사용자가 이미 정한 값은 존중한다.
for _variable in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_variable, "1")

# 01v2와 관측·행동 형식은 같지만 IK의 접근 기울기(35° -> 45°)가 달라 같은 행동이 다른 팔 움직임이 된다.
# 01v2 정책과 섞어 쓸 수 없다. 01v2 actor는 train --init-actor로 가중치만 옮겨 이어 학습할 수 있다.
ENVIRONMENT_VERSION = "pick_place_01v3"
ACTOR_COMPATIBLE_VERSIONS = ("pick_place_01v2", "pick_place_01v3")   # 관측·행동 형식이 같은 버전
