# Team 13 — 단일 큐브 Pick-and-place (Advanced Task)

참가자: 김민욱, 정지인, 황진섭

MuJoCo + SAC(stable-baselines3)

- `simulation/` — MuJoCo 환경과 SAC 학습 (아래 내용)
- `yolo/` — 실물 탑 카메라 큐브 인식: 7주차 YOLO 검출기(`week07_vision_control`) + 보정·색상 분할로 base_link xy·yaw, ROS 2 패키지 `cube_vision` ([yolo/README.md](yolo/README.md))

## 디렉터리

```
term_project/
├── config.yaml              # task / reward / training / evaluation 설정 (공통 시작·성공 조건 포함)
├── requirements.txt
├── models/
│   ├── pick_scene.xml       # 큐브 1개 + 목표 영역·시작 범위 표시 site + demo_view 카메라
│   ├── physicai_arm.xml     # week12 그대로 (작업대, top_view 카메라)
│   ├── robot.xml            # week12 그대로 (SO-101)
│   └── assets/
├── pick_place/
│   ├── scene.py             # MuJoCo 핸들, base_link 변환, 큐브 꼭짓점, 접촉 분류
│   ├── controller.py        # action → grasp point 목표 → IK → 관절·그리퍼 명령   (실물 공유)  [황진섭]
│   ├── judge.py             # 성공·실패 판정 상태기계                               
│   ├── perception.py        # 큐브 인식: 탑 카메라 모델(시뮬) + 추정기(시뮬·실물 공통)
│   ├── observation.py       # 26차원 관측 (실물 센서로 계산 가능한 값만)
│   ├── reward.py            # baseline / shaped 보상                               
│   ├── env.py               # gymnasium.Env (위 모듈 조합)                          
│   ├── scripted.py          # 규칙 기반 pick-place (RL 아님, 환경 검증용)
│   ├── train.py             # SAC 학습                                              
│   ├── evaluate.py          # Seed 0~9 평가 → CSV/JSON
│   ├── record_video.py      # 제출용 10회 영상
│   └── view.py              # 실시간 뷰어 (WSLg)
├── tests/                   # pytest: 판정 단위 테스트, 환경 계약 테스트
└── outputs/                 # 학습·평가 결과 (git 제외)
```

## 설치

```bash
cd simulation
python3 -m venv .venv && source .venv/bin/activate

# torch: 둘 중 하나만 설치 (requirements.txt보다 먼저)
pip install torch==2.9.1 --index-url https://download.pytorch.org/whl/cpu     # CPU 전용 (GPU 없음)
pip install torch==2.9.1 --index-url https://download.pytorch.org/whl/cu128   # NVIDIA GPU

pip install -r requirements.txt
python -m pytest -q
```

**GPU로 학습하기**

1. `nvidia-smi`가 동작하는지 확인합니다. 오른쪽 위의 `CUDA Version`이 12.8 이상이어야 합니다. 12.6~12.7이면 위 주소를 `cu126`으로 바꾸고, 그보다 낮으면 드라이버를 업데이트합니다. CUDA Toolkit은 따로 설치할 필요가 없습니다.
2. 이미 CPU 버전이 깔려 있으면 `pip uninstall -y torch` 후 GPU 버전을 설치합니다. Windows에서 `pip install -r requirements.txt`만 하면 CPU 버전이 설치됩니다.
3. `python -c "import torch; print(torch.__version__, torch.cuda.is_available())"` → `2.9.1+cu128 True`가 나오는지 확인합니다.
4. `config.yaml`에서 `training.device: cuda`로 바꿉니다. 학습 시작 시 `Using cuda device`가 출력되면 정상입니다. CUDA를 못 찾으면 `train.py`가 에러를 내고 멈춥니다.

네트워크가 작아서(MLP 256×256) GPU를 써도 학습 속도는 시뮬레이션(CPU) 속도에 크게 좌우됩니다.

## 실행

```bash
python -m pick_place.scripted --seeds 0-9 --verbose        # 환경·파지 물리 검증
python -m pick_place.train --run-name shaped_s13            # reward.type=shaped (config)
python -m pick_place.train --reward baseline --run-name baseline_s13
python -m pick_place.evaluate --run shaped_s13 --model best # Seed 0~9
python -m pick_place.record_video --run shaped_s13 --model best --with-top-inset
python -m pick_place.view --scripted --seeds 0-9              # 실시간 창으로 보기 (WSLg OK)
```

**WSL에서 렌더링이 줄무늬로 깨지는 경우**:
`LIBGL_ALWAYS_SOFTWARE=1 MUJOCO_GL=glfw python -m pick_place.record_video ...`

## 설계 요약

| 항목 | 내용 |
|---|---|
| 시작 | 큐브 중심 X [0.270, 0.330], Y [-0.060, 0.060], yaw [-π, π] 균등 무작위, `reset(seed)`만으로 결정 |
| 제어 주기 | 2 ms × 25 = 50 ms (20 Hz), 물리 시간 30 s = 600 step |
| Action (4) | grasp point XYZ 이동 (±8, ±8, ±6 mm) + 그리퍼 열기/닫기 (>0 닫기) |
| 손목 (규칙) | wrist_flex: IK 2순위(null-space)로 접근축 35° 기울기 유지 / wrist_roll: 그리퍼가 열려 있을 때 큐브 yaw에 jaw를 90° 주기로 정렬, 닫으면 고정 |
| Observation (26) | 관절 6, grasp point xyz, 그리퍼 개도, 큐브 xyz, sin/cos(4·yaw), 큐브−손, 목표−큐브 xy, 마지막 검출 후 경과 시간, 파지 추정, 직전 action. 큐브 값은 모두 perception 추정값 |
| 큐브 인식 (`perception.py`) | 탑 카메라 모델: 10 Hz, 지연 0.1 s, 위치 노이즈 2 mm, yaw 3°, 에피소드별 보정 오차, 검출 실패 5 %, 로봇 팔에 가려짐(광선 판정). 추정기: 놓여 있으면 작업면 높이, 잡고 있으면 grasp point를 따라감. `perception.mode: ideal`이면 실제 상태 그대로 |
| 파지 추정 | 닫기 완료 후 그리퍼 서보 부하가 1.0 N·m 초과(3 step 연속)면 시작, 0.3 N·m 미만이면 해제. 실물에서는 STS3215 present load |
| Reward | `baseline`: 거리 기반 / `shaped`: 접근→파지→들기→운반→배치 단계값 (max-stage) |

### 성공 판정 (`judge.py`)

1. **grasped**: fixed jaw와 moving jaw가 모두 큐브와 접촉
2. **lifted** (래치): 잡은 상태에서 큐브 꼭짓점 최저점이 작업면 위 5 mm 이상
3. **carried** (래치): 들어 올린 채 큐브 중심이 목표 영역 위에 도달
4. **released**: 그리퍼 열기 명령 + 관절이 열림 각도 도달 + 로봇–큐브 접촉 없음
5. **in_goal**: 밑면 꼭짓점 4개가 모두 (0.390, 0.000) ± 25 mm 안
6. **resting**: 밑면이 작업면 위 2 mm 이내, 속도 < 1 cm/s, 면이 바닥에 닿음
7. lifted ∧ carried ∧ in_goal ∧ released ∧ resting 이 **2.0 s 연속** → success
8. 실패: 큐브가 작업영역 밖 / 작업면 아래로 낙하. 30 s 도달 → timeout (truncated)

밀기만 한 경우와 잡은 채 맞춘 경우는 성공 아님 (`tests/test_judge.py`).

### 모델에서 측정한 값 (근거)

- `gripperframe` local x = 접근축(손목→손끝), local z = jaw 여는 방향. fixed jaw 안쪽 면은 local z ≈ 0.
- grasp point = gripperframe + (−8, 0, +16.5) mm: 큐브 반폭 12.5 mm + fixed jaw와 4 mm 여유.
  12.5 mm(여유 0)일 때는 하강 중 fixed jaw가 큐브를 밀어냄.
- 수직(0°) 접근은 X ≥ 0.33에서 도달 불가, 목표(X 0.39)는 최소 약 30° 기울기 필요 → 35°를 2순위 목표로 사용.
- 25 mm 큐브를 잡으면 그리퍼각 ≈ 0.1 rad (닫기 목표 −0.10 rad) → 파지 감지 기준 margin 0.08 rad.

## 현재 상태

- 테스트 13개 통과, 단일 코어 약 200 step/s, 동일 seed 완전 재현.
- 규칙 기반 정책: Seed 0~9 중 1회 성공 (seed 9, 5.1 s). 남은 실패 유형:
  파지 실패(하강 중 큐브 밀림·jaw 정렬), 놓을 때 큐브가 밀려 모서리가 목표 밖으로 나감.
  → 규칙 기반 정책으로 파지가 안정되어야 RL 학습 결과를 해석할 수 있으므로 다음 작업 1순위.


---

| 하고 싶은 일 | 시작할 곳 |
|---|---|
| 모델을 학습하거나 평가를 재현하기 | [Simulation · 학습 소스](Simulation/README.md) |
| 실습실에서 학습된 정책을 바로 실행하기 | [Model · 독립 실행 폴더](Model/README.md) |
| 모델별 차이, 평가 결과, 시연 영상 보기 | [Doc · 모델별 자료](Doc/README.md) |
| ROS 2 탑 카메라로 큐브 자세 추정하기 | [yolo · 카메라 패키지](yolo/README.md) |

세 폴더에서 같은 번호와 이름은 같은 모델을 가리킨다. 실습실에는 사용할 Model 하위 폴더 하나를 통째로 복사한다.


04번을 사용할 경우 [실습 실행](Model/04_RobotLab_GraspRecovery/README.md)에서 시작한다. 수업 발표용으로는 [10회 전체 영상](Doc/04_RobotLab_GraspRecovery/simulation.mp4)과 [재집기 전후 비교](Doc/04_RobotLab_GraspRecovery/experiment/recovery_example.mp4)를 볼 수 있다.
