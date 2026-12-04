# RobotLab SAC Original

실행 정책은 [policy_final.zip](policies/policy_final.zip)이다. 배포본의 시드 0~9 검증 결과는 **0/10**이다.

이 폴더 전체를 x86-64 Ubuntu 또는 Windows의 Ubuntu WSL에 복사한다. USB로 옮길 때도 runtime과 models를 포함한다. CPU용 Python 3.11과 추론 라이브러리가 들어 있다.

- Windows에서는 기본 WSL 배포판이 x86-64 Ubuntu이면 [Run_WSL.cmd](Run_WSL.cmd)를 더블클릭한다. 다른 배포판이 기본이면 사용할 Ubuntu 터미널에서 아래 명령을 직접 실행한다.
- Ubuntu/WSL 터미널에서는 이 폴더에서 `bash run.sh`를 실행한다. 시드 0~9의 MuJoCo 결과가 터미널과 outputs 아래 새 평가 폴더에 기록된다.
- 영상은 `bash run.sh video`로 생성한다. EGL/OpenGL을 지원하는 그래픽 환경이 필요하다. 영상과 평가 기록은 outputs 아래 새 폴더에 저장된다.
- 처음 실행하면 runtime 조각의 체크섬을 검사하고 사용자 캐시에 실행 환경을 푼다. 인터넷·pip·관리자 권한 없이 동작한다. 캐시 경로는 XDG_CACHE_HOME 또는 ~/.cache 아래 robotlab-portable이다.
- 시뮬레이션 기본 평가에는 모터와 ROS가 필요하지 않다. Linux 시스템 공유 라이브러리와 bash, tar, flock, sha256sum을 사용한다. Jetson ARM64는 동봉 런타임의 대상이 아니다.
실물에서 SAC를 쓰려면 현장 ROS 드라이버에 26차원 관측과 4차원 행동을 연결해야 한다.

WSLg에서 녹화를 시작하면 `RobotLab recording` 창에 저장 중인 프레임이 표시된다. 창에서 `q` 또는 `Esc`를 누르면 창만 닫히고 녹화는 계속된다. 창 없이 녹화하려면 녹화 명령 끝에 `--no-preview`를 추가한다.

기본 녹화 화면은 04번과 같은 왼쪽 탑뷰·오른쪽 사선뷰다. 기존 단일 화면은 녹화 명령에 `--camera demo_view`를 추가해 선택한다.


## WSL에서 명령을 직접 실행하기

탐색기에서 이 모델 폴더를 선택하고 Ctrl+Shift+C로 경로를 복사한다. Ubuntu에서 첫 줄을 실행한 뒤 경로를 붙여넣는다.

```bash
IFS= read -r -p '복사한 Windows 모델 폴더 경로: ' model_win
cd -- "$(wslpath -u "${model_win//\"/}")"
```

첫 사용 시 아래 명령으로 동봉 런타임을 WSL 홈의 새 디렉터리에 푼다. 각 줄이 성공하면 다음 줄을 실행한다. 같은 터미널에서는 이후 평가·녹화 명령만 반복하면 된다.

```bash
runtime_dir=$(mktemp -d "$HOME/robotlab-runtime-XXXXXXXX")
cat runtime/linux-x86_64.part* > "$runtime_dir/bundle.tgz"
printf '%s  %s\n' "$(cat runtime/sha256)" "$runtime_dir/bundle.tgz" | sha256sum -c - && tar -xzf "$runtime_dir/bundle.tgz" -C "$runtime_dir" && rm -- "$runtime_dir/bundle.tgz"
py="$runtime_dir/bin/python3.11"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export MUJOCO_GL=egl
mkdir -p outputs
out=$(mktemp -d "$PWD/outputs/evaluation_XXXXXXXX")
"$py" -Es -m pick_place.evaluate --policy policies/policy_final.zip --output-dir "$out"  # 시드 0~9 평가와 결과 저장
video=$(mktemp -d "$PWD/outputs/video_XXXXXXXX")
"$py" -Es -m pick_place.record_video --policy policies/policy_final.zip --seeds 0-9 --output "$video/simulation.mp4"  # 10회 영상 녹화
```

시뮬레이션 영상 경로는 실행 후 출력된다. 배포 정책의 기존 영상 경로(저장소 기준)는 `Doc/01_RobotLab_SAC_Original/simulation.mp4`다.

평가 중 탑뷰와 사선뷰를 보려면 위의 `python -m pick_place.evaluate` 평가 명령(또는 동봉 Python의 같은 모듈 명령)에 `--preview`를 추가한다. 영상 파일은 녹화 명령으로 저장한다.
