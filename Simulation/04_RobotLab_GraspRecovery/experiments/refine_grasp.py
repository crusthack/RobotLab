"""Seek robust oblique grasps, then compare a locked policy on unseen paired seeds."""
import argparse
import csv
import json
from copy import deepcopy
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from grasp import robust_env
from train_v3 import run, scores

FAILURES = [411003,411029,411037,411047,411075,411076,921001,921023,921080,921083,921087,921092,921143]

def diagnose(base, out):
    robust_env.setup()
    task = robust_env.task
    original = task.inspect
    events = []
    def inspect():
        original()
        if task.phase in ("lift","carry") and task.ticks % 25 == 0:
            contacts = [c for c in task.d.contact if task.cube in c.geom and c.dist <= 0]
            peers = {task.m.geom_bodyid[int(g)] for c in contacts for g in c.geom if g != task.cube}
            events.append(dict(seed=seed, phase=task.phase, seconds=task.ticks*.002,
                               z=float(task.position()[2]), both=task.fixed in peers and task.moving in peers,
                               on_board=any(task.floor in c.geom for c in contacts)))
    task.inspect = inspect
    for seed in FAILURES:
        robust_env.trial(("combined",seed,"v3",0,base))
    with (out/"trace.csv").open("x",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=events[0])
        writer.writeheader()
        writer.writerows(events)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("output",type=Path)
    parser.add_argument("--workers",type=int,default=12)
    args=parser.parse_args()
    out=args.output
    out.mkdir(parents=True,exist_ok=False)
    base=json.loads((Path(__file__).resolve().parents[1] / "config" / "baseline_v3.json").read_text())
    diagnose(base,out)
    options={"v3":base}
    for x,y,h in [(14,-18,10),(12,-12,10),(8,-4,11),(8,-4,13),(12,-8,12),
                  (5,-1,10),(8,0,10),(4,-4,12),(10,-4,14),(8,-8,14),(14,-12,14),
                  (5,0,14),(8,2,16),(14,-15,16),(12,-12,18),(10,-4,18)]:
        policy=deepcopy(base)
        policy["actions"][1][:3]=[x/1000,y/1000,h/1000]
        options[f"x{x}y{y}h{h}"]=policy
    with ProcessPoolExecutor(args.workers,initializer=robust_env.setup) as pool:
        spec=[("combined",s,1) for s in FAILURES]+[("combined",1101000,36)]
        search=run(pool,options,spec,out/"search.csv")
        def rank(key):
            rows=[r for r in search if r["profile"]==key]
            return sum(r["success"] for r in rows),sum(r["reward"] for r in rows)
        best=max(options,key=rank)
        print("winner",best,rank(best),rank("v3"),flush=True)
        (out/"candidate.json").write_text(json.dumps(options[best],indent=2))
        suites=[("combined",1300000,320),("friction",1310000,96),("boundary",1320000,48),
                ("nominal",1330000,64),("camera",1340000,48),("mass",1350000,48),("nominal",0,10)]
        rows=run(pool,{"v3":base,"candidate":options[best]},suites,out/"test.csv")
        summary=dict(winner=best,search=scores(search),heldout=scores([r for r in rows if r["seed"]>=1300000]),
                     official=scores([r for r in rows if r["seed"]<10]))
        (out/"summary.json").write_text(json.dumps(summary,indent=2))
        print(summary,flush=True)

if __name__=="__main__":
    main()

