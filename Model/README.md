# Model · 실물 실행 파일

[ONESHOT 실행 순서](../ONESHOT.md)대로 Jetson의 `~/RobotLab`에 설치한다. 카메라와 팔 드라이버, `.venv`는 두 모델이 공유한다.

| 번호 | 실행 안내 | ONESHOT에서 준비하는 정책 |
|---|---|---|
| 01 | [SAC Curriculum 학생](01_RobotLab_SAC_Curriculum/README.md) | `policies/asym_s13_v4l_policy_best.zip` |
| 02 | [SAC Release 12 mm](02_RobotLab_SAC_Release/README.md) | `policies/policy_z12_router90.zip` |
| 02 v1.1 | [실물 안정화 버전](02_RobotLab_SAC_Release/v1.1/README.md) | 같은 12 mm 정책을 별도 설치 |

02의 표에 표시된 경로는 배포 준비를 마친 후의 위치다. 저장소 원본에서는 `candidates/z12/` 아래에 있다. ONESHOT 2-4절에서 `outputs/02`에 12 mm 설정을 준비한다. `source ~/RobotLab/field_setup.bash 01`은 01 원본에서, `source ~/RobotLab/field_setup.bash 02`는 이 실행 사본에서 정책을 선택한다.

## 다른 모델로 교체할 때

1. ONESHOT 8절의 정지 명령으로 회차를 마치고 D의 정책 노드를 종료한다.
2. 장비와 카메라 설치가 같으면 A의 YOLO·보정과 B의 팔 드라이버를 그대로 사용한다. C에서 큐브 자세와 관절 상태가 계속 들어오는지 확인한다.
3. D에서 7절을 다시 실행해 새 번호를 선택한다. 각 폴더의 정책 ZIP·설정·실행 코드를 함께 사용하고 관절 목표 미리보기부터 확인한다.
