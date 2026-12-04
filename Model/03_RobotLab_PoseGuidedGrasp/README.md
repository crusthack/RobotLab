# RobotLab PoseGuidedGrasp

실행 정책은 [policy.json](policies/policy.json)이다. 배포본의 시드 0~9 검증 결과는 **10/10**이다.

이 폴더 전체를 x86-64 Ubuntu 또는 Windows의 Ubuntu WSL에 복사한다. USB로 옮길 때도 runtime과 models를 포함한다. CPU용 Python 3.11과 추론 라이브러리가 들어 있다.

- Windows에서는 기본 WSL 배포판이 x86-64 Ubuntu이면 [Run_WSL.cmd](Run_WSL.cmd)를 더블클릭한다. 다른 배포판이 기본이면 사용할 Ubuntu 터미널에서 아래 명령을 직접 실행한다.
- Ubuntu/WSL 터미널에서는 이 폴더에서 `bash run.sh`를 실행한다. 시드 0~9의 MuJoCo 결과가 터미널과 outputs 아래 새 평가 폴더에 기록된다.
- 영상은 `bash run.sh video`로 생성한다. EGL/OpenGL을 지원하는 그래픽 환경이 필요하다. outputs 아래 새 video_ 폴더에 simulation.mp4와 evaluation.json을 저장한다.
- 처음 실행하면 runtime 조각의 체크섬을 검사하고 사용자 캐시에 실행 환경을 푼다. 인터넷·pip·관리자 권한 없이 동작한다. 캐시 경로는 XDG_CACHE_HOME 또는 ~/.cache 아래 robotlab-portable이다.
- 시뮬레이션 기본 평가에는 모터와 ROS가 필요하지 않다. Linux 시스템 공유 라이브러리와 bash, tar, flock, sha256sum을 사용한다. Jetson ARM64는 동봉 런타임의 대상이 아니다.
실제 로봇은 [실물 실습 안내](field/실물_실습안내.md)에 따라 ROS 카메라 보정과 배정 장비의 드라이버·가동 범위 검증이 필요하다.

현장 상태 파일과 장비 제한 파일을 준비한 후 무구동 경로 점검은 `bash run.sh preflight --state capture_01/state.json --limits site_limits.json`으로 수행한다. 기본 수업 예제의 X 상한 0.350 m는 목표 0.390 m보다 작아 예제 설정의 경로 검사가 거부될 수 있다.

WSLg에서 녹화를 시작하면 `RobotLab recording` 창에 저장 중인 프레임이 표시된다. 창에서 `q` 또는 `Esc`를 누르면 창만 닫히고 녹화는 계속된다. 창 없이 녹화하려면 녹화 명령 끝에 `--no-preview`를 추가한다.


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
"$py" -Es -m grasp.evaluate_headless  # 시드 0~9 평가와 결과 저장
"$py" -Es -m grasp.evaluate  # 같은 정책으로 10회 영상 녹화
```

시뮬레이션 영상 경로는 실행 후 출력된다. 배포 정책의 기존 영상 경로(저장소 기준)는 `Doc/03_RobotLab_PoseGuidedGrasp/simulation.mp4`다.
