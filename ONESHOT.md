# ONESHOT · 01/02 실물 한 회차

**준비물** · Windows PC의 RobotLab 저장소와 WSL, 수업용 Jetson(ROS 2, week6 드라이버, week7 비전 환경), 상단 카메라, 작업판, 배정 색상의 25 mm 큐브. 아래 블록은 표시된 장치와 터미널에서 한 줄씩 실행한다. 진행 중 오류가 나오면 해당 단계의 정상 출력을 먼저 확인한다.

## 1. PC의 WSL에서 실습 폴더 복사

탐색기에서 **RobotLab 루트 폴더**를 선택하고 Ctrl+Shift+C로 경로를 복사한다. Jetson 수업 계정과 주소를 입력한다. 아래 경로는 이번 실습용이다. Jetson에 같은 폴더가 이미 있으면 현장에서 변경한 모델이나 설정을 별도 보관한 뒤 다시 복사한다.

```bash
IFS= read -r -p '복사한 RobotLab Windows 경로: ' win
cd -- "$(wslpath -u "${win//\"/}")"
test -f ONESHOT.md && pwd                       # 저장소 루트 확인
read -r -p 'Jetson 사용자@주소: ' jetson
ssh "$jetson" 'mkdir -p ~/robotlab-field/{01,02,vision}'
rsync -a Model/01_RobotLab_SAC_Curriculum/ "$jetson:robotlab-field/01/"
rsync -a --exclude=candidates Model/02_RobotLab_SAC_Release/ "$jetson:robotlab-field/02/"
rsync -a Model/02_RobotLab_SAC_Release/candidates/z12/{config,models,policies} "$jetson:robotlab-field/02/"
rsync -a --exclude=.venv --exclude=build --exclude=install --exclude=log --exclude=datasets yolo/ "$jetson:robotlab-field/vision/"
ssh "$jetson"                                    # 이후 명령은 Jetson에서 실행
```

02의 마지막 복사 명령이 정책 입력과 제어기 높이 하한을 같은 12 mm로 맞춘다. 현장 사진으로 새 YOLO를 학습하려면 [사진 수집·라벨·학습 안내](yolo/docs/week7_practice.md)를 따른 뒤 학습한 `.pt`와 같은 이름의 `.vision.json`을 `~/robotlab-field/vision/week07_vision_control/models/`에 배치한다. 아래 기본 파일명은 `vision_pose_best.pt`다.

## 2. Jetson에서 최초 1회 설치

```bash
cd ~/robotlab-field
source ~/ros2_base/install/setup.bash
source ~/week6/install/setup.bash
ros2 pkg prefix week06_ee_control                 # week6 드라이버 설치 경로
/usr/bin/python3 -m venv --system-site-packages ~/robotlab-field/policy-env
source ~/robotlab-field/policy-env/bin/activate
python -m pip install torch==2.9.1 --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r 01/requirements-robot.txt -r 02/requirements-robot.txt
python -c 'import rclpy, mujoco, torch, stable_baselines3; print(mujoco.__version__)'
deactivate
cd ~/robotlab-field/vision
source ~/week7/.venv/bin/activate
python -c 'import rclpy, cv2, ultralytics; print(ultralytics.__version__)'
colcon build --base-paths week07_vision_control cube_vision --symlink-install --packages-select week07_vision_control cube_vision
source install/setup.bash
ros2 pkg prefix cube_vision                       # 이번 vision/install 아래 경로
```

정상 출력은 MuJoCo 3.11.0, Ultralytics 8.3.253, colcon 두 패키지 완료다. `~/week7/.venv`가 없거나 import가 실패하면 [week7 환경 설치](yolo/docs/week7_practice.md)의 Python 패키지 설치 절차를 먼저 마친다. Jetson NVIDIA torch를 재사용하는 대안은 [01 설치 안내 2.2절](Model/01_RobotLab_SAC_Curriculum/실물_실습안내.md)에 있다.

## 3. 같은 카메라 설치에서 보정

모터 토크를 해제하고 카메라 발행 노드를 종료한다. 시작 영역·목표 영역이 보이도록 고정한다. 기본 `target_class: cube1`과 HSV는 초록 큐브용이다. 다른 색은 학습한 클래스 이름과 `cube_vision/config/cube_pose.yaml`의 색 범위를 먼저 맞춘다.

```bash
cd ~/robotlab-field/vision
source ~/week7/.venv/bin/activate
python cube_calibrate.py                          # 안내된 작업판 8점에서 큐브 중심을 맞추고 Space
python cube_calibrate.py --check                  # 별도 실측점에 놓고 XY·yaw 대조, 확인 후 종료
```

RMS 목표는 3 mm 이하이다. 이전 위치에서 60 mm 옮겼는데 기록된 픽셀이 거의 같으면 큐브와 YOLO 상자가 함께 움직였는지 다시 확인한다. 카메라 위치·해상도가 같고 해당 설치에서 검증한 보정 파일이 있으면 `--check`부터 한다.

## 4. 터미널 A · 카메라 켜기

A~D는 **같은 Jetson 계정에서 별도로 연 터미널**이다. 조별 ROS_DOMAIN_ID를 쓰는 수업이면 네 터미널 모두 같은 값을 적용한다.

```bash
cd ~/robotlab-field/vision
source ~/ros2_base/install/setup.bash
source ~/week7/.venv/bin/activate
source install/setup.bash
ros2 launch cube_vision cube_vision.launch.py python_executable:="$(command -v python3)" config_path:="$PWD/week07_vision_control/config/vision.yaml" model_path:="$PWD/week07_vision_control/models/vision_pose_best.pt" cube_config_path:="$PWD/cube_vision/config/cube_pose.yaml" calibration_path:="$PWD/cube_vision/config/top_camera_calibration.yaml"
```

## 5. 터미널 B · 부하를 읽는 팔 드라이버 켜기

기존 week6 arm_driver가 같은 직렬 포트를 사용 중이면 먼저 종료한다.

```bash
cd ~/robotlab-field/01
source ~/ros2_base/install/setup.bash
source ~/week6/install/setup.bash
source ~/robotlab-field/policy-env/bin/activate
python -m pick_place.arm_driver_load              # 관절각과 그리퍼 부하 발행
```

## 6. 터미널 C · 입력 확인

```bash
source ~/ros2_base/install/setup.bash
ros2 topic echo --once /vision/cube/pose          # frame_id: base_link, XY 단위 m
ros2 topic echo --once /joint_states              # 이름·위치 6개와 그리퍼 effort
ros2 topic info -v /joint_targets                 # week6는 sensor_msgs/msg/JointState 구독
```

큐브를 시작 영역에 둔다. 배포된 `robot_params.yaml`은 측정에 쓴 팔의 값이다. 이번 팔의 관절 순서·영점·회전 방향·그리퍼 부하를 [관절 점검과 준비 자세](Model/01_RobotLab_SAC_Curriculum/실물_실습안내.md) 4~5절로 확인하고, 빈 그리퍼를 연 준비 자세로 둔다.

## 7. 터미널 D · 모델 하나 선택 후 미리보기

```bash
source ~/ros2_base/install/setup.bash
source ~/robotlab-field/policy-env/bin/activate
read -r -p '정책 번호 (01 또는 02): ' model
case "$model" in 01) policy=policies/asym_s13_v1_policy_best.zip ;; 02) policy=policies/policy_z12_router90.zip ;; *) echo '01 또는 02를 입력하세요';; esac
cd "$HOME/robotlab-field/$model" && test -f "$policy" && python -m pick_place.ros_node --ros-args --params-file robot_params.yaml -p policy:="$policy" -p dry_run:=true
```

터미널 C에서 다음을 실행한다. 관절 목표가 출력되고 팔은 정지한 상태여야 한다.

```bash
ros2 topic pub --once /policy_runner/enable std_msgs/msg/Bool "{data: true}"
ros2 topic echo --once /policy_runner/joint_targets_preview
ros2 topic pub --once /policy_runner/enable std_msgs/msg/Bool "{data: false}"
```

## 8. 실물 한 회차와 정지

C에서 미리보기를 정지한 후 D에서 Ctrl+C를 누른다. 드라이버 토크는 해제 상태에서 시작한다. 실습 팔의 속도 제한·축 방향·정지 기능을 확인하고 작업자가 팔의 가동 범위 밖에서 조작한다. **D에서 다음 명령**을 실행한다.

```bash
python -m pick_place.ros_node --ros-args --params-file robot_params.yaml -p policy:="$policy" -p dry_run:=false
```

**C에서** 팔이 준비 자세에 있고 큐브 좌표가 정상인지 확인한 뒤 실행한다. 실물 평가는 같은 정책·설정으로 4회 진행한다.

```bash
ros2 topic pub --once /safety/torque_enable std_msgs/msg/Bool "{data: true}"    # 확인한 팔에 토크 인가
ros2 topic pub --once /policy_runner/enable std_msgs/msg/Bool "{data: true}"   # 한 회차 시작
```

회차를 중단할 때는 C에서 다음 명령을 실행한다. 비상시에는 현장 하드웨어 정지를 사용한다.

```bash
ros2 topic pub --once /policy_runner/enable std_msgs/msg/Bool "{data: false}"
ros2 topic pub --once /safety/torque_enable std_msgs/msg/Bool "{data: false}"
```

| 막힌 위치 | 확인할 것 |
|---|---|
| 화면에 상자는 보이지만 pose가 없음 | YOLO 클래스·보정 파일·상자 안 HSV와 실제 큐브 크기. [사진 한 장 진단](Doc/현장실행.md) |
| enable을 보냈지만 회차가 시작되지 않음 | D의 거부 메시지, 최근 관절 상태와 cube pose, 열린 그리퍼 확인 |
| 목표가 나오지만 팔이 정지해 있음 | 미리보기 종료 여부, 실제 목표 토픽의 형식과 구독자, 토크 상태 확인 |
| 02가 파일 또는 관측 오류를 냄 | 최신 02 소스와 1절의 12 mm config·models·policies 복사 여부 확인 |

## 선택 · 실습실에 가기 전 WSL 시뮬레이션 확인

WSL에서 1절과 같은 방법으로 저장소 루트로 이동한다. 아래 명령은 새 작업 폴더에서 02의 최종 모델로 시드 0~9를 평가한다. 01을 평가하려면 복사 단계에서 01 모델 폴더만 복사하고, 마지막 명령의 정책을 `policies/asym_s13_v1_policy_best.zip`으로 바꾼다.

```bash
repo="$PWD"
work=$(mktemp -d "$HOME/robotlab-check-XXXXXXXX")
cp -a "$repo/Model/02_RobotLab_SAC_Release/." "$work/"
cp -a "$work/candidates/z12/"{config,models,policies} "$work/"
cd "$work"
python3 -m venv .bootstrap
.bootstrap/bin/python -m pip install uv
.bootstrap/bin/uv python install 3.11
.bootstrap/bin/uv venv --python 3.11 --seed .venv
source .venv/bin/activate
python -m pip install torch==2.9.1 --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r requirements-robot.txt
OMP_NUM_THREADS=1 python -m pick_place.evaluate --policy policies/policy_z12_router90.zip --seeds 0-9 --output-dir outputs/check
cat outputs/check/evaluation_summary.json       # successes, episodes, success_rate 확인
```

저장소의 02 검증 기록은 10/10이다. 실습 PC 실행 결과는 위 명령이 새로 작성한 JSON에서 확인한다.
