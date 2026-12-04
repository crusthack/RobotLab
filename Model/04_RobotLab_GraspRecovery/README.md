# RobotLab GraspRecovery

실행 정책은 [policy.json](policies/policy.json)이다. 배포본의 시드 0~9 검증 결과는 **10/10**이다.

이 폴더 전체를 x86-64 Ubuntu 또는 Windows의 Ubuntu WSL에 복사한다. USB로 옮길 때도 runtime과 models를 포함한다. CPU용 Python 3.11과 추론 라이브러리가 들어 있다.

모델 폴더를 쓰기 가능한 위치에 복사하고 아래 명령을 Ubuntu 터미널에서 한 줄씩 실행한다. 영상 녹화에는 EGL/OpenGL 환경이 필요하다.

WSLg에서 녹화를 시작하면 `RobotLab recording` 창에 저장 중인 프레임이 표시된다. 창에서 `q` 또는 `Esc`를 누르면 창만 닫히고 녹화는 계속된다. 창 없이 녹화하려면 녹화 명령 끝에 `--no-preview`를 추가한다.


## WSL에서 명령을 직접 실행하기

탐색기에서 이 모델 폴더를 선택하고 Ctrl+Shift+C로 경로를 복사한다. Ubuntu에서 첫 줄을 실행한 뒤 경로를 붙여넣는다.

```bash
IFS= read -r -p '복사한 Windows 모델 폴더 경로: ' model_win
cd -- "$(wslpath -u "${model_win//\"/}")"
```

첫 사용 시 아래 명령으로 동봉 런타임을 WSL 홈의 새 디렉터리에 푼다. 각 줄이 성공하면 다음 줄을 실행한다. 같은 터미널에서는 이후 평가·녹화 명령만 반복하면 된다.

```bash
runtime_dir=$(mktemp -d "$HOME/robotlab-runtime-XXXXXXXX")
cat runtime/linux-x86_64.part* > "$runtime_dir/bundle.tgz"
printf '%s  %s\n' "$(cat runtime/sha256)" "$runtime_dir/bundle.tgz" | sha256sum -c -  # OK가 나온 뒤 다음 줄 실행
tar -xzf "$runtime_dir/bundle.tgz" -C "$runtime_dir"
py="$runtime_dir/bin/python3.11"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export MUJOCO_GL=egl
"$py" -Es -m grasp.evaluate_headless  # 시드 0~9 평가와 결과 저장
"$py" -Es -m grasp.evaluate  # 같은 정책으로 10회 영상 녹화
```

시뮬레이션 영상 경로는 실행 후 출력된다. 배포 정책의 기존 영상 경로(저장소 기준)는 `Doc/04_RobotLab_GraspRecovery/simulation.mp4`다.

## 현장 실습 · 사진 8장으로 보정하고 위치 확인하기

**권장 수량은 빈 작업판 1장과 큐브 사진 7장, 총 8장**이다. 배정 색 하나로 검사하는 예다. 세 색을 모두 확인하려면 같은 기준점에서 나머지 두 색을 한 장씩 추가해 10장으로 시작한다. 이 수량은 카메라 내부 행렬 `K`와 왜곡 계수를 이미 확보한 경우의 외부 보정·검증용이다. 내부 보정값이 없으면 먼저 수업 장비의 보정 파일을 받거나 해당 카메라·해상도에서 별도로 내부 보정을 수행한다.

### 1. 카메라를 고정하고 터미널 두 개 열기

모터 구동을 해제하고 로봇 팔을 작업판이 보이는 준비 자세에 둔다. 상단 카메라를 작업판에 가깝게 수직으로 고정하고 **시작 영역 네 모서리와 목표 정사각형**이 한 화면에 보이게 한다. 실제 사용할 조명·해상도·초점을 유지한다. 반사가 심하면 촬영 전에 조명을 조정한다.

두 터미널 모두 이 모델의 README가 있는 폴더에서 시작한다. **A는 ROS 수집용**으로 ROS 2와 cv_bridge가 준비된 시스템 Python을 쓴다. **B는 계산용**으로 앞 절에서 설정한 `"$py"`를 쓴다. 아래 예시의 `captures/session01`은 이번 실습의 새 폴더다. 다시 찍을 때는 두 터미널 모두에서 같은 새 이름을 사용한다.

### 2. 빈 작업판과 기준점 큐브, 두 장부터 찍기

터미널 A에서 카메라와 관절 상태 발행기가 켜져 있는지 확인한다. 토픽 이름이 다르면 촬영 명령에 `--image 실제영상토픽 --joints 실제관절토픽`을 추가한다.

```bash
ros2 topic list -t  # /top_cam은 sensor_msgs/msg/Image, /joint_states는 sensor_msgs/msg/JointState인지 확인
session=captures/session01
python3 -m field.ros_snapshot "$session/board"  # 큐브를 치우고 표시점이 보이는 작업판 1장 촬영
```

이제 25 mm 큐브 **중심**을 빨간 표시점 (0.270, 0.000) m에 놓는다. 손을 빼고 큐브가 멈춘 뒤 다음 줄을 실행한다.

```bash
python3 -m field.ros_snapshot "$session/reference"  # 기준점의 큐브와 같은 시각대의 관절값 저장
ls "$session/board" "$session/reference"  # 각 폴더에 frame.png와 joints.json이 있는지 확인
```

`board/frame.png`에서 작업판 기준점이 식별되고 `reference/frame.png`에서 큐브 윗면 네 모서리가 선명하면 계속한다. 15초 뒤 수집이 종료되고 파일이 없으면 두 토픽과 시각 동기화를 확인한다. 수집기는 메시지 나이 각각 250 ms 이내, 두 메시지 시각 차이 100 ms 이내인 쌍을 사용한다.

### 3. 현장 카메라 설정 입력하기

터미널 B에서 다음을 실행한다. `session`은 터미널마다 따로 설정해야 한다.

```bash
session=captures/session01
cp -n config/camera_site.template.json "$session/site.json"  # 현장 설정 사본 생성
cat "$session/reference/joints.json"  # 저장된 카메라 frame_id 확인
nano "$session/site.json"  # 실제 카메라와 작업판 값 입력
```

| 설정 항목 | 어디서 값을 구하나 |
|---|---|
| `frame_id`, `image_size` | 저장된 frame_id와 원본 PNG의 [너비, 높이] 픽셀값을 사용한다. |
| `K`, `distortion` | 같은 카메라·해상도·크롭에 대응하는 내부 보정값을 사용한다. K는 3×3 배열이다. |
| `roi_polygon_px` | 원본 사진에서 작업판 영역 꼭짓점의 [u,v]를 둘레 순서로 기록한다. |
| `hsv_ranges`, `area_limits` | 현장 조명에서 큐브 윗면의 OpenCV HSV 범위를 `[[하한,상한], …]`으로, 허용 윤곽 면적을 `[최소,최대]` 픽셀²로 입력한다. |
| `base_from_camera`, `max_reprojection_px` | 같은 설치에서 검증한 4×4 외부 변환이 있으면 입력한다. 새 변환은 4단계에서 구한다. 윗면 자세 추정의 허용 재투영 오차는 실측에 맞춰 픽셀 단위로 입력한다. |

### 4. 작업판 기준점으로 외부 변환 계산하기

검증된 외부 변환을 이미 입력했다면 터미널 B에서 `calibration="$session/site.json"`을 실행하고 5단계로 간다. 새로 계산하는 경우 아래 순서를 따른다.

1. 원본 크기로 `board/frame.png`를 열어 실제 위치를 아는 점을 화면 전체에 분산해 고른다. **보정용 4점 이상, 검증용 별도 2점 이상**이다. 6점 모두 보이면 작업판 사진 한 장으로 충분하다.
2. 각 점마다 로봇 `base_link` 기준 [X,Y,Z]를 **m**로, 대응하는 원본 픽셀 [u,v]를 **px**로 적는다. 이미지 편집기의 커서 좌표를 읽을 때 왼쪽 위가 (0,0)이고 오른쪽이 +u, 아래가 +v다. 체커 한 칸은 0.060 m이고 빨간 표시점은 X=0.270, Y=0.000 m다. Z는 해당 표시점의 실제 높이를 쓴다.
3. 터미널 B에서 `nano "$session/points.json"`을 열어 `{"fit": [], "check": []}` 형태로 작성한다. 각 배열에 한 점당 **숫자 다섯 개**로 된 `[X,Y,Z,u,v]` 행을 넣는다. 보정에 쓴 점은 검증점에서 제외한다.

```bash
IFS= read -r -p '독립 검증점의 허용 재투영 오차(px): ' max_px
calibration="$session/calibrated.json"
"$py" -Es -m field.field_calibrate "$session/site.json" "$session/points.json" "$calibration" --max-check-px "$max_px"  # 외부 변환 추정 및 별도 점 검사
```

검증점 오차가 허용값 이내여야 새 보정 파일이 생성된다. 초과하면 점의 대응 순서, m/mm 단위, 픽셀 좌표, 카메라 해상도를 확인한다. 출력 파일이 이미 있다면 새 이름으로 실행한다.

### 5. 빨간 기준점에서 축별 오차 확인하기

터미널 B에서 **2단계에 촬영한 큐브 사진**을 사용한다. 여기서 쓰는 입력은 `reference` 폴더다.

```bash
sample="$session/reference"
"$py" -Es -m field.field_observe "$sample" "$calibration" --reference-xy 0.270 0.000  # 기준점 대비 X·Y 오차를 mm로 출력하고 state.json 저장
```

`xy_error_mm`는 **검출 좌표 − 실측 좌표**다. 예를 들어 `[2,-1]`이면 X를 2 mm 크게, Y를 1 mm 작게 읽은 것이다. 이는 출력 해석 예시다. 합격 여부는 실습에서 정한 허용 오차로 판단한다. 오차가 수 cm이거나 축이 뒤바뀌면 3·4단계를 확인한다. 윗면이 검출되지 않으면 손·반사·ROI·HSV·면적 설정부터 확인한다. 같은 색 사각형이 여럿이면 모델은 관측을 거부할 수 있다.

### 6. 나머지 6장을 찍고 모서리·목표에서도 확인하기

아래 표의 **각 행마다** 터미널 A에서 큐브를 놓고 한 장 촬영한 뒤, 터미널 B에서 같은 이름과 기준 좌표로 검사한다. 중심이 표시에서 벗어났다면 실제 측정값을 사용한다.

| 샘플 이름 | 중심 X (m) | 중심 Y (m) | 배치 |
|---|---:|---:|---|
| corner_1 | 0.270 | −0.060 | 시작 영역 모서리 |
| corner_2 | 0.270 | +0.060 | 시작 영역 모서리 |
| corner_3 | 0.330 | −0.060 | 시작 영역 모서리 |
| corner_4 | 0.330 | +0.060 | 시작 영역 모서리 |
| goal | 0.390 | 0.000 | 목표 중심 |
| goal_rotated | 0.390 | 0.000 | 같은 중심에서 약 30° 회전 |

첫 행을 찍는 터미널 A 명령이다. 다른 행도 마지막 폴더 이름을 표에 맞게 바꿔 실행한다.

```bash
python3 -m field.ros_snapshot "$session/corner_1"  # 첫 모서리의 영상·관절값 수집
```

터미널 B에서 같은 행을 검사한다.

```bash
"$py" -Es -m field.field_observe "$session/corner_1" "$calibration" --reference-xy 0.270 -0.060  # 첫 모서리 오차 계산
```

행마다 샘플 이름·색·실측 XY·검출 XY·`xy_error_mm`·`yaw`를 기록한다. 목표의 두 사진에서는 중심은 유지되고 방향만 변하는지 확인한다. 정사각형 윗면의 방향은 90° 주기로 비교한다. 세 색을 쓸 때는 기준점에 한 색씩 놓고 같은 검사를 추가한다. 카메라를 움직이거나 해상도·크롭을 바꾸면 기준점부터 재확인한다.

### 7. 무구동 경로 확인 후 첫 실습

빈 그리퍼가 열린 준비 자세이고 큐브가 시작 범위에 있을 때의 샘플을 쓴다. 담당자가 승인한 장비의 관절·손끝·속도 제한을 `site_limits.json`에 준비한다. 수업 예제 X 상한은 0.350 m이고 목표는 0.390 m라서 예제 설정에서는 경로가 거부된다.

```bash
"$py" -Es -m field.field_checks  # 모의 드라이버로 센서 오류·정지·해제 처리 확인
"$py" -Es -m field.field_preflight --limits site_limits.json --state "$sample/state.json"  # 실측 상태의 단계별 IK·시간·한계 검사
echo "$?"  # 직전 경로 검사 결과. 0은 통과, 1은 거부
```

실물 시험에서는 장비별 드라이버가 실시간 카메라·관절 상태를 공급하고 `field.robot_bridge.run_trial`의 명령을 수행한다. 저장한 샘플은 좌표·경로 점검용이다. 모터 정지와 명령 차단을 확인한 뒤 큐브 없이 저속 점검 → 고정 큐브 → 무작위 큐브 순으로 진행한다.

04번은 첫 시도 후 시작 영역 근처에 큐브가 다시 보이면 새 관측으로 재집기 조건을 확인한다. 첫 시도와 재집기는 같은 30초 제한을 공유한다. [실물 실습 순서와 기록표](field/실물_실습안내.md)

**실습 판정 기록** · 목표 중심 (0.390, 0.000) m, 한 변 50 mm. 회차별로 시작 XY·yaw, 집기·들기·운반·완전 해제 여부, 목표 안 연속 유지 시간과 종료 사유를 적는다. 성공 조건은 30초 이내에 큐브 밑면 전체가 목표 안에서 연속 2초 유지되는 것이다. 공식 실물 검사는 동일 설정으로 4회 진행한다.
