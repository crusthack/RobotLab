#!/usr/bin/env bash
# Assemble an isolated copy using only the repository's shared 02 assets.
set -eo pipefail
version=$(cd "$(dirname "$0")" && pwd -P)
src=$(dirname "$version")
dst=${1:?usage: build.sh NEW_DIRECTORY [--test]}
mkdir "$dst"
mkdir "$dst/pick_place"
cp "$src"/pick_place/*.py "$dst/pick_place/"
cp "$version"/pick_place/*.py "$dst/pick_place/"
cp -R "$src/models" "$src/config" "$dst/"
cp "$src/robot_params.yaml" "$version"/{run,ready_pose.py,check_ros.py} "$dst/"
chmod +x "$dst/run"
if [[ ${2:-} == --test ]]; then
    mkdir -p "$dst/tests" "$dst/candidates"
    cp -R "$src/candidates/z12" "$dst/candidates/"
    cp -R "$src/policies" "$dst/"
    cp "$src"/tests/test_*.py "$dst/tests/"
    for file in "$version"/tests/case_*.py; do
        cp "$file" "$dst/tests/test_${file##*/case_}"
    done
    cp "$version/simulate.py" "$dst/"
else
    cp -R "$src/candidates/z12/"{config,models} "$dst/"
    mkdir "$dst/policies"
    cp "$src/candidates/z12/policies/policy_z12_router90.zip" "$dst/policies/"
fi
