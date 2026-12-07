# 학습 모델 저장 위치

`yolo_finetune.py`로 학습하면 다음 두 파일이 생성된다. 두 파일은 한 쌍으로 보관한다.

- cube_pose_best.pt
- cube_pose_best.vision.json  (클래스·점 기준·Keypoint 수·영상 크기 기록)

기록이 config/vision.yaml과 일치해야 도구와 ROS 노드가 모델을 불러온다.
모델을 만들거나 바꾼 뒤에는 패키지를 다시 빌드한다 (ROS 노드는 설치된 share 폴더의 모델을 읽는다).
사전학습 가중치 yolo11n-pose.pt는 yolo/ 최상위에 있으며 이 학습 결과와 다르다.


[촬영·라벨링·학습 순서](../../README.md) · [클래스와 추론 설정](../config/vision.yaml) · [학습 스크립트](../../yolo_finetune.py)
