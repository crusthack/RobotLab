"""Course Real-to-Sim check: put a measured 6-joint ROS snapshot and detected cube in MuJoCo."""
import argparse,json,os
from pathlib import Path
os.environ.setdefault("MUJOCO_GL","egl")
import numpy as np
import mujoco as mj
import cv2
from grasp.pick import Task
from field.field_limits import vector
from field.field_preflight import inspect_plan
from field.field_limits import SiteLimits
from grasp.pick import ROOT,policy_context

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("state",type=Path);ap.add_argument("--limits",type=Path,required=True)
    ap.add_argument("--out",type=Path,required=True)
    a=ap.parse_args()
    s=json.loads(a.state.read_text(encoding="utf-8-sig"))
    q=vector(s["q"],6);xyz=vector(s["cube_xyz"],3);yaw=float(s["yaw"])
    if not np.isfinite(yaw):raise ValueError("invalid yaw")
    task=Task();task.reset(0)
    task.d.qpos[:6]=q;task.d.qpos[task.address:task.address+7]=[*xyz,np.cos(yaw/2),0.,0.,np.sin(yaw/2)]
    mj.mj_forward(task.m,task.d)
    policy=json.loads((ROOT/"config/policy.json").read_text())
    ctx=policy_context(policy,*xyz[:2],yaw)
    action=policy["actions"][policy["selected_by_context"][ctx]]
    plan=inspect_plan(task,SiteLimits(a.limits),q,xyz,yaw,action)
    a.out.mkdir(parents=True,exist_ok=False)
    report=dict(source=str(a.state),context=ctx,action=action,phases=plan,
                scope="static snapshot mapped to simulator; no motor output, no swept collision check")
    (a.out/"plan.json").write_text(json.dumps(report,indent=2))
    with mj.Renderer(task.m,400,600) as renderer:
        view=mj.MjvCamera();view.lookat[:]=[.30,0,.04];view.distance=.50;view.azimuth=115;view.elevation=-30
        renderer.update_scene(task.d,camera=view)
        if not cv2.imwrite(str(a.out/"measured_pose.png"),renderer.render()[:,:,::-1]):
            raise IOError("could not save snapshot")
    for item in plan:
        if item["violations"]:print(item["phase"],item["violations"])
    return int(any(item["violations"] for item in plan) or sum(item["seconds"] for item in plan)+2>30)
if __name__=="__main__":raise SystemExit(main())
