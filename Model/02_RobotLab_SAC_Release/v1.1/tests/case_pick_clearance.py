import numpy as np
import pytest

from pick_place.placement import PickClearance


def step(pick, t, x, z, held=True, phase="carry", grip=1.):
    return pick.command(t, np.array([-.8, .4, .9, grip]), phase,
                        np.array([x, 0., z]), held, np.array([.390, 0.]),
                        np.array([.008, .008, .006]))


def test_close_lift_and_recover_height():
    p = PickClearance()
    np.testing.assert_array_equal(step(p, 0, .300, .012, False, "close"), [0, 0, 0, 1])
    np.testing.assert_array_equal(step(p, .4, .300, .012, True, "close"), [0, 0, 0, 1])
    for t, z in ((.6, .012), (.75, .030), (.8, .036)):
        action = step(p, t, .300, z)
        assert p.stage == "vertical" and action[2] > 0
        np.testing.assert_array_equal(action[:2], [0, 0])
    action = step(p, .9, .300, .038)
    assert p.stage == "transport" and action[0] == 0 and action[1] > 0
    np.testing.assert_array_equal(step(p, 1., .319, .020)[:2], [0, 0])
    with pytest.raises(RuntimeError, match="grip lost"):
        step(p, 1.1, .325, .032, held=False)


def test_timeout_and_open():
    p = PickClearance()
    step(p, 0., .300, .012, False)
    with pytest.raises(RuntimeError, match="no confirmed lift"):
        step(p, 1.6, .300, .012, False)
    assert step(p, 2., .300, .012, False, grip=-1.)[3] < 0
    assert p.stage is None
    step(p, 3., .300, .012)
    with pytest.raises(RuntimeError, match="clearance timeout"):
        step(p, 5.2, .300, .012)


def test_drift_correction_before_abort():
    p = PickClearance()
    step(p, 0., .294, .011, phase="lift")
    near = step(p, .05, .292, .012)
    far = step(p, .25, .285, .016)
    assert near[0] * .008 == pytest.approx(.0009)
    assert far[0] * .008 == pytest.approx(.003)
    assert far[2] == pytest.approx(0.)
    assert far[3] == near[3] == 1.
    with pytest.raises(RuntimeError, match="excessive lateral drift"):
        step(p, .35, .280, .040)


def test_drift_recovered_before_starting_transport():
    p = PickClearance()
    step(p, 0., .294, .011, phase="lift")
    cmd = step(p, .3, .287, .037)
    assert p.stage == "vertical" and cmd[2] == 0
    step(p, .5, .293, .038)
    assert p.stage == "transport"


def test_low_transport_stops_horizontal_motion_at_field_height():
    pick = PickClearance()
    step(pick, 0., .2931, .0109, phase="lift")
    step(pick, .8, .2931, .0389)
    for x, z in ((.3746, .0236), (.3454, .0259)):
        cmd = step(pick, 1., x, z)
        assert pick.stage == "transport"
        np.testing.assert_array_equal(cmd[:2], [0., 0.])
        assert cmd[2] > 0 and cmd[3] > 0


def test_measured_progress_at_field_timeout():
    p = PickClearance()
    p.progress_grace = True
    step(p, 0., .3017, .011, phase="lift")
    for i in range(10):
        cmd = step(p, 1.60 + i * .05, .2977, .0293 + i * .0005)
    assert p.stage == "vertical" and cmd[2] > 0 and cmd[3] == 1.
    step(p, 2.10, .298, .0365)
    assert p.stage == "transport"


@pytest.mark.parametrize("scenario", ["stall", "far", "hard_limit", "feedback_gap"])
def test_lift_grace_is_bounded(scenario):
    p = PickClearance()
    p.progress_grace = True
    step(p, 0., .30, .011, phase="lift")
    for i in range(29 if scenario == "hard_limit" else 9):
        if scenario == "hard_limit":
            z = .028 + i * .0002
        elif scenario == "stall":
            z = .033
        else:
            z = (.016 if scenario == "far" else .030) + .0003 * i
        step(p, 1.60 + i * .05, .30, z)
    with pytest.raises(RuntimeError, match="clearance timeout.*target_z_mm"):
        step(p, 3.05 if scenario == "hard_limit" else 2.25 if scenario == "feedback_gap" else 2.05,
             .30, .034 if scenario in ("hard_limit", "feedback_gap") else z)


def test_progress_after_second_pick_at_22mm():
    p = PickClearance()
    p.progress_grace = p.allow_slow_lift = True
    step(p, 0., .299, .010, phase="lift")
    for i in range(10):
        cmd = step(p, 1.60 + .05*i, .2961, .021 + .00014*i)
    assert p.stage == "vertical" and cmd[2] > 0
    with pytest.raises(RuntimeError, match="lift clearance timeout"):
        step(p, 3.01, .2961, .024)


def stable_pick():
    p = PickClearance()
    p.stable_lift = p.progress_grace = p.allow_slow_lift = True
    step(p, 0., .2956, .010, phase="lift")
    return p


def test_stable_field_trace_37_8mm():
    p = stable_pick()
    for t, x, z in [(2.10, .2910, .0372), (2.15, .2910, .0372),
                    (2.20, .2910, .0372), (2.25, .29135, .0375)]:
        cmd = step(p, t, x, z)
        assert p.stage == "vertical" and cmd[2] == 0
    step(p, 2.30, .29156, .0378)  # 4.04 mm rounds to the logged 4.0 mm
    assert p.stage == "transport"


def test_stable_alignment_has_its_own_deadline():
    p = stable_pick()
    step(p, 2.95, .289, .036)
    step(p, 4.1, .289, .036)
    with pytest.raises(RuntimeError, match="horizontal alignment timeout"):
        step(p, 4.5, .289, .036)


def test_stable_slow_lift_has_a_hard_limit():
    p = stable_pick()
    for i in range(30):
        step(p, 2.55 + .05*i, .2956, .025 + i*.0002)
    with pytest.raises(RuntimeError, match="lift clearance timeout"):
        step(p, 4.05, .2956, .031)


def test_stable_stall_and_drift_guards():
    p = stable_pick()
    step(p, 2.95, .2956, .022)
    with pytest.raises(RuntimeError, match="lift clearance timeout"):
        step(p, 3.05, .2956, .022)
    with pytest.raises(RuntimeError, match="excessive lateral drift"):
        step(stable_pick(), 2.3, .280, .0378)


def test_stable_y_drift_trace_recovers():
    p = stable_pick()
    for t, y in ((.20, .0072), (.25, .0115), (.30, .0128), (.35, .0120)):
        cmd = p.command(t, np.array([-.2, 0., 1., 1.]), "lift",
                        np.array([.2929, y, .0176]), True, np.array([.39, 0.]),
                        np.array([.008, .008, .006]))
        if t >= .30:
            assert cmd[2] == 0 and cmd[1] < 0 and np.linalg.norm(cmd[:2]) <= .125001
    assert step(p, .45, .295, .021)[2] > 0
    step(p, .9, .295, .038)
    assert p.stage == "transport"


@pytest.mark.parametrize("t,x", [(.25, .281), (.6, .2825)])
def test_stable_drift_growing_or_persistent(t, x):
    p = stable_pick()
    step(p, .2, .2825, .018)
    with pytest.raises(RuntimeError, match="excessive lateral drift"):
        step(p, t, x, .018)


def test_landing_pause_before_release():
    p = stable_pick()
    step(p, .9, .295, .038)
    step(p, 1.4, .38, .035)
    cmd = step(p, 1.5, .373, .028, phase="lower", grip=-1.)
    assert p.realigning and cmd[0] > 0 and cmd[2] == 0 and cmd[3] > 0
    assert step(p, 1.6, .38, .028, grip=-1.)[3] < 0
    assert not p.realigning


@pytest.mark.parametrize("x,z,held", [(.37,.03,True), (.373,.02,True), (.373,.03,False)])
def test_landing_abort(x, z, held):
    p = stable_pick()
    step(p, .9, .295, .038)
    step(p, 1.4, .38, .035)
    with pytest.raises(RuntimeError, match="landing area|grip lost"):
        step(p, 1.5, x, z, held=held)
