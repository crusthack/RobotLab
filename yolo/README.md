# 01 Student Best용 큐브 인식

[ONESHOT 2~4절](../ONESHOT.md)에 설치, 보정, ROS 실행 명령이 있다. Jetson 라이브러리 설치는 [Jetson 환경](docs/jetson.md)을 참고한다.

1. [배포 가중치](yolo_vision/models/README.md)와 [카메라 설정](yolo_vision/config/vision.yaml)을 확인한다. YOLO가 초기 객체를 검출하고 OpenCV가 검출 상자 안에서 윤곽과 방향을 계산한다.
2. [큐브 설정](cube_vision/config/cube_pose.yaml)의 기본 대상은 `cube1`, HSV 범위는 초록색 기준이다. 다른 색은 YOLO 검출 클래스와 상자 내부 윤곽을 모두 점검한다. HSV만 바꿔도 YOLO가 놓친 큐브는 복구되지 않는다.
3. 상단 카메라와 작업판을 고정하고 `cube_calibrate.py`의 9개 지점을 보정한다. `--check` 화면에서 작업판 기준점과 큐브 중심·방향을 대조한다. 카메라 위치와 해상도가 바뀌면 다시 보정한다.
4. ROS에서 큐브를 움직일 때 좌표가 갱신되고 가리면 검출이 해제되는지 확인한다. 좌표 오차나 오탐이 남으면 팔을 구동하지 않는다.

기존 사진 한 장을 점검할 때는 ONESHOT의 YOLO 환경에서 `python check_policy_photo.py --help`로 입력 옵션을 확인한다. 사진 검사는 ROS 토픽의 지연과 끊김을 검증하지 않는다.
