#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
python_bin="${PYTHON_BIN:-python}"
exec "$python_bin" -m pick_place.evaluate --policy "weights/policy_final.zip" --output-dir "outputs/evaluation_$(date +%Y%m%d_%H%M%S)" "$@"
