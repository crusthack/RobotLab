# RobotLab · 큐브 집기와 놓기

**실습실에서 처음 실행한다면 [ONESHOT.md](ONESHOT.md)를 연다.** Windows에서 폴더 복사 → Jetson 설치 → YOLO 보정 → 관절 목표 미리보기 → 실물 한 회차 순서다. 두 모델 모두 상단 카메라와 수업용 로봇 드라이버를 사용한다.

| 번호 | 로봇팔 정책 | 같은 작업판에서 실시한 시뮬레이션 | 자료 |
|---|---|---|---|
| **01 · SAC Curriculum** | 교사로부터 증류하고 비대칭 SAC로 개선한 학생. 손끝 이동·손목 회전·그리퍼를 학습 | 기본 6/10 · 고정 복합 224/320 | [실습](Model/01_RobotLab_SAC_Curriculum/README.md) · [학습](Simulation/01_RobotLab_SAC_Curriculum/README.md) · [기록](Doc/01_RobotLab_SAC_Curriculum/README.md) |
| **02 · SAC Release** | 첫 관측에 맞는 SAC 정책을 선택하는 12 mm 버전. 손끝 이동·그리퍼를 학습 | 기본 10/10 · 고정 복합 299/320 · 별도 복합 302/320 | [실습](Model/02_RobotLab_SAC_Release/README.md) · [학습](Simulation/02_RobotLab_SAC_Release/README.md) · [기록](Doc/02_RobotLab_SAC_Release/z12_router90/README.md) |

**폴더를 고르는 법** · 학습이 끝난 파일은 `Model/`, WSL 재학습 코드는 `Simulation/`, 시험 CSV와 영상은 `Doc/`, 사진 수집·YOLO 학습·좌표 보정은 `yolo/`에 있다. 실제 로봇의 성공률은 현장에서 별도로 측정한다.
