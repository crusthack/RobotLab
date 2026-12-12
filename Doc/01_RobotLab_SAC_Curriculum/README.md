# 01 · SAC Curriculum

01 학생의 재평가 기록은 [작업판 비교](../benchmark_01_02/README.md)에 있다. 현재 02의 12 mm 버전과 비교할 때는 [배포 정책 요약](../../README.md#검증-기록)을 사용한다. 아래는 모델 개발 기록이다.

특권 관측을 쓰는 RL 선생을 역방향 커리큘럼으로 학습하고, DAgger로 실물 관측만 쓰는 학생에게 증류한다. 그다음 critic만 특권 관측을 보는 비대칭 SAC로 학생을 더 학습한다. 규칙 기반 제어기는 학습에도 실행에도 쓰지 않는다.

| 정책 | 관측 | 시드 0~9 | 시드 0~99 | 영상 |
|---|---|---:|---:|---|
| **선생 `teacher_s13_v4_long` (policy_final), 끌기 판정·드라이버 속도 제한** | 특권 (실제 큐브 상태, 접촉) | | **97/100** | |
| **학생 `asym_s13_v4l` (policy_best), 끌기 판정·드라이버 속도 제한** | 실물과 같음 (카메라 추정, 서보 값, 최근 4스텝) | **10/10** | **81/100** | |
| 선생 `teacher_s13_v3` (policy_final), 이전 판정 | 특권 | 10/10 | 96/100 | `simulation_teacher.mp4` |
| 학생 `asym_s13_v2_speed` (policy_final), 이전 판정 | 실물과 같음 | 8/10 | 82/100 | `simulation_student.mp4` |
| 학생 `asym_s13_v1` (policy_best), 이전 판정, 제한 없음 | 위와 같음 | 7/10 | 74/100 | (이전 영상, 커밋 이력) |

학생 `asym_s13_v4l`은 시드 100~299에서 155/200으로, 합계 300회 중 236회(78.7%) 성공했다. 이전 판정의 v2_speed(248/300)보다 숫자는 조금 낮지만, v2_speed는 큐브를 작업면에 끌어서 옮기므로 새 판정에서는 시드 0~19 모두 `cube_dragged`로 실패한다. 영상 두 개는 이전 판정의 선생 v3와 학생 v2_speed 기록이다.

실물에 올릴 수 있는 것은 **학생**뿐이다. 선생은 시뮬레이션에서만 얻을 수 있는 정보를 보므로 증류의 정답과 critic 초기값 제공용이다. 실물 시연에는 `asym_s13_v4l` policy_best를 쓴다(아래).

### 새 학생 `asym_s13_v4l` (2026-12-11)

`teacher_s13_v4_long` final을 정답으로 DAgger 증류(16라운드 × 96회, 관측 4프레임)를 한 뒤, 증류 best에서 비대칭 SAC를 100만 스텝 더 했다(선생 critic 이식, 선생 actor로 BC 가중치 0.4, 3h48m). 평가는 모두 새 판정·속도 제한 아래 공식 시작 조건이다.

| 정책 | 시드 0~99 | 시드 100~299 | 합계 | `cube_dragged` | 시간 초과 | 성공 시간 중앙값 |
|---|---:|---:|---:|---:|---:|---:|
| 증류 `distill_s13_v4l` best (16라운드, 검증 85%) | 75/100 | 155/200 | 230/300 (76.7%) | 48 | 21 | 4.70 s |
| **비대칭 SAC `asym_s13_v4l` best (30만 스텝, 검증 90%)** | **81/100** | **155/200** | **236/300 (78.7%)** | 42 | 22 | 4.75 s |
| 비대칭 SAC `asym_s13_v4l` final (100만 스텝) | 71/100 | 147/200 | 218/300 (72.7%) | 74 | 8 | 4.65 s |
| 참고: 선생 `teacher_s13_v4_long` final (특권 관측) | 97/100 | | | 1 | 2 | 4.75 s |

- **들어서 옮긴다.** 시드 0~99 best에서 쥔 뒤 작업면에서 미끄러진 거리 중앙값 3 mm(v2_speed 53 mm), 쥔 동안 최고 높이 중앙값 36 mm(v2_speed 7 mm), 이동의 절반 넘게 끈 회차 5/100(v2_speed 35/48). 작업면 접촉력 회차 최대값 중앙값 56 N, 상위 10% 125 N으로 선생(56 N, 126 N)과 같다.
- **비대칭 SAC 이득은 작다.** best는 증류보다 6회 많을 뿐이고, final은 오히려 떨어졌다. 학습 중 critic 손실이 4.6(10만 스텝)에서 38(88만 스텝)로 계속 커졌다(v2_speed 학습은 4–9). 검증은 30만 스텝 90% 이후 55–80%를 오갔다.
- **남은 실패는 대부분 대각선 들기다.** `cube_dragged` 실패는 거의 다 쥔 직후 1.5–2.5 s, LIFTED 단계에서 난다. 실패 19회 중 작업면에 붙여(<2 mm) 끈 회차는 3–4회뿐이고, 나머지는 25–48 mm까지 들었다. 수직으로 먼저 들지 않고 목표 쪽으로 움직이며 들어서, 15 mm 아래에서 수평 30 mm를 넘긴 것이다. 선생은 먼저 높이 들어 이 판정에 거의 걸리지 않는다.
- **증류를 더 오래·크게 해도 나아지지 않았다.** 학습량을 늘리거나 망을 키운 세 가지 비교(시드 0~299 226, 198, 214)는 모두 이 학생보다 낮았다. 남은 실패는 선생이 실제 접촉을 보고 다시 잡는 상태처럼, 학생이 볼 수 없는 잡기 품질이 필요한 상태에서 난다([실험 기록 14절](experiment_notes.md#14-증류-개선-비교와-실패-원인-2026-12-12)).
- 기록: [best 100회](results/asym_s13_v4l/eval100_best/evaluation_episodes.csv) · [best 시드 100~299](results/asym_s13_v4l/eval200_seeds100-299_best/evaluation_episodes.csv) · [검증 경과](results/asym_s13_v4l/validation_history.csv) · [끌기 지표](results/asym_s13_v4l/drag_metrics/summary.txt) · [증류 기록](results/distill_s13_v4l/)

### 끌기 판정과 새 선생 (2026-12-11)

v3 선생은 큐브를 쥔 뒤 이동 거리의 절반가량을 작업면에 붙여 끌다가 목표 위에서만 5 mm를 넘겨 성공했다. 판정을 바꿔 목표 위에서 밑면 15 mm 이상이어야 운반으로 인정하고, 운반 전에 로봇이 닿은 채 15 mm 아래에서 큐브가 30 mm 넘게 움직이면 실패(`cube_dragged`)로 했다. 같은 설정으로 350만 스텝 학습한 `teacher_s13_v4_long` final은 속도 제한 아래 시드 0–99에서 97/100이고, 끈 거리 중앙값은 53 → 3 mm, 쥔 동안 최고 높이 중앙값은 7 → 36 mm다. v3와 이전 학생들은 새 판정에서 모두 끌기로 실패하므로, 학생을 이 선생으로 다시 만들었다(위 `asym_s13_v4l`). 자세한 내용은 [실험 기록 12절](experiment_notes.md#12-끌기-판정과-선생-teacher_s13_v4_long-2026-12-1011).

### 실물 드라이버 속도 제한 (2026-12-10)

실물 시험에서 기본 드라이버가 관절 목표를 초당 shoulder_lift·elbow_flex 1.0, wrist_flex 1.5, wrist_roll·gripper 2.0 rad로 제한한다는 것을 확인했다(shoulder_pan은 1.0으로 둠). 시뮬레이션 컨트롤러에 같은 제한을 넣었다(`config.yaml` `control.max_joint_speed_rad_s`). 실물 실행도 같은 코드를 쓰므로, 정책 목표가 드라이버 한도를 넘지 않는다. 그 제한 아래에서 `asym_s13_v1` best를 출발점으로 비대칭 SAC를 100만 스텝 더 학습했다(`asym_s13_v2_speed`, 3h49m).

| 정책 (속도 제한 적용) | 시드 0~99 | 시드 100~299 | 합계 | 성공 시간 중앙값 |
|---|---:|---:|---:|---:|
| 선생 `teacher_s13_v3` final | 89/100 | | | 4.9 s |
| 학생 `asym_s13_v1` best (제한 없이 학습) | 72/100 | 103/200 | 175/300 (58%) | 6.5 s |
| 학생 `asym_s13_v2_speed` best (60만 스텝, 검증 90%) | 76/100 | 166/200 | 242/300 (81%) | |
| **학생 `asym_s13_v2_speed` final** | **82/100** | **166/200** | **248/300 (83%)** | 5.4 s |

- v1은 제한이 없을 때 시드 100~299에서 150/200이었는데, 제한을 넣자 103/200으로 떨어졌다. 실패가 늘어난 곳은 들어 올린 뒤(LIFTED 59회)와 옮기는 중(CARRIED_TO_GOAL 28회)이다.
- v2 final의 실패(시드 0~99, 18회)는 LIFTED 9회, CARRIED_TO_GOAL 5회, GRASPED 4회다. 작업면 접촉력은 회차 최대값 중앙값 55 N, 상위 10% 151 N이다. v1(같은 조건 51 N, 118 N)과 비슷하다.
- 기록: [v2 회차별 100회](results/asym_s13_v2_speed/eval100_final/evaluation_episodes.csv) · [v2 시드 100~299](results/asym_s13_v2_speed/eval200_seeds100-299_final/evaluation_episodes.csv) · [검증 경과](results/asym_s13_v2_speed/validation_history.csv) · [v1 속도 제한 100회](results/asym_s13_v1/eval100_best_speedlimit/evaluation_episodes.csv) · [선생 속도 제한 100회](results/teacher_s13_v3/eval100_final_speedlimit/evaluation_episodes.csv)

두 정책 모두 작업면 접촉을 단단하게 고친 새 물리에서 학습했다. 이전 물리에서는 작업면이 물러 큐브가 최대 10 mm 넘게 꺼졌다. 이전 물리의 학생 `student_s13_v3`(시드 0~99 47/100)는 새 물리에서 40/100이다.

**학생 학습 경과 (새 물리, 시드 0~99)**

| 단계 | 정책 | 성공 |
|---|---|---:|
| DAgger 증류, 관측 4프레임 | `distill_s13_h4_long` | 56/100 |
| 대칭 SAC 미세조정 (actor·critic 모두 학생 관측) | `student_s13_v4` final | 19/100 (critic 발산) |
| **비대칭 SAC** (critic만 특권 관측, 선생 critic 이식) | `asym_s13_v1` best | **74/100** |

학생 v2 영상(속도 제한 적용, 2026-12-10)에서 실패한 시드는 7과 8이고 둘 다 시간 초과다. 성공한 8회는 4.8–7.5 s에 끝났다.
- **시드 7:** 큐브를 쥐었지만 들어 올리지 않았다(큐브 높이 그대로). 작업면 위로 끌어 목표 중심 근처 (388, −2) mm까지 옮긴 뒤 놓았다. 큐브는 목표 안에 바르게 놓였지만, 들어 올림 단계(LIFTED)를 거치지 않아 판정은 GRASPED에서 멈췄다. 사람이 보면 성공처럼 보이는 실패라서 실물 판정 때 주의한다.
- **시드 8:** 들어 올려 옮긴 뒤 놓았지만, 큐브가 목표 경계를 9.7 mm 넘어 (407, −3) mm에 놓였다.

이전 v1 영상의 실패는 시드 4, 6, 8이었다. v2의 시드 4와 6은 성공했고, 시드 8은 둘 다 목표 밖에 놓아 실패했다(v1 10.1 mm 초과).

- 영상: `simulation_teacher.mp4` · `simulation_student.mp4` (둘 다 800×328, 20 fps, 1배속)
- [실험 기록](experiment_notes.md): 선생 커리큘럼·보상 수정, 작업면 물리 수정, 관측 이력 증류, 대칭 SAC의 critic 발산, 비대칭 SAC, 드라이버 속도 제한과 재학습, 끌기 판정과 새 선생
- 회차별 평가: [새 선생 100회](results/teacher_s13_v4_long/eval100_final/evaluation_episodes.csv) · [이전 선생 100회](results/teacher_s13_v3/eval100_final/evaluation_episodes.csv) · [학생 100회](results/asym_s13_v4l/eval100_best/evaluation_episodes.csv) · [학생 시드 100~299](results/asym_s13_v4l/eval200_seeds100-299_best/evaluation_episodes.csv) · [이전 학생 v2_speed 100회](results/asym_s13_v2_speed/eval100_final/evaluation_episodes.csv) · [영상 회차 (선생)](results/teacher_s13_v3/video_trials.csv) · [영상 회차 (학생)](results/asym_s13_v2_speed/video_trials.csv) · [v1 영상 회차](results/asym_s13_v1/video_trials.csv)
- 정책: [선생](policies/teacher_s13_v4_long_policy_final.zip) · [이전 선생](policies/teacher_s13_v3_policy_final.zip) · [학생](policies/asym_s13_v4l_policy_best.zip) · [이전 학생](policies/asym_s13_v2_speed_policy_final.zip)
- [학습 소스](../../Simulation/01_RobotLab_SAC_Curriculum/README.md)

### 정책 파일

| 파일 | 내용 | SHA-256 |
|---|---|---|
| `policies/asym_s13_v4l_policy_best.zip` | **실물 시연용 학생** (끌기 판정, 선생 v4_long에서 증류 + 비대칭 SAC 30만 스텝) | `2214c11a631301f0c0a2078a9c7eefa072db71f42cb6f7478a7695d877faaf66` |
| `policies/asym_s13_v2_speed_policy_final.zip` | 이전 실물용 학생 (드라이버 속도 제한, 이전 판정. 큐브를 끄는 경향) | `1f8a7cd4d5cd10d5a08b3faa67dc8709580d6bdeb7051742625c2ac8112a01bd` |
| `policies/asym_s13_v1_policy_best.zip` | 이전 실물용 학생 (비대칭 SAC, 90만 스텝, 속도 제한 없이 학습) | `f997b4f737f7a9fbf739335277d0fb675c140d60940c60db1756d84085084111` |
| `policies/teacher_s13_v4_long_policy_final.zip` | **선생** (끌기 판정, 드라이버 속도 제한, 350만 스텝). `asym_s13_v4l` 증류의 정답 | `dbd39bf6133625b041e2db23cc8868dd2c71dc6a74b8038fd179d3bb1cba2e34` |
| `policies/teacher_s13_v3_policy_final.zip` | 이전 선생 (새 물리, 이전 판정) | `bb79a57bc4994fb45d1ff6e5b694b9b3048cfe56843bf06e63833387dee75c3b` |
| `policies/distill_s13_h4_long_policy_best.zip` | 증류 학생 (비대칭 SAC의 시작점) | `758d7652789c7c7398c207b2b5c08b28c00530b30dbb471bc38b13c85ee37fed` |
| `policies/teacher_s13_v2_policy_final.zip` | 이전 물리의 선생 (기록용) | `a93c979e7adba3772d0044790fc06bdc79986eb9d04c4d22d0c34a839d9df4ef` |
| `policies/student_s13_v3_policy_best.zip` | 이전 물리의 학생 (기록용) | `ba4e40d27a27199ed2e48e33c5ff4c569de28cd367ae463684e2a3ff5cded0fe` |

학생 정책 파일에는 관측 이력 길이(4)가 저장돼 있어 평가 도구와 실물 노드가 알아서 최근 4스텝을 쌓는다. 비대칭 SAC 학생 파일은 actor만 떼어 낸 일반 SAC 정책이라, 증류 학생과 같은 방식으로 읽는다. 정책의 `environment_version` 표기는 물리를 고친 뒤에도 `pick_place_v2`로 남아 있다. 재생과 평가는 학습 소스 폴더에서 한다.

~~~bash
cd "$HOME/src/RobotLab/Simulation/01_RobotLab_SAC_Curriculum"
source .venv/bin/activate
python -m pick_place.evaluate --policy ../../Doc/01_RobotLab_SAC_Curriculum/policies/asym_s13_v4l_policy_best.zip --seeds 0-9
python -m pick_place.view --policy ../../Doc/01_RobotLab_SAC_Curriculum/policies/teacher_s13_v4_long_policy_final.zip --seeds 0-9
~~~

Jetson에서는 [ONESHOT 1~6절](../../ONESHOT.md)을 마치고 새 터미널 D에서 배포 학생으로 미리보기를 실행한다. C에서 7절에 따라 확인하고 정지한다.

```bash
source ~/RobotLab/field_setup.bash 01 &&
python -m pick_place.ros_node --ros-args --params-file robot_params.yaml \
  -p policy:="$policy" -p dry_run:=true
```

### 시드별 범위 판정

[학생 범위 기록](seed_goal_ranges.csv)과 [선생 범위 기록](seed_goal_ranges_teacher.csv)에서 영상 10회의 종료 사유와 목표 경계를 함께 확인한다. final_goal_overrun_mm은 종료 순간 목표 정사각형의 X 또는 Y 경계를 가장 많이 넘은 거리(mm)이며 안쪽이면 0이다. first_goal_exit_s는 큐브가 완전히 들어왔다가 처음 다시 벗어난 시뮬레이션 시각이다. 빈칸은 해당 전환이 관측되지 않았다는 뜻이다.
