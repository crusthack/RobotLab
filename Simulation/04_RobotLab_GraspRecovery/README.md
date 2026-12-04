# 04 Grasp Recovery 학습

**WSL 2 예상 학습 시간 · 약 5~8분**

첫 집기 학습·내부 평가와 재집기 비교까지 포함한다. 첫 단계는 8 workers로 6가지 조건 96회를 9.34초에 처리한 표본을 전체 1,660회에 적용하면 약 2분 42초다. 재집기 비교만 재현하면 이전 기록 기준 약 3분 31초다. 기준 PC는 Core Ultra 9 285K이며, 환경 설치와 마지막 10회 영상 렌더링 시간은 별도다.

**학습 중 터미널 출력** · 32개 에피소드마다 현재 시험 전체의 누적 성공률·평균 보상이 표에 표시된다. 후보별 비교값은 단계 종료 시 출력되는 집계를 확인한다. ETA는 현재 단계 기준이고 성공률 0.02는 2%다.

루트에는 학습·평가 실행 파일이 있다. `grasp/`에는 시뮬레이션 내부 코드, `config/`에는 정책과 보정 예시, `models/`에는 MuJoCo 자산, `field/`에는 실물 연동 코드와 실습 안내가 있다. `experiments/`에는 추가 실험·검증 코드, `experiment/`에는 검증 결과를 둔다.

## WSL에서 학습하기

Windows PowerShell에서 설치된 배포판 이름을 확인한다. 두 번째 줄의 `<Ubuntu 배포판 이름>`을 목록에 나온 이름으로 바꿔 실행한다. 이미 Ubuntu 터미널이면 1단계부터 시작한다.

```powershell
wsl --list --verbose
wsl -d "<Ubuntu 배포판 이름>"
```

이후 명령은 같은 **Ubuntu Bash** 창에서 순서대로 실행한다.

### 1. 소스를 WSL 홈에 복사하고 Python 환경 준비

Windows 탐색기에서 `RobotLab\Simulation`을 열고 **`04_RobotLab_GraspRecovery` 폴더를 선택한 상태에서 Ctrl+Shift+C**를 누른다. Ubuntu 터미널에서 아래 한 줄을 실행한다. 입력 안내가 뜨면 복사한 경로를 **Ctrl+Shift+V**로 붙여넣고 Enter를 누른다. 탐색기가 붙인 큰따옴표는 그대로 둔다.

```bash
IFS= read -r -p '모델 폴더의 Windows 경로: ' model_win
```

다음 두 줄을 실행하면 `C:\...` 경로가 `/mnt/c/...`로 변환되고 선택한 모델 폴더로 이동한다.

```bash
cd -- "$(wslpath -u "${model_win//\"/}")"
pwd
```

출력 경로의 끝이 `/Simulation/04_RobotLab_GraspRecovery`인지 확인한 뒤, WSL 홈에 이번 학습용 사본을 만든다.

```bash
work=$(mktemp -d "$HOME/robotlab-04-XXXXXXXX")
cp -r *.py grasp field config models experiments experiment requirements.txt "$work/"
cd "$work"
pwd
```

Python 3.11이 없는 Ubuntu에서도 아래 순서로 준비할 수 있다. uv 설치는 사용자 계정당 한 번이면 된다. 각 줄이 성공한 뒤 다음 줄을 실행한다.

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
uv python install 3.11
uv venv --python 3.11 --seed .venv
source .venv/bin/activate
python --version  # 활성 가상환경의 Python 버전 확인
python -m pip install -r requirements.txt  # 학습과 시뮬레이션에 필요한 패키지 설치
```

### 2. 첫 집기 정책 학습

config/baseline_v2.json을 시작점으로 삼아 집기 위치, 손목 각도, 들기 높이 조합을 비교한다. 검증 성공 수가 증가하고 기본 조건 성적을 유지하면 후보를 채택한다. first_grasp/policy.json에는 이 기준을 통과한 정책 또는 기존 정책이 저장된다.

```bash
time python train_v3.py --workers 8 --out first_grasp  # 집기 위치·손목 각도·들기 높이 후보를 비교해 첫 집기 정책 선택
python -m json.tool first_grasp/summary.json  # 첫 집기 후보의 채택 여부와 조건별 성공 횟수 출력
```

### 3. 재집기에 사용할 첫 정책 연결

validate_recovery.py는 config/baseline_v3.json을 읽는다. 방금 학습한 첫 정책으로 이어서 실험하려면 아래 명령을 실행한다. 배포 버전의 재집기 실험만 재현하려면 2단계와 이 복사를 생략하고 동봉된 config/baseline_v3.json을 사용한다.

```bash
cp first_grasp/policy.json config/baseline_v3.json
```

### 4. 재집기 규칙을 결합하고 같은 배치에서 비교

이 단계는 정해 둔 재집기 오프셋과 자세를 첫 정책에 결합한다. 스크립트가 출력한 성공 횟수와 recovery_run/holdout.csv에서 첫 정책과 재집기 정책의 회차를 비교한다. 복합 조건은 320회이며 별도로 기본·마찰·경계 등의 조건을 검사한다. recovery_run/policy.json은 비교 대상인 재집기 정책이며, 결과를 보고 사용할지 결정한다.

```bash
time python validate_recovery.py recovery_run  # 기준 정책에 재집기 동작을 추가하고 같은 배치에서 두 정책 비교
```

### 5. 선택한 재집기 정책으로 최종 평가

재집기 정책을 사용할 경우 작업 사본에 적용한다. 출력되는 evaluation.json에서 baseline은 3단계에서 지정한 첫 정책, final은 재집기를 포함한 정책이다. simulation.mp4는 final의 시드 0~9 영상이다.

```bash
cp recovery_run/policy.json config/policy.json
python evaluate.py  # 재집기 정책으로 시드 0~9를 평가하고 영상과 JSON 저장
```

실물 실습 안내 파일: `field/실물_실습안내.md`

## 시뮬레이션 영상 확인

배포 모델의 시드 0~9 영상 경로(저장소 루트 기준) `Doc/04_RobotLab_GraspRecovery/simulation.mp4`

재집기 비교 영상 경로(저장소 루트 기준) `Doc/04_RobotLab_GraspRecovery/experiment/recovery_example.mp4`

**이번에 학습한 모델의 영상**은 5단계에서 `python evaluate.py`를 실행하면 작업 폴더에 생성된다. 아래 명령으로 해당 폴더를 열고 `simulation.mp4`를 더블클릭한다.

```bash
explorer.exe "$(wslpath -w "$PWD")"  # Windows 탐색기에서 이번 영상 폴더 열기
```

WSLg에서 녹화를 시작하면 `RobotLab recording` 창에 저장 중인 프레임이 표시된다. 창에서 `q` 또는 `Esc`를 누르면 창만 닫히고 녹화는 계속된다. 창 없이 녹화하려면 녹화 명령 끝에 `--no-preview`를 추가한다.


## 추가 실험 · 카메라 오차·큐브 질량·접촉 마찰 복합 시험

카메라가 큐브 위치를 조금 잘못 보고, 큐브 무게가 달라지고, 접촉면이 평소보다 미끄러운 상황을 한 회차에 함께 적용한다. 매 시드에서 질량과 관성은 기준의 70–130%, 미끄럼 마찰계수는 65–90%로 뽑는다. 카메라 XY에는 회차 동안 일정한 축별 편향(±3 mm)과 관측마다 바뀌는 잡음(표준편차 1 mm)을, yaw에는 각도 잡음(표준편차 3°)을 준다. 위치·각도 오차는 검출 좌표 수준에서 모사한다. 정책은 오차가 섞인 큐브 자세로 집기 동작을 선택하고 위치를 보정한다. 성공 여부는 MuJoCo의 실제 큐브와 그리퍼 상태로 판정한다. 집기·들기·운반 후 그리퍼를 해제하고 큐브 밑면 전체가 목표 안에 2초 연속 머물러야 한다.

### 기본 벤치마크 · 320회

**배포 정책 실측 결과는 312/320회 성공(97.5%)이다.** 네 모델 모두 시드 1700000–1700319를 사용한다. 관측 방식과 성공 판정은 각 모델의 구현을 따른다.

배포 정책만 평가하려면 1단계에서 소스 복사와 패키지 설치를 마친 뒤 이 절로 건너뛴다. 아래 명령은 해당 WSL 작업 폴더에서 실행한다. 재학습 없이 위 결과를 재현하려면 탐색기에서 `Model/04_RobotLab_GraspRecovery/policies/policy.json` **파일**을 선택하고 Ctrl+Shift+C로 경로를 복사한다.

```bash
source .venv/bin/activate
IFS= read -r -p '배포 정책 파일의 Windows 경로: ' policy_win
policy=$(wslpath -u "${policy_win//\"/}")
python -m grasp.benchmark --policy "$policy" --start-seed 1700000 --trials 320  # 배포 정책으로 전체 320개 시드 평가
```

위에서 학습한 모델을 시험하려면 `"$policy"`를 `config/policy.json`로 바꾼다. 터미널에는 시드별 종료 사유와 누적 성공 횟수/완료 횟수가 표시된다. 배포 정책의 마지막 줄은 `복합 시험 최종 성공 312/320 (97.5%)`다. 실행마다 질량·마찰 배율과 회차별 결과를 새 `outputs/combined/run_*/trials.csv`에 저장한다.

### 빠른 검사 · 10회

같은 작업 폴더에서 위와 같이 `policy`를 설정하고 실행한다. 전체 시험의 처음 10개 시드(1700000–1700009)만 검사한다. 배포 정책의 이 구간 결과는 **10/10 (100.0%)**다.

```bash
python -m grasp.benchmark --policy "$policy" --start-seed 1700000 --trials 10  # 처음 10개 시드로 빠르게 동작 확인
```
