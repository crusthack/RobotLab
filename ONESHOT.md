# ONESHOT · 01/02 실물 한 회차

**준비물** · Git을 사용할 수 있는 Ubuntu WSL, 수업용 Jetson(ROS 2, 수업에서 Ultralytics를 설치한 비전 가상환경, Feetech 서보 SDK), 상단 카메라, 작업판, 배정 색상의 25 mm 큐브. 아래 블록은 표시된 장치와 터미널에서 한 줄씩 실행한다. 진행 중 오류가 나오면 해당 단계의 정상 출력을 먼저 확인한다.

| 어디서 | 작업 위치 | 완료 확인 |
|---|---|---|
| PC의 Ubuntu WSL | `~/src/RobotLab` | 0절 SSH 결과가 Jetson의 장비 이름·계정과 같고 1절 전송이 끝난다. |
| Jetson 비전 터미널 A | `~/robotlab-field/vision` | 보정 확인점에서 XY가 맞고 C에서 `/vision/cube/pose`가 수신된다. |
| Jetson 팔 드라이버 B와 점검 C | B는 `~/robotlab-field/01`, C는 어느 폴더든 가능 | C에서 관절 여섯 개와 그리퍼 부하가 수신된다. 두 모델 모두 같은 드라이버를 쓴다. |
| Jetson 정책 터미널 D | `~/robotlab-field/01` 또는 `02` | 7절에서 선택한 정책으로 관절 목표 미리보기가 나온다. |

## 0. PC와 Jetson 연결 확인 · 파일 복사 전

4주차 제공 자료 `practice.md` 1-2절(IP·Ping)과 `lecture.md` 3절(WSL2·ROS 네트워크)을 따른다. 4주차 강의 슬라이드 23쪽에 따라 **Jetson의 Ethernet 포트 → 랜선 → USB–Ethernet 어댑터 → PC의 USB 포트** 순서로 연결한다. 로봇팔과 Jetson 사이에는 별도의 USB 시리얼 케이블을 쓴다.

**① Jetson 본체에 연결한 화면과 키보드**에서 터미널을 열고 실행한다.

```bash
whoami                 # SSH 로그인에 사용할 Jetson 계정
hostname               # SSH 연결 후 대조할 장비 이름
hostname -I            # 대문자 I. Jetson에 할당된 IP 주소 목록
ip -br -4 addr show up # 활성 인터페이스별 IPv4 주소
```

주소가 여러 개면 방금 랜선을 꽂은 Jetson 유선 LAN 인터페이스 행의 IPv4를 고른다. 예를 들어 해당 행이 `192.168.10.42/24`면 입력할 주소는 `192.168.10.42`다. `lo`의 `127.0.0.1`과 Docker 브리지 주소는 제외한다. 네트워크를 바꿨다면 다시 확인한다.

**② PC의 Ubuntu WSL 터미널**에서 아래 명령을 실행한다. 이후 1절의 파일 복사까지 이 창을 사용한다.

```bash
read -r -p 'Jetson에서 확인한 IPv4: ' jetson_ip
read -r -p 'Jetson에서 whoami로 확인한 계정: ' jetson_user
jetson="${jetson_user}@${jetson_ip}"
ping -c 3 "$jetson_ip"                       # 실습망에서 Jetson 응답 확인
ssh -o ConnectTimeout=5 "$jetson" 'hostname; whoami'  # Jetson 이름·계정 출력 후 WSL로 복귀
```

SSH 출력이 ①의 장비 이름·계정과 같으면 파일을 복사할 수 있다. 처음 접속해 호스트 키 확인이 뜨면 실습 장비의 키인지 확인한 뒤 진행한다. Ping 응답이 없어도 SSH가 성공하면 복사를 진행할 수 있다. SSH가 시간 초과면 두 장비의 네트워크와 IP를, `Connection refused`면 Jetson에서 `systemctl status ssh`를, `Permission denied`면 로그인 계정과 인증 수단을 확인한다.

## 1. PC의 WSL에서 실습 폴더 복사

Ubuntu WSL의 Bash에서 처음 한 번 실행한다. 01·02 모델과 현장 실행 안내가 함께 있는 `kmwook03/RobotLab`의 `main` 브랜치를 사용한다.

```bash
mkdir -p "$HOME/src"
cd "$HOME/src"
git clone --depth 1 --single-branch --branch main https://github.com/kmwook03/RobotLab.git RobotLab
```

이미 이 브랜치를 복제했다면 다음 블록부터 시작한다.

0절에서 확인한 `$jetson`을 같은 WSL 터미널에서 사용한다. 새 터미널을 열었다면 0절 ②를 다시 실행한다. 아래 명령은 Jetson 계정의 홈에 `robotlab-field`를 만든다. 같은 이름의 폴더가 이미 있으면 복사 전에 현장에서 수정한 정책과 보정 파일을 보관한다.

```bash
cd "$HOME/src/RobotLab"
test -f ONESHOT.md && pwd  # WSL 저장소 위치 확인
ssh "$jetson" 'mkdir -p ~/robotlab-field/{01,02,vision,driver}'
rsync -a Model/01_RobotLab_SAC_Curriculum/ "$jetson:robotlab-field/01/"
rsync -a --exclude=candidates Model/02_RobotLab_SAC_Release/ "$jetson:robotlab-field/02/"
rsync -a --checksum Model/02_RobotLab_SAC_Release/candidates/z12/{config,models,policies} "$jetson:robotlab-field/02/"
rsync -a --exclude=.venv --exclude=build --exclude=install --exclude=log --exclude=datasets yolo/ "$jetson:robotlab-field/vision/"
rsync -a --exclude=build --exclude=install --exclude=log driver/ "$jetson:robotlab-field/driver/"
ssh "$jetson"                                    # 이후 명령은 Jetson에서 실행
```

02의 마지막 복사 명령이 정책 입력과 제어기 높이 하한을 같은 12 mm로 맞춘다. 기본 `config.yaml`과 크기·시각이 같아 `--checksum` 없이는 rsync가 덮어쓰지 않으므로 옵션을 빼지 않는다. 현장 사진으로 새 YOLO를 학습하려면 [사진 수집·라벨·학습 안내](yolo/docs/week7_practice.md)를 따른 뒤 학습한 `.pt`와 같은 이름의 `.vision.json`을 `~/robotlab-field/vision/yolo_vision/models/`에 배치한다. 아래 기본 파일명은 `vision_pose_best.pt`다.

## Jetson 터미널에서 ROS 환경 확인

2절 설치 터미널과 4~7절의 A~D 터미널을 **새로 열 때마다** 먼저 `command -v ros2`를 실행한다. 경로가 출력되면 아래 설치 파일 검색을 건너뛰고 이 절의 조별 ROS 통신 설정을 적용한다. 출력이 비어 있으면 아래 명령으로 이 Jetson에 설치된 환경 파일을 찾는다.

```bash
find /opt/ros "$HOME" -name setup.bash -print 2>/dev/null
```

수업 7주차 실습 자료에서 기본 ROS 환경 예시는 `~/ros2_base/install/setup.bash`다. 시스템 설치에서는 `/opt/ros/humble/setup.bash`일 수 있다. 출력에서 실제 ROS 기본 설치 파일의 **절대 경로**를 복사해 입력한다. `source`는 그 터미널에 ROS 명령·패키지 검색 경로를 적용한다. 해당 설치 파일이 없다면 실습 PC의 ROS 설치 위치를 먼저 확인한다.

```bash
IFS= read -r -p '이 Jetson의 ROS 기본 setup.bash 절대 경로: ' ros_setup
test -f "$ros_setup" && source "$ros_setup"
command -v ros2                              # 경로가 출력되면 준비 완료
```

**4주차 ROS 통신 설정.** 새로 연 Jetson ROS 터미널(A~D 포함)에서 아래 값을 적용한다. PC의 WSL에서 ROS 토픽까지 확인할 때는 그 WSL 터미널에서도 설치된 ROS 환경을 먼저 적용하고 아래 세 값을 동일하게 설정한다. 13은 이 저장소 팀 번호이며, 실습실에서 별도로 배정한 도메인이 있으면 양쪽 모두 그 값을 사용한다.

```bash
export ROS_DOMAIN_ID=13
export ROS_LOCALHOST_ONLY=0
export RMW_IMPLEMENTATION=rmw_fastrtps_cpp
```

## 2. Jetson에서 최초 1회 설치

**2-1. 팔 정책 환경.** 1절 마지막의 SSH로 접속한 Jetson에서 실행한다. 시스템 Python으로 가상환경을 만드는 이유는 ROS의 Python 모듈인 `rclpy`도 함께 불러오기 위해서다.

```bash
cd ~/robotlab-field
/usr/bin/python3 -m venv --system-site-packages ~/robotlab-field/policy-env
source ~/robotlab-field/policy-env/bin/activate
python -m pip install torch==2.9.1 --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r 01/requirements-robot.txt -r 02/requirements-robot.txt
python -c 'import rclpy, mujoco, torch, stable_baselines3; print(mujoco.__version__)'
deactivate
```

**2-2. 카메라 환경.** 바로 위에서 MuJoCo 버전이 출력되면, 같은 Jetson에서 비전 폴더로 이동한다. 입력할 경로는 수업에서 Ultralytics를 설치한 가상환경이다. 어느 환경인지 모르면 `find "$HOME" -path '*/bin/activate' -print`로 후보를 확인한다. 입력하는 것은 끝의 `/bin/activate`를 뺀 폴더 경로다.

```bash
cd ~/robotlab-field/vision
IFS= read -r -p '이 Jetson의 YOLO 가상환경 폴더 절대 경로: ' vision_env
test -f "$vision_env/bin/activate" && source "$vision_env/bin/activate"
python -c 'import rclpy, cv2, ultralytics; print(ultralytics.__version__)'
colcon build --base-paths yolo_vision cube_vision --symlink-install --packages-select yolo_vision cube_vision
source install/setup.bash
ros2 pkg prefix cube_vision                       # 이번 vision/install 아래 경로
```

**2-3. 팔 드라이버.** 같은 Jetson에서 저장소의 `so101_driver`(수업 6주차 `week06_ee_control`의 드라이버 부분)를 빌드한다. 가상환경 없이 ROS 환경만 적용한 터미널에서 실행한다.

```bash
cd ~/robotlab-field/driver
python3 -c 'import vassar_feetech_servo_sdk' || python3 -m pip install --user vassar-feetech-servo-sdk
colcon build --symlink-install --packages-select so101_driver
source install/setup.bash
ros2 pkg prefix so101_driver                      # ~/robotlab-field/driver/install/so101_driver
```

정상 출력은 MuJoCo 3.11.0, Ultralytics 8.3.253, colcon 패키지 완료(비전 두 개, 드라이버 한 개)다. 수업용 비전 가상환경이 없거나 import가 실패하면 [수업 비전 환경 설치](yolo/docs/week7_practice.md)의 Python 패키지 설치 절차를 먼저 마친다. Jetson NVIDIA torch를 재사용하는 대안은 [01 설치 안내 2.2절](Model/01_RobotLab_SAC_Curriculum/실물_실습안내.md)에 있다.

## 3. 같은 카메라 설치에서 보정

모터 토크를 해제하고 카메라 발행 노드를 종료한다. 시작 영역·목표 영역이 보이도록 고정한다. 기본 `target_class: cube1`과 HSV는 초록 큐브용이다. 다른 색은 학습한 클래스 이름과 `cube_vision/config/cube_pose.yaml`의 색 범위를 먼저 맞춘다.

```bash
cd ~/robotlab-field/vision
IFS= read -r -p '이 Jetson의 YOLO 가상환경 폴더 절대 경로: ' vision_env
test -f "$vision_env/bin/activate" && source "$vision_env/bin/activate"
python cube_calibrate.py                          # 안내된 작업판 8점에서 큐브 중심을 맞추고 Space
python cube_calibrate.py --check                  # 별도 실측점에 놓고 XY·yaw 대조, 확인 후 종료
```

첫 번째 명령은 보정 파일을 저장하고 두 번째 명령은 그 파일로 현재 좌표를 표시한다. 예를 들어 X 방향으로 60 mm 옮겼다면 표시된 X 차이가 약 0.060 m이고 Y 변화는 작은지 본다. 확인을 마치면 보정 창을 종료해 A가 카메라를 열 수 있게 한다. RMS 목표는 3 mm 이하이다. 이전 위치에서 60 mm 옮겼는데 기록된 픽셀이 거의 같으면 큐브와 YOLO 상자가 함께 움직였는지 다시 확인한다. 카메라 위치·해상도가 같고 해당 설치에서 검증한 보정 파일이 있으면 `--check`부터 한다.

## 4. 터미널 A · 카메라 켜기

A~D는 **같은 Jetson 계정에서 별도로 연 터미널**이다. PC에서 조작한다면 WSL 탭마다 0절에서 확인한 계정과 주소로 SSH 접속한다. 셸 변수와 가상환경은 탭마다 별도로 설정한다. A와 B는 실행한 채로 두고 C에서 관측값과 시작·정지 신호를 다룬다. 조별 ROS_DOMAIN_ID를 쓰는 수업이면 네 터미널 모두 같은 값을 적용한다.

```bash
cd ~/robotlab-field/vision
IFS= read -r -p '이 Jetson의 YOLO 가상환경 폴더 절대 경로: ' vision_env
test -f "$vision_env/bin/activate" && source "$vision_env/bin/activate"
source install/setup.bash
ros2 launch cube_vision cube_vision.launch.py python_executable:="$(command -v python3)" config_path:="$PWD/yolo_vision/config/vision.yaml" model_path:="$PWD/yolo_vision/models/vision_pose_best.pt" cube_config_path:="$PWD/cube_vision/config/cube_pose.yaml" calibration_path:="$PWD/cube_vision/config/top_camera_calibration.yaml"
```

## 5. 터미널 B · 부하를 읽는 팔 드라이버 켜기

다른 팔 드라이버(수업 6주차 `arm_driver` 등)가 같은 직렬 포트를 사용 중이면 먼저 종료한다. 2-3절에서 빌드한 `so101_driver` 환경을 적용한 뒤 부하를 함께 읽는 드라이버를 실행한다.

```bash
source ~/robotlab-field/driver/install/setup.bash
ros2 pkg prefix so101_driver                      # 설치 경로가 출력된 뒤 아래로 진행
cd ~/robotlab-field/01
source ~/robotlab-field/policy-env/bin/activate
python -m pick_place.arm_driver_load              # 관절각과 그리퍼 부하 발행
```

## 6. 터미널 C · 입력 확인

```bash
ros2 topic echo --once /vision/cube/pose          # frame_id: base_link, XY 단위 m
ros2 topic echo --once /joint_states              # 이름·위치 6개와 그리퍼 effort
ros2 topic info -v /joint_targets                 # so101_driver는 sensor_msgs/msg/JointState 구독
```

큐브를 시작 영역에 둔다. 배포된 `robot_params.yaml`은 측정에 쓴 팔의 값이다. 이번 팔의 관절 순서·영점·회전 방향·그리퍼 부하를 [관절 점검과 준비 자세](Model/01_RobotLab_SAC_Curriculum/실물_실습안내.md) 4~5절로 확인하고, 빈 그리퍼를 연 준비 자세로 둔다.

### PC의 WSL에서도 Jetson 관절값 수신 확인

4주차 `practice.md` 4~5절의 Jetson 발행 → WSL 구독 시험이다. 이 안내에서는 5절에서 실행한 팔 드라이버가 `/joint_states`를 발행한다. Jetson 터미널 C에서 관절값을 확인한 다음, **PC에 새 Ubuntu WSL 터미널**을 열고 진행한다. SSH로 로그인한 창에서 실행하면 Jetson 내부 수신만 검사하게 된다. 카메라와 정책을 모두 Jetson에서 실행하고 WSL에는 ROS가 없는 구성에서는 0절의 SSH 확인으로 파일 전송을 검증하고, 토픽 점검은 Jetson의 6절을 사용한다.

WSL에 설치된 ROS 2 환경을 적용하고 위의 조별 ROS 설정을 맞춘 뒤 실행한다.

```bash
command -v ros2                              # PC의 WSL에서 ROS 명령 확인
ros2 topic list -t                           # /joint_states와 sensor_msgs/msg/JointState 확인
ros2 topic echo --once /joint_states         # Jetson에서 발행한 관절 이름·위치 한 건 수신
```

SSH는 되는데 WSL에서 토픽이 보이지 않으면 먼저 Jetson C에서 발행 여부를 확인한다. 이어 양쪽 터미널의 도메인·localhost·RMW 값을 대조한다. 4주차 실습은 WSL2의 `networkingMode=mirrored`와 실습망의 인바운드 통신 허용을 사용한다(`practice.md` 1-1절). WSL 네트워크 설정 변경에는 재시작이 필요하므로 실행 중인 WSL 작업을 마친 뒤 적용한다. 토픽 이름만 보이고 메시지가 없으면 `ros2 topic info -v /joint_states`에서 발행자와 QoS를 확인한다. 수신을 종료하려면 Ctrl+C를 누른다.

## 7. 터미널 D · 모델 하나 선택 후 미리보기

```bash
source ~/robotlab-field/policy-env/bin/activate
read -r -p '정책 번호 (01 또는 02): ' model
case "$model" in 01) policy=policies/asym_s13_v4l_policy_best.zip ;; 02) policy=policies/policy_z12_router90.zip ;; *) echo '01 또는 02를 입력하세요';; esac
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

[루트 README의 WSL 설치·평가](README.md)에서 모델 번호를 선택한다. 시드 0~9의 성공 횟수, 회차별 종료 사유, 녹화 파일 경로까지 같은 작업 폴더에서 확인할 수 있다.
