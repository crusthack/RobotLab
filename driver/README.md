# so101_driver · SO-101 팔 드라이버

Feetech STS3215 서보 6개(팔 5 + 그리퍼)를 읽고 움직이는 ROS 2 패키지다. `so101_driver`에는 관절 상태와 목표를 처리하는 `arm_driver.py`, 서보 통신을 담당하는 `hardware_interface.py`, 관절 설정 `config/joints.yaml`이 들어 있다. 팔 정책이 관절 목표를 계산하므로 별도 게임패드나 IK 노드를 실행할 필요가 없다.

| 토픽 | 방향 | 형식 |
|---|---|---|
| `/joint_states` | 발행 (50 Hz) | `sensor_msgs/JointState` 관절 6개 위치(rad) |
| `/joint_targets` | 구독 | `sensor_msgs/JointState` 관절 6개 이름+위치. 300 ms 동안 새 목표가 없으면 그 자리에 멈춘다 |
| `/safety/torque_enable` | 구독 | `std_msgs/Bool`. 시작·종료 때는 항상 토크 해제 |

정책 실행에는 이 패키지를 상속해 그리퍼 부하를 effort로 함께 보내는 `python -m pick_place.arm_driver_load`(01·02 폴더)를 쓴다. 직렬 포트·속도 제한·관절 범위는 `config/joints.yaml`에 있다.

## Jetson에서 빌드

[ONESHOT 2-1절](../ONESHOT.md)에서 공용 환경과 서보 SDK를 준비한다. 기본 ROS만 불러온 새 Bash에서 저장소의 패키지를 빌드한다.

```bash
source ~/RobotLab/field_setup.bash base &&
cd ~/RobotLab/driver &&
colcon build --base-paths so101_driver --symlink-install --packages-select so101_driver &&
source install/local_setup.bash &&
ros2 pkg prefix so101_driver
```

## 새 터미널 B에서 실행

팔이 처지지 않게 지지한 뒤 실행한다. 01·02 모두 같은 드라이버를 쓰므로 한 번만 켠다. 기본 `arm_driver`와 중복 실행하면 안 된다.

```bash
source ~/RobotLab/field_setup.bash 01 &&
python -m pick_place.arm_driver_load
```

## 새 터미널 C에서 확인

```bash
source ~/RobotLab/field_setup.bash 01 &&
ros2 pkg prefix so101_driver &&
cat "$(ros2 pkg prefix so101_driver)/share/so101_driver/config/joints.yaml" &&
timeout 5s ros2 topic echo --once /joint_states
```

`name`, `position`, `effort`는 각각 6개다. 그리퍼 부하는 서보 원시값이다. 부하 읽기 실패가 0.2초를 넘으면 `effort`가 비고 정책이 정지할 수 있다. 과부하 또는 부하 누락이 보이면 [현장 점검](../Doc/현장실행.md)을 먼저 진행한다.
