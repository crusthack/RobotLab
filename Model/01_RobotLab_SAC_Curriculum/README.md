# 01 Student Best · 정책 확인

실물 실행은 [ONESHOT](../../ONESHOT.md)을 따른다. 관절 영점과 파지 설정은 [실물 운용 가이드](실물_운용_가이드.md)에서 확인한다.

## 1. WSL에서 시뮬레이션 준비

Ubuntu에 Git과 Python 3.11 및 venv가 설치된 환경 기준이다. 이미 복제했다면 첫 줄은 건너뛴다. Jetson과 별도의 가상환경을 쓴다.

```bash
git clone --depth 1 --branch main https://github.com/crusthack/RobotLab.git ~/RobotLab
cd ~/RobotLab/Model/01_RobotLab_SAC_Curriculum
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install torch==2.9.1 --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r requirements-robot.txt
python -m pytest -q  # 환경과 판정, 준비 자세 계산 검사
```

## 2. 원본 가중치와 기본 시드 확인

```bash
sha256sum policies/asym_s13_v4l_policy_best.zip
python -m pick_place.evaluate --policy policies/asym_s13_v4l_policy_best.zip --seeds 0-9 --output-dir outputs/check  # MuJoCo에서 10회 평가
```

SHA-256은 `2214c11a631301f0c0a2078a9c7eefa072db71f42cb6f7478a7695d877faaf66`이다. WSL 검증 결과는 기본 시드 10/10이다. 결과는 `outputs/check/`에서 확인한다. 이 시험에는 실물 카메라와 ROS 통신이 포함되지 않는다.

## 3. 현장 준비

저장소 루트에서 `python ready_pose.py`를 실행하면 정책 기준 각도와 장비 보정 후 목표각을 비교할 수 있다. 이 명령은 관절 명령을 보내지 않는다. 장비에서 피드백을 읽는 `--check`와 모터를 움직이는 `--move`는 ONESHOT 6절의 조건을 먼저 확인한다.
