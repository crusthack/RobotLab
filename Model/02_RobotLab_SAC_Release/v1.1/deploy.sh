#!/usr/bin/env bash
# Run from WSL with an SSH destination, or directly on the Jetson with --local.
set -eo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)
mode=install
if [[ ${1:-} == --update ]]; then mode=update; shift; fi
[[ $# == 1 && ( "$1" == --local || "$1" != -* ) ]] || {
    echo "usage: bash deploy.sh [--update] user@jetson-or-hostname | --local" >&2
    exit 2
}
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
bash "$here/build.sh" "$tmp/package"
install_script=$(cat <<'REMOTE'
set -eo pipefail
dst="$HOME/rl02-stable"
root="$HOME/RobotLab"
if [[ -L "$dst" || ( -e "$dst" && ! -d "$dst" ) ]]; then
    echo "설치 경로를 확인하세요 $dst" >&2
    exit 1
fi
params="$root/outputs/02/robot_params.yaml"
if [[ -d "$dst" ]]; then
    [[ "$mode" == update ]] || { echo "Use --update for $dst"; exit 1; }
    (cd "$dst" && sha256sum --quiet -c files.sha256)
    params="$dst/robot_params.yaml"
elif [[ -s "$HOME/rl02-44cb4af/robot_params.yaml" ]]; then
    params="$HOME/rl02-44cb4af/robot_params.yaml"
fi
test -s "$params" || { echo "ONESHOT 2-4절에서 보정 파일을 준비하세요 $params"; exit 1; }
work=$(mktemp -d "$HOME/.rl02-stable.XXXXXXXX")
cd "$work"
tar -xf -
cp -L "$params" robot_params.yaml
echo "Calibration $params"
source "$root/field_setup.bash" check || exit 1
cd "$work"
bash -n run
python -m py_compile ready_pose.py pick_place/*.py
python -c "from pick_place.runtime import PolicyRuntime; PolicyRuntime('policies/policy_z12_router90.zip', placement_guard=True, pick_clearance=True)"
sha256sum policies/*.zip models/*.xml config/config.yaml robot_params.yaml ready_pose.py pick_place/*.py run check_ros.py > files.sha256
if [[ -d "$dst" ]]; then
    [[ "$mode" == update ]] || exit 1
    backup=$(mktemp -d "$HOME/rl02-stable-backup.XXXXXXXX")
    mv -T "$dst" "$backup/stable"
    echo "BACKUP $backup/stable"
fi
if ! mv -T --no-clobber "$work" "$dst" || test -d "$work"; then
    if [[ -n "${backup:-}" && ! -e "$dst" ]]; then mv -T "$backup/stable" "$dst"; fi
    exit 1
fi
echo "READY $dst/run (02 v1.1)"
REMOTE
)
install_script="mode=$mode
$install_script"
if [[ "$1" == --local ]]; then
    tar -C "$tmp/package" -cf - . | bash -c "$install_script"
else
    tar -C "$tmp/package" -cf - . | ssh "$1" "$install_script"
fi
