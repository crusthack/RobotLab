# 모델별 문서와 영상

영상은 MuJoCo 시뮬레이션 녹화본이다. 성공 횟수는 각 모델의 지정 시드 0~9 기준이다.

| 모델 | 모델 설명·평가 기록 | 시연 영상 | 성공 |
|---|---|---|---:|
| 01 SAC Original | [모델 설명](01_RobotLab_SAC_Original/README.md) | [10회 영상](01_RobotLab_SAC_Original/simulation.mp4) | 0/10 |
| 02 SAC Placement | [모델 설명](02_RobotLab_SAC_Placement/README.md) | [10회 영상](02_RobotLab_SAC_Placement/simulation.mp4) | 5/10 |
| 03 Pose Guided Grasp | [모델 설명](03_RobotLab_PoseGuidedGrasp/README.md) | [10회 영상](03_RobotLab_PoseGuidedGrasp/simulation.mp4) | 10/10 |
| 04 Grasp Recovery | [모델 설명](04_RobotLab_GraspRecovery/README.md) | [10회 영상](04_RobotLab_GraspRecovery/simulation.mp4) | 10/10 |
| 05 SAC Curriculum (학생) | [모델 설명](05_RobotLab_SAC_Curriculum/README.md) | [10회 영상](05_RobotLab_SAC_Curriculum/simulation_student.mp4) | 7/10 |


04번의 [재집기 비교 영상](04_RobotLab_GraspRecovery/experiment/recovery_example.mp4)은 같은 시드에서 한 번 더 집는 동작을 보여준다. [복합 조건 시험](04_RobotLab_GraspRecovery/experiment/recovery/holdout.csv)은 카메라·질량·마찰을 함께 변화시킨 별도 기록이다.

05번은 실물 관측만 쓰는 학생 정책(비대칭 SAC `asym_s13_v1`)의 결과다. 시드 0~99에서는 74/100이다. 학생에게 정답을 주는 특권 관측 선생은 [10회 영상](05_RobotLab_SAC_Curriculum/simulation_teacher.mp4)에서 10/10이지만 실물에는 올릴 수 없다. 카메라 인식 오차는 아직 실측값이 아니라 가정한 값으로 학습했다.
