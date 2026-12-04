# 02 SAC Placement 학습

**WSL 2 예상 학습 시간 · 약 10~15분**

기존 가중치에서 시작하는 네 단계와 각 스크립트의 내부 평가를 합친 시간이다. 이전 WSL 실행의 단계별 출력 생성 시각으로 추산하면 약 2분 38초 + 2분 12초 + 2분 39초 + 2분 6초, 합계 약 9분 35초다. 01번을 처음부터 학습하는 시간은 별도다. 기준 PC는 Core Ultra 9 285K이며, 환경 설치와 마지막 10회 영상 렌더링 시간은 별도다.

**학습 중 터미널 출력** · 각 단계가 터미널에 진행 표를 출력한다. SAC 업데이트에는 actor·critic 손실이, 시연 모방 단계에는 imitation_loss가 표시된다. ETA는 현재 단계 기준이고 성공률 0.02는 2%다.

## WSL에서 학습하기

Windows PowerShell에서 설치된 배포판 이름을 확인한다. 두 번째 줄의 `<Ubuntu 배포판 이름>`을 목록에 나온 이름으로 바꿔 실행한다. 이미 Ubuntu 터미널이면 1단계부터 시작한다.

```powershell
wsl --list --verbose
wsl -d "<Ubuntu 배포판 이름>"
```

이후 명령은 같은 **Ubuntu Bash** 창에서 순서대로 실행한다.

### 1. 소스를 WSL 홈에 복사하고 Python 환경 준비

Windows 탐색기에서 `RobotLab\Simulation`을 열고 **`02_RobotLab_SAC_Placement` 폴더를 선택한 상태에서 Ctrl+Shift+C**를 누른다. Ubuntu 터미널에서 아래 한 줄을 실행한다. 입력 안내가 뜨면 복사한 경로를 **Ctrl+Shift+V**로 붙여넣고 Enter를 누른다. 탐색기가 붙인 큰따옴표는 그대로 둔다.

```bash
IFS= read -r -p '모델 폴더의 Windows 경로: ' model_win
```

다음 두 줄을 실행하면 `C:\...` 경로가 `/mnt/c/...`로 변환되고 선택한 모델 폴더로 이동한다.

```bash
cd -- "$(wslpath -u "${model_win//\"/}")"
pwd
```

출력 경로의 끝이 `/Simulation/02_RobotLab_SAC_Placement`인지 확인한 뒤, WSL 홈에 이번 학습용 사본을 만든다.

```bash
work=$(mktemp -d "$HOME/robotlab-02-XXXXXXXX")
cp -r config.yaml requirements.txt models pick_place "$work/"
mkdir "$work/training"
cp -r training/*.py training/original "$work/training/"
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
python -m pip install torch==2.9.1 --index-url https://download.pytorch.org/whl/cpu  # CPU용 PyTorch 설치
python -m pip install -r requirements.txt  # 학습과 시뮬레이션에 필요한 패키지 설치
```

### 2. 원본 체크포인트에서 첫 개선 모델 생성

training/original/policy_final.zip에서 시작한다. 시연 데이터로 정책을 개선하고 검증한 최상위 모델을 training/improved에 저장한다. 하위 스크립트가 현재 프로젝트의 pick_place를 찾도록 경로를 지정한다.

```bash
export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"
time python training/improve_sac.py  # 원본 SAC 가중치를 시연 데이터로 개선하고 검증 우수 모델 저장
```

### 3. 행동을 반복 학습하고 출력 편향 조정

iterate_sac는 여러 차례 모은 관측·교사 행동으로 actor를 갱신한다. refine_sac는 네 행동 출력의 편향 후보를 탐색한다. 첫 번째 명령이 성공하면 두 번째 명령을 입력한다.

```bash
time python training/iterate_sac.py  # 새 시연을 모아 정책을 반복 학습하고 검증 성적이 오른 후보 선택
time python training/refine_sac.py  # 네 행동 출력의 편향을 조정해 집기와 운반 성공률 비교
```

### 4. 운반·하강·개방 단계 미세조정

refined/policy_best.zip을 읽어 240개 시연 후보 중 성공한 시연을 사용한다. 운반·하강·개방을 더 자주 샘플링하고, 검증 32회에서 기준 정책보다 성공 횟수가 많은 후보를 채택한다. 선택 내역은 selection.json에 저장한다.

```bash
time python training/placement_train.py  # 운반·하강·개방 시연에 가중치를 두어 미세조정
python -m json.tool training/placement_v3/selection.json  # 최종 선택된 체크포인트와 후보별 검증 결과 출력
```

### 5. 최종 선정 가중치 평가

방금 학습한 파일을 명시해 시드 0~9의 회차별 성공과 종료 사유를 확인한다. 실습에 사용할 가중치는 training/placement_v3/policy_best.zip이다.

```bash
python -m pick_place.evaluate --policy training/placement_v3/policy_best.zip --seeds 0-9 --output-dir outputs/placement_test  # 선택된 배치 정책을 시드 0~9로 평가하고 CSV와 JSON 저장
cat outputs/placement_test/evaluation_summary.json
```

## 시뮬레이션 영상 확인

배포 모델의 시드 0~9 영상 경로(저장소 루트 기준) `Doc/02_RobotLab_SAC_Placement/simulation.mp4`

**이번에 학습한 모델의 영상**은 5단계 평가 후 아래 두 줄로 확인한다. 첫 줄이 끝나면 두 번째 줄로 폴더를 열고 `simulation.mp4`를 더블클릭한다.

```bash
python -m pick_place.record_video --policy training/placement_v3/policy_best.zip --seeds 0-9 --output outputs/placement_video/simulation.mp4  # 이번 학습에서 채택한 모델의 10회 동작을 녹화
explorer.exe "$(wslpath -w "$PWD/outputs/placement_video")"  # Windows 탐색기에서 녹화 폴더 열기
```

WSLg에서 녹화를 시작하면 `RobotLab recording` 창에 저장 중인 프레임이 표시된다. 창에서 `q` 또는 `Esc`를 누르면 창만 닫히고 녹화는 계속된다. 창 없이 녹화하려면 녹화 명령 끝에 `--no-preview`를 추가한다.

기본 녹화 화면은 04번과 같은 왼쪽 탑뷰·오른쪽 사선뷰다. 기존 단일 화면은 녹화 명령에 `--camera demo_view`를 추가해 선택한다.

평가 중 탑뷰와 사선뷰를 보려면 위의 `python -m pick_place.evaluate` 평가 명령에 `--preview`를 추가한다. 영상 파일은 녹화 명령으로 저장한다.


## 추가 실험 · 카메라 오차·큐브 질량·접촉 마찰 복합 시험

카메라가 큐브 위치를 조금 잘못 보고, 큐브 무게가 달라지고, 접촉면이 평소보다 미끄러운 상황을 한 회차에 함께 적용한다. 매 시드에서 질량과 관성은 기준의 70–130%, 미끄럼 마찰계수는 65–90%로 뽑는다. 카메라 XY에는 회차 동안 일정한 축별 편향(±3 mm)과 관측마다 바뀌는 잡음(표준편차 1 mm)을, yaw에는 각도 잡음(표준편차 3°)을 준다. 위치·각도 오차는 검출 좌표 수준에서 모사한다. SAC는 기존 카메라의 지연·가림·검출 잡음 위에 이 오차를 추가한다. 성공 여부는 MuJoCo의 실제 큐브와 그리퍼 상태로 판정한다. 집기·들기·운반 후 그리퍼를 해제하고 큐브 밑면 전체가 목표 안에 2초 연속 머물러야 한다.

### 기본 벤치마크 · 320회

**배포 정책 실측 결과는 138/320회 성공(43.1%)이다.** 네 모델 모두 시드 1700000–1700319를 사용한다. 관측 방식과 성공 판정은 각 모델의 구현을 따른다.

배포 정책만 평가하려면 1단계에서 소스 복사와 패키지 설치를 마친 뒤 이 절로 건너뛴다. 아래 명령은 해당 WSL 작업 폴더에서 실행한다. 재학습 없이 위 결과를 재현하려면 탐색기에서 `Model/02_RobotLab_SAC_Placement/policies/policy_best.zip` **파일**을 선택하고 Ctrl+Shift+C로 경로를 복사한다.

```bash
source .venv/bin/activate
IFS= read -r -p '배포 정책 파일의 Windows 경로: ' policy_win
policy=$(wslpath -u "${policy_win//\"/}")
python -m pick_place.benchmark --policy "$policy" --start-seed 1700000 --trials 320  # 배포 정책으로 전체 320개 시드 평가
```

위에서 학습한 모델을 시험하려면 `"$policy"`를 `training/placement_v3/policy_best.zip`로 바꾼다. 터미널에는 시드별 종료 사유와 누적 성공 횟수/완료 횟수가 표시된다. 배포 정책의 마지막 줄은 `복합 시험 최종 성공 138/320 (43.1%)`다. 실행마다 질량·마찰 배율과 회차별 결과를 새 `outputs/combined/run_*/trials.csv`에 저장한다.

### 빠른 검사 · 10회

같은 작업 폴더에서 위와 같이 `policy`를 설정하고 실행한다. 전체 시험의 처음 10개 시드(1700000–1700009)만 검사한다. 배포 정책의 이 구간 결과는 **6/10 (60.0%)**다.

```bash
python -m pick_place.benchmark --policy "$policy" --start-seed 1700000 --trials 10  # 처음 10개 시드로 빠르게 동작 확인
```
