# 04 Grasp Recovery

첫 집기 후 물체가 시작 영역에 남으면 다시 관측해 한 번 더 집는다. 두 시도는 한 회차의 30초 제한을 공유한다. 복합 조건 320회에서 기존 v3는 288회, 재집기 정책은 312회 성공했다.

시드 411003의 재집기 비교 영상에서는 두 번째 시도로 14.78초에 성공한다.

시드 0~9 성공 횟수는 **10/10**이다.

- [10회 전체 시뮬레이션 영상](simulation.mp4)
- [회차별 평가](evaluation.json)
- [재집기 비교 영상](experiment/recovery_example.mp4) · [복합 조건 평가 CSV](experiment/recovery/holdout.csv) · [실험 상세](experiment_notes.md) · [기존 v3 실험 보고서](experiment/v3_baseline/실험보고서.pdf)
- [학습 소스](../../Simulation/04_RobotLab_GraspRecovery/README.md) · [복사용 실습 폴더](../../Model/04_RobotLab_GraspRecovery/README.md)

### 시드별 범위 판정

[배포 정책을 재실행한 범위 기록](seed_goal_ranges.csv)에서 종료 사유와 목표 경계를 함께 확인한다. final_goal_overrun_mm은 종료 순간 목표 정사각형의 X 또는 Y 경계를 가장 많이 넘은 거리(mm)이며 안쪽이면 0이다. first_goal_exit_s는 큐브가 완전히 들어왔다가 처음 다시 벗어난 시뮬레이션 시각이다. 빈칸은 해당 전환이 관측되지 않았다는 뜻이다.
