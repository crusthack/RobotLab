# Simulation · WSL 학습과 평가

이 폴더는 PC 시뮬레이션용이다. ROS 없이 모델별 `.venv`를 사용한다. Jetson 실물 명령은 [ONESHOT](../ONESHOT.md)에서 확인한다.

[WSL에서 저장소 받기](../README.md#wsl에서-저장소-받기)를 마친 뒤 `~/src/RobotLab/Simulation/`에서 모델을 선택한다. 모델별 README에서 WSL 환경 준비, 학습, 시드 평가, 녹화 순으로 진행한다. 현장에 배포할 가중치는 [Model](../Model/README.md)에 있다.

- [01 · SAC Curriculum](01_RobotLab_SAC_Curriculum/README.md) — 교사 학습, 학생 증류 및 SAC 미세조정
- [02 · SAC Release](02_RobotLab_SAC_Release/README.md) — SAC 초기화, 행동 학습 및 12 mm 정책 개선

**예상 시간** · 01은 교사 7시간 54분과 비대칭 SAC 4시간 2분에 증류·평가 시간이 추가됐다. 02는 초기 온라인 SAC 100만 스텝에 54.7분이 걸렸고 후보 탐색·평가는 별도다. 기존 체크포인트만 확인할 때는 [루트 README](../README.md)의 WSL 평가부터 실행한다.

## 학습이 끝난 뒤 확인할 것

학습 로그의 `rollout/success_rate`는 학습 중 수집한 회차에 대한 값이다. 보고서용 성공 횟수는 저장된 정책을 고정한 뒤 시드별 평가로 확인한다. 01은 비대칭 SAC 출력의 `policy_best.zip`이 학생 정책이다. 02의 2~3절에서 재구성한 0 mm 모델과 최종 12 mm 모델은 작업판·제어기 설정도 다르므로 해당 버전의 평가 절차를 사용한다.

먼저 기본 시드 0~9로 동작을 확인하고, 복합 시험에서는 비교할 두 정책의 시작 시드와 회차 수를 맞춘다. 기록에는 정책 파일명, 시드 범위, 성공/시도 횟수와 주요 종료 사유를 함께 남긴다. [결과와 영상 찾기](../Doc/README.md)
