# Jetson 비전 환경 설치

## 1. 환경 확인

### 1.1 실행 폴더와 Python 환경

Jetson의 시스템 Python이 NVIDIA torch와 OpenCV를 읽을 수 있어야 한다. [ONESHOT 2-1절](../../ONESHOT.md)에서 공용 가상환경을 이미 만들었다면 첫 블록은 생략한다.

```bash
source ~/RobotLab/field_setup.bash base &&
python3 -m venv --system-site-packages .venv
```

```bash
source ~/RobotLab/field_setup.bash yolo &&
command -v python3 && command -v colcon && python3 -m pip --version
```

Python과 pip 경로는 자기 계정의 `~/RobotLab/.venv/` 아래여야 한다.

### Python 패키지 설치

이 안내는 Jetson의 NVIDIA torch 2.4 / CUDA 12.2 기준이다.
공용 가상환경에서 아래 명령을 순서대로 실행한다. `sudo`는 사용하지 않는다.
YOLO 학습·추론에 필요한 Ultralytics 8.3.253과 의존성을 설치하고,
기존 NVIDIA torch·NumPy·시스템 OpenCV는 유지한다. [환경 예시](../jetson-constraints.example.txt)는 특정 설치의 버전 기록이다. 아래 명령은 현재 장치의 버전을 읽어 `.venv/vision-constraints.txt`에 저장한다.

```bash
source ~/RobotLab/field_setup.bash yolo &&
(
set -e
# 기존 GPU 패키지 버전을 고정한다.
python3 - <<'PY'
import sys
import torch
from importlib.metadata import version
from pathlib import Path
assert sys.prefix != sys.base_prefix, 'venv 활성화 필요'
assert torch.__version__.startswith('2.4.'), 'Jetson용 NVIDIA torch 2.4가 필요합니다'
assert torch.cuda.is_available(), 'NVIDIA torch의 CUDA 환경을 확인하세요'
Path('../.venv/vision-constraints.txt').write_text(
    ''.join(f'{name}==={version(name)}\n' for name in ('torch', 'numpy'))
)
PY

# 빌드 도구와 학습·추론 의존성을 설치한다.
python3 -m pip install -c ../.venv/vision-constraints.txt \
  'setuptools<81' wheel ninja \
  'matplotlib>=3.3.0' 'Pillow>=7.1.2' 'PyYAML>=5.3.1' \
  'requests>=2.23.0' 'scipy==1.11.4' 'psutil>=5.8.0' \
  'polars>=0.20.0' 'ultralytics-thop>=2.0.18'

# CUDA NMS를 사용할 수 있으면 기존 torchvision을 유지한다.
if ! python3 -c "import torch, torchvision; torchvision.ops.nms(torch.zeros((1,4),device='cuda'), torch.ones(1,device='cuda'), 0.5)"; then
(
set -e
export CUDA_HOME=/usr/local/cuda
export PATH="$CUDA_HOME/bin:$PATH"
command -v git
command -v g++
test -x "$CUDA_HOME/bin/nvcc"
mkdir -p ~/RobotLab/outputs/build
VISION_BUILD_DIR=$(mktemp -d "$HOME/RobotLab/outputs/build/torchvision-0.19.0.XXXXXX")
git clone --depth 1 --branch v0.19.0 https://github.com/pytorch/vision.git "$VISION_BUILD_DIR"
cd "$VISION_BUILD_DIR"
FORCE_CUDA=1 MAX_JOBS=2 BUILD_VERSION=0.19.0 \
  python3 -m pip install --no-build-isolation --no-deps .
)
fi

# 추론과 학습에 쓰는 YOLO 패키지를 설치한다.
python3 -m pip install --no-deps ultralytics==8.3.253

# 이후 설치에서도 torchvision 버전을 유지한다.
python3 - <<'PY'
from importlib.metadata import version
from pathlib import Path
with Path('../.venv/vision-constraints.txt').open('a') as f:
    f.write(f'torchvision==={version("torchvision")}\n')
PY
)
```

각 명령이 오류 없이 끝난 다음 다음 명령으로 진행한다. torchvision 빌드는 시간이 걸린다.
`--no-build-isolation --no-deps`는 기존 NVIDIA torch를 사용해 빌드하고,
Ultralytics의 `--no-deps`는 시스템 OpenCV와 GPU 패키지의 자동 교체를 막는다.
설치가 끝나면 바로 아래의 패키지 검사와 CUDA NMS 검사를 실행한다.

### 1.2 패키지 설치 상태와 GPU 확인

환경을 활성화한 터미널에서 다음을 실행한다. 패키지별 OK 또는 FAIL을 확인한다.
버전의 `-` 표시는 버전 속성이 없는 모듈이며, 설치 실패를 뜻하지 않는다.

```bash
source ~/RobotLab/field_setup.bash yolo &&
{
python3 - <<'PY'
import importlib
import sys

failed = []
for name in (
    'numpy', 'yaml', 'cv2', 'torch', 'torchvision', 'ultralytics',
    'matplotlib', 'PIL', 'scipy', 'requests', 'psutil', 'polars', 'thop',
    'setuptools', 'rclpy', 'cv_bridge', 'ament_index_python', 'launch', 'launch_ros',
    'sensor_msgs.msg', 'geometry_msgs.msg', 'std_msgs.msg',
):
    try:
        module = importlib.import_module(name)
        print('OK  ', name, getattr(module, '__version__', '-'))
    except Exception as error:
        failed.append(name)
        print('FAIL', name, error)
sys.exit(bool(failed))
PY

python3 - <<'PY'
import cv2
import numpy as np
import torch
import torchvision
from cv_bridge import CvBridge
from importlib.metadata import version

assert version('ultralytics') == '8.3.253', 'Ultralytics 버전을 확인한다.'
assert torch.cuda.is_available(), 'CUDA를 사용할 수 없다.'
assert torchvision.extension._has_ops(), 'torchvision 연산을 사용할 수 없다.'
boxes = torch.tensor([[0., 0., 10., 10.]], device='cuda')
torchvision.ops.nms(boxes, torch.ones(1, device='cuda'), 0.5)
bridge = CvBridge()
image = np.zeros((8, 8, 3), dtype=np.uint8)
assert bridge.imgmsg_to_cv2(bridge.cv2_to_imgmsg(image, 'bgr8'), 'bgr8').shape == image.shape
print('GPU:', torch.cuda.get_device_name(0))
print('CUDA / torchvision CUDA NMS / cv_bridge: OK')
for line in cv2.getBuildInformation().splitlines():
    if 'GStreamer' in line or 'GUI:' in line:
        print(line)
PY
}
```

모든 패키지가 OK이고, GPU 이름과 연산 검사 OK가 출력되어야 한다.
GStreamer는 YES, GUI는 NONE이 아닌 사용 가능한 백엔드여야 한다.
검사 성공은 실제 카메라 수신이나 학습 완료를 보장하지 않는다. 재학습할 때만 수집 화면과 1 Epoch 시험 학습도 확인한다.

ONESHOT에서 넘어온 경우 여기서 [2-1절 정책 패키지 설치](../../ONESHOT.md)로 돌아간다.

### 1.3 카메라 연결 확인

촬영·라벨링·실시간 확인은 Jetson 데스크톱에서 실행한다. 카메라를 사용하는 다른 창은 먼저 종료한다.

```bash
source ~/RobotLab/field_setup.bash yolo &&
{
ls -l /dev/video*
echo "$DISPLAY"
}
```
