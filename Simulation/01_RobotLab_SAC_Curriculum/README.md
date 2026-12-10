# 01 · RobotLab SAC Curriculum · 커리큘럼과 특권정보 전문가 증류

실물에서 배포 정책부터 실행할 때는 [실습용 모델](../../Model/01_RobotLab_SAC_Curriculum/README.md)을 사용한다. 아래 절차는 학습과 평가를 다시 수행할 때 사용한다.

01 SAC Original의 환경을 바탕으로, 교과목 기준인 **"RL 에이전트가 로봇의 행동을 직접 출력하는 정책"**에 맞게 다시 설계한 모델이다.

- **정책 출력(5차원, 20 Hz):** grasp point xyz 이동, 손목 yaw 이동, 그리퍼 개폐. IK가 EE 목표를 추종한다.
- **규칙 기반 제어 없음:** 01에 있던 손목 자동 정렬과 규칙 기반 시연 prefill을 없앴다. 학습에도 실행에도 규칙 기반 제어기를 쓰지 않는다. `scripted.py`는 환경과 실물 파이프라인을 점검하는 도구로만 남겼다.
- **학습 3단계:**
  1. 특권 관측을 쓰는 RL 선생을 커리큘럼으로 학습한다.
  2. DAgger로 선생을 학생에게 증류한다. 학생 관측은 최근 4스텝을 쌓는다.
  3. 실물 관측만 쓰는 학생 actor를 **비대칭 SAC**로 더 학습한다. critic만 특권 관측을 보고, 선생 critic을 이식해 시작한다.

학습된 정책, 평가 기록, 영상은 [Doc/01_RobotLab_SAC_Curriculum](../../Doc/01_RobotLab_SAC_Curriculum/README.md)에 있다. 실물 시연용 학생은 `asym_s13_v1` policy_best다 (시드 0~99 74/100). 이 폴더를 만들 때 확인한 범위는 이 문서 끝의 [구현 확인 기록](#구현-확인-기록)에 적었다.

## 01과 무엇이 다른가

| 항목 | 01 SAC Original | 05 SAC Curriculum | 바꾼 이유 |
|---|---|---|---|
| 행동 | 4차원 (xyz, 그리퍼) | **5차원 (xyz, 손목 yaw, 그리퍼)** | 01은 제어기가 손목을 큐브 yaw에 자동 정렬했다. 이제 정책이 결정한다. |
| 작업 공간 z 하한 | 0.000 m | **0.012 m** | 01은 작업판을 최대 550/600 스텝 누르는 동작을 학습했다. 35° 접근 자세에서 fixed jaw 끝이 grasp point보다 최대 15.5 mm 아래에 있어, 놓인 큐브 중심(약 0.0077)보다 4.3 mm 위로 잡았다. |
| 보상 | 도달 단계 값을 매 스텝 지급 | **potential 차분 shaping + 성공 보너스 + 시간 비용** | 01에서는 큐브를 들고 버티는 가치(약 75)와 내려놓는 가치(약 98)의 차이가 작았다. 실제로 10회 중 7회가 LIFTED에서 멈췄다. |
| 탐색 | 규칙 기반 시연 100회 prefill | **역방향 커리큘럼** (release → place → carry → close → descend → grasp → full) | 규칙 기반 제어에 의존하지 않고 끝 단계부터 연습한다. |
| 관측 | 26차원 | 학생 **29차원** (jaw-큐브 상대 yaw 추가), 최근 4스텝을 쌓아 116차원. 선생은 29차원에 특권 정보 16차원을 더해 **45차원** | 특권정보 전문가 증류. 이력은 서보 부하 기반 파지 추정의 지연을 보완 |
| 실물 이전 | 카메라 지연·가림·잡음 | + 큐브 질량·마찰, 서보 게인, 관절 영점·잡음, 행동 지연 무작위화 | sim-to-real |

### 보상 (`pick_place/reward.py`)

shaping은 `10 × (Φ(s′) − Φ(s))`로만 준다(Ng et al., 1999의 potential 차분). 같은 상태에 머물면 shaping이 0이고 시간 비용만 남으므로 버티기가 이득이 아니다. Φ는 과제 순서를 따라 단조 증가한다.

처음에는 할인 형태 `γΦ(s′) − Φ(s)`를 썼으나 다음 문제 때문에 바꿨다.
- 할인 형태에서는 쥐고 있는 동안 매 스텝 약 −0.13을 받는다. 무한 수평선으로 합하면 쥐고 버티는 가치와 바로 떨어뜨리는 가치가 같아진다.
- 떨어뜨린 뒤에는 어떤 행동을 해도 결과가 같아 SAC 엔트로피 보너스를 안전하게 받을 수 있다.

차분 형태에서는 떨어뜨리면 즉시 약 −8을 받는다(`tests/test_redesign.py`의 `test_dropping_the_cube_costs_more_than_holding`).

| 단계 | Φ |
|---|---|
| 접근(cm·mm 두 거리 항) + jaw 정렬 | 최대 0.45 |
| 쥠, 목표 거리, 들어 올림 | 0.5–1.1 |
| 운반 후 내리기 | 최대 1.3 |
| 목표 안 작업면 위에서 jaw를 여는 중 | 1.4 |
| 해제·정지, 유지 시간 비례 | 1.6–1.8 |

나머지 항: 성공 +50, 실패 −10, 시간 −0.02/스텝, 작업판 접촉 −0.03, IK 거부 −0.05, 행동 변화량² −0.01, 누름 벌점(큐브·로봇이 작업면을 누르는 힘이 2 N을 넘으면 10 N당 −0.02, 스텝당 최대 −0.10).

`teacher_s13`(200만 스텝)은 grasp 단계에서 180만 스텝 동안 성공률 0.05%였다. 학습된 정책은 큐브에서 멀어져 작업 공간 천장에 머물렀다. 잡으려다 실패하면(약 −16~−23) 도망치는 것(약 −10)보다 손해였기 때문이다. 그래서 다음을 바꿨다.
- 작업판 접촉을 −0.2에서 −0.03으로 낮췄다. 규칙 기반 정책도 성공한 회차에서 6–14스텝 닿는다.
- 접근 potential에 `1 − tanh(50d)` 항을 더했다. 기존 `tanh(10d)`는 2 cm 안쪽에서 거의 평평했다.
- jaw 정렬 항은 닫힘축이 수평에 가까울수록 가중한다. `cos(4Δ)`는 90° 대칭이라, fixed jaw가 작업면에 먼저 닿는 해에도 같은 값을 줬다.

### 커리큘럼 (`pick_place/curriculum.py`)

| 단계 | 시작 상태 | 시간 제한 | 성공에 필요한 유지 시간 |
|---|---|---|---|
| release | 큐브를 쥔 채 작업면 바로 위 (밑면 3–6 mm). 쥔 뒤 큐브 밑면 전체가 목표 안 | 5 s | 0 s (완전 해제·정지 순간) |
| place | 큐브를 쥔 채 목표 위 (±12 mm, 밑면 6–25 mm) | 6 s | 1 s |
| carry | 큐브를 쥔 채 집기 영역에서 들어 올림 (밑면 8–35 mm) | 15 s | 2 s |
| close | 그리퍼를 연 채 jaw가 이미 큐브 양옆 (grasp point가 큐브 중심 위 4.5–8 mm, xy ±3 mm, jaw 정렬 오차 ±0.08 rad) | 16 s | 2 s |
| descend | 그리퍼를 연 채 큐브 위 10–20 mm (xy ±5 mm, jaw 정렬 오차 ±0.2 rad) | 18 s | 2 s |
| grasp | 그리퍼를 연 채 큐브 위 2–4.5 cm (xy ±8 mm, jaw 정렬 오차 ±0.35 rad) | 20 s | 2 s |
| full | 공식 시작 조건 | 30 s | 2 s (공식) |

- 쥔 상태는 grasp point를 큐브 중심보다 4.5–7.5 mm 위에 두고 잡는다. 정책이 실제로 집는 높이(z 하한 이상)와 맞춘 것이다. 로봇이 작업면에 0.5 mm 넘게 박힌 시작 상태는 버린다.
- 쥔 상태는 무중력에서 그리퍼를 닫아 만든다. 그런 다음 중력을 되돌리고 두 jaw 접촉과 서보 부하 기반 파지 추정이 모두 성립하는지 확인한다. 최대 16번 시도하고, 모두 실패하면 full로 대체한다. 실측 생성률은 release 27/30, place·carry 30/30이다.
- close·descend는 carry(쥔 상태)와 grasp(1.5–4 cm 위) 사이 간극을 메운다. close 시작 상태에서 닫고 들어 올리기만 해도 30/30이 파지한다.
- release 단계는 place보다 한 단계 더 끝에 가까운 출발점이다. 내리기를 빼고 열기만 남겼다. 현재 release 시작 상태에서는 열고 물러나기만 해도 27/27이 성공한다.
- release 시작 상태는 처음에 목표 중심 ±10 mm로 뽑았다. 그런데 그리퍼를 닫는 동안 큐브가 약 11 mm 밀려, 시작 상태 37개 중 18개는 이미 큐브가 목표 밖에 있었다. 지금은 큐브 yaw에 맞춘 허용 범위 안에서 뽑고, 쥔 뒤의 밑면이 목표 안에 있는지 다시 확인한다.
- 앞 단계의 유지 시간을 줄인 이유: 판정은 그리퍼가 완전히 열려야(0.6 rad) '해제'로 본다. 그리퍼 행동은 닫기 명령(>0)이라, 스텝마다 독립인 탐색 잡음으로는 10스텝 이상 열어 두는 경우가 약 1/1000에 그친다.
  - 무작위 행동 60회로 측정했다. 유지 시간 0.5 s에서는 0회 성공했고(완전 해제 순간에 도달한 경우는 3–11회), 0 s에서는 4–16회 성공했다. 따라서 0 s로 두면 학습 초기부터 +50을 경험한다. 열기를 배운 뒤에는 다시 닫으면 shaping −2, 열어 두면 스텝당 +0.05이므로 유지 행동도 이어서 학습할 수 있다.
  - 검증·평가(full)는 항상 공식 2 s다.
- 현재 단계의 최근 100회 성공률이 60%를 넘으면 다음 단계를 연다. 현재 단계는 60%, 나머지 40%는 이전 단계에 균등 배분해 이미 배운 것을 잊지 않게 한다.
- **검증과 평가는 항상 full(공식 시작 조건)에서, 무작위화 없이** 한다.

### 특권정보 전문가 증류 (`pick_place/distill.py`)

- 선생은 RL 정책이다. 실제 큐브 위치·yaw·속도, 두 jaw 접촉, 작업면 접촉, 판정 래치, 밑면 높이를 추가로 관측한다.
- DAgger 방식으로 학생과 선생을 섞어 실행한다. 선생 비율은 1.0에서 0까지 줄인다. 방문한 상태마다 선생의 행동을 학생 관측에 대한 정답으로 모은다.
- 학생 actor 학습: 결정적 행동의 MSE에, 탐색 표준편차를 0.2로 맞추는 항을 더한다.
- 학생 관측 이력: `distill.student_history`(기본 4)만큼 최근 관측을 오래된 것부터 이어 붙인다. 정책 파일에 길이가 저장되어 평가 도구와 실물 노드가 그대로 따른다.
- 대칭 SAC 미세조정(`--role student`)은 actor와 critic이 모두 학생 관측을 본다. 새 물리에서 critic이 발산했다 (`student_s13_v4`, final 19/100).

### 비대칭 SAC (`pick_place/asymmetric.py`)

critic은 학습할 때만 쓰므로 특권 관측을 줘도 실물 실행에 영향이 없다. 알고리즘은 SB3 `SAC` 그대로이고 policy 클래스만 다르다.

- 관측은 `[학생 관측 4프레임 116 | 특권 정보 16]`이다. actor는 앞 116차원만, critic은 전부 본다.
- critic은 선생 critic을 이식해 시작한다. 학생 최신 프레임 + 특권 정보가 선생 관측 45차원과 같으므로 그 가중치를 복사하고, 이전 3프레임 가중치는 0으로 둔다.
- actor는 증류 정책에서 시작한다. BC anchor는 같은 순간 선생 actor가 낸 행동을 정답으로 쓴다 (`training.asymmetric.bc_target: teacher`, 가중치 0.4).
- 처음 5만 스텝은 actor를 고정하고 critic만 학습한다.
- 저장: 학습 모델은 `asym_best.zip`·`asym_final.zip`, actor만 떼어 낸 학생 정책은 `policy_best.zip`·`policy_final.zip`이다. 평가·영상·실물 노드에는 `policy_*.zip`을 쓴다.

## WSL에서 학습하기

Windows PowerShell에서 설치된 배포판 이름을 확인한다. 두 번째 줄의 `<Ubuntu 배포판 이름>`을 목록에 나온 이름으로 바꿔 실행한다. 이미 Ubuntu 터미널이면 1단계부터 시작한다.

```powershell
wsl --list --verbose
wsl -d "<Ubuntu 배포판 이름>"
```

이후 명령은 같은 **Ubuntu Bash** 창에서 순서대로 실행한다.

### 1. 소스를 WSL 홈에 복사하고 Python 환경 준비

Windows 탐색기에서 `RobotLab\Simulation`을 열고 **`01_RobotLab_SAC_Curriculum` 폴더를 선택한 상태에서 Ctrl+Shift+C**를 누른다. Ubuntu 터미널에서 아래 한 줄을 실행하고, 입력 안내가 뜨면 복사한 경로를 **Ctrl+Shift+V**로 붙여넣는다.

```bash
IFS= read -r -p '모델 폴더의 Windows 경로: ' model_win
cd -- "$(wslpath -u "${model_win//\"/}")"
pwd
```

출력 경로의 끝이 `/Simulation/01_RobotLab_SAC_Curriculum`인지 확인한 뒤, WSL 홈에 학습용 사본을 만든다.

```bash
work=$(mktemp -d "$HOME/robotlab-05-XXXXXXXX")
cp -r config.yaml requirements.txt pytest.ini models pick_place tests "$work/"
cd "$work"
```

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
uv python install 3.11
uv venv --python 3.11 --seed .venv
source .venv/bin/activate
python -m pip install torch==2.9.1 --index-url https://download.pytorch.org/whl/cpu  # CPU용 PyTorch 설치
python -m pip install -r requirements.txt  # 학습과 시뮬레이션에 필요한 패키지 설치
python -m pytest -q  # 환경·보상·커리큘럼 계약 테스트 (약 20초)
```

### 2. 1단계: 선생 학습 (특권 관측 + 커리큘럼)

```bash
time python -m pick_place.train --role teacher --run-name teacher_s13  # 기본 200만 스텝, 환경 8개
tail outputs/teacher_s13/curriculum.csv          # 단계가 열린 시점과 단계별 성공률
tail outputs/teacher_s13/evaluations/history.csv # 5만 스텝마다 full 조건 검증 20회
```

선생 성공률이 충분히 오르지 않으면 증류해도 학생이 좋아지지 않는다. full 검증 성공률이 목표(예: 80%)에 못 미치면 `--steps`를 늘리거나 `reward.py`의 계수를 조정한다.

### 3. 2단계: DAgger 증류

```bash
time python -m pick_place.distill --teacher outputs/teacher_s13/policy_best.zip --run-name distill_s13
cat outputs/distill_s13/history.csv   # 회차별 선생 비율, 표본 수, 학생 검증 성공률
```

### 4. 3단계: 비대칭 SAC (actor는 실물 관측만)

```bash
time python -m pick_place.train --role asymmetric --init-policy outputs/distill_s13/policy_best.zip \
    --teacher outputs/teacher_s13/policy_final.zip --run-name asym_s13 --device cuda   # 기본 100만 스텝
```

대칭 SAC 미세조정(`--role student`, critic도 학생 관측)도 남아 있지만 비교용이다.

### 5. 평가, 벤치마크, 영상

실물 배포 대상은 **학생** 정책이다. 선생 정책도 같은 명령으로 평가할 수 있지만 특권 관측을 쓰므로 실물에는 올릴 수 없다.

```bash
python -m pick_place.evaluate --policy outputs/asym_s13/policy_best.zip --seeds 0-99 --output-dir outputs/asym_s13/eval100_best
python -m pick_place.benchmark --policy outputs/asym_s13/policy_best.zip --start-seed 1700000 --trials 320  # 다른 모델과 같은 복합 시험
MUJOCO_GL=egl python -m pick_place.record_video --policy outputs/asym_s13/policy_best.zip --seeds 0-9 --no-preview --output outputs/asym_s13/video/simulation.mp4
```

### 6. 실물 실행 (ROS 2 노드, 20 Hz)

**Jetson(Ubuntu 22.04)에서 설치부터 관절 매핑, 실제 구동까지의 순서는 [실물 실습 안내](실물_실습안내.md)를 따른다.** 로봇 PC에서는 1절의 Python 3.11 venv 대신 시스템 Python 3.10에 `--system-site-packages`로 venv를 만들고 `requirements-robot.txt`(CPU torch 2.9.1) 또는 `requirements-robot-torch24.txt`(Jetson의 NVIDIA torch 2.4 재사용)를 설치한다(ROS `rclpy`가 Python 3.10용이다). `Doc/01_RobotLab_SAC_Curriculum/policies/`의 학생 가중치를 변환 없이 그대로 쓴다. 관절 이름·부호·영점과 그리퍼 부하 배율은 구독만 하는 점검 노드 `python -m pick_place.joint_check`로 맞춘다.

학생 정책을 실물 팔과 탑캠으로 돌리는 노드다. 핵심 로직(`pick_place/runtime.py`)은 시뮬레이션과 같은 컨트롤러(IK), 큐브 트래커, 관측 생성 코드를 쓴다. `tests/test_runtime.py`가 시뮬레이션 환경과 매 스텝 관측(1e-5)과 관절 목표(1e-9)가 같은지 확인한다. ROS 연결은 `pick_place/ros_node.py`가 맡는다.

| 방향 | 토픽 | 형식 |
|---|---|---|
| 입력 | `/joint_states` | `sensor_msgs/JointState`: 관절각(rad), `effort` = 서보 부하 (그리퍼 파지 추정에 사용) |
| 입력 | `/vision/cube/pose` | `geometry_msgs/PoseStamped` (`yolo/cube_vision` 출력, week7 YOLO + 보정): base_link xy, z축 yaw, `header.stamp` = 촬영 시각 |
| 입력 | `/policy_runner/enable` | `std_msgs/Bool`: true = 회차 시작, false = 정지 |
| 출력 | `/joint_targets` | `sensor_msgs/JointState`(name + position). `-p target_message:=float64_array`이면 `Float64MultiArray` |
| 출력 | `/policy_runner/status`, `/policy_runner/action` | 상태 문자열, 정책 행동 5개 |

```bash
source /opt/ros/humble/setup.bash
# 1) 무구동 확인 (기본 dry_run:=true): 목표를 /policy_runner/joint_targets_preview로만 보낸다
.venv/bin/python -m pick_place.ros_node --ros-args -p policy:=outputs/<student_run>/policy_best.zip
ros2 topic pub --once /policy_runner/enable std_msgs/msg/Bool "{data: true}"
ros2 topic echo /policy_runner/joint_targets_preview
# 2) 실제 구동
.venv/bin/python -m pick_place.ros_node --ros-args -p policy:=outputs/<student_run>/policy_best.zip -p dry_run:=false
```

실물에 맞춰야 하는 파라미터:

| 파라미터 | 기본값 | 의미 |
|---|---|---|
| `joint_names` | MuJoCo 이름 6개 | 실물 `JointState`의 관절 이름을 MuJoCo 관절 순서대로 |
| `joint_signs`, `joint_offsets` | 1, 0 | `q_sim = sign × q_real + offset`. 실물 영점·방향이 모델과 다를 때 |
| `gripper_load_source`, `gripper_load_scale` | effort, 1.0 | 그리퍼 `effort`를 N·m로 바꾸는 배율. 시뮬레이션은 큐브를 쥐면 0.7–3.35 N·m, 판정 기준은 1.0 N·m |
| `camera_stamp` | header | 카메라와 이 PC의 시계가 맞지 않으면 `receipt`(도착 시각 − `assumed_latency_s`) |
| `max_joint_age_s`, `camera_timeout_s` | 0.15, 5.0 | 관절 메시지가 이보다 오래되거나, 파지하지 않은 채 검출이 이 시간 동안 없으면 정지 |

안전 동작:
- 시작 조건은 관절·카메라 메시지가 신선하고, 그리퍼가 열려 있고, 큐브 검출이 있는 것이다.
- 센서가 끊기거나, 예외가 나거나, 운영자가 끄거나, Ctrl+C·SIGTERM이 오면 그 자리 관절값을 목표로 한 번 보내고 멈춘다.
- 판정이 없으므로 카메라로 본 큐브 밑면이 목표 안에 있고, 그리퍼가 완전히 열려 있고, 파지가 아닌 상태가 2 s 이어지면 성공으로 보고 마지막 목표를 유지한다. 30 s가 지나면 시간 초과다.
- 수업 `/joint_targets`는 발행이 끊겨도 마지막 목표를 유지한다. **이 노드의 정지는 물리 비상정지가 아니다.**

**하드웨어 없이 시험하기**: `pick_place/ros_sim_bridge.py`가 MuJoCo로 실물 팔과 탑캠 역할을 하며 같은 토픽을 쓴다. 두 루프는 실물처럼 동기화하지 않는다.

```bash
export ROS_DOMAIN_ID=77   # 실물 장비와 섞이지 않게
.venv/bin/python -m pick_place.ros_sim_bridge --ros-args -p seed:=0 &
.venv/bin/python -m pick_place.ros_node --ros-args -p policy:=<student>.zip -p dry_run:=false &
ros2 topic pub --once /policy_runner/enable std_msgs/msg/Bool "{data: true}"
ros2 topic echo --once /sim/result
```

**YOLO까지 묶은 통합 시험** (`pick_place/yolo_integration.py`): 위 브리지가 `/vision/cube/pose` 대신 탑 카메라 영상을 그려 `/top_cam`으로 보내고(`-p cube_source:=image`), 실물과 같은 `yolo/cube_vision` 노드(week7 YOLO + homography + HSV yaw)가 그 영상에서 `/vision/cube/pose`를 만든다. 정책 노드·토픽·판정은 위와 같다.

```text
ros_sim_bridge ── /top_cam ──▶ cube_pose_detector (~/week7/.venv, GPU) ── /vision/cube/pose ──▶ ros_node (05 학생 SAC)
      ▲   /joint_states, /sim/cube_truth, /sim/result                                              │
      └──────────────────────────────────────── /joint_targets ◀────────────────────────────────────┘
```

```bash
source ~/ros2_base/install/setup.bash
# 한 번: yolo/ 에서 week07_vision_control, cube_vision 빌드 (yolo/README.md 5절, week7 venv로)
.venv/bin/python -m pick_place.yolo_integration --seeds 0-9                      # YOLO 경로
.venv/bin/python -m pick_place.yolo_integration --seeds 0-9 --cube-source pose   # 같은 시험, YOLO 없이 (비교 기준)
```

- 실행기는 `ROS_DOMAIN_ID=77`에서 세 프로세스를 띄운다. 검출 노드는 `--vision-python`(기본 `~/week7/.venv/bin/python3`, ultralytics + CUDA torch), 나머지는 이 venv를 쓴다. 시드마다 브리지를 새로 띄우고, 그 시드 큐브의 YOLO pose가 들어오면 `/policy_runner/enable`을 보낸다.
- 보정은 시뮬레이션 카메라용으로 새로 만든다(`pick_place/sim_camera.py`). 실물 `cube_calibrate.py`처럼 큐브를 yaw 0으로 보정점에 놓고, 큐브 8꼭짓점을 카메라 모델로 투영한 Box 중심을 대응점으로 쓴다. 실물 보정 파일은 건드리지 않는다.
- YOLO는 실물 사진으로만 학습했다. 노란 시뮬레이션 그리퍼가 큐브 옆에 오면 큐브를 놓치므로, 영상은 기본으로 로봇을 흰색, 큐브를 실물 초록으로 그린다(`--appearance lab`, 색만 바꾸고 물리는 같다). `--confidence`로 이 시험에서만 YOLO 임계값을 바꿀 수 있다.
- 결과(`outputs/yolo_integration/<시각>_<cube_source>/`): `results.json`·`results.csv`(시드별 판정, YOLO 검출률, 놓인 큐브의 xy·yaw 오차(`/sim/cube_truth`와 촬영 시각으로 맞춤), 촬영→pose 도착 지연), `debug/`(시작·종료 시점 YOLO 표시 영상), `logs/`(노드별 로그).

Jetson에서 `asym_s13_v1` policy_best로 시드 0–9를 돌린 결과(2026-12-09, 회차당 1회라 표본이 작다):

| 경로 | 성공 | 비고 |
|---|---:|---|
| 오프라인 평가 (`evaluate`, 동기 실행) | 7/10 | Doc 기록 |
| ROS, 시뮬레이션 검출기 (`--cube-source pose`) | 3/10 | 나머지 7회 시간 초과. 비동기 ROS 경로 자체에서 성능이 떨어진다 |
| ROS, YOLO (`--appearance lab`) | 5/10 | 시간 초과 3, 시작 검출 없음 2 (시드 3, 4) |

- YOLO 경로: 큐브를 검출하면 위치 오차 중앙값 1.7 mm(p95 3.8 mm), yaw 오차 중앙값 0.4°(p95 7°), 촬영→pose 도착 지연 중앙값 61 ms다. 실패는 모두 그리퍼가 큐브에 다가갈 때 YOLO가 큐브를 놓친 경우(5 s 검출 없음으로 정책 노드 정지)이거나 처음부터 못 찾은 경우다. 실물 사진으로 학습한 모델을 렌더링 영상에 쓴 결과라 실물 검출률을 대신하지 않는다.
- 같은 정책이 동기 평가 7/10, ROS 경로 3/10이므로, 실물에서도 두 루프의 시간 어긋남이 성능을 떨어뜨릴 수 있다. 원인은 아직 확인하지 않았다.

실물 장비에서는 아직 시험하지 않았다.

### 비교 실험 옵션

| 옵션 | 효과 |
|---|---|
| `--reward shaped` | 01의 보상으로 학습 |
| `--no-curriculum` | 공식 시작 조건으로만 학습 |
| `--no-randomize` | 도메인 무작위화 끄기 |
| `--critic-warmup-steps N` | 학생·비대칭 SAC의 critic 예열 길이 |
| `--role student` | 대칭 SAC 미세조정 (critic도 학생 관측) |
| `training.asymmetric.bc_target: distilled` | 비대칭 SAC의 BC 정답을 선생 대신 증류 정책 사본으로 |

## 구현 확인 기록

이 폴더를 만들 때 확인한 범위다.

- 계약 테스트 43개가 통과한다(`tests/`). 확인하는 성질:
  - 손목과 그리퍼는 정책이 요청할 때만 움직인다.
  - 기본 reset은 01과 같은 공식 배치다.
  - 커리큘럼의 쥔 상태가 유효하다.
  - Φ가 과제 순서대로 증가한다.
  - 큐브를 들고 버티면 스텝 보상이 음수다.
  - 내려놓기의 총 보상이 버티기보다 크다.
  - 무작위화는 매 reset마다 기준값에서 다시 뽑는다.
- 규칙 기반 점검 정책이 시드 0–9에서 6/10을 성공한다. 환경과 판정이 과제를 풀 수 있는 상태라는 뜻이다.
- 학습, 증류, 학생 미세조정, 평가, 벤치마크를 짧게 실행해 각 단계가 끝까지 도는 것을 확인했다.
- 확인 실행 중 도메인 무작위화 버그를 찾아 고쳤다.
  - 원인: `mujoco.mj_setConst`가 `qpos`를 모델 기본 자세로 덮어썼다. 그래서 무작위화를 켠 학습 회차(선생 학습·DAgger·학생 미세조정의 기본값)는 모두 같은 자리에서 시작했다. 팔은 기본 자세, 큐브는 (0.30, 0)이었다.
  - 검증은 무작위화 없이 하므로 이 버그가 드러나지 않았다.
  - 지금은 상태를 저장했다가 되돌린다. 또 무작위화를 시작 상태 생성 전에 별도 난수열로 적용해, 쥔 상태를 그 회차의 질량·마찰·게인에서 검증한다.
  - 회귀 시험은 `test_randomization_keeps_the_start_state`다.
  - 이 수정 이전의 확인 실행 결과는 근거로 쓰지 않았다.
- 버그를 고친 뒤 선생 학습 확인 실행(`outputs/check_teacher_300k_v6`, 기본 설정, 환경 8개)을 약 4.7만 스텝에서 멈췄다. 5만 스텝 full 검증 전이라 저장된 가중치는 없다.

  | release 회차 (시간순) | 성공률 | 평균 회차 보상 |
  |---|---:|---:|
  | 1–49 (대부분 무작위 행동 구간) | 10% | −13.8 |
  | 50–98 | 18% | −8.3 |
  | 99–147 | 14% | −10.6 |
  | 148–196 | 63% | 26.3 |
  | 197–245 | 53% | 18.7 |
  | 246–292 | 72% | 33.7 |

  - 35,240 스텝에서 release 최근 100회 성공률이 60%에 도달해 place 단계가 열렸다(`curriculum.csv`). 이후 place는 58회 중 9회 성공했다.
  - 이 확인은 커리큘럼 앞 단계에서 선생 SAC가 보상 신호로 학습한다는 것까지다. full(공식 시작 조건) 성공률은 아직 확인하지 않았다. 전체 학습(200만 스텝)이 필요하다.
