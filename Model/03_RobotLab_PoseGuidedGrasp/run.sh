#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
mode=${1:-evaluate}
case "$mode" in evaluate|video|preflight) ;; *) echo "Usage: bash run.sh [evaluate|video|preflight]" >&2; exit 2;; esac
if [[ $(uname -s)/$(uname -m) != Linux/x86_64 ]]; then
    echo "이 실행 환경은 x86-64 Ubuntu/WSL용입니다." >&2
    exit 1
fi
read -r digest < runtime/sha256
[[ $digest =~ ^[0-9a-f]{64}$ ]] || { echo "Invalid runtime checksum" >&2; exit 1; }
cache="${XDG_CACHE_HOME:-$HOME/.cache}/robotlab-portable"
mkdir -p -- "$cache"
runtime="$cache/$digest"
(
    flock -x 9
    if [[ ! -x "$runtime/bin/python3.11" ]]; then
        tmp=$(mktemp -d "$cache/install.XXXXXXXX")
        trap 'rm -f -- "$tmp/bundle.tgz"; rmdir -- "$tmp" 2>/dev/null || true' EXIT
        cat runtime/linux-x86_64.part* > "$tmp/bundle.tgz"
        printf '%s  %s\n' "$digest" "$tmp/bundle.tgz" | sha256sum -c -
        mkdir "$tmp/python"
        tar -xzf "$tmp/bundle.tgz" -C "$tmp/python"
        mv -T "$tmp/python" "$runtime"
    fi
) 9>"$cache/$digest.lock"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python="$runtime/bin/python3.11"
if [[ $mode == preflight ]]; then
    shift
    exec "$python" -Es -m field.field_preflight "$@"
fi
if [[ $mode == video ]]; then
    shift
    export MUJOCO_GL=${MUJOCO_GL:-egl}
    exec "$python" -Es -m grasp.evaluate "$@"
fi
exec "$python" -Es -m grasp.evaluate_headless
