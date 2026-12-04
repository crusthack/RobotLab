# 추가 검증 결과 폴더

04번 시뮬레이션 루트에서 아래 명령을 실행한다.

```bash
python -m experiments.check_site_plans  # 수업 예제의 가동 범위로 경로를 검사해 experiment/preflight.csv 저장
python -m experiments.validate_transfer  # 그리퍼 힘 감소·카메라 지연·두 조건 조합을 검사해 experiment/transfer_recovery.csv 생성
```

두 번째 명령은 CSV를 새로 생성한다. 재실행할 때는 기존 결과를 먼저 다른 이름으로 보관한다. 카메라 오차·질량·마찰 복합 시험 명령은 04번 모델 README의 마지막 절에 있고, 그 시험은 `outputs/combined/run_*/trials.csv`에 저장한다. 기존 측정값과 영상 경로는 저장소 기준 `Doc/04_RobotLab_GraspRecovery/`다.
