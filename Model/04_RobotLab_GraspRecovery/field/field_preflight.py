"""Preflight a nominal complete sequence before transmission. Use during field setup."""
import argparse,json
from pathlib import Path
import numpy as np
from grasp.pick import ROOT,Task,policy_context,execute_skill,OPEN,GOAL
from field.field_limits import SiteLimits,vector

def inspect_plan(task,limits,q,cube,yaw,action):
    q=vector(q,6).copy()
    reports=[]
    feedback=iter([cube[:2]+action[:2],GOAL])
    def move(phase,xy,z,slope,opening,seconds):
        nonlocal q
        q,duration,error,problems=limits.plan(task,q,xy,z,slope,opening,seconds)
        reports.append(dict(phase=phase,seconds=round(duration,4),ik_error_mm=round(1000*error,3),violations=problems))
    execute_skill(cube,action,True,move,lambda:np.r_[next(feedback),cube[2]])
    return reports

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--limits",type=Path,default=ROOT/"config/course_example_limits.json")
    ap.add_argument("--state",type=Path,help="JSON with q[6], cube_xyz[3], yaw in base_link")
    args=ap.parse_args()
    task=Task()
    if args.state:
        s=json.loads(args.state.read_text(encoding="utf-8-sig"))
        q=vector(s["q"],6); cube=vector(s["cube_xyz"],3);yaw=float(s["yaw"])
        if not np.isfinite(yaw): raise ValueError("invalid yaw")
    else:
        task.reset(0);q=task.d.qpos[:6].copy();cube=task.position();yaw=task.start[2]
    policy=json.loads((ROOT/"policies/policy.json").read_text())
    action=policy["actions"][policy["selected_by_context"][policy_context(policy,*cube[:2],yaw)]]
    rows=inspect_plan(task,SiteLimits(args.limits),q,cube,yaw,action)
    print(json.dumps(rows,indent=2))
    return int(any(r["violations"] for r in rows) or sum(r["seconds"] for r in rows)+2>30)
if __name__=="__main__":raise SystemExit(main())
