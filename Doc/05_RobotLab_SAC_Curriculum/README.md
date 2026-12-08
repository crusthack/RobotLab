# 05 SAC Curriculum

특권 관측을 쓰는 RL 선생을 역방향 커리큘럼으로 학습하고, DAgger로 실물 관측만 쓰는 학생에게 증류한 뒤 SAC로 미세조정한다. 규칙 기반 제어기는 학습에도 실행에도 쓰지 않는다.

시드 0~9 성공 횟수:

| 정책 | 관측 | 시드 0~9 | 시드 0~99 | 영상 |
|---|---|---:|---:|---|
| 선생 `teacher_s13_v2` (policy_final) | 특권 (실제 큐브 상태, 접촉) | **10/10** | 98/100 | [10회 영상](simulation_teacher.mp4) |
| 학생 `student_s13_v3` (policy_best) | 실물과 같음 (카메라 추정, 서보 값) | **3/10** | 47/100 | [10회 영상](simulation_student.mp4) |

실물에 올릴 수 있는 것은 **학생**뿐이다. 선생은 시뮬레이션에서만 얻을 수 있는 정보를 보므로 증류의 정답 제공용이다. 학생 정책은 아직 최종이 아니다. 실물 탑캠(YOLO)의 인식 오차를 실측해 시뮬레이션 설정에 반영한 뒤 증류와 미세조정을 다시 할 예정이다.

학생 영상에서 성공한 시드는 4, 5, 8이다. 실패 7회는 모두 시간 초과다. 큐브를 목표 위로 옮긴 뒤 놓다가 목표 밖으로 밀어내는 경우가 많다 (시드 6: 54 mm, 시드 9: 44 mm 초과).

- 영상: [선생 10회](simulation_teacher.mp4) · [학생 10회](simulation_student.mp4) (학생 영상은 용량 때문에 해상도를 절반으로 줄였다)
- [실험 기록](experiment_notes.md): 첫 선생 학습의 실패 원인, 커리큘럼·보상 수정, 증류와 미세조정 경과
- 회차별 평가: [선생 100회](results/teacher_s13_v2/eval100_final/evaluation_episodes.csv) · [학생 100회](results/student_s13_v3/eval100_best/evaluation_episodes.csv) · [영상 회차 (선생)](results/teacher_s13_v2/video_trials.csv) · [영상 회차 (학생)](results/student_s13_v3/video_trials.csv)
- 정책: [선생](policies/teacher_s13_v2_policy_final.zip) · [학생](policies/student_s13_v3_policy_best.zip)
- [학습 소스](../../Simulation/05_RobotLab_SAC_Curriculum/README.md)

### 정책 파일

| 파일 | SHA-256 |
|---|---|
| `policies/teacher_s13_v2_policy_final.zip` | `a93c979e7adba3772d0044790fc06bdc79986eb9d04c4d22d0c34a839d9df4ef` |
| `policies/student_s13_v3_policy_best.zip` | `ba4e40d27a27199ed2e48e33c5ff4c569de28cd367ae463684e2a3ff5cded0fe` |

두 정책 모두 `environment_version: pick_place_v2`다. 재생과 평가는 학습 소스 폴더에서 한다.

~~~bash
cd Simulation/05_RobotLab_SAC_Curriculum
python -m pick_place.evaluate --policy ../../Doc/05_RobotLab_SAC_Curriculum/policies/student_s13_v3_policy_best.zip --seeds 0-9
python -m pick_place.view --policy ../../Doc/05_RobotLab_SAC_Curriculum/policies/teacher_s13_v2_policy_final.zip --seeds 0-9
~~~

### 시드별 범위 판정

[학생 범위 기록](seed_goal_ranges.csv)과 [선생 범위 기록](seed_goal_ranges_teacher.csv)에서 종료 사유와 목표 경계를 함께 확인한다. final_goal_overrun_mm은 종료 순간 목표 정사각형의 X 또는 Y 경계를 가장 많이 넘은 거리(mm)이며 안쪽이면 0이다. first_goal_exit_s는 큐브가 완전히 들어왔다가 처음 다시 벗어난 시뮬레이션 시각이다. 빈칸은 해당 전환이 관측되지 않았다는 뜻이다.
