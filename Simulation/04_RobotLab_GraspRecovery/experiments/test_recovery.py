"""Check the real-driver recovery gate with simulated acquisition times."""
from unittest.mock import patch
import time
from experiments.test_supervisor import Clock, IO, make

def main():
    for case in ("ok","moving","occluded","reversed_time","near_goal","tilt","frozen"):
        clock=Clock()
        io=IO(clock)
        driver=make(io)
        original=io.read_state
        def read():
            state=original()
            now=clock.now()
            state["cube_xyz"]=[.31,.01,.0125]
            if case=="moving": state["cube_speed_m_s"]=.2
            if case=="occluded": state["placement_observed"]=False
            if case=="near_goal": state["cube_xyz"][0]=.38
            if case=="tilt": state["cube_tilt_rad"]=.3
            if case=="reversed_time" and now>5.09: state["camera_timestamp"]=now-.08
            if case=="frozen": state["camera_timestamp"]=5.
            return state
        io.read_state=read
        with patch.object(time,"monotonic",clock.now),patch.object(time,"sleep",clock.sleep):
            driver.lift_seen=driver.carry_seen=True
            try:
                driver.confirm_recovery(6.)
            except RuntimeError:
                assert case!="ok",case
            else:
                assert case=="ok" and clock.now()>=5.2
                assert not driver.lift_seen and not driver.carry_seen
            assert not io.commands
    print("PASS 7 recovery gate cases")

if __name__=="__main__":main()
