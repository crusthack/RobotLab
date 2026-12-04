# 03 Pose Guided Grasp

큐브의 위치와 방향에 따라 집기 오프셋과 높이를 선택하고, 운반 중 다시 관측한 위치로 목적지를 보정한다. 최종 정책은 policy.json에 저장된다.

채택용 40회 비교에서 기존 정책은 39회, 후보 정책은 40회 성공했다. 아래 영상은 별도로 실행한 지정 시드 10회다.

시드 0~9 성공 횟수는 **10/10**이다.

- [10회 전체 시뮬레이션 영상](simulation.mp4)
- [회차별 평가](evaluation.json)
- [학습 및 후보 비교 기록](learning/comparison.json)
- [학습 소스](../../Simulation/03_RobotLab_PoseGuidedGrasp/README.md) · [복사용 실습 폴더](../../Model/03_RobotLab_PoseGuidedGrasp/README.md)

### 시드별 범위 판정

[배포 정책을 재실행한 범위 기록](seed_goal_ranges.csv)에서 종료 사유와 목표 경계를 함께 확인한다. final_goal_overrun_mm은 종료 순간 목표 정사각형의 X 또는 Y 경계를 가장 많이 넘은 거리(mm)이며 안쪽이면 0이다. first_goal_exit_s는 큐브가 완전히 들어왔다가 처음 다시 벗어난 시뮬레이션 시각이다. 빈칸은 해당 전환이 관측되지 않았다는 뜻이다.
