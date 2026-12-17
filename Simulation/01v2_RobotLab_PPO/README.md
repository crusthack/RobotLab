# 01v2 · 비대칭 PPO

SO-101 팔로 25 mm 큐브를 집어 50 mm 목표 안에 놓는 정책을 강화학습만으로 학습한다. 규칙 기반 제어기, 시연, 선생 정책을 쓰지 않는다. 장면, 판정, 시작 조건은 [01](../01_RobotLab_SAC_Curriculum/README.md)과 같아 결과를 직접 비교할 수 있다.

**상태** · 학습 중이다. 최종 정책과 평가 결과는 아직 없고, 실물에서 시험하지 않았다. `field_setup.bash`와 `Model/`에도 아직 등록하지 않았다.

## 구성

| 항목 | 내용 |
|---|---|
| 행동 (20 Hz) | 손끝 XYZ 이동, 손목 회전, 그리퍼 개폐의 5개 값. 손끝 목표는 IK로 추종한다. 그리퍼 값이 ±0.3 안이면 직전 명령을 유지한다 |
| actor 관측 | 실물에서 얻는 값 36개 × 최근 4주기 = 144 |
| critic 관측 | actor 관측 + 시뮬레이션 실제 상태 31개 (학습에만 사용) |
| 알고리즘 | PPO (Stable-Baselines3), 33개 환경, 4000만 step |
| 실물 차이 | 서보 처짐과 처짐 보정, 명령 지연 0~2 step, 관절 영점 오차, 질량·마찰·서보 이득을 무작위로 바꾼다 |

## 보상

`pick_place/reward.py`. 단계가 진행될수록 커지는 값(0~13)에 벌점을 더한다.

| 단계 | 값 |
|---|---|
| 접근과 정렬 | 0~3 |
| 파지, 들기, 운반 | 4~6 |
| 목표 위에서 내리기 | 6~8 |
| 놓기와 정지 | 8~11 |
| 놓은 채 2초 유지 | 11~12 |
| 성공 | 13, 그리고 이 값을 계속 받는 것과 같은 보너스 1/(1-γ) |

- 단계 구조: ManiSkill3 StackCube·PlaceSphere의 dense reward
- 거리 커널(tanh)과 행동 변화·관절 속도 벌점: Isaac Lab Lift
- 단계 순서: robosuite PickPlace의 staged reward
- 환경에 맞춰 더한 것: 작업면 누름 벌점, 쥔 뒤 낮게 옆으로 움직이는 벌점

## 학습 일정

- 시작 상태를 섞는다: 놓은 직후, 쥔 채 목표 위, 들고 있는 상태, 큐브 근처, 공식 준비 자세. 학습이 진행되면 공식 시작 비율을 73%까지 올린다.
- 탐색 잡음은 표준편차 0.25에서 시작한다. 0.6에서는 쥔 큐브를 끌거나 놓은 큐브를 쳐서, 쥐기와 놓기가 오히려 손해가 되어 학습이 막혔다.
- 끌기 실패 한도(30 mm)는 학습 초기에만 4배로 두고 되돌린다. 검증과 평가는 항상 원래 판정을 쓴다.

## 실행

이 폴더에서 `.venv`를 만들고 `requirements.txt`를 설치한 뒤 실행한다.

```bash
python -m pick_place.train --run-name ppo_s1                                   # 학습 (GPU, 약 12시간)
python -m pick_place.evaluate --run ppo_s1 --model best --seeds 0-99 --jobs 4  # 평가
python -m pick_place.evaluate --run ppo_s1 --model best --seeds 0-99 --jobs 4 --sag 0.10 --delay 1   # 실물 수준 처짐·지연
env -u PYTHONPATH python -m pytest -q                                          # 시험
```

`outputs/<run>/`의 `policy_*.zip`은 배포용 actor, `ppo_*.zip`은 이어 학습용 모델이다. 검증 기록은 `validation.csv`에 있다.
