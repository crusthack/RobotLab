# so101_driver · SO-101 팔 드라이버

Feetech STS3215 서보 6개(팔 5 + 그리퍼)를 읽고 움직이는 ROS 2 패키지다. 수업 6주차 `week06_ee_control`에서 드라이버 부분(`arm_driver.py`, `hardware_interface.py`, `config/joints.yaml`)만 가져와 이름을 바꿨다. 게임패드·IK·FK 노드는 01·02 정책이 쓰지 않으므로 넣지 않았다. 드라이버 동작은 수업본과 같다.

| 토픽 | 방향 | 형식 |
|---|---|---|
| `/joint_states` | 발행 (50 Hz) | `sensor_msgs/JointState` 관절 6개 위치(rad) |
| `/joint_targets` | 구독 | `sensor_msgs/JointState` 관절 6개 이름+위치. 300 ms 동안 새 목표가 없으면 그 자리에 멈춘다 |
| `/safety/torque_enable` | 구독 | `std_msgs/Bool`. 시작·종료 때는 항상 토크 해제 |

정책 실행에는 이 패키지를 상속해 그리퍼 부하를 effort로 함께 보내는 `python -m pick_place.arm_driver_load`(01·02 폴더)를 쓴다. 직렬 포트·속도 제한·관절 범위는 `config/joints.yaml`에 있다.

## Jetson에서 빌드

[ONESHOT](../ONESHOT.md) 1절에서 `~/robotlab-field/driver`로 복사한 뒤 실행한다. 서보 SDK는 `pip install vassar-feetech-servo-sdk`로 설치한다.

```bash
cd ~/robotlab-field/driver
colcon build --symlink-install --packages-select so101_driver
source install/setup.bash
ros2 pkg prefix so101_driver
```
