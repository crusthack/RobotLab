# yolo — 탑 카메라 큐브 인식 (실물)

[구현 가이드 · 구성 요소와 처리 순서](구현_가이드.md)

팔 정책과 카메라를 함께 실행하는 순서는 [ONESHOT](../ONESHOT.md)에 있다. 이 문서는 큐브 검출·좌표 변환과 작업판 보정을 설명한다.

탑 카메라 영상에서 **YOLO Pose 검출기(`yolo_vision`)**로 큐브(`cube1`)의 Box를 찾고,
프로젝트 층(`cube_vision`)이 보정한 homography와 Box 안 색상 분할로 **로봇 base_link 기준 큐브 중심 xy와 yaw**를
계산한다. 이 출력은 시뮬레이션 perception의 `CubeDetection`(xy, yaw, 촬영 시각)과 같은 의미라서
01·02 중 선택한 팔 정책의 큐브 관측으로 쓴다. 두 정책 모두 같은 카메라 노드를 사용한다.

[비전 원리](docs/vision_concepts.md)와 [설치·촬영·학습 가이드](docs/vision_training.md)를 참고한다. Jetson 설치는 학습 가이드 1절부터 시작한다.

[큐브 박스·집게 오탐 개선 실험안](docs/라벨_개선_실험안.md)에는 촬영·라벨 기준과 팔 전체 클래스를 추가하는 비교 방법을 정리했다.

## 구조

```text
탑 카메라 ─▶ yolo_vision top_camera_publisher ─▶ /top_cam
                                              │
                cube_vision cube_pose_detector (yolo_vision YoloObjectDetector를 이어받음, 추론 1번)
                 ├─ yolo_vision 토픽 그대로: /vision/<class>/pixel·detected·confidence·bbox, /vision/debug_image
                 └─ cube1 Box 중심 ─(homography)─▶ xy,  Box 안 HSV 분할 윤곽 ─(homography + minAreaRect)─▶ yaw
                                              ▼
                                       /vision/cube/pose ─▶ 01 또는 02의 pick_place.ros_node
```

- **`yolo_vision/`** — 클래스·카메라·학습·추론 설정
  (`config/vision.yaml`)과 학습 모델(`models/vision_pose_best.pt` + `.vision.json`)의 기본 로드 위치가 이 패키지에 있다.
  촬영·학습 도구(`yolo_dataset_tool.py`, `yolo_finetune.py`, `yolo_pose_live.py`)도 이 패키지를 쓴다.
- **`cube_vision/`** — 프로젝트 층. 모델·클래스 설정을 따로 갖지 않고 yolo_vision 검출 결과에 보정과 yaw만 더한다.

```text
yolo/                          # Jetson의 ~/RobotLab/yolo
├── datasets/                  # baseline(기본), field_v2(현장), advanced(별도 기준점)
├── yolo_dataset_tool.py       # 촬영·라벨링·train/val 분할
├── yolo_finetune.py           # Jetson GPU 파인튜닝
├── yolo_pose_live.py          # 실시간 픽셀 검출 확인 (ROS 없이)
├── cube_calibrate.py          # 픽셀 -> base_link 보정, --check로 xy·yaw 실시간 확인 (ROS 없이)
├── yolo11n-pose.pt            # 사전학습 가중치
├── yolo_vision/               # 카메라 입력·픽셀 검출 ROS 2 패키지
│   ├── config/vision.yaml     # 클래스(cube1, cube2, tip)·카메라·학습·추론
│   ├── models/vision_pose_best.pt (+ .vision.json)
│   └── yolo_vision/           # vision_common, top_camera_publisher, yolo_object_detector
├── cube_vision/               # ROS 2 패키지 (프로젝트 층)
│   ├── config/cube_pose.yaml  # 대상 클래스, 큐브 크기, HSV 범위, 보정 위치
│   ├── cube_vision/
│   │   ├── cube_geometry.py   # 보정(homography), 색상 분할, Box -> 큐브 xy/yaw
│   │   └── cube_pose_detector.py
│   └── launch/cube_vision.launch.py
├── tests/                     # 카메라·ROS 없이 도는 단위 테스트
└── docs/                      # 비전 원리·데이터 수집·학습 안내
```

## xy와 yaw를 구하는 방법

- **xy**: yolo_vision 모델이 주는 `cube1` Box 중심 픽셀을 homography로 base_link에 옮긴다. 비스듬히 보이면 옆면까지
  Box에 들어가 Box 중심이 큐브 중심에서 조금 밀리는데, 보정도 같은 검출기로 하므로(아래 3단계) 이 밀림이
  보정에 함께 들어간다.
- **yaw**: yolo_vision 모델은 큐브당 점이 Box 중심 하나뿐이라 방향을 모른다. 그래서 Box 안에서 HSV 색상으로
  큐브 영역을 분할하고, 윤곽을 base_link 평면으로 옮겨 최소 외접 사각형의 변 방향을 yaw로 쓴다
  (90도 대칭이므로 [-45°, 45°)). 옆면이 보이는 이미지 가장자리에서는 사각형이 한쪽으로 늘어나 오차가
  커질 수 있으니 4단계에서 꼭 실측한다.
- 큐브가 안 보이거나, 색상 영역이 없거나, 윤곽 크기가 25 mm ±50%를 벗어나면 pose를 보내지 않는다.

## 순서

[ONESHOT 1~2절](../ONESHOT.md)에서 Jetson의 `~/RobotLab/.venv`와 ROS 패키지를 준비한다. 아래 블록은 새 Bash에서 각각 실행할 수 있다. `yolo`는 보정·학습용이고 `vision`은 빌드된 ROS 패키지까지 불러온다.

```bash
source ~/RobotLab/field_setup.bash yolo &&
ls -lh yolo_vision/models/vision_pose_best.{pt,vision.json}
```

### 1~2. 선택 사항 · 현장 사진으로 재학습

**기본 가중치로 실행하려면 3단계로 간다.** 시험 학습도 기존 배포 파일 두 개를 교체하므로 먼저 백업한다.

```bash
source ~/RobotLab/field_setup.bash yolo &&
mkdir -p ../outputs &&
backup=$(mktemp -d ../outputs/vision.XXXXXXXX) &&
cp yolo_vision/models/vision_pose_best.{pt,vision.json} "$backup/" &&
echo "$backup"
```

현재 현장 사진은 `datasets/field_v2`에 있다. 기본 데이터셋 `datasets/baseline`과 구분해 수집과 학습 모두에 경로를 명시한다. 추가로 촬영할 때만 Jetson 화면에서 다음을 실행한다.

```bash
source ~/RobotLab/field_setup.bash yolo &&
python yolo_dataset_tool.py --dataset-dir datasets/field_v2
```

`dataset.yaml`은 해당 파일 위치를 기준으로 `images/train`과 `images/val`을 찾는다. 아래 첫 명령은 원본 사진과 라벨로 분할을 다시 만든다. 분할이 확정된 경우에는 학습 블록만 실행한다. 학습이 끝나면 배포 모델이 변경된다.

```bash
source ~/RobotLab/field_setup.bash yolo &&
python yolo_dataset_tool.py --dataset-dir datasets/field_v2 --prepare-only
```

분할된 `field_v2`로 학습한다.

```bash
source ~/RobotLab/field_setup.bash yolo &&
python yolo_finetune.py --data datasets/field_v2/dataset.yaml --name field_pose
```

마지막 출력의 `Best checkpoint`는 학습 실행 폴더의 파일이고 `Installed model`은 카메라가 읽을 파일이다. 클래스 이름·순서와 점 기준을 바꾸면 데이터 라벨과 모델을 함께 갱신한다. 사용하려는 클래스가 `cube_vision/config/cube_pose.yaml`의 `target_class`와 일치하는지도 확인한다. [라벨링 키와 학습 옵션](docs/vision_training.md)

찍을 장면: 시작 범위 전체(x 270~330 mm, y ±60 mm)와 목표 주변, 여러 yaw, 그리퍼가 내려와 가리는 장면,
잡은 장면, 빈 작업판. 날짜·조명을 바꿔 여러 번 찍는다.

### 3. 보정 (카메라를 고정한 뒤 한 번, 카메라를 움직이면 다시)

카메라를 사용하는 ROS 노드를 종료하고 Jetson 데스크톱에서 실행한다. 기존 보정을 유지하려면 먼저 4단계로 확인한다. 보정점은 작업판 체커보드(600×600 mm, 한 칸 60 mm)의 **칸 꼭짓점**이다. 빨간 점이 base_link
(270, 0) mm이고, 시작 범위 모서리 (270, ±60)·(330, ±60)과 목표 중심 (390, 0)이 모두 칸 꼭짓점이다
(`cube_pose.yaml`의 `board`, `calibration.points_cells`).

```bash
source ~/RobotLab/field_setup.bash yolo &&
python3 cube_calibrate.py
```

- 터미널이 점마다 "큐브 중심을 빨간 점 앞으로 1칸, 왼쪽 1칸 꼭짓점에 놓고…"처럼 안내한다. 앞 = 로봇에서 멀어지는 쪽,
  왼쪽 = 로봇 뒤에서 앞을 볼 때 왼쪽이다. 큐브 중심을 네 칸이 만나는 점 위에 놓고 **변을 칸 선에 나란히**(yaw 0)
  둔 뒤 Space를 누른다. YOLO Box 중심을 `calibration.frames`(15) 프레임 모아 중앙값을 대응점으로 쓴다.
- 4점을 기록한 뒤부터는 다음 꼭짓점의 예상 위치를 화면에 노란 원으로 그린다.
- 이미 기록한 점과 픽셀이 거의 같으면(큐브를 옮기지 않음), 또는 예상 위치에서 20 mm 넘게 벗어나면(다른 꼭짓점)
  받지 않는다. 확실하면 F로 검사 없이 받는다.
- 끝나면 점별 오차, 분할한 윤곽 크기(약 25 mm), yaw(약 0°), RMS가 출력된다. RMS가 3 mm 이하일 때만
  `cube_vision/config/top_camera_calibration.yaml`에 저장한다(`--force`로 강제 저장). 넘으면 `<- check` 점을
  확인하고 다시 실행한다.

### 4. 확인

```bash
source ~/RobotLab/field_setup.bash yolo &&
python3 cube_calibrate.py --check
```

분할 윤곽, `base=(…)mm yaw=… mask=…`와 가장 가까운 칸 꼭짓점과의 차이(`corner red dot + 1 fwd: dx … dy … mm`)가
화면과 터미널에 나온다. 큐브를 칸 꼭짓점(특히 시작 범위 모서리)에 yaw 0°·30°·45°로 놓고 **dx, dy와 yaw 오차**를 기록한다.

- 윤곽이 큐브를 다 덮지 않거나 배경이 섞이면 `cube_pose.yaml`의 `segmentation.hsv_ranges`를 조정한다
  (OpenCV HSV: H 0~179). 다른 색 큐브를 쓰면 `target_class`와 함께 바꾼다.
- 시뮬레이션은 위치 노이즈 2 mm, 고정 편향 1.5 mm, yaw 노이즈 약 3°, 검출 실패 5%, 지연 0.1 s를 가정한다
  (`Simulation/01_RobotLab_SAC_Curriculum/config.yaml`의 `perception`). 실물 오차가 이보다 크면
  시뮬레이션 값을 실측에 맞춰 올리고 정책을 다시 학습한다.

### 5. ROS 2

[ONESHOT 2-2절](../ONESHOT.md)에서 빌드를 마쳤으면 바로 실행한다. 터미널 A에서 아래 블록을 실행한 채로 둔다.

```bash
source ~/RobotLab/field_setup.bash vision &&
env -u DISPLAY ros2 launch cube_vision cube_vision.launch.py \
  python_executable:="$(command -v python3)" \
  config_path:="$PWD/yolo_vision/config/vision.yaml" \
  model_path:="$PWD/yolo_vision/models/vision_pose_best.pt" \
  cube_config_path:="$PWD/cube_vision/config/cube_pose.yaml" \
  calibration_path:="$PWD/cube_vision/config/top_camera_calibration.yaml"
```

새 터미널 C에서 메시지를 확인한다.

```bash
source ~/RobotLab/field_setup.bash vision &&
timeout 5s ros2 topic echo --once /vision/cube/pose
```

launch는 yolo_vision의 `top_camera_publisher`와 `cube_pose_detector`를 띄운다. yolo_vision의 `yolo_object_detector`를
따로 띄우지 않는다 (`cube_pose_detector`가 같은 토픽을 내므로 함께 띄우면 추론이 두 번 돈다).

| 토픽 | 형식 | 내용 |
|---|---|---|
| `/vision/cube/pose` | PoseStamped (`base_link`) | `cube1` 중심 x, y (m), yaw (z축 회전, [-45°, 45°)). z는 측정값이 아니라 0. header.stamp = 촬영 시각 |
| `/vision/<class>/pixel`, `detected`, `confidence`, `bbox` | | yolo_vision과 같음 (cube1, cube2, tip) |
| `/vision/debug_image` | Image | yolo_vision 표시 + 분할 윤곽, pose 또는 pose를 못 낸 이유 |

위 명령은 네 파일의 경로를 직접 지정한다. 설정·보정·모델 교체 후에는 A를 재시작한다. 패키지나 launch 파일이 바뀌었다면 다시 빌드한다.
제어 쪽은 시뮬레이션의 CubeTracker처럼 pose가 안 오는 동안 마지막 값을 쓰되 경과 시간(age)을 함께 본다.

## 테스트

카메라·ROS·Ultralytics 없이 numpy, OpenCV, PyYAML, pytest만으로 돈다.

```bash
source ~/RobotLab/field_setup.bash yolo &&
python3 -m pytest -q tests
```
