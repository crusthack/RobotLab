# Jetson에서 읽는 YOLO 모델

이 폴더에는 저장소의 기본 검출 가중치 `vision_pose_best.pt`와 그 가중치에 대응하는 `vision_pose_best.vision.json`이 들어 있다. JSON에는 클래스 순서, 각 클래스의 점 기준, 영상 크기(640×480)가 기록돼 있다. 현장 모델을 교체할 때는 학습 결과로 생성된 두 파일을 함께 배치한다.

| 파일 | 사용하는 단계 |
|---|---|
| `yolo/yolo11n-pose.pt` | 새 YOLO 학습을 시작할 때 읽는 초기 가중치 |
| 이 폴더의 `vision_pose_best.pt`와 `.vision.json` | 상단 카메라 검출 및 큐브 자세 계산 |
| `cube_vision/config/top_camera_calibration.yaml` (비전 작업 폴더 기준) | 해당 카메라 설치에서 측정한 픽셀을 작업판 좌표로 변환 |

Jetson의 `~/RobotLab/yolo`에서 기본 모델을 확인한다.

```bash
source ~/RobotLab/field_setup.bash yolo &&
ls -lh yolo_vision/models/vision_pose_best.{pt,vision.json}
```

[ONESHOT](../../../ONESHOT.md) 3절에서 대상 색상과 현장 보정을 확인한다. 새로 학습하면 `yolo_finetune.py`가 학습 결과의 `best.pt`를 이 폴더에 복사하고 JSON도 갱신한다. 기존 모델로 돌아갈 계획이라면 두 파일을 함께 보관한다. [촬영·학습·보정](../../README.md) · [Jetson 실행](../../../ONESHOT.md)
