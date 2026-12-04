"""Fit a pose-dependent grasp table on training seeds, evaluate locked table on separate suites."""
import argparse
import json
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from grasp.robust_env import Sensor, setup
from grasp.pick import policy_context
from train_v3 import run, scores

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("out",type=Path)
    ap.add_argument("--workers",type=int,default=12)
    args=ap.parse_args()
    args.out.mkdir(exist_ok=False,parents=True)
    base=json.loads((Path(__file__).resolve().parents[1] / "config" / "baseline_v3.json").read_text())
    options={}
    for name,xyz in {"v3":[8,-4,8],"outer":[14,-18,10],"inner":[4,-4,12],"mid":[12,-12,10],
                     "shallow":[5,-1,10],"side":[16,-20,8]}.items():
        action=[v/1000 for v in xyz]+base["actions"][1][3:]
        options[name]=dict(actions=[base["actions"][0],action],selected_by_context=[0,1])
    with ProcessPoolExecutor(args.workers,initializer=setup) as pool:
        training=run(pool,options,[("combined",1500000,192)],args.out/"train.csv")
        policy=dict(method="pose-conditioned episodic Monte Carlo",pose_groups="oblique_side_angle",
                    actions=[base["actions"][0]],selected_by_context=list(range(5)))
        totals={}
        for r in training:
            sensor=Sensor(r["seed"])
            xy=sensor.position(np.array([r["x"],r["y"],0.]))
            ctx=policy_context(policy,*xy[:2],sensor.yaw(r["yaw"]))
            bucket=totals.setdefault((ctx,r["profile"]),[])
            bucket.append(r["success"])
        labels=[]
        for ctx in range(1,5):
            key=max(options,key=lambda name:sum(totals[ctx,name]))
            labels.append(key)
            policy["actions"].append(options[key]["actions"][1])
        (args.out/"candidate.json").write_text(json.dumps(policy,indent=2))
        print(labels,flush=True)
        suites=[("combined",1600000,320),("friction",1610000,96),("boundary",1620000,48),
                ("nominal",1630000,64),("camera",1640000,48),("mass",1650000,48),("nominal",0,10)]
        rows=run(pool,{"v3":base,"v3.1":policy},suites,args.out/"holdout.csv")
        result=dict(labels=labels,heldout=scores([r for r in rows if r["seed"]>=1600000]),
                    official=scores([r for r in rows if r["seed"]<10]))
        (args.out/"summary.json").write_text(json.dumps(result,indent=2))
        print(result)
if __name__=="__main__":main()
