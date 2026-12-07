"""Unseen stress family: camera sample latency and reduced available closing torque."""
from collections import deque
from concurrent.futures import ProcessPoolExecutor
import csv,json
import numpy as np
from grasp.pick import ROOT,Task
from grasp.robust_env import Sensor

class Lagged(Sensor):
    def __init__(self,seed):
        super().__init__(seed);self.queue=deque(maxlen=3)
    def record(self,now,xyz):
        self.queue.append(xyz.copy())
    def position(self,xyz):
        # Latest sample is quantized at 50 ms. Use the sample two intervals behind it.
        return super().position(self.queue[0].copy())

def run(job):
    name,seed,label=job
    global task
    sensor=Lagged(seed) if name!="grip" else None
    force=1. if name=="latency" else np.random.default_rng(seed).uniform(.65,.85)
    row=task.rollout(seed,policies[label],sensor=sensor,grip_scale=force)
    return dict(condition=name,policy=label,force_scale=force,**row)
def init():
    global task,policies
    task=Task();policies={k:json.loads((ROOT/"config"/f).read_text()) for k,f in [("v3","policy.json"),("v2","baseline_v2.json")]}
if __name__=="__main__":
    jobs=[(n,s,p) for n in ("latency","grip","both") for s in range(750000,750032) for p in ("v2","v3")]
    with ProcessPoolExecutor(10,initializer=init) as pool:rows=list(pool.map(run,jobs,chunksize=2))
    with (ROOT/"experiment/transfer.csv").open("x",newline="") as f:
        w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
    print({n:{p:sum(r["success"] for r in rows if r["policy"]==p and r["condition"]==n) for p in ["v2","v3"]} for n in ["latency","grip","both"]})
