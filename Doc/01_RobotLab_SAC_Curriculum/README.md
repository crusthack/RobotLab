# 01 · SAC Curriculum

01 학생의 재평가 기록은 [작업판 비교](../benchmark_01_02/README.md)에 있다. 현재 02의 12 mm 버전과 비교할 때는 [배포 정책 요약](../../README.md#검증-기록)을 사용한다. 아래는 모델 개발 기록이다.

특권 관측을 쓰는 RL 선생을 역방향 커리큘럼으로 학습하고, DAgger로 실물 관측만 쓰는 학생에게 증류한다. 그다음 critic만 특권 관측을 보는 비대칭 SAC로 학생을 더 학습한다. 규칙 기반 제어기는 학습에도 실행에도 쓰지 않는다.

| 정책 | 관측 | 시드 0~9 | 시드 0~99 | 영상 |
|---|---|---:|---:|---|
| 선생 `teacher_s13_v3` (policy_final) | 특권 (실제 큐브 상태, 접촉) | **10/10** | 96/100 | `simulation_teacher.mp4` |
| 학생 `asym_s13_v1` (policy_best) | 실물과 같음 (카메라 추정, 서보 값, 최근 4스텝) | **7/10** | 74/100 | `simulation_student.mp4` |

학생은 시드 100~299에서도 150/200으로, 합계 300회 중 224회(74.7%) 성공했다.

실물에 올릴 수 있는 것은 **학생**뿐이다. 선생은 시뮬레이션에서만 얻을 수 있는 정보를 보므로 증류의 정답과 critic 초기값 제공용이다. 실물 시연에는 `asym_s13_v1` policy_best를 쓴다.

두 정책 모두 작업면 접촉을 단단하게 고친 새 물리에서 학습했다. 이전 물리에서는 작업면이 물러 큐브가 최대 10 mm 넘게 꺼졌다. 이전 물리의 학생 `student_s13_v3`(시드 0~99 47/100)는 새 물리에서 40/100이다.

**학생 학습 경과 (새 물리, 시드 0~99)**

| 단계 | 정책 | 성공 |
|---|---|---:|
| DAgger 증류, 관측 4프레임 | `distill_s13_h4_long` | 56/100 |
| 대칭 SAC 미세조정 (actor·critic 모두 학생 관측) | `student_s13_v4` final | 19/100 (critic 발산) |
| **비대칭 SAC** (critic만 특권 관측, 선생 critic 이식) | `asym_s13_v1` best | **74/100** |

학생 영상에서 실패한 시드는 4, 6, 8이고 모두 시간 초과다. 시드 6과 8은 큐브를 목표까지 옮긴 뒤 놓다가 목표 밖으로 밀어냈다 (각각 17.6 mm, 10.1 mm 초과). 시드 4는 큐브를 들어 올린 단계(LIFTED)에서 시간이 끝났다. 종료 순간 큐브는 목표 안에 있었다. 100회 평가에서도 실패는 대부분 들어 올린 뒤(LIFTED)나 옮기는 중(CARRIED_TO_GOAL)에 나오고, 잡기 단계 실패는 2회뿐이다.

- 영상: `simulation_teacher.mp4` · `simulation_student.mp4` (둘 다 800×328, 20 fps, 1배속)
- [실험 기록](experiment_notes.md): 선생 커리큘럼·보상 수정, 작업면 물리 수정, 관측 이력 증류, 대칭 SAC의 critic 발산, 비대칭 SAC
- 회차별 평가: [선생 100회](results/teacher_s13_v3/eval100_final/evaluation_episodes.csv) · [학생 100회](results/asym_s13_v1/eval100_best/evaluation_episodes.csv) · [학생 시드 100~299](results/asym_s13_v1/eval200_seeds100-299_best/evaluation_episodes.csv) · [영상 회차 (선생)](results/teacher_s13_v3/video_trials.csv) · [영상 회차 (학생)](results/asym_s13_v1/video_trials.csv)
- 정책: [선생](policies/teacher_s13_v3_policy_final.zip) · [학생](policies/asym_s13_v1_policy_best.zip)
- [학습 소스](../../Simulation/01_RobotLab_SAC_Curriculum/README.md)

### 정책 파일

| 파일 | 내용 | SHA-256 |
|---|---|---|
| `policies/asym_s13_v1_policy_best.zip` | **실물 시연용 학생** (비대칭 SAC, 90만 스텝) | `f997b4f737f7a9fbf739335277d0fb675c140d60940c60db1756d84085084111` |
| `policies/teacher_s13_v3_policy_final.zip` | 선생 (새 물리) | `bb79a57bc4994fb45d1ff6e5b694b9b3048cfe56843bf06e63833387dee75c3b` |
| `policies/distill_s13_h4_long_policy_best.zip` | 증류 학생 (비대칭 SAC의 시작점) | `758d7652789c7c7398c207b2b5c08b28c00530b30dbb471bc38b13c85ee37fed` |
| `policies/teacher_s13_v2_policy_final.zip` | 이전 물리의 선생 (기록용) | `a93c979e7adba3772d0044790fc06bdc79986eb9d04c4d22d0c34a839d9df4ef` |
| `policies/student_s13_v3_policy_best.zip` | 이전 물리의 학생 (기록용) | `ba4e40d27a27199ed2e48e33c5ff4c569de28cd367ae463684e2a3ff5cded0fe` |

학생 정책 파일에는 관측 이력 길이(4)가 저장돼 있어 평가 도구와 실물 노드가 알아서 최근 4스텝을 쌓는다. 비대칭 SAC 학생 파일은 actor만 떼어 낸 일반 SAC 정책이라, 증류 학생과 같은 방식으로 읽는다. 정책의 `environment_version` 표기는 물리를 고친 뒤에도 `pick_place_v2`로 남아 있다. 재생과 평가는 학습 소스 폴더에서 한다.

~~~bash
cd Simulation/01_RobotLab_SAC_Curriculum
python -m pick_place.evaluate --policy ../../Doc/01_RobotLab_SAC_Curriculum/policies/asym_s13_v1_policy_best.zip --seeds 0-9
python -m pick_place.view --policy ../../Doc/01_RobotLab_SAC_Curriculum/policies/teacher_s13_v3_policy_final.zip --seeds 0-9
~~~

실물 팔에서는 ROS 2 노드에 같은 파일을 준다.

~~~bash
python -m pick_place.ros_node --ros-args -p policy:=../../Doc/01_RobotLab_SAC_Curriculum/policies/asym_s13_v1_policy_best.zip
~~~

### 시드별 범위 판정

[학생 범위 기록](seed_goal_ranges.csv)과 [선생 범위 기록](seed_goal_ranges_teacher.csv)에서 영상 10회의 종료 사유와 목표 경계를 함께 확인한다. final_goal_overrun_mm은 종료 순간 목표 정사각형의 X 또는 Y 경계를 가장 많이 넘은 거리(mm)이며 안쪽이면 0이다. first_goal_exit_s는 큐브가 완전히 들어왔다가 처음 다시 벗어난 시뮬레이션 시각이다. 빈칸은 해당 전환이 관측되지 않았다는 뜻이다.
