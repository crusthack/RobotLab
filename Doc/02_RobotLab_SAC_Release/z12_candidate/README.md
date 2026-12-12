# Sub 12 mm 적응 학습

기존 Sub 가중치에서 시작해 Main 작업판과 12 mm 하한의 새 시연 128회(성공 61회 포함), 52,032개 전이로 단계 전환 분류기와 단계별 목표 Z 출력을 다시 학습했다. 5개 파지 X 보정 후보를 별도 개발 시드 24개에서 비교했고, 성공 횟수가 동률인 두 후보 중 보상 합이 높은 +2 mm를 선택했다. 추가 SAC 경사 업데이트는 수행하지 않았다.

| 같은 Main 작업판·12 mm 조건 | 기존 Sub | 새 Sub 후보 | Main Student |
|---|---:|---:|---:|
| 기본 시드 0~9 | 0/10 | 6/10 | 6/10 |
| 복합 시드 1700000~1700319 | 16/320 | 138/320 | 224/320 |

복합 시험에서 새 후보의 종료 사유는 성공 138회, 시간 초과 180회, 작업영역 이탈 2회였다. 파지를 전혀 달성하지 못한 회차는 기존 281회에서 27회로 줄었다. 127회는 목표까지 운반한 단계에서 끝났다. 작업판 접촉이 관측된 회차는 기존 27회에서 241회로 늘었으며 충돌력과 실물 성공률은 확인하지 않았다.

[학습 코드](../../../Simulation/02_RobotLab_SAC_Release/z12_candidate/train.py) · [후보 모델 및 설정](../../../Model/02_RobotLab_SAC_Release/candidates/z12/README.md) · [회차별 원자료](evaluation.csv) · [후보 선택 기록](training.json)

저장소 루트에서 기존 Sub 시뮬레이션 가상환경을 활성화한 뒤 WSL에서 실행한다. 출력 폴더는 새 이름을 사용한다.

```bash
(
set -e
cd "$HOME/src/RobotLab"
source Simulation/02_RobotLab_SAC_Release/.venv/bin/activate
python -m pip install scikit-learn==1.6.1 scipy==1.15.3
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python Simulation/02_RobotLab_SAC_Release/z12_candidate/train.py --out outputs/sub_z12_repeat
)
```
