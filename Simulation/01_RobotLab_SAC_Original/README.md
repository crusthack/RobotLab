# 01 RobotLab SAC Original · 단일 큐브 집기와 운반

**WSL 2 예상 학습 시간 · 약 2시간 30분~3시간 30분**

기본 설정인 CPU·병렬 환경 8개 기준 추정이다. WSL 단축 시험에서 11,000회 업데이트와 검증 1회에 127초가 걸렸다(검증 29초 포함). 업데이트 99만 회와 검증 20회로 환산한 중심값은 약 2시간 37분이다. 표본은 시연 수집을 생략하고 작은 버퍼를 사용해 전체 학습 시간에는 차이가 날 수 있다. 동일 PC에서 RTX 5070 Ti·환경 16개로 100만 스텝을 학습한 기록은 2시간 37분 22초였고, 그 전에 시연 수집에 1분 25초가 걸렸다. 기준 PC는 Core Ultra 9 285K이며, 환경 설치와 마지막 10회 영상 렌더링 시간은 별도다.

**학습 중 터미널 출력** · SAC는 rollout·time·train 표를 출력한다. 검증 시점에는 성공률, 평균 도달 단계, 업데이트 수와 ETA가 표시된다. ETA는 현재 단계 기준이고 성공률 0.02는 2%다.

## WSL에서 학습하기

Windows PowerShell에서 설치된 배포판 이름을 확인한다. 두 번째 줄의 `<Ubuntu 배포판 이름>`을 목록에 나온 이름으로 바꿔 실행한다. 이미 Ubuntu 터미널이면 1단계부터 시작한다.

```powershell
wsl --list --verbose
wsl -d "<Ubuntu 배포판 이름>"
```

이후 명령은 같은 **Ubuntu Bash** 창에서 순서대로 실행한다.

### 1. 소스를 WSL 홈에 복사하고 Python 환경 준비

Windows 탐색기에서 `RobotLab\Simulation`을 열고 **`01_RobotLab_SAC_Original` 폴더를 선택한 상태에서 Ctrl+Shift+C**를 누른다. Ubuntu 터미널에서 아래 한 줄을 실행한다. 입력 안내가 뜨면 복사한 경로를 **Ctrl+Shift+V**로 붙여넣고 Enter를 누른다. 탐색기가 붙인 큰따옴표는 그대로 둔다.

```bash
IFS= read -r -p '모델 폴더의 Windows 경로: ' model_win
```

다음 두 줄을 실행하면 `C:\...` 경로가 `/mnt/c/...`로 변환되고 선택한 모델 폴더로 이동한다.

```bash
cd -- "$(wslpath -u "${model_win//\"/}")"
pwd
```

출력 경로의 끝이 `/Simulation/01_RobotLab_SAC_Original`인지 확인한 뒤, WSL 홈에 이번 학습용 사본을 만든다.

```bash
work=$(mktemp -d "$HOME/robotlab-01-XXXXXXXX")
cp -r config.yaml requirements.txt models pick_place "$work/"
cd "$work"
pwd
```

Python 3.11이 없는 Ubuntu에서도 아래 순서로 준비할 수 있다. uv 설치는 사용자 계정당 한 번이면 된다. 각 줄이 성공한 뒤 다음 줄을 실행한다.

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
uv python install 3.11
uv venv --python 3.11 --seed .venv
source .venv/bin/activate
python --version  # 활성 가상환경의 Python 버전 확인
python -m pip install torch==2.9.1 --index-url https://download.pytorch.org/whl/cpu  # CPU용 PyTorch 설치
python -m pip install -r requirements.txt  # 학습과 시뮬레이션에 필요한 패키지 설치
```

**01번을 NVIDIA GPU로 학습할 경우만** 다음 명령을 한 줄씩 실행한다. 아래는 CUDA 12.8용 PyTorch 설치 예시다. CPU로 진행하면 바로 2단계로 이동한다.

```bash
nvidia-smi
python -c "import torch; print(torch.__version__, torch.cuda.is_available())"  # PyTorch 버전과 GPU 사용 가능 여부 확인
```

CUDA 12.8 빌드와 호환되는 환경에서 CPU 전용 PyTorch가 설치되어 있으면 아래 첫 줄로 CUDA 빌드를 설치한다. 두 번째 줄의 결과가 True이면 세 번째 줄로 작업 사본의 설정 파일을 열고 training 아래 device 값을 cpu에서 cuda로 바꿔 저장한다.

```bash
python -m pip install torch==2.9.1+cu128 --index-url https://download.pytorch.org/whl/cu128  # CUDA 12.8용 PyTorch 설치
python -c "import torch; print(torch.cuda.is_available())"  # CUDA가 인식되면 True 출력
nano config.yaml
```

기본 학습 명령은 환경 8개를 사용한다. 이전 GPU 실측과 같은 조건으로 돌리려면 2단계에서 --n-envs 16을 지정한다.

### 2. 훈련 시작

규칙 기반 시연 100회를 리플레이 버퍼에 채운 뒤 SAC 학습을 시작한다. 아래 명령은 저장소 기본값인 시드 13, 환경 8개, 100만 스텝을 사용한다. 실행 이름은 출력 폴더 이름이 된다.

```bash
run="shaped_s13_$(date +%Y%m%d_%H%M%S)"
time python -m pick_place.train --run-name "$run" --reward shaped --seed 13 --n-envs 8 --steps 1000000  # 규칙 기반 시연을 수집한 뒤 SAC 정책을 100만 스텝 학습
```

### 3. 검증 기록과 체크포인트 확인

기본 설정에서는 5만 스텝마다 검증 20회를 수행한다. 검증 성공률을 먼저 비교하고 동률이면 평균 도달 단계로 best를 정한다. final은 마지막 업데이트 시점의 모델이다.

```bash
ls "outputs/$run"/policy_*.zip
tail "outputs/$run/evaluations/history.csv"
```

### 4. 새 모델로 시드 0~9 평가

배포본과 동일한 기준으로 final을 평가한다. best도 같은 시드로 돌려 두 결과 폴더의 evaluation_summary.json과 evaluation_episodes.csv를 비교한다.

```bash
python -m pick_place.evaluate --run "$run" --model final --seeds 0-9 --output-dir "outputs/$run/test_final"  # 마지막 체크포인트로 시드 0~9를 평가하고 회차별 결과 저장
python -m pick_place.evaluate --run "$run" --model best --seeds 0-9 --output-dir "outputs/$run/test_best"  # 검증 성적이 가장 높았던 체크포인트를 같은 시드로 평가
```

### 5. 선택한 모델의 영상 생성

다음 예시는 방금 만든 final을 녹화한다. best를 선택했다면 --model best로 바꾼다. 영상에는 OpenGL을 사용할 수 있는 환경이 필요하다.

```bash
python -m pick_place.record_video --run "$run" --model final --seeds 0-9 --output "outputs/$run/test_final/simulation.mp4"  # 최종 정책의 시드 0~9 동작을 MP4로 녹화
```

참가자: 김민욱, 정지인, 황진섭

MuJoCo + SAC(stable-baselines3)

- `Simulation/01_RobotLab_SAC_Original/` — MuJoCo 환경과 SAC 학습 (아래 내용)
- `yolo/` — 실물 탑 카메라 큐브 인식: 7주차 YOLO 검출기(`week07_vision_control`) + 보정·색상 분할로 base_link xy·yaw, ROS 2 패키지 `cube_vision` (`yolo/README.md`)

## 디렉터리

```
01_RobotLab_SAC_Original/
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
│   ├── benchmark.py         # 복합 조건 평가 → 회차별 CSV
│   ├── record_video.py      # 제출용 10회 영상
│   └── view.py              # 실시간 뷰어 (WSLg)
├── tests/                   # pytest: 판정 단위 테스트, 환경 계약 테스트
└── outputs/                 # 학습·평가 결과 (git 제외)
```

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
- 25 mm 큐브를 잡으면 그리퍼각 ≈ 0.1 rad (닫기 목표 −0.10 rad)였다. 현재 파지 추정은 서보 부하와 연속 확인 횟수를 사용한다.

## 원본 개발 당시의 기록

- 테스트 13개 통과, 단일 코어 약 200 step/s, 동일 seed 완전 재현.
- 규칙 기반 정책: Seed 0~9 중 1회 성공 (seed 9, 5.1 s). 남은 실패 유형:
  파지 실패(하강 중 큐브 밀림·jaw 정렬), 놓을 때 큐브가 밀려 모서리가 목표 밖으로 나감.
  → 규칙 기반 정책으로 파지가 안정되어야 RL 학습 결과를 해석할 수 있으므로 다음 작업 1순위.

## 시뮬레이션 영상 확인

배포 모델의 시드 0~9 영상 경로(저장소 루트 기준) `Doc/01_RobotLab_SAC_Original/simulation.mp4`

**이번에 학습한 모델의 영상**은 5단계에서 생성된다. 학습할 때 사용한 WSL 터미널에서 아래 명령으로 결과 폴더를 열고 `simulation.mp4`를 더블클릭한다.

```bash
explorer.exe "$(wslpath -w "$PWD/outputs/$run/test_final")"  # Windows 탐색기에서 이번 영상 폴더 열기
```

WSLg에서 녹화를 시작하면 `RobotLab recording` 창에 저장 중인 프레임이 표시된다. 창에서 `q` 또는 `Esc`를 누르면 창만 닫히고 녹화는 계속된다. 창 없이 녹화하려면 녹화 명령 끝에 `--no-preview`를 추가한다.

기본 녹화 화면은 04번과 같은 왼쪽 탑뷰·오른쪽 사선뷰다. 기존 단일 화면은 녹화 명령에 `--camera demo_view`를 추가해 선택한다.

평가 중 탑뷰와 사선뷰를 보려면 위의 `python -m pick_place.evaluate` 평가 명령에 `--preview`를 추가한다. 영상 파일은 녹화 명령으로 저장한다.


## 추가 실험 · 카메라 오차·큐브 질량·접촉 마찰 복합 시험

카메라가 큐브 위치를 조금 잘못 보고, 큐브 무게가 달라지고, 접촉면이 평소보다 미끄러운 상황을 한 회차에 함께 적용한다. 매 시드에서 질량과 관성은 기준의 70–130%, 미끄럼 마찰계수는 65–90%로 뽑는다. 카메라 XY에는 회차 동안 일정한 축별 편향(±3 mm)과 관측마다 바뀌는 잡음(표준편차 1 mm)을, yaw에는 각도 잡음(표준편차 3°)을 준다. 위치·각도 오차는 검출 좌표 수준에서 모사한다. SAC는 기존 카메라의 지연·가림·검출 잡음 위에 이 오차를 추가한다. 성공 여부는 MuJoCo의 실제 큐브와 그리퍼 상태로 판정한다. 집기·들기·운반 후 그리퍼를 해제하고 큐브 밑면 전체가 목표 안에 2초 연속 머물러야 한다.

### 기본 벤치마크 · 320회

**배포 정책 실측 결과는 0/320회 성공(0.0%)이다.** 네 모델 모두 시드 1700000–1700319를 사용한다. 관측 방식과 성공 판정은 각 모델의 구현을 따른다.

배포 정책만 평가하려면 1단계에서 소스 복사와 패키지 설치를 마친 뒤 이 절로 건너뛴다. 아래 명령은 해당 WSL 작업 폴더에서 실행한다. 재학습 없이 위 결과를 재현하려면 탐색기에서 `Model/01_RobotLab_SAC_Original/policies/policy_final.zip` **파일**을 선택하고 Ctrl+Shift+C로 경로를 복사한다.

```bash
source .venv/bin/activate
IFS= read -r -p '배포 정책 파일의 Windows 경로: ' policy_win
policy=$(wslpath -u "${policy_win//\"/}")
python -m pick_place.benchmark --policy "$policy" --start-seed 1700000 --trials 320  # 배포 정책으로 전체 320개 시드 평가
```

위에서 학습한 모델을 시험하려면 `"$policy"`를 `"outputs/$run/policy_final.zip"`로 바꾼다. 터미널에는 시드별 종료 사유와 누적 성공 횟수/완료 횟수가 표시된다. 배포 정책의 마지막 줄은 `복합 시험 최종 성공 0/320 (0.0%)`다. 실행마다 질량·마찰 배율과 회차별 결과를 새 `outputs/combined/run_*/trials.csv`에 저장한다.

### 빠른 검사 · 10회

같은 작업 폴더에서 위와 같이 `policy`를 설정하고 실행한다. 전체 시험의 처음 10개 시드(1700000–1700009)만 검사한다. 배포 정책의 이 구간 결과는 **0/10 (0.0%)**다.

```bash
python -m pick_place.benchmark --policy "$policy" --start-seed 1700000 --trials 10  # 처음 10개 시드로 빠르게 동작 확인
```
