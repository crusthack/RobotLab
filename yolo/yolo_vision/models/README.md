# Jetson에서 읽는 YOLO 모델

이 폴더에는 저장소의 기본 검출 가중치 `vision_pose_best.pt`와 그 가중치에 대응하는 `vision_pose_best.vision.json`이 들어 있다. JSON에는 클래스 순서, 각 클래스의 점 기준, 영상 크기(640×480)가 기록돼 있다. 현장 모델을 교체할 때는 학습 결과로 생성된 두 파일을 함께 배치한다.
