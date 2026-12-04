# yolo — 탑 카메라 큐브 인식 (실물)

7주차 YOLO Pose 실습 코드를 텀프로젝트용으로 고친 것이다. 원래 실습 문서는 `docs/`에 참고용으로 둔다
(Jetson 환경 설치 절차는 [수업 환경 준비](docs/week7_practice.md) 1절을 그대로 따른다).

탑 카메라 영상에서 **큐브 윗면 꼭짓점 4개**를 YOLO Pose로 찾고, 보정한 homography로
**로봇 base_link 기준 큐브 중심 xy와 yaw**를 계산한다. 이 출력은 시뮬레이션 perception의
`CubeDetection`(xy, yaw, 촬영 시각)과 같은 의미라서 학습한 정책의 큐브 관측으로 쓸 수 있다.

저장소에는 사전학습 가중치가 들어 있다. 현장 데이터로 생성할 [큐브 검출 모델과 메타데이터](cube_vision/models/README.md), 카메라 보정 파일은 별도로 준비한다. 03·04 실습 폴더의 기본 검출기는 색상과 윗면 꼭짓점을 사용한다.

## week7 코드에서 바뀐 점

| | week7 | 프로젝트 |
|---|---|---|
| 클래스 | cube1, cube2 (Box 중심), tip | **cube (윗면 꼭짓점 4개)**, tip |
| Keypoint | 객체당 1개 | 4개 (`kpt_shape=[4, 3]`, tip은 1번만 사용) |
| 꼭짓점 순서 | — | 아무 순서로 클릭하면 도구가 정렬 (왼쪽 위에 가장 가까운 점 = 1번, 화면 시계 방향) |
| 출력 | 픽셀 좌표 | 픽셀 + **base_link xy (m) / yaw** (`cube_calibrate.py`로 보정) |
| augmentation | 회전 ±3° | 회전 0° (좌우 반전도 끔. 꼭짓점 번호 규칙과 어긋나므로) |
| train/val 분할 | 프레임 단위 무작위 | **촬영 세션 단위** (세션이 하나면 프레임 단위로 나누고 경고) |
| ROS 패키지 | week07_vision_control | `cube_vision` (+ `/vision/cube/pose`, `/vision/<class>/keypoints`) |

## 구성

```text
yolo/                          # Jetson에서는 ~/yolo 처럼 이 폴더를 그대로 복사해 실행 폴더로 쓴다
├── yolo_dataset_tool.py       # 촬영·라벨링·train/val 분할
├── yolo_finetune.py           # Jetson GPU 파인튜닝
├── yolo_pose_live.py          # 실시간 확인 (ROS 없이)
├── cube_calibrate.py          # 픽셀 -> base_link 보정 (큐브 윗면 높이 평면)
├── yolo11n-pose.pt            # 사전학습 가중치
├── cube_vision/               # ROS 2 패키지
│   ├── config/vision.yaml     # 클래스·카메라·학습·추론·보정 설정
│   ├── cube_vision/
│   │   ├── cube_geometry.py   # 꼭짓점 정렬, homography, 꼭짓점 -> 큐브 xy/yaw
│   │   ├── vision_common.py   # 설정, 카메라, 추론 결과 해석
│   │   ├── top_camera_publisher.py
│   │   └── yolo_object_detector.py
│   └── launch/cube_vision.launch.py
├── tests/                     # 카메라·ROS 없이 도는 단위 테스트
└── docs/                      # 7주차 원본 수업·실습 문서
```

## 순서

환경은 매번 `docs/week7_practice.md` 1절처럼 적용한다 (`~/week7`을 이 폴더 위치로 바꿔서).

### 1. 촬영·라벨링

```bash
python3 yolo_dataset_tool.py
```

한 장마다: Space(멈춤) → **cube** Box 드래그 → Space → 윗면 꼭짓점 4개를 아무 순서로 클릭(각각 Space)
→ **tip** Box → Space → tip 점 클릭 → Space(저장). 가려진 꼭짓점은 N(위치 미상).

- 화면에 번호(1~4)가 붙으면 정렬된 순서다. 큐브가 약 45° 돌아가 있을 때 번호가 갑자기 바뀌는 것은
  대칭 때문에 생기는 정상 동작이다.
- 꼭짓점은 **윗면** 모서리에 찍는다. 이미지 가장자리에서는 옆면이 보이니 헷갈리지 않게 확대해서 본다.
- 꼭짓점 3개만 알면 나머지 순서는 정해진다 (빠진 자리는 위치 미상). 2개 이하면 4개 모두 미상이 되고 Box만 학습한다.
- 이 도구를 한 번 실행한 것이 한 세션이다. **날짜·조명·카메라 노출을 바꿔 여러 세션**으로 찍어야
  val 점수를 믿을 수 있다.
- 찍을 장면: 시작 범위 전체(x 270~330 mm, y ±60 mm)와 목표 주변, yaw 0~90° 고르게(특히 45° 근처),
  그리퍼가 내려와 가리는 장면, 잡은 장면, 빈 작업판. 실물에서 scripted 정책을 돌리며 찍으면 실제 가려짐이 담긴다.

### 2. 학습

```bash
python3 yolo_finetune.py --epochs 1 --name environment_check   # 환경 확인
python3 yolo_finetune.py --name cube_pose                       # 본 학습
```

결과: `cube_vision/models/cube_pose_best.pt` + `.vision.json` (한 쌍).

### 3. 보정 (카메라를 고정한 뒤 한 번, 카메라를 움직이면 다시)

`vision.yaml`의 `calibration.points_m`을 작업판에 실제로 표시한 위치(base_link, m)로 바꾼 뒤:

```bash
python3 cube_calibrate.py
```

점마다 큐브 중심을 표시 위에 놓고 Space → 윗면 꼭짓점 4개 클릭 → Space. 끝나면 점별 오차, 변환한
큐브 한 변 길이(약 25 mm여야 함), RMS가 출력되고 `cube_vision/config/top_camera_calibration.yaml`에 저장된다.
RMS가 3 mm를 넘으면 큐브를 표시 중심에 정확히 놓았는지, 윗면 꼭짓점을 찍었는지 확인한다.

보정을 큐브 **윗면 높이**에서 하는 이유: 작업면 표시로 보정하면 25 mm 높은 윗면이 이미지 가장자리로 갈수록
바깥으로 밀려 보인다. 큐브를 표시 위에 놓고 윗면을 찍으면 이 높이 차이가 보정에 이미 들어간다.

### 4. 확인

```bash
python3 yolo_pose_live.py
```

꼭짓점 번호와 `x=… y=… mm yaw=…`가 화면에, 같은 값이 터미널에 나온다. 큐브를 표시한 위치에 놓고
실측과 비교해 **위치 오차와 yaw 오차**를 기록한다. 시뮬레이션은 위치 노이즈 2 mm, 고정 편향 1.5 mm,
yaw 노이즈 약 3°, 검출 실패 5%, 지연 0.1 s를 가정한다 (`Simulation/01_RobotLab_SAC_Original/config.yaml`의 `perception`).
실물 오차가 이보다 크면 시뮬레이션 값을 실측에 맞춰 올리고 정책을 다시 학습한다.

### 5. ROS 2

```bash
colcon build --base-paths cube_vision --symlink-install --packages-select cube_vision
source install/setup.bash
ros2 launch cube_vision cube_vision.launch.py python_executable:="$(command -v python3)"
```

| 토픽 | 형식 | 내용 |
|---|---|---|
| `/vision/cube/pose` | PoseStamped (`base_link`) | 큐브 중심 x, y (m), yaw (z축 회전, [-45°, 45°)). z는 측정값이 아니라 0. header.stamp = 촬영 시각 |
| `/vision/<class>/pixel` | PointStamped | 640×480 픽셀 (cube: 신뢰도 넘은 꼭짓점 평균, tip: 점) |
| `/vision/<class>/keypoints` | Float32MultiArray | `[x, y, conf] × 4` 픽셀 |
| `/vision/<class>/detected`, `confidence`, `bbox` | | week7과 같음 |

모델이나 보정 파일을 바꾸면 다시 빌드한다 (노드는 설치된 share 폴더의 파일을 읽는다).
꼭짓점이 3개 미만이거나 변환한 크기가 25 mm ±30%를 벗어나면 pose를 보내지 않는다.
제어 쪽은 시뮬레이션의 CubeTracker처럼 pose가 안 오는 동안 마지막 값을 쓰되 경과 시간(age)을 함께 본다.

## 테스트

카메라·ROS·Ultralytics 없이 numpy, OpenCV, PyYAML, pytest만으로 돈다.

```bash
python3 -m pytest -q tests
```
