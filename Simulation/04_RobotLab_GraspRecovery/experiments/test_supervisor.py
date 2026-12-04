"""Exercise actual segment/hold code against a deterministic fake clock and actuator."""
import time
from unittest.mock import patch
import numpy as np
from grasp.pick import OPEN
from field.supervised_driver import SupervisedDriver

class Clock:
    t=5.
    def now(self):return self.t
    def sleep(self,dt):self.t+=dt
class IO:
    def __init__(self,c):
        self.c=c;self.q=np.array([0.,0.,0.,0.,0.,OPEN]);self.stopped=False;self.commands=[]
        self.lift=False;self.stale=False;self.block=False;self.bad_frame=False
    def read_state(self):
        t=self.c.now()
        return dict(q=self.q.copy(),camera_timestamp=t-(1. if self.stale else 0.),joint_timestamp=t,
            safety_timestamp=t,path_clear=not self.block,ready=True,armed=True,fault=False,
            cube_xyz=[.390,0,.0125],yaw=0.,placement_observed=not(self.bad_frame and 5.9<t<6.2),
            pinched_verified=self.lift,cube_bottom_z=.04 if self.lift else 0.,cube_speed_m_s=0.,cube_tilt_rad=0.,footprint_margin_mm=9.,robot_cube_contact=False)
    def send_joint_positions(self,q):self.commands.append(q.copy());self.q=q.copy()
    def stop(self):self.stopped=True
def make(io):
    return SupervisedDriver(io,max_state_age=.15,tracking_error_rad=[.1]*6,period_s=.02,
        xy_bound_mm=2.,yaw_bound_deg=2.,surface_z=0.,rest_height_tol_m=.002,max_rest_speed_m_s=.01,max_tilt_rad=.08)
def main():
    c=Clock();io=IO(c);d=make(io)
    with patch.object(time,"monotonic",c.now),patch.object(time,"sleep",c.sleep):
        d.begin(12.);io.lift=True;goal=io.q.copy();goal[0]=.15;d.segment("test",goal,.4,12.)
        assert len(io.commands)>2 and np.allclose(io.q,goal)
        io.lift=False;io.bad_frame=True
        assert d.observe_released(2.,12.) and c.now()>=8.2
        for field in ["block","stale"]:
            setattr(io,field,True)
            before=len(io.commands)
            try:d.segment("blocked",goal,.5,12.)
            except RuntimeError:pass
            else:raise AssertionError(field)
            assert len(io.commands)==before
            setattr(io,field,False)
        d.stop();assert io.stopped
    print("PASS: interpolation, observed hold restart, blocked and stale inputs")
if __name__=="__main__":main()
