# 01 SAC Original

시뮬레이터에서 관측한 상태를 입력받아 SAC 정책이 집기 위치의 이동량과 그리퍼 동작을 결정한다. 기본 평가는 최종 학습 체크포인트인 policy_final.zip을 사용한다.

10회 모두 30초 제한으로 종료됐다. 시드 0은 목표까지 운반 단계에 도달했다.

시드 0~9 성공 횟수는 **0/10**이다.

- [10회 전체 시뮬레이션 영상](simulation.mp4)
- [회차별 CSV](results/evaluation_episodes.csv) · [요약 JSON](results/evaluation_summary.json) · [영상 회차와 정책 해시](results/video_trials.json)
- [학습 소스](../../Simulation/01_RobotLab_SAC_Original/README.md) · [복사용 실습 폴더](../../Model/01_RobotLab_SAC_Original/README.md)

### 시드별 범위 판정

[배포 정책을 재실행한 범위 기록](seed_goal_ranges.csv)에서 종료 사유와 목표 경계를 함께 확인한다. final_goal_overrun_mm은 종료 순간 목표 정사각형의 X 또는 Y 경계를 가장 많이 넘은 거리(mm)이며 안쪽이면 0이다. first_goal_exit_s는 큐브가 완전히 들어왔다가 처음 다시 벗어난 시뮬레이션 시각이다. 빈칸은 해당 전환이 관측되지 않았다는 뜻이다.
