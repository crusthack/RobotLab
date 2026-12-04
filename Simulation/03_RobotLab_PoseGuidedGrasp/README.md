# 03 Pose Guided Grasp 학습

**WSL 2 예상 학습 시간 · 약 1~3분**

두 자세 그룹의 후보 탐색과 별도 40회 비교를 포함한다. 이전 WSL 2-worker 실행에서 학습 출력 폴더 생성부터 최종 정책 저장까지 약 1분 41초였다. 아래 명령은 4 workers를 사용한다. 기준 PC는 Core Ultra 9 285K이며, 환경 설치와 마지막 10회 영상 렌더링 시간은 별도다.

**학습 중 터미널 출력** · 집기 후보별 성공률·평균 보상과 검증 정책별 성공률이 표에 표시된다. ETA는 현재 단계 기준이고 성공률 0.02는 2%다.

루트에는 학습·평가 실행 파일이 있다. `grasp/`에는 시뮬레이션 내부 코드, `config/`에는 정책과 보정 예시, `models/`에는 MuJoCo 자산, `field/`에는 실물 연동 코드와 실습 안내가 있다.

## WSL에서 학습하기

Windows PowerShell에서 설치된 배포판 이름을 확인한다. 두 번째 줄의 `<Ubuntu 배포판 이름>`을 목록에 나온 이름으로 바꿔 실행한다. 이미 Ubuntu 터미널이면 1단계부터 시작한다.

```powershell
wsl --list --verbose
wsl -d "<Ubuntu 배포판 이름>"
```

이후 명령은 같은 **Ubuntu Bash** 창에서 순서대로 실행한다.

### 1. 소스를 WSL 홈에 복사하고 Python 환경 준비

Windows 탐색기에서 `RobotLab\Simulation`을 열고 **`03_RobotLab_PoseGuidedGrasp` 폴더를 선택한 상태에서 Ctrl+Shift+C**를 누른다. Ubuntu 터미널에서 아래 한 줄을 실행한다. 입력 안내가 뜨면 복사한 경로를 **Ctrl+Shift+V**로 붙여넣고 Enter를 누른다. 탐색기가 붙인 큰따옴표는 그대로 둔다.

```bash
IFS= read -r -p '모델 폴더의 Windows 경로: ' model_win
```

다음 두 줄을 실행하면 `C:\...` 경로가 `/mnt/c/...`로 변환되고 선택한 모델 폴더로 이동한다.

```bash
cd -- "$(wslpath -u "${model_win//\"/}")"
pwd
```

출력 경로의 끝이 `/Simulation/03_RobotLab_PoseGuidedGrasp`인지 확인한 뒤, WSL 홈에 이번 학습용 사본을 만든다.

```bash
work=$(mktemp -d "$HOME/robotlab-03-XXXXXXXX")
cp -r *.py grasp field config models requirements.txt "$work/"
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

### 2. 초기 정책 선택

아래 명령은 수업 실험의 시작 상태를 재현한다. 작업 사본의 policy.json을 시작 정책으로 바꾼다. 이미 채택한 정책에서 추가 탐색하려면 이 복사를 생략한다.

```bash
cp config/policy_original.json config/policy.json
```

### 3. 두 자세 그룹별 집기 후보 탐색

각 자세 그룹에서 시작 동작과 주변 동작을 비교한다. X·Y 오프셋을 각각 ±4 mm, 높이를 ±2 mm 바꾸며 같은 배치에서 성공 수와 누적 보상을 비교한다.

```bash
time python train_v2.py --workers 4 --out learning_new  # 큐브 자세별 집기 오프셋과 높이를 탐색하고 40회 비교로 정책 선택
```

### 4. 후보 채택 여부 확인

학습과 다른 시드 40개에서 후보 성공 수가 기존보다 높을 때만 채택한다. candidate.json은 탐색 후보이고, learning_new/policy.json이 비교를 마친 최종 정책이다.

```bash
python -c "import json; r=json.load(open('learning_new/comparison.json')); print(r['original'], r['candidate'], r['trials'], r['adopt_candidate'])"  # 기존·후보 정책의 성공 횟수, 비교 회차 수, 채택 여부 출력
```

### 5. 새 정책으로 제출 시드 평가 및 녹화

evaluate.py는 config/policy.json을 읽는다. 작업 사본에 최종 정책을 적용한 뒤 실행해 evaluation.json과 simulation.mp4를 확인한다.

```bash
cp learning_new/policy.json config/policy.json
python evaluate.py  # 선택한 집기 정책으로 시드 0~9를 평가하고 영상과 JSON 저장
```

## 시뮬레이션 영상 확인

배포 모델의 시드 0~9 영상 경로(저장소 루트 기준) `Doc/03_RobotLab_PoseGuidedGrasp/simulation.mp4`

**이번에 학습한 모델의 영상**은 5단계에서 `python evaluate.py`를 실행하면 작업 폴더에 생성된다. 아래 명령으로 해당 폴더를 열고 `simulation.mp4`를 더블클릭한다.

```bash
explorer.exe "$(wslpath -w "$PWD")"  # Windows 탐색기에서 이번 영상 폴더 열기
```

WSLg에서 녹화를 시작하면 `RobotLab recording` 창에 저장 중인 프레임이 표시된다. 창에서 `q` 또는 `Esc`를 누르면 창만 닫히고 녹화는 계속된다. 창 없이 녹화하려면 녹화 명령 끝에 `--no-preview`를 추가한다.


## 추가 실험 · 카메라 오차·큐브 질량·접촉 마찰 복합 시험

카메라가 큐브 위치를 조금 잘못 보고, 큐브 무게가 달라지고, 접촉면이 평소보다 미끄러운 상황을 한 회차에 함께 적용한다. 매 시드에서 질량과 관성은 기준의 70–130%, 미끄럼 마찰계수는 65–90%로 뽑는다. 카메라 XY에는 회차 동안 일정한 축별 편향(±3 mm)과 관측마다 바뀌는 잡음(표준편차 1 mm)을, yaw에는 각도 잡음(표준편차 3°)을 준다. 위치·각도 오차는 검출 좌표 수준에서 모사한다. 정책은 오차가 섞인 큐브 자세로 집기 동작을 선택하고 위치를 보정한다. 성공 여부는 MuJoCo의 실제 큐브와 그리퍼 상태로 판정한다. 집기·들기·운반 후 그리퍼를 해제하고 큐브 밑면 전체가 목표 안에 2초 연속 머물러야 한다.

### 기본 벤치마크 · 320회

**배포 정책 실측 결과는 274/320회 성공(85.6%)이다.** 네 모델 모두 시드 1700000–1700319를 사용한다. 관측 방식과 성공 판정은 각 모델의 구현을 따른다.

배포 정책만 평가하려면 1단계에서 소스 복사와 패키지 설치를 마친 뒤 이 절로 건너뛴다. 아래 명령은 해당 WSL 작업 폴더에서 실행한다. 재학습 없이 위 결과를 재현하려면 탐색기에서 `Model/03_RobotLab_PoseGuidedGrasp/policies/policy.json` **파일**을 선택하고 Ctrl+Shift+C로 경로를 복사한다.

```bash
source .venv/bin/activate
IFS= read -r -p '배포 정책 파일의 Windows 경로: ' policy_win
policy=$(wslpath -u "${policy_win//\"/}")
python -m grasp.benchmark --policy "$policy" --start-seed 1700000 --trials 320  # 배포 정책으로 전체 320개 시드 평가
```

위에서 학습한 모델을 시험하려면 `"$policy"`를 `config/policy.json`로 바꾼다. 터미널에는 시드별 종료 사유와 누적 성공 횟수/완료 횟수가 표시된다. 배포 정책의 마지막 줄은 `복합 시험 최종 성공 274/320 (85.6%)`다. 실행마다 질량·마찰 배율과 회차별 결과를 새 `outputs/combined/run_*/trials.csv`에 저장한다.

### 빠른 검사 · 10회

같은 작업 폴더에서 위와 같이 `policy`를 설정하고 실행한다. 전체 시험의 처음 10개 시드(1700000–1700009)만 검사한다. 배포 정책의 이 구간 결과는 **9/10 (90.0%)**다.

```bash
python -m grasp.benchmark --policy "$policy" --start-seed 1700000 --trials 10  # 처음 10개 시드로 빠르게 동작 확인
```
