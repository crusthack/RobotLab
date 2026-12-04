# 02 SAC Placement

기존 SAC 정책에서 이어서 학습한 뒤 목표 영역에 놓는 성능을 비교해 policy_best.zip을 선택했다. 실습본은 이 체크포인트를 사용한다.

영상에서 성공한 시드는 0, 1, 3, 7, 9이다.

시드 0~9 성공 횟수는 **5/10**이다.

- [10회 전체 시뮬레이션 영상](simulation.mp4)
- [회차별 CSV](results/evaluation_episodes.csv) · [요약 JSON](results/evaluation_summary.json) · [영상 회차와 정책 해시](results/video_trials.json)
- [학습 소스](../../Simulation/02_RobotLab_SAC_Placement/README.md) · [복사용 실습 폴더](../../Model/02_RobotLab_SAC_Placement/README.md)

### 시드별 범위 판정

[배포 정책을 재실행한 범위 기록](seed_goal_ranges.csv)에서 종료 사유와 목표 경계를 함께 확인한다. final_goal_overrun_mm은 종료 순간 목표 정사각형의 X 또는 Y 경계를 가장 많이 넘은 거리(mm)이며 안쪽이면 0이다. first_goal_exit_s는 큐브가 완전히 들어왔다가 처음 다시 벗어난 시뮬레이션 시각이다. 빈칸은 해당 전환이 관측되지 않았다는 뜻이다.
