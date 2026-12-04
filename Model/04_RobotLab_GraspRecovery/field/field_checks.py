"""Check ROS-independent field code without transmitting a motor command."""
import json,tempfile,time
from pathlib import Path
import cv2,numpy as np
from grasp.pick import Task,ROOT,OPEN
from field.field_observe import estimate
from field.field_limits_names import NAMES,ordered_sample
from field.robot_bridge import run_trial

class Probe:
    max_state_age=.5
    def __init__(self,fault=None):
        self.fault=fault;self.moves=[];self.stopped=False
        task=Task();task.reset(0);self.q=task.d.qpos[:6].copy()
    def begin(self,deadline):pass
    def read_state(self):
        t=time.monotonic()
        x=.39 if len(self.moves)>=8 and (self.fault!="retry" or len(self.moves)>=16) else .30
        return dict(q=self.q.copy(),cube_xyz=np.array([x,0.,.0125]),yaw=0.,ready=True,
                    armed=True,fault=self.fault=="during" and bool(self.moves),
                    camera_timestamp=t-(1 if self.fault=="camera" else 0),
                    joint_timestamp=t-(1 if self.fault=="joints" else 0))
    def segment(self,phase,command,seconds,deadline):
        self.moves.append(phase);self.q=command.copy()
    def confirm_recovery(self,deadline):
        assert len(self.moves)==8 and self.fault=="retry"
        return self.q.copy(),np.array([.30,0.,.0125]),0.
    def observe_released(self,seconds,deadline):return self.fault!="release"
    def stop(self):self.stopped=True

def rejected(driver,limits=None):
    try:run_trial(driver,limits)
    except (RuntimeError,ValueError):return
    raise AssertionError("expected rejection")

def main():
    assert ordered_sample(NAMES[::-1],list(range(6)))==[5,4,3,2,1,0]
    d=Probe();rejected(d);assert d.stopped and not d.moves
    # Fixture only: widened example envelope for branch tests. Never written as a site profile.
    cfg=json.loads((ROOT/"config/course_example_limits.json").read_text(encoding="utf-8-sig"))
    cfg["pose"]["x"][1]=.45;cfg["pose"]["pitch"][0]=.2
    with tempfile.TemporaryDirectory() as temp:
        path=Path(temp)/"mock.json";path.write_text(json.dumps(cfg))
        for fault,n in [("camera",0),("joints",0),("during",1),("release",8)]:
            d=Probe(fault);rejected(d,path);assert d.stopped and len(d.moves)==n,(fault,d.moves)
        d=Probe();run_trial(d,path);assert d.stopped and len(d.moves)==8
        d=Probe("retry");run_trial(d,path);assert d.stopped and len(d.moves)==16
    K=[[800,0,320],[0,800,240],[0,0,1]]
    tf=np.diag([1.,-1.,-1.,1.]);tf[:3,3]=[.32,0,.40]
    cfg=dict(K=K,distortion=[0]*5,base_from_camera=tf,image_size=[640,480],
             hsv_ranges=[([52,100,100],[68,255,255])],roi_polygon_px=[[0,0],[639,0],[639,479],[0,479]],
             area_limits=[1800,5000],max_reprojection_px=1)
    image=np.zeros((480,640,3),np.uint8);cv2.rectangle(image,(293,213),(347,267),(0,255,0),-1)
    xyz,_=estimate(image,cfg);assert np.linalg.norm(xyz[:2]-[.32,0])<.003
    try:estimate(image[:400],cfg)
    except ValueError:pass
    else:raise AssertionError("resolution mismatch")
    print("PASS: joint order, full-course preflight, sensor freshness, mid-run fault, release, mock run, camera and wrong resolution")
if __name__=="__main__":main()
