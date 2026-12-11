# 01 학생과 초기 02 정책의 작업판 비교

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

- [Main](Main.csv)
- [Sub](Sub.csv)
- [Sub, Main 물리 조건](SubCommon.csv)
- [실행 코드](run.py)

동일 패키지가 설치된 WSL 가상환경에서 저장소 루트로 이동한다. 결과 폴더는 새 이름을 사용한다.

```bash
cd "$HOME/src/RobotLab"
output=$(mktemp -d Doc/bench_XXXXXXXX)
for role in Main Sub SubCommon; do
  OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python Doc/benchmark_01_02/run.py "$role" "$(basename "$output")"
done
```

## 배포 정책 SHA-256

- Main · f997b4f737f7a9fbf739335277d0fb675c140d60940c60db1756d84085084111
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

[Teacher 회차 기록](Teacher.csv) · [Student 회차 기록](Main.csv)

## Sub 성능 하락 요인 분리

같은 Sub 정책으로 작업판 물성 세트와 손끝 목표 Z 하한을 하나씩 교체했다. 각 조건의 복합 시드 320개는 시작 XY·yaw와 질량·마찰 배율이 동일하다. Z는 base_link 기준 파지점 목표 높이다.

| 작업판 | 목표 Z 하한 | 기본 성공 | 복합 성공 | 복합 파지 단계 미도달 | 복합 바닥 접촉 회차 |
|---|---:|---:|---:|---:|---:|
| Sub | 0 mm | 10/10 | 312/320 (97.50%) | 2/320 | 320/320 |
| Main | 0 mm | 10/10 | 297/320 (92.81%) | 7/320 | 320/320 |
| Sub | 12 mm | 0/10 | 12/320 (3.75%) | 285/320 | 51/320 |
| Main | 12 mm | 0/10 | 16/320 (5.00%) | 281/320 | 27/320 |

추가 시험 원시 기록 · [작업판만 변경](SubFloor.csv) · [높이 하한만 변경](SubHeight.csv)
