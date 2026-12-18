# Jetson에서 큐브 한 번 옮기기 · 01

처음이면 0~3절을 마친다. **같은 설치에서 다시 실행할 때는 4절부터** 시작한다. 6-2절만 준비 자세 이동용이며, 7절은 무구동 검사, 8절은 실물 실행이다. 카메라를 옮기거나 모델을 바꿨으면 3절부터 확인한다. 기본 YOLO와 정책 ZIP은 저장소에 있다. 배포 가중치로 시작할 수 있다.

| 터미널 | 역할 | 시작 위치 |
|---|---|---|
| A | 카메라와 큐브 좌표 발행 | 4절 |
| B | 팔 드라이버와 그리퍼 부하 발행 | 5절 |
| C | 입력 확인, 준비 자세, 시작·정지 | 6~8절 |
| D | 정책 하나만 실행 | 7~8절 |

명령은 **Jetson Bash** 기준이다. 각 블록 첫머리의 `source`가 ROS, Python, 필요한 패키지와 작업 위치를 다시 설정한다. 새 창에도 블록 전체를 붙여 넣는다. 오류가 나면 다음 단계로 넘어가지 않는다. 실제 구동 전에 장비 비상정지 수단과 주변 공간을 확인한다. **모터 과부하가 남아 있으면 구동을 재개하지 않는다.**

## 0. 장비 확인

Jetson에서 계정과 IP를 확인한다. 로컬 터미널만 쓰면 SSH와 PC 쪽 ROS 설치가 필요 없다.

```bash
whoami
hostname
hostname -I
```

PC에서 접속할 때만 WSL Bash에서 다음 블록을 탭마다 실행한다. SSH로 들어간 뒤 모든 명령은 Jetson에서 실행한다. 화면을 쓰는 3절은 Jetson 데스크톱에서 진행한다.

```bash
read -r -p 'Jetson 계정@IP ' jetson
ssh -o ConnectTimeout=5 "$jetson"
```

## 1. Jetson에 저장소 준비

처음 한 번만 Jetson에서 아래 명령을 실행한다. 기존 `~/RobotLab`이 있다면 먼저 현장 보정값을 별도로 보관한다. 다른 저장소가 같은 경로에 있으면 덮어쓰지 않는다. 이미 이 포크를 설치했다면 `git -C ~/RobotLab status -sb`와 `git -C ~/RobotLab remote -v`로 브랜치와 원격 주소를 확인한다.

```bash
git clone --depth 1 --branch main https://github.com/crusthack/RobotLab.git ~/RobotLab
```

### 새 터미널의 환경

Jetson에 남겨 둘 외부 작업 공간은 **기본 ROS 2 설치**다. `~/ros2_base/install/setup.bash`를 먼저 찾고 없으면 `~/ros_base/install/setup.bash`를 찾는다. 실제로 사용하는 설치 폴더는 유지한다. 이전 작업 공간이나 가상환경을 불러오는 줄이 `~/.bashrc`에 있으면 해당 줄만 정리하고 새 Bash를 연다. 이전 폴더를 정리하기 전 새 환경에서 아래 검사와 7절까지 통과하는지 확인한다.

```bash
source ~/RobotLab/field_setup.bash base &&
printf 'ROS=%s\n도메인=%s\n' "$ROS_SETUP" "$ROS_DOMAIN_ID" &&
command -v ros2 && command -v colcon &&
python3 -c 'import rclpy, cv_bridge, cv2, torch; print(torch.__version__, torch.cuda.is_available())'
```

[환경 설정 파일](field_setup.bash)은 장비를 구동하지 않는다. 공통값은 `ROS_DOMAIN_ID=13`, `ROS_LOCALHOST_ONLY=0`, `RMW_IMPLEMENTATION=rmw_fastrtps_cpp`다. 같은 네트워크의 다른 로봇과 겹치면 모든 창에서 `source` 전에 같은 값을 지정한다. 예를 들어 도메인 14를 쓰려면 `export ROBOTLAB_DOMAIN_ID=14`를 쓴다. 기본 ROS 위치가 다르면 각 창에 `export ROS_SETUP=/실제/경로/setup.bash`를 먼저 지정한다.

| `source ~/RobotLab/field_setup.bash` 뒤 인수 | 적용하는 환경과 작업 경로 |
|---|---|
| `base` | 기본 ROS만 적용하고 `~/RobotLab`으로 이동. 설치·빌드용 새 창과 정지 명령에서 사용 |
| `python` | 기본 ROS + `~/RobotLab/.venv/bin/activate`, 저장소 루트 |
| `yolo` / `vision` | 공용 Python으로 `yolo/` 이동. `vision`은 `yolo/install/local_setup.bash`도 적용 |
| `01` | 공용 Python + `driver/install/local_setup.bash`, Student Best 폴더로 이동하고 `$policy` 선택 |
| `check` | 공용 Python + 두 패키지의 `local_setup.bash`, 저장소 루트 |

## 2. 최초 설치와 빌드

### 2-1. 공용 Python 환경

Jetson에 ROS 2와 `colcon`, `cv_bridge`, 카메라용 OpenCV·GStreamer, CUDA 지원 NVIDIA torch 2.4가 있어야 한다. 이전 가상환경에서만 torch가 보이면 새 환경에도 장비에 맞는 NVIDIA 패키지를 준비해야 한다. 기존 가상환경 디렉터리를 복사하지 않는다.

```bash
source ~/RobotLab/field_setup.bash base &&
python3 -m venv --system-site-packages .venv &&
source ~/RobotLab/field_setup.bash python &&
python -c 'import torch; print(torch.__version__); assert torch.cuda.is_available()'
```

torchvision 또는 Ultralytics가 없으면 [Jetson 비전 설치 안내](yolo/docs/jetson.md)에서 설치한다. 이미 있다면 1.2절의 CUDA NMS와 cv_bridge 검사부터 진행한다. **검사 통과 후** 아래 명령으로 정책과 드라이버에 필요한 패키지를 같은 환경에 설치한다.

```bash
source ~/RobotLab/field_setup.bash python &&
python -c 'from importlib.metadata import version; print(*(f"{p}==={version(p)}" for p in ("torch","torchvision")), sep="\n")' > .venv/torch-constraint.txt &&
python -m pip install -c .venv/torch-constraint.txt \
  -r Model/01_RobotLab_SAC_Curriculum/requirements-robot-torch24.txt &&
(python -c 'import vassar_feetech_servo_sdk' || python -m pip install vassar-feetech-servo-sdk) &&
python -c 'import rclpy, cv_bridge, cv2, torch, torchvision, ultralytics, mujoco, stable_baselines3, vassar_feetech_servo_sdk; print(torch.cuda.is_available(), ultralytics.__version__, mujoco.__version__)'
```

### 2-2. 비전 빌드 · 새 창

```bash
source ~/RobotLab/field_setup.bash base &&
cd ~/RobotLab/yolo &&
colcon build --base-paths yolo_vision cube_vision --symlink-install --packages-select yolo_vision cube_vision &&
source install/local_setup.bash &&
ros2 pkg prefix yolo_vision && ros2 pkg prefix cube_vision
```

### 2-3. 팔 드라이버 빌드 · 다른 새 창

```bash
source ~/RobotLab/field_setup.bash base &&
cd ~/RobotLab/driver &&
colcon build --base-paths so101_driver --symlink-install --packages-select so101_driver &&
source install/local_setup.bash &&
ros2 pkg prefix so101_driver
```

출력 경로가 각각 `~/RobotLab/yolo/install`과 `~/RobotLab/driver/install` 아래인지 확인한다. 저장소를 옮겼다면 그 위치에서 가상환경과 두 빌드를 새로 만든다.

### 2-4. 가중치와 준비 자세 오프라인 확인

```bash
source ~/RobotLab/field_setup.bash 01 &&
python ~/RobotLab/ready_pose.py &&
python -m pytest -q tests/test_runtime.py tests/test_preflight.py tests/test_ready_pose.py &&
POLICY_FILE="$policy" python -c 'from pick_place.runtime import PolicyRuntime; import os; r=PolicyRuntime(os.environ["POLICY_FILE"]); print("관측 이력",r.history.length)'
```

마지막 출력이 `관측 이력 4`인지 확인한다. 01을 불러올 때마다 원본 가중치 SHA-256을 검사한다. 이 단계에서는 토크 또는 목표 명령을 보내지 않는다.

## 3. 카메라 보정 · Jetson 모니터에서 실행

카메라를 쓰는 다른 노드를 종료한다. 기존 보정이 같은 설치에 맞으면 `--check`부터 확인한다. 새로 보정할 때는 안내하는 칸 꼭짓점 9곳에 초록색 `cube1` 중심을 맞추고 매번 Space를 누른다. 저장 전 기존 보정을 백업한다.

```bash
source ~/RobotLab/field_setup.bash yolo &&
{
  cal=cube_vision/config/top_camera_calibration.yaml
  if [[ -f "$cal" ]]; then
    mkdir -p ../outputs && backup=$(mktemp ../outputs/calibration.XXXXXXXX) &&
    cp "$cal" "$backup" && echo "$backup"
  fi
} &&
python cube_calibrate.py
```

RMS가 3 mm를 넘으면 점 위치를 다시 맞춘다. 보정 후 또는 기존 보정 사용 시 아래에서 실측 위치를 확인한다.

```bash
source ~/RobotLab/field_setup.bash yolo &&
python cube_calibrate.py --check
```

빨간 점의 기준은 `base_link`에서 **x ≈ 0.270 m, y ≈ 0 m**다. 다른 꼭짓점도 확인하고 창을 닫는다. GTK 초기화 오류가 뜨면 Jetson에 직접 로그인한 데스크톱 터미널에서 다시 실행한다.

## 4. 터미널 A · 카메라 계속 실행

```bash
source ~/RobotLab/field_setup.bash vision &&
env -u DISPLAY ros2 launch cube_vision cube_vision.launch.py \
  python_executable:="$(command -v python3)" \
  config_path:="$PWD/yolo_vision/config/vision.yaml" \
  model_path:="$PWD/yolo_vision/models/vision_pose_best.pt" \
  cube_config_path:="$PWD/cube_vision/config/cube_pose.yaml" \
  calibration_path:="$PWD/cube_vision/config/top_camera_calibration.yaml"
```

`env -u DISPLAY`는 화면이 필요 없는 이 프로세스에만 적용한다. `Failed to initialize EGLDisplay`, `Topcam frame read failed`가 반복되면 A를 종료하고 카메라를 점유한 다른 프로세스와 장비 연결을 확인한다. `Publishing` 로그만으로 수신 여부를 판단하지 않는다.

## 5. 터미널 B · 팔 드라이버 계속 실행

**시작과 종료 때 토크가 풀리므로 팔이 처지지 않게 지지한다.** 이 드라이버 하나만 켠다.

```bash
source ~/RobotLab/field_setup.bash 01 &&
python -m pick_place.arm_driver_load
```

## 6. 터미널 C · 입력 확인

```bash
source ~/RobotLab/field_setup.bash check &&
{
  ros2 pkg prefix so101_driver
  timeout 5s ros2 topic echo --once /vision/cube/pose
  timeout 5s ros2 topic echo --once /joint_states
  ros2 topic info -v /joint_states
  ros2 topic info -v /joint_targets
}
```

- 큐브를 놓은 위치와 `pose.position.x/y`를 m 단위로 비교한다. `orientation.x`는 회전 성분이다.
- `/joint_states` 발행자는 한 개이고 `name`, `position`, `effort`가 각각 6개여야 한다. `/joint_targets`의 구독 형식은 `sensor_msgs/msg/JointState`다.
- 응답이 없거나 부하 읽기 실패가 반복되면 아래 단계로 넘어가지 않는다. [카메라·드라이버 진단](Doc/현장실행.md)을 참고한다.

### 6-1. 관절 영점·준비 자세 확인

**B의 토크 해제 로그부터 확인한다.** [관절 보정 가이드 4절](Model/01_RobotLab_SAC_Curriculum/실물_운용_가이드.md)에 따라 해당 장비에서 영점, 부호, 그리퍼 부하를 확인한다. 저장된 값은 다른 팔에서 그대로 쓰지 않는다. `zero_calibrate`로 값을 갱신한 경우 기존 정책 프로세스를 종료한 뒤 다시 실행해야 한다.

```bash
source ~/RobotLab/field_setup.bash 01 &&
python ~/RobotLab/ready_pose.py --check
```

이 명령은 관절을 읽기만 한다. 6개 모두 목표와 2° 이내이면 `READY_POSE OK`가 나온다. 목표는 `config.yaml`의 ready_qpos에 그리퍼 open_rad를 적용한 후 현장 영점과 부호를 역변환한 값이다. **초기 자세를 최대한 뒤로 빼지 않는다.** 기본 자세와 차이가 크면 담당자와 장비의 준비 절차로 먼저 근처에 맞춘다. 토크를 끈 상태에서 팔이 처질 수 있으므로 지지한다.

### 6-2. 필요한 경우에만 준비 자세로 실제 이동

이미 준비 자세면 이 단계를 건너뛴다. **실제 구동 명령이다.** 7절의 무구동 확인만 하려면 토크를 켜지 않는다. 영점과 목표를 확인한 뒤 D와 다른 관절 명령 노드를 종료하고 B만 팔을 제어하는지 확인한다. 큐브와 장애물은 치우고 이동 경로와 장비 비상정지 수단을 확보한다. 이 도구는 충돌 회피 경로를 계획하지 않는다.

```bash
source ~/RobotLab/field_setup.bash check &&
ros2 topic info -v /joint_targets &&
ros2 topic info -v /safety/torque_enable
```

관절 목표 발행자 0개, 드라이버 구독자 1개와 토크 구독자 1개를 확인한 뒤 아래 명령으로 토크를 인가한다.

```bash
timeout 5s ros2 topic pub --once /safety/torque_enable std_msgs/msg/Bool "{data: true}"
```

B에서 토크 인가와 오류 유무를 확인하고 작업 범위 밖에서 실행한다.

```bash
source ~/RobotLab/field_setup.bash 01 &&
python ~/RobotLab/ready_pose.py --move
```

최대 8초간 20 Hz로 준비 목표를 발행한다. 종료해도 토크는 자동으로 풀리지 않는다. `NOT REACHED`나 오류가 나오면 그대로 재시도하지 않는다. 이동 중 위험하면 즉시 장비 비상정지를 사용한다. 정지 후 팔을 지지하고 아래 명령으로 토크를 해제한다. B에서 해제를 확인한 뒤에만 큐브를 놓는다.

```bash
source ~/RobotLab/field_setup.bash base &&
timeout 5s ros2 topic pub --once /safety/torque_enable std_msgs/msg/Bool "{data: false}"
```

### 6-3. 입력과 계산 시간 사전 검사

토크 해제, 빈 집게 열림, 준비 자세, 시작 영역의 큐브 한 개, 카메라 A와 부하 드라이버 B를 확인한다. D는 아직 실행하지 않는다.

```bash
source ~/RobotLab/field_setup.bash 01 &&
python -m pick_place.preflight --ros-args --params-file robot_params.yaml \
  -p policy:="$policy" -p log_dir:="$HOME/RobotLab/outputs/preflight"
```

`FAIL`이면 중단하고 `WARN`도 원인을 확인한다. 결과 파일은 `~/RobotLab/outputs/preflight/`에 저장한다. 제어 주기 50 ms를 넘기는 지연, 빈 effort, 오래된 좌표는 [현장 진단](Doc/현장실행.md)을 참고한다.

## 7. 무구동 미리보기

**D**에서 01 Student Best를 실행한다. D의 정책은 계속 실행해 둔다. 토크는 해제한 상태로 유지한다.

```bash
source ~/RobotLab/field_setup.bash 01 &&
python -m pick_place.ros_node --ros-args --params-file robot_params.yaml \
  -p policy:="$policy" -p dry_run:=true
```

**C**에서 `/policy_runner`가 한 개이고 `dry_run`이 `True`인지 확인한다.

```bash
source ~/RobotLab/field_setup.bash check &&
ros2 node list && ros2 param get /policy_runner dry_run &&
ros2 topic info /policy_runner/enable
```

구독자가 하나이고 D의 목표가 `/policy_runner/joint_targets_preview`이면 **C**에서 아래 블록을 실행한다. 미리보기 대기가 끝나면 정지 요청을 보낸다.

```bash
source ~/RobotLab/field_setup.bash check &&
{
  timeout 5s ros2 topic pub --once /policy_runner/enable std_msgs/msg/Bool "{data: true}"
  timeout 5s ros2 topic echo --once /policy_runner/joint_targets_preview
  timeout 5s ros2 topic pub --once /policy_runner/enable std_msgs/msg/Bool "{data: false}"
}
```

목표가 나오고 D에서 정지를 확인한 뒤 D를 Ctrl+C로 종료한다. 시간 초과나 경고가 있으면 원인을 확인한다. 미리보기만 할 때는 여기서 종료한다.

## 8. 실물 한 회차와 정지

**D**에서 무구동 노드를 Ctrl+C로 종료한 뒤 같은 01 가중치로 실행한다.

```bash
source ~/RobotLab/field_setup.bash 01 &&
python -m pick_place.ros_node --ros-args --params-file robot_params.yaml \
  -p policy:="$policy" -p dry_run:=false
```

**C**에서 정책 하나, `dry_run=False`, 관절 영점과 부하 배율, 목표 발행자를 확인한다. D에서 선택한 ZIP도 확인한다.

```bash
source ~/RobotLab/field_setup.bash check &&
ros2 node list && ros2 param get /policy_runner dry_run &&
ros2 param get /policy_runner joint_offsets &&
ros2 param get /policy_runner gripper_load_scale &&
ros2 topic info -v /joint_targets
```

**C · 토크 인가** — 준비 자세와 열린 그리퍼, 비상정지 수단을 확인한다. 작업 범위에서 손과 물체를 치운다.

```bash
source ~/RobotLab/field_setup.bash check &&
timeout 5s ros2 topic pub --once /safety/torque_enable std_msgs/msg/Bool "{data: true}"
```

**C · 한 회차 시작** — B에서 토크 인가와 오류 유무를 확인한다. C에서 아래 자세 확인이 통과하고 집게와 큐브가 떨어져 있을 때만 다음 시작 명령을 실행한다.

```bash
source ~/RobotLab/field_setup.bash 01 &&
python ~/RobotLab/ready_pose.py --check
```

시작 신호는 회차당 한 번만 보낸다. 실패한 자세 확인을 무시하고 시작하지 않는다.

```bash
source ~/RobotLab/field_setup.bash check &&
timeout 5s ros2 topic pub --once /policy_runner/enable std_msgs/msg/Bool "{data: true}"
```

**C · 정지** — 위험하면 장비 비상정지를 먼저 사용한다. 정지와 토크 해제는 기본 ROS만 불러온다. ROS 명령은 전달이나 자세 유지를 보장하지 않는다.

```bash
source ~/RobotLab/field_setup.bash base &&
timeout 5s ros2 topic pub --once /policy_runner/enable std_msgs/msg/Bool "{data: false}"
```

**C · 토크 해제** — 정지를 확인하고 팔이 떨어지지 않게 지지한 뒤 실행한다.

```bash
source ~/RobotLab/field_setup.bash base &&
timeout 5s ros2 topic pub --once /safety/torque_enable std_msgs/msg/Bool "{data: false}"
```

B에서 토크 해제를 확인하고 D, B, A를 Ctrl+C로 종료한다. `Overload`, `no effort`, `could not publish hold target`이 뜨면 같은 동작을 반복하지 않는다. [오류별 점검](Doc/현장실행.md)을 따른다.

다음 회차는 토크 해제와 D 종료 후 6절부터 준비 자세와 카메라 입력을 다시 점검한다.
