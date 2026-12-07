# 통합 전 v3 실험 기록

재집기 추가 전의 v3 결과를 보관한다. [평가 결과](evaluation.json), [시연 영상](simulation.mp4), [실험 보고서](실험보고서.pdf)를 여기에서 확인할 수 있다. 통합 버전의 [실험 재현 안내](../../experiment_notes.md)를 참고한다.

## 수업 자료와 코드의 대응
- 5주차 joint_controller.py, joint_plotter.py, joints.yaml: 관절 이름과 단위, 제한 거부, 실제값·요청값 기록. `python analyze_course_log.py joint_log_날짜.csv`는 5주차 CSV 헤더 그대로 관절별 RMSE(rad), 최대 오차, 유효 샘플 수를 계산한다. 요청값은 성공적으로 실행된 명령을 뜻하지 않는다.
- 7주차 폴더(교안 6주차)의 arm_driver.py, joystick_to_pose.py, joints.yaml: /joint_states, /joint_targets, 토크 요청, 입력 단절, IK와 실습 범위를 참조했다. course_example_limits.json은 실습 예제이다.
- 9주차 폴더(교안 7주차)의 카메라 발행과 큐브 자세 관측 흐름: /top_cam을 구독한다. 현재 검출기는 색상과 상면 네 모서리를 사용한다. YOLO 학습 결과를 사용했다고 보고하지 않는다.
- 10주차 폴더(교안 9주차)의 MuJoCo 실물 상태 복사와 응답 비교: replay_field_pose.py는 저장된 실측 관절과 큐브 좌표를 모델에 넣어 무구동 미리보기 및 계획 점검을 제공한다.
- 12·13주차 폴더(교안 11·12주차)의 관측/행동/보상, 정책 저장, 무작위 초기 배치, 비교 평가를 따른다. 알고리즘은 수업 SAC 대신 이산 행동의 에피소드 기반 몬테카를로 선택이다. 13주차 제공 ZIP의 models 파일 316개는 이 폴더의 models와 바이트 단위로 동일하다. Advanced 장면에서는 실행 시 불필요한 목표 큐브를 제거하고 고정 목표 영역을 표시한다.
- 공식 기준은 임베실/텀프로젝트/TERM_PROJECT.pdf. 암묵적인 추가 허용오차 없이 접촉·들기·운반·완전 개방·바닥 접촉·영역 안 연속 2초를 검사하며 v3는 유지 중 큐브 선속도 0.01 m/s 이하도 요구한다. 시뮬레이션은 회차당 30초 상한, 후퇴 후 실패 시 10초에서 조기 종료한다.

## 실물 실습
아래 명령은 당시 실험 절차다. 통합 소스의 Python 환경에서 `P=python`으로 설정한다.

1. [현재 실물 안내](../../../../Simulation/04_RobotLab_GraspRecovery/field/실물_실습안내.md) 순서로 범위·드라이버·카메라 캘리브레이션을 확인한다. ROS 구독용은 ROS용 시스템 Python, 시뮬레이션·진단용은 위 가상환경 Python으로 실행한다.
2. `python3 ros_snapshot.py capture_01` → `"$P" field_observe.py capture_01 calibrated.json --reference-xy 0.270 0.000` (실제 그 기준점에 놓은 경우). 측정한 오차가 있으면 --xy-bound-mm와 --yaw-bound-deg를 함께 넘긴다. goal_margin은 똑바로 놓인 큐브 밑면의 경계 여유이며 단독 성공 신호가 아니다.
3. `"$P" replay_field_pose.py capture_01/state.json --limits site_limits.json --out preview_01`. 이미지와 plan.json을 확인한다. 예제 제한에서 거부되는 것은 정상이다. 물리 충돌 경로·장비별 한계의 검증을 대신하지 않는다.
4. supervised_driver.SupervisedDriver(io, ...)는 실제 io.read_state/send_joint_positions/stop에 연결하는 보간·추종오차·연속 안착 확인 코드이다. io는 현장 담당자가 검증한 장비 측 watchdog/정지와 다음 증거를 제공해야 한다: 독립 획득 시각(camera_timestamp, joint_timestamp, safety_timestamp, host monotonic), armed/ready/fault/path_clear, 관절 q와 base_link 기준 cube_xyz/yaw, pinched_verified, placement_observed, robot_cube_contact(bool), cube_bottom_z, cube_tilt_rad, cube_speed_m_s, footprint_margin_mm. 가려짐·잡기·해제 값을 상수로 대체하지 않는다. 그리퍼 접촉과 바닥 높이·자세가 확인되지 않으면 성공으로 처리할 수 없다. stop은 마지막 명령 hold와 구별되어야 한다. 준비 후 robot_bridge.run_trial(driver, limits_path=...)를 호출한다.
5. 무부하 저속 → 고정 큐브 → 무작위 시험 순서. 실제 검사 4회는 동일 모델과 설정으로 실시한다. 최종 제출 시 ZIP에 현장 IO, 보정값, 실행 방법을 추가하고 보고서의 팀원 기여와 실물 적용 기록을 실제 내용으로 작성한다.

## 검증 결과와 남은 항목
독립 320개 배치 v2 288/320, v3 308/320. 공식 10회는 두 모델 모두 성공. 마찰·질량·카메라 오차가 겹친 80회에서 74회 성공. 카메라 지연·닫힘 힘 감소 추가 시험은 조건별 32회씩 두 정책 모두 성공했다. v3의 명령과 장비별 감독 IO 사이의 인터페이스는 mock으로만 검증했다. 실제 보드의 미끄러짐, 충돌 및 독립 정지, 보정값과 실물 성공률은 미확인이다.
