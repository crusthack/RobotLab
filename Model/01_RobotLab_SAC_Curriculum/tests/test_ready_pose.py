"""Offline checks for the repository's 01 ready pose. No ROS or servos."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("ready_pose", ROOT / "ready_pose.py")
rp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rp)


@pytest.fixture
def settings():
    return (rp.read_yaml(rp.MODEL / "config.yaml")["task"],
            rp.read_yaml(rp.MODEL / "robot_params.yaml")["/**"]["ros__parameters"],
            rp.read_yaml(ROOT / "driver/so101_driver/config/joints.yaml"))


def test_ready_angles(settings):
    task, params, _ = settings
    names, ready, target = rp.ready_target(*settings)
    assert names[-1] == "gripper" and ready[-1] == task["gripper"]["open_rad"]
    np.testing.assert_allclose(target * params["joint_signs"] + params["joint_offsets"], ready)
    msg = SimpleNamespace(name=names[::-1], position=target[::-1])
    np.testing.assert_allclose(rp.positions(names, msg), target)


@pytest.mark.parametrize("key,value", [("joint_signs", 0), ("joint_offsets", 20),
                                        ("joint_offsets", float("nan"))])
def test_reject_calibration(settings, key, value):
    settings[1][key][0] = value
    with pytest.raises(ValueError):
        rp.ready_target(*settings)


def test_reject_incomplete_state(settings):
    names = settings[1]["joint_names"]
    with pytest.raises(KeyError):
        rp.positions(names, SimpleNamespace(name=names[:-1], position=[0] * 5))


def test_default_does_not_use_ros(monkeypatch):
    monkeypatch.setattr("sys.argv", ["ready_pose.py"])
    monkeypatch.setattr(rp, "observe", lambda *args: pytest.fail("offline only"))
    assert rp.main() == 0


def test_read_only_and_move_do_not_overlap(monkeypatch):
    monkeypatch.setattr("sys.argv", ["ready_pose.py", "--check", "--move"])
    with pytest.raises(SystemExit):
        rp.main()
