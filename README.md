# RobotLab · 01 Student Best

SO-101로 25 mm 큐브 한 개를 집어 목표 영역에 놓는 실습용 저장소다. [원본 코드](https://github.com/kmwook03/RobotLab/tree/c48fea834346fdac1ac6e88b2243fc00d99ad58a)의 Student Best 가중치와 제어 코드를 사용한다.

**[Jetson 실습 순서 열기](ONESHOT.md)** · 첫 설치는 0절, 설치와 보정이 끝난 장비는 4절부터 진행한다. 기존 장비의 `robot_params.yaml`, 카메라 보정 파일과 드라이버 설정은 별도 보관한다. 장비가 바뀌면 영점과 보정을 다시 확인한다.

| 목적 | 파일 |
|---|---|
| 모터 없이 기본 시드 10회 평가 | [Model/01_RobotLab_SAC_Curriculum](Model/01_RobotLab_SAC_Curriculum/README.md) |
| YOLO 검출과 좌표 보정 | [yolo](yolo/README.md) |
| 서보 통신과 관절 상태 | [driver](driver/README.md) |
| ROS와 Python 환경 설정 | [field_setup.bash](field_setup.bash) |
| 시작 관절각 계산과 준비 자세 확인 | [ready_pose.py](ready_pose.py) |
| 통신·입력·제어 지연 진단 | [현장 실행](Doc/현장실행.md) |

YOLO가 검출한 큐브 좌표와 관절·그리퍼 상태를 Student에 입력한다. 팔 제어 정책은 `asym_s13_v4l_policy_best.zip` 하나다. 카메라용 `vision_pose_best.pt`도 필요하다.

**실물 구동 전** 준비 자세와 센서 입력을 확인한 뒤 ONESHOT 7절에서 무구동 미리보기를 수행한다. 준비 자세로 움직이는 6-2절과 실물 제어 8절은 장비가 실제로 움직인다. 시뮬레이션 성공률은 현장 성능을 보장하지 않는다.
