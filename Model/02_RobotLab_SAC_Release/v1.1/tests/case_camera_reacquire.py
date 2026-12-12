import pytest
import numpy as np
from pick_place.placement import Placement
from pick_place.ros_node import check_cube_timeout


def release():
    p = Placement()
    for t, x, z, close in [(3., .29, .01, 1.), (4., .29, .038, 1.), (8.6, .387, .031, -1.)]:
        p.command(t, np.array([0., 0., 0., close]), "release", np.array([x, 0., z]),
                  True, False, np.array([.39, 0.]), np.array([.008, .008, .006]))
    return p


def test_occlusion_at_release_and_reacquisition():
    p = release()
    assert p.stage == "opening"
    with pytest.raises(RuntimeError, match="no cube detection"):
        check_cube_timeout(8.7, 3.48, 5., False, p)
    assert check_cube_timeout(8.7, 3.48, 5., False, p, 8.6)
    for stage in ("rise", "clear_view", "verify"):
        p.stage = stage
        assert check_cube_timeout(12., 3.48, 5., False, p, 11.9)
    assert not check_cube_timeout(12.1, 12., 5., False, p, 12.)
    with pytest.raises(RuntimeError, match="no cube detection"):
        check_cube_timeout(13.61, 3.48, 5., False, p, 13.6)


def test_no_grace_without_vision_or_release():
    with pytest.raises(RuntimeError, match="frame stale"):
        check_cube_timeout(8.7, 3.48, 5., False, release(), 8.)
    with pytest.raises(RuntimeError, match="no cube detection"):
        check_cube_timeout(8.7, 3.48, 5., False, Placement(), 8.6)
