# Sub 12 mm 후속 정책 평가

기존 12 mm SAC 기반 정책에서 파지·운반·하강·개방 시의 목표 위치 가중치와 하강 단계 시간 배율을 조정했다. 3라운드에서 각 10개 설정을 같은 개발 시드 16개로 평가하고, 결선은 별도 64개 시드로 진행했다. 성공 횟수, 작업판 접촉 제어 주기 수가 적은 순, 보상 합 순으로 선택했다. 최종 후보 고정 후 아래 시험을 수행했다. 작업판, 높이 하한, 관측, 성공 판정은 두 후보에서 같다.

| 시험 | 이전 Sub-12mm | 후속 후보 | 작업판 접촉 회차(이전 → 후속) |
|---|---:|---:|---:|
| 기본 0~9 | 6/10 | 6/10 | 7 → 5 |
| 고정 복합 1700000~1700319 | 138/320 | 243/320 | 241 → 184 |
| 독립 복합 8150000~8150319 | 177/320 | 245/320 | 233 → 183 |

고정과 독립 시험 각각에서 기록된 초기 XY·yaw 및 질량·마찰 배율을 시드별로 대조했다. 독립 시험의 후속 후보 실패 75회는 시간 초과였다. 현장 어댑터에서 시뮬레이션 센서를 재생해 정책 행동과 관절 목표를 대조한 테스트 2개가 통과했다. 실물 팔의 접촉력 및 실물 성공률은 측정하지 않았다.

[개선 정책](../../../Model/02_RobotLab_SAC_Release/candidates/z12/policies/policy_z12_refined.zip) · [반복 개선 코드](../../../Simulation/02_RobotLab_SAC_Release/z12_candidate/refine.py) · [후보별 선택 기록](selection.json) · [고정 시험](fixed_policy_refined.csv) · [독립 시험 이전](independent_policy_z12.csv) · [독립 시험 후속](independent_policy_refined.csv)

학습 가상환경을 활성화한 WSL 저장소 루트에서 실행한다. 출력은 새로운 폴더를 지정한다.

```bash
(
set -e
cd "$HOME/src/RobotLab"
source Simulation/02_RobotLab_SAC_Release/.venv/bin/activate
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python Simulation/02_RobotLab_SAC_Release/z12_candidate/refine.py --out outputs/sub_z12_refine_repeat
)
```
