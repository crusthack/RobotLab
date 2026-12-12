# 01 학생과 초기 02 정책의 작업판 비교

## 01 새 학생 `asym_s13_v4l` (2026-12-11)

01의 배포 학생을 `asym_s13_v4l` policy_best로 바꾸고 같은 시드로 다시 쟀다. 01 판정기에는 끌기 실패(`cube_dragged`: 운반 전에 로봇이 닿은 채 밑면 15 mm 아래에서 큐브가 30 mm 넘게 움직임)와 '목표 위 15 mm 이상'의 운반 조건이 들어갔다. 아래 다른 표의 Main(`asym_s13_v1`)은 이전 판정이라 숫자를 바로 비교할 수 없다. 이전 학생들은 큐브를 작업면에 끌어 옮겨서, 새 판정에서는 기본 시드에서도 끌기로 실패한다.

| 모델 | 시험 | 성공/시도 | 성공률 | 성공 회차 물리시간 중앙값 | 바닥 접촉 회차 | 종료 사유 |
|---|---|---:|---:|---:|---:|---|
| Main `asym_s13_v4l` · 새 판정 | nominal | 10/10 | 100.00% | 4.68초 | 10/10 | 모두 성공 |
| Main `asym_s13_v4l` · 새 판정 | combined | 202/320 | 63.12% | 4.80초 | 265/320 | cube_dragged 74, timeout 43, cube_out_of_workspace 1 |

복합 시험의 카메라 편향·잡음과 질량·마찰 변화 아래에서는 쥔 직후 대각선으로 들다가 끌기 판정에 걸리는 회차가 늘었다. 회차 기록은 [Main.csv](Main.csv), SHA-256은 `2214c11a631301f0c0a2078a9c7eefa072db71f42cb6f7478a7695d877faaf66`이다. 아래는 이전 학생 `asym_s13_v1`의 기록이다.

## 이전 학생 `asym_s13_v1`과 초기 02

아래 Sub는 0 mm 정책이다. 현재 배포하는 02의 12 mm 정책과 독립 평가 결과는 [12 mm 시험 기록](../02_RobotLab_SAC_Release/z12_router90/README.md)에 있다.

WSL CPU에서 MuJoCo 3.11.0, PyTorch 2.9.1+cu128, Stable-Baselines3 2.9.2로 시뮬레이션했다. 기본 회차는 시드 0~9, 복합 회차는 1700000~1700319다. 기본 센서 모델 위에 복합 시험은 XY 고정 편향 축별 ±3 mm, 위치 잡음 표준편차 1 mm, yaw 잡음 표준편차 3°, 큐브 질량·관성 70~130%, 미끄럼 마찰 65~90%를 적용한다. YOLO 영상 추론 또는 실물 동작을 측정한 결과는 없다.

| 모델·평가 환경 | 시험 | 성공/시도 | 성공률 | 성공 회차 물리시간 중앙값 | 바닥 접촉 회차 | 종료 사유 |
|---|---|---:|---:|---:|---:|---|
| Main · 기본 작업판 | nominal | 6/10 | 60.00% | 4.00초 | 8/10 | timeout 4 |
| Main · 기본 작업판 | combined | 224/320 | 70.00% | 3.98초 | 239/320 | timeout 96 |
| Sub · 기본 작업판 | nominal | 10/10 | 100.00% | 6.75초 | 10/10 | 모두 성공 |
| Sub · 기본 작업판 | combined | 312/320 | 97.50% | 6.80초 | 320/320 | timeout 8 |
| Sub · Main 작업판 및 높이 제한 | nominal | 0/10 | 0.00% | 해당 없음 | 0/10 | timeout 10 |
| Sub · Main 작업판 및 높이 제한 | combined | 16/320 | 5.00% | 20.65초 | 27/320 | timeout 302, cube_out_of_workspace 2 |

SubCommon은 Sub의 가중치·관측·제어기를 유지한 채, 평가용 임시 설정으로 Main의 MuJoCo 장면과 손끝 Z 범위(12~80 mm)를 사용한다. Sub 기본 범위는 0~80 mm이며 작업판 접촉 강성과 마찰 설정도 다르다. 두 변경의 개별 효과는 이번 시험에서 분리하지 않았다. 같은 시드의 기록된 시작 XY·yaw 및 복합 시험 질량·마찰 배율이 세 조건에서 모두 일치함을 확인했다.

## 원시 결과와 재현

- [Main, 새 학생 asym_s13_v4l](Main.csv) · [Main, 이전 학생 asym_s13_v1](Main_asym_s13_v1.csv)
- [Sub](Sub.csv)
- [Sub, Main 물리 조건](SubCommon.csv)
- [실행 코드](run.py)

동일 패키지가 설치된 WSL 가상환경에서 저장소 루트로 이동한다. 결과 폴더는 새 이름을 사용한다. Main은 `Model/01_RobotLab_SAC_Curriculum/policies/asym_s13_v4l_policy_best.zip`을 쓴다. 이전 학생을 재현하려면 `MAIN_POLICY=asym_s13_v1_policy_best.zip`을 붙이고, 01 판정기도 끌기 판정 이전 커밋으로 맞춘다.

```bash
(
set -e
cd "$HOME/src/RobotLab"
source Simulation/01_RobotLab_SAC_Curriculum/.venv/bin/activate
output=$(mktemp -d Doc/bench_XXXXXXXX)
for role in Main Sub SubCommon; do
  OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python Doc/benchmark_01_02/run.py "$role" "$(basename "$output")"
done
)
```

## 배포 정책 SHA-256

- Main (새 학생 asym_s13_v4l) · 2214c11a631301f0c0a2078a9c7eefa072db71f42cb6f7478a7695d877faaf66
- Main (이전 학생 asym_s13_v1) · f997b4f737f7a9fbf739335277d0fb675c140d60940c60db1756d84085084111
- Sub · 77bf43e47753a0383bde6666cbee2d84e776c4964fb909b3a284edc5d91088be

## Teacher와 Main Student의 동일 시드 비교

Teacher는 teacher_s13_v3_policy_final.zip을 사용했다. 기존 Student의 동일 평가기를 사용하고 기록된 초기 XY·yaw와 질량·마찰 배율이 모든 회차에서 일치하는지 확인했다. 두 정책은 같은 Main 작업판과 성공 판정을 적용받는다. Teacher는 카메라 기반 관측에 추가로 시뮬레이터의 큐브 상태·접촉 정보도 받는다.

| 시험 | 정책 | 성공/시도 | 성공률 | 성공 회차 물리시간 중앙값 | 실패 사유 |
|---|---|---:|---:|---:|---|
| nominal | Teacher | 10/10 | 100.00% | 3.50초 | 모두 성공 |
| nominal | Student | 6/10 | 60.00% | 4.00초 | timeout 4 |
| combined | Teacher | 309/320 | 96.56% | 3.55초 | timeout 11 |
| combined | Student | 224/320 | 70.00% | 3.98초 | timeout 96 |

복합 시드 320개 중 둘 다 성공 216회, Teacher만 성공 93회, Student만 성공 8회, 둘 다 실패 3회.

[Teacher 회차 기록](Teacher.csv) · [Student 회차 기록](Main_asym_s13_v1.csv)

## Sub 성능 하락 요인 분리

같은 Sub 정책으로 작업판 물성 세트와 손끝 목표 Z 하한을 하나씩 교체했다. 각 조건의 복합 시드 320개는 시작 XY·yaw와 질량·마찰 배율이 동일하다. Z는 base_link 기준 파지점 목표 높이다.

| 작업판 | 목표 Z 하한 | 기본 성공 | 복합 성공 | 복합 파지 단계 미도달 | 복합 바닥 접촉 회차 |
|---|---:|---:|---:|---:|---:|
| Sub | 0 mm | 10/10 | 312/320 (97.50%) | 2/320 | 320/320 |
| Main | 0 mm | 10/10 | 297/320 (92.81%) | 7/320 | 320/320 |
| Sub | 12 mm | 0/10 | 12/320 (3.75%) | 285/320 | 51/320 |
| Main | 12 mm | 0/10 | 16/320 (5.00%) | 281/320 | 27/320 |

추가 시험 원시 기록 · [작업판만 변경](SubFloor.csv) · [높이 하한만 변경](SubHeight.csv)
