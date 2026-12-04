"""Exercise the site-limit planner without sending motor commands."""
import csv
import json
from pathlib import Path
from field.field_preflight import inspect_plan
from field.field_limits import SiteLimits
from grasp.pick import Task,ROOT,policy_context
from grasp.robust_env import setup,trial
from grasp import robust_env
from experiments.refine_grasp import FAILURES

def main():
    policy=json.loads((ROOT/"config/policy.json").read_text())
    task=Task()
    limits=SiteLimits(ROOT/"config/course_example_limits.json")
    rows=[]
    def inspect(seed,kind,q,xyz,yaw,action,elapsed):
        phases=inspect_plan(task,limits,q,xyz,yaw,action)
        duration=sum(p["seconds"] for p in phases)
        issues=[p["phase"]+": "+", ".join(p["violations"]) for p in phases if p["violations"]]
        rows.append(dict(seed=seed,kind=kind,duration=duration,estimated_total=elapsed+duration+2,
                         problems=" | ".join(issues)))
        return duration
    setup()
    for seed in list(range(24))+FAILURES:
        task.reset(seed)
        xyz=task.position()
        yaw=task.start[2]
        ctx=policy_context(policy,*xyz[:2],yaw)
        elapsed=inspect(seed,"first",task.d.qpos[:6],xyz,yaw,policy["actions"][policy["selected_by_context"][ctx]],0)
        if seed in FAILURES:
            outcome=trial(("combined",seed,"v3",0,json.loads((ROOT/"config/baseline_v3.json").read_text())))
            xyz=robust_env.task.position()
            if .265<=xyz[0]<=.335 and abs(xyz[1])<=.065:
                inspect(seed,"recovery",robust_env.task.d.qpos[:6],xyz,0.,policy["recovery_action"],elapsed+.2)
    with (ROOT/"experiment/preflight.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
    for kind in ("first","recovery"):
        group=[r for r in rows if r["kind"]==kind]
        print(kind,len(group),sum(not r["problems"] and r["estimated_total"]<=30 for r in group),flush=True)
if __name__=="__main__":main()
