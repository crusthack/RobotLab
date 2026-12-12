import numpy as np
import pytest

from pick_place.placement import ClearanceTimeout, Placement


@pytest.mark.parametrize("stage", ["rise", "clear_view"])
def test_missed_viewpoint_is_distinct_from_feedback_loss(stage):
    placement = Placement()
    placement.stage = stage
    placement.started = 0.
    placement.anchor = np.array([.39, 0., .02])
    point = np.array([.39, 0., .045])
    args = (3.1, np.zeros(4), "rise", point, False)
    goal = np.array([.39, 0.])
    scale = np.array([.008, .008, .006])
    with pytest.raises(ClearanceTimeout):
        placement.command(*args, True, goal, scale)
    with pytest.raises(RuntimeError, match="feedback lost") as fault:
        placement.command(*args, False, goal, scale)
    assert not isinstance(fault.value, ClearanceTimeout)
