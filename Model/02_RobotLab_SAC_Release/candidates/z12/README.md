# 02 · 12 mm 가중치와 작업판 설정

실습 기본값은 `policy_z12_router90.zip`이다. [ONESHOT](../../../../ONESHOT.md) 1절의 복사 명령이 필요한 파일을 배치한다. 아래는 개발 순서별 체크포인트다.

Sub 배포 폴더를 별도 작업 경로에 복사한 뒤 이 후보의 config, models, policies 내용을 같은 상대 경로에 덧씌운다. 원래 Sub 폴더는 유지한다. 첫 12 mm 후보의 파일명은 `policies/policy_z12.zip`이고, 현재 실습용 최종 파일은 `policies/policy_z12_router90.zip`이다. config/config.yaml의 파지점 높이 하한은 12 mm이며 models/physicai_arm.xml은 Main 작업판 물성을 사용한다. 정책만 복사하면 관측 정규화와 제어기 한계가 학습 환경과 달라진다. 해당 구성으로 실물 실행기의 체크포인트 로딩과 두 높이 하한을 확인했다. 실물 구동 전 단계의 실험 후보다.

[학습 및 시뮬레이션 평가](../../../../Doc/02_RobotLab_SAC_Release/z12_candidate/README.md)

## 12 mm 후속 후보

같은 설정을 사용해 개선한 정책은 `policies/policy_z12_refined.zip`이다. 위 복사 절차를 수행한 별도 작업 폴더에서 이 파일을 정책 인자로 지정한다. 고정 복합 243/320, 별도 독립 복합 245/320이었다. [벤치마크 및 비교 기록](../../../../Doc/02_RobotLab_SAC_Release/z12_refined/README.md)

## 기본 10/10·독립 복합 90% 달성 후보

실습 우선 후보는 `policies/policy_z12_router90.zip`이다. 첫 카메라 관측의 XY와 yaw로 학습된 SAC 파라미터 한 세트를 선택하고, 선택된 정책이 회차 내내 행동을 출력한다. 기본 10/10, 고정 복합 299/320, 별도 독립 복합 302/320이다. 단일 정책 구성을 원하면 `policies/policy_z12_speed90.zip`을 사용한다. 기본 10/10, 고정 복합 297/320, 별도 독립 복합 301/320이다.

최신 Sub 배포 폴더 전체를 복사한 후 위의 12 mm config와 models를 적용해야 한다. 최신 pick_place/sensor_history.py에 학습된 관측 변환과 정책 선택 로직이 들어 있다. 두 체크포인트 모두 실습 실행기의 센서 재생 테스트 2개를 통과했다. 실물 실험 결과는 아직 없다.

무구동 확인 예시(복사한 실습 폴더에서):

```bash
python -m pick_place.ros_node --ros-args --params-file robot_params.yaml -p policy:=policies/policy_z12_router90.zip -p dry_run:=true
```

[두 모델의 벤치마크](../../../../Doc/02_RobotLab_SAC_Release/z12_router90/README.md)
