# Jetson에서 큐브 한 번 옮기기 · 01~05

처음이면 0~3절을 마친다. **같은 설치에서 다시 실행할 때는 4절부터** 시작한다. 카메라를 옮기거나 모델을 바꿨으면 3절부터 확인한다. 기본 YOLO와 정책 ZIP은 저장소에 있다. 사진 수집·재학습은 선택이다.

| 터미널 | 역할 | 시작 위치 |
|---|---|---|
| A | 카메라와 큐브 좌표 발행 | 4절 |
| B | 팔 드라이버와 그리퍼 부하 발행 | 5절 |
| C | 입력 확인, 시작·정지 | 6~8절 |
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

03~05가 원격에 반영되기 전에는 **방법 B**로 해당 폴더가 있는 작업 사본을 전달한다.

이미 `~/RobotLab`에 이번 버전이 있다면 복사를 건너뛴다. 다른 버전이 있다면 먼저 로컬 수정, 원본 사진·라벨, 학습된 `.pt`와 같은 이름의 `.vision.json`, 카메라 보정과 `robot_params.yaml`을 백업한다. 아래 두 방법 중 **하나만** 쓴다.

**방법 A · GitHub에 반영된 버전**을 Jetson에서 처음 받을 때 사용한다.

```bash
git clone --depth 1 --branch main https://github.com/kmwook03/RobotLab.git ~/RobotLab
```

**방법 B · Windows에서 수정한 버전**은 WSL에서 아래와 같이 전송한다. 경로는 `/mnt/c/Users/계정명/Downloads/RobotLab` 형식으로 입력한다. 대상 폴더가 이미 있으면 전송하지 않는다. Git에 아직 올리지 않은 문서와 설정도 들어간다. Git 이력과 로컬 빌드 산출물은 제외한다.

```bash
read -r -e -p 'WSL에서 보이는 RobotLab 절대 경로 ' repo &&
cd "$repo" &&
test -f field_setup.bash &&
read -r -p 'Jetson 계정@IP ' jetson &&
tar --exclude=.git --exclude=.venv --exclude=outputs --exclude=__pycache__ \
    --exclude=build --exclude=install --exclude=log --exclude=runs -cf - . |
  ssh "$jetson" 'mkdir "$HOME/RobotLab" && tar -xf - -C "$HOME/RobotLab"'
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
| `01`~`05` | 공용 Python + `driver/install/local_setup.bash`, 해당 실행 폴더로 이동하고 `$policy` 선택 |
| `check` | 공용 Python + 두 패키지의 `local_setup.bash`, 저장소 루트 |

## 2. 최초 설치와 빌드

### 2-1. 공용 Python 환경

Jetson에 ROS 2와 `colcon`, `cv_bridge`, 카메라용 OpenCV·GStreamer, CUDA 지원 NVIDIA torch 2.4가 있어야 한다. 이전 가상환경에서만 torch가 보이면 새 환경에도 장비에 맞는 NVIDIA 패키지를 준비해야 한다. 기존 가상환경 디렉터리를 복사하지 않는다.

```bash
source ~/RobotLab/field_setup.bash base &&
python3 -m venv --system-site-packages .venv &&
source ~/RobotLab/field_setup.bash python &&
python -c 'import torch, torchvision, ultralytics; print(torch.__version__, torchvision.__version__, ultralytics.__version__); assert torch.cuda.is_available()'
```

torchvision 또는 Ultralytics가 없으면 [비전 설치 안내 1.1절](yolo/docs/vision_training.md)에서 설치한다. 이미 있다면 1.2절의 CUDA NMS와 cv_bridge 검사부터 진행한다. **검사 통과 후** 아래 명령으로 정책과 드라이버에 필요한 패키지를 같은 환경에 설치한다.

```bash
source ~/RobotLab/field_setup.bash python &&
python -c 'from importlib.metadata import version; print(*(f"{p}==={version(p)}" for p in ("torch","torchvision")), sep="\n")' > .venv/torch-constraint.txt &&
python -m pip install -c .venv/torch-constraint.txt \
  -r Model/01_RobotLab_SAC_Curriculum/requirements-robot-torch24.txt \
  -r Model/02_RobotLab_SAC_Release/requirements-robot-torch24.txt &&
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

### 2-4. 02를 쓸 때만 12 mm 실행 폴더 준비

**03~05는 아래 복사를 건너뛴다.** 03은 G25-645, 04는 G25-1448, 05는 G24-2129다. 12 mm 설정과 정책이 각 Model 폴더에 있다. 세 모델은 시뮬레이션과 센서 재생으로 검사했다. 3절 카메라 보정과 6~7절 관절 점검·미리보기를 실제 장비에서 다시 수행한다.

01은 `Model/01_RobotLab_SAC_Curriculum`에서 바로 실행한다. 02는 기본 모델의 메시와 관측 설정을 보존한 채 `candidates/z12`의 설정·작업판·정책을 `outputs/02`에 겹쳐 복사한다. `robot_params.yaml`은 02 원본에 연결한다. 02 코드를 갱신했으면 실행 중인 노드를 종료한 뒤 이 블록을 다시 실행한다. `outputs/02` 안의 배포 파일은 덮어쓴다.

```bash
src="$HOME/RobotLab/Model/02_RobotLab_SAC_Release"
dst="$HOME/RobotLab/outputs/02"
mkdir -p "$dst" &&
cp -a "$src"/{pick_place,config,models} "$dst/" &&
cp -a "$src/candidates/z12/"{config,models,policies} "$dst/" &&
{ test "$src/robot_params.yaml" -ef "$dst/robot_params.yaml" ||
  ln -s "$src/robot_params.yaml" "$dst/robot_params.yaml"; } &&
cmp "$src/candidates/z12/config/config.yaml" "$dst/config/config.yaml" &&
cmp "$src/candidates/z12/models/physicai_arm.xml" "$dst/models/physicai_arm.xml" &&
test -s "$dst/config/observation.json" && test -d "$dst/models/assets" &&
source ~/RobotLab/field_setup.bash 02 && ls -lh "$policy"
```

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

**시작과 종료 때 토크가 풀리므로 팔이 처지지 않게 지지한다.** 01~05 모두 이 드라이버 하나만 켠다.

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

처음 쓰는 팔은 [관절 점검 4~5절](Model/01_RobotLab_SAC_Curriculum/실물_운용_가이드.md)에서 부호·영점·부하·준비 자세를 확인한다. 02~05를 쓸 때는 아래 예시에서 두 번째 경로를 선택한 Model 폴더로 바꿔 `robot_params.yaml`을 대조한다. 보정값은 폴더 사이에 자동 반영되지 않는다. 각 파일에 해당 팔에서 검증한 값이 있는지 확인한다.

```bash
source ~/RobotLab/field_setup.bash check &&
diff -u Model/01_RobotLab_SAC_Curriculum/robot_params.yaml Model/02_RobotLab_SAC_Release/robot_params.yaml
```

## 7. 무구동 미리보기

**D**에서 01~05 중 하나를 선택한다. D의 정책은 계속 실행해 둔다. 토크는 해제한 상태로 유지한다.

```bash
read -r -p '정책 번호 (01~05) ' model &&
case "$model" in
  01|02|03|04|05) source ~/RobotLab/field_setup.bash "$model" &&
         python -m pick_place.ros_node --ros-args --params-file robot_params.yaml \
           -p policy:="$policy" -p dry_run:=true ;;
  *) echo '01~05 중 하나를 입력하세요.' ;;
esac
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

**D**에서 미리보기와 같은 번호를 다시 선택한다. 이전 셸의 변수는 필요 없다.

```bash
read -r -p '정책 번호 (01~05) ' model &&
case "$model" in
  01|02|03|04|05) source ~/RobotLab/field_setup.bash "$model" &&
         python -m pick_place.ros_node --ros-args --params-file robot_params.yaml \
           -p policy:="$policy" -p dry_run:=false ;;
  *) echo '01~05 중 하나를 입력하세요.' ;;
esac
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

**C · 한 회차 시작** — B에서 토크 상태와 오류 유무를 확인한 뒤에만 실행한다.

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

PC에서 먼저 연습하려면 [WSL 시뮬레이션](README.md#wsl에서-저장소-받기)을 사용한다.
