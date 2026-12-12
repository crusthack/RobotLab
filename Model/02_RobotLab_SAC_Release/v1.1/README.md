# 02 v1.1 · 실물 실행 안내

[업데이트](../../../02_v1.1_업데이트.md) · [실습 문제](../../../02_v1.1_실습문제.md) · [점검 계획](../../../02_v1.1_점검계획.md) · [개선 지침](../../../02_v1.1_개선지침.md)

최신 stable 한 버전을 제공한다. [기존 02](../README.md)의 공통 모듈과 12 mm 설정, `policy_z12_router90.zip`을 재사용한다. [build.sh](build.sh)가 공통 파일을 복사하고 이 폴더의 변경 모듈을 적용한다. 설치 위치는 `~/rl02-stable`이다. 기존 01과 02의 소스, 실행 폴더, 모델 가중치를 변경하지 않는다.

## 1. 설치

처음이면 Jetson에 [ONESHOT 0~3절](../../../ONESHOT.md)의 ROS·Python 환경, 드라이버, 비전 빌드, 02 실행 폴더와 카메라 보정을 준비한다. 이 버전이 있는 브랜치의 저장소를 사용한다. 실물 팔에 맞춘 관절 영점과 그리퍼 부하를 확인한다. 회차를 마치고 D의 정책 노드를 종료한 뒤 **다음 두 방법 중 하나**를 사용한다.

**Jetson에서 직접 설치**할 때는 아래 명령을 사용한다.

```bash
cd ~/RobotLab
bash Model/02_RobotLab_SAC_Release/v1.1/deploy.sh --update --local
```

**WSL에서 전송**할 때는 이 브랜치의 저장소 루트에서 실행한다. Jetson에는 기존 `~/RobotLab` 환경이 필요하다.

```bash
read -rp 'Jetson SSH 계정과 주소 (계정@주소) ' host
bash Model/02_RobotLab_SAC_Release/v1.1/deploy.sh --update "$host"
```

`--update`는 설치본이 없으면 새로 설치한다. 기존 stable이 있으면 체크섬을 확인한 뒤 `BACKUP` 경로에 보관한다. 첫 설치는 기존 현장 폴더 `~/rl02-44cb4af/robot_params.yaml`이 있으면 그 값을, 없으면 `~/RobotLab/outputs/02/robot_params.yaml`을 사용한다. 업데이트는 stable의 보정값을 유지한다. 출력된 `Calibration` 경로와 `READY`를 확인한다. 설치만으로 팔은 움직이지 않는다.

## 2. 터미널 A~D

각 명령의 [run](run)이 `~/RobotLab/field_setup.bash`를 불러온다. 새 SSH 창에서 바로 실행할 수 있다. 이미 카메라와 드라이버가 정상 동작 중이면 A와 B를 중복 실행하지 않는다.

| 창 | 실행 명령 | 확인할 내용 |
|---|---|---|
| A | `~/rl02-stable/run camera` | 카메라와 YOLO 추론을 유지한다. |
| B | `~/rl02-stable/run driver` | 시작 시 토크가 풀린다. 팔을 지지하고 부하 읽기 오류를 확인한다. |
| C | `~/rl02-stable/run xy` | 알려진 작업판 위치의 좌표가 맞는지 확인한다. |
| C | `~/rl02-stable/run joints` | 관절 이름·부호·영점·effort를 확인하고 Ctrl+C로 점검만 종료한다. |
| D | `~/rl02-stable/run preview` | 토크를 끈 채 미리보기 정책 하나를 실행한다. |
| C | `~/rl02-stable/run test` | 미리보기 목표를 확인한다. 실물 시행 전 D의 preview를 Ctrl+C로 종료한다. |

## 3. 실물 회차

작업 공간과 정지 수단을 확인한다. 과부하, 통신 이상, 파지 중단이 남아 있으면 원인을 해소한 뒤 재개한다. D에서 정책을 하나만 실행한다. 전진 보정 기본값은 +3 mm다.

```bash
~/rl02-stable/run live
```

C에서 토크가 꺼져 있을 때만 `~/rl02-stable/run torque`를 실행한다. 집게가 비어 있고 준비 자세까지 경로가 확보되면 C에서 회차마다 다음 명령을 실행한다.

```bash
~/rl02-stable/run trial
```

`trial`은 준비 자세를 확인한 뒤 시작 요청을 보낸다. D의 `trial started`와 종료 사유를 확인한다. 성공 시 Ready를 거쳐 Neutral로 팔을 올리고, 복귀 가능한 실패는 Ready에서 마친다. 빈 파지·미검출은 복귀 후 새 좌표가 확인되면 한 번 재시도한다.

수동 중단은 C의 `~/rl02-stable/run stop`이다. 토크는 유지된다. 팔과 물체를 지지하고 토크 해제가 필요할 때는 D를 켜 둔 상태에서 C의 `~/rl02-stable/run reset`으로 정책 정지 응답 후 토크 해제를 요청한다. 비상 상황에서는 장비의 비상정지 수단을 사용한다.

### 정지 로그 읽기

- 상승은 기본 3초, 진행 조건을 만족하면 최대 4초까지 허용한다. 목표 높이에 도달하면 수평 정렬에 별도로 최대 1.5초를 둔다.
- 상승 중 시작점에서 12 mm, 배치 중 목표 중심에서 16 mm를 넘으면 최대 0.35초간 수직 이동을 멈추고 한 주기 최대 1 mm의 수평 보정을 요청한다. 각각 11 mm, 15 mm 이내로 돌아오면 보정 유예를 마친다.
- 배치 재정렬은 손끝 높이 25 mm 이상에서만 허용하고 개방도 보류한다. 상승 15 mm, 배치 19 mm 초과 또는 유예 시작보다 1 mm를 넘는 추가 이탈, 시간 만료 시 정지한다.
- 자동 복귀가 취소되면 `stopped` 직전의 `hand_y_mm`, `applied_dy_mm`, `drift_mm`, `load`, `grip_q`와 카메라 관측 나이를 함께 확인한다.

## 4. 오프라인 재현

저장소 루트에서 [02 평가 환경](../../../README.md)을 활성화하고 pytest를 설치한 뒤 실행한다. 시험용 사본에는 기존 02 호환성 테스트용 자산도 포함한다. 실물 배포본에는 선택된 정책 ZIP 한 개만 복사한다.

```bash
work=$(mktemp -d) &&
bash Model/02_RobotLab_SAC_Release/v1.1/build.sh "$work/02" --test &&
cd "$work/02" &&
python -m pytest tests -q &&
python simulate.py
```

`simulate.py`는 시드 0~19에서 정책과 이동 보정을 평가한다. 실물 서보 응답과 ROS 복구 절차는 포함하지 않는다. ROS 2 및 모델 의존성이 설치된 별도 시험 환경에서 다음 명령으로 복귀·재시도를 검증한다. 실제 장비와 연결되지 않은 사용하지 않는 도메인을 선택한다.

```bash
work=$(mktemp -d) &&
bash Model/02_RobotLab_SAC_Release/v1.1/build.sh "$work/field" &&
cd "$work/field" &&
ROS_LOCALHOST_ONLY=1 ROS_DOMAIN_ID=94 python check_ros.py
```
