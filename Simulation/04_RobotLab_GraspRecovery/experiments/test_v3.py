"""Repeatable geometry, joint-log and grading checks; no hardware or motors required."""
import csv,tempfile
from pathlib import Path
import numpy as np
from field.analyze_course_log import analyze
from field.field_limits_names import NAMES
from field.field_checks import main as field_checks
from grasp.goal_margin import goal_margin_mm
from grasp.pick import Task,HALF,GOAL,DT
import json
from grasp.pick import ROOT

def main():
    field_checks()
    rng=np.random.default_rng(421)
    for _ in range(300):
        xy=GOAL+rng.uniform(-.025,.025,2);yaw=rng.uniform(-np.pi,np.pi)
        u,v=np.cos(yaw),np.sin(yaw)
        corners=np.array([[x,y] for x in [-HALF,HALF] for y in [-HALF,HALF]])@np.array([[u,v],[-v,u]])+xy
        truth=(.025-np.max(abs(corners-GOAL)))*1000
        assert abs(truth-goal_margin_mm(xy,yaw))<1e-8
        assert goal_margin_mm(xy,yaw,3,4)<=truth+1e-9
    with tempfile.TemporaryDirectory() as t:
        path=Path(t)/"joint_log.csv"
        with path.open("w",newline="") as f:
            w=csv.writer(f);w.writerow(["time_s"]+[f"{n}_{suffix}" for n in NAMES for suffix in ["current","requested"]])
            for i in range(3):w.writerow([i*.02]+[v for n in NAMES for v in [i*.1,i*.1+.05]])
        r=analyze(path)
        assert all(abs(m["rmse_rad"]-.05)<1e-9 for m in r["joints"].values())
    task=Task();policy=json.loads((ROOT/"config/policy.json").read_text())
    def frame(en):
        if en.ok:assert en.held and en.transported and en.lifted and en.hold*DT>=2.
    row=task.rollout(0,policy,frame=frame)
    assert row["seconds"]<=30 and row["success"] and row["carry"] and row["hold_seconds"]>=2
    print("PASS: 300 rotated footprints, uncertainty bounds, week-5 CSV units, official trial chain")
if __name__=="__main__":main()
