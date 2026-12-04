"""Train high-level motor actions by episodic Monte Carlo on randomized simulation episodes."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import monotonic
from grasp.training_progress import Progress, saved
import argparse,csv,json
from grasp.robust_env import setup,trial,SCENARIOS
ROOT=Path(__file__).resolve().parent

def save_json(path,value):
    path.write_text(json.dumps(value,indent=2))

def run(pool,policies,spec,out):
    jobs=((s,seed,label,i,policy) for s,first,count in spec for i,seed in enumerate(range(first,first+count))
          for label,policy in policies.items())
    total = len(policies) * sum(count for _, _, count in spec)
    progress = Progress(out.stem + " episodes", total)
    rows = []
    wins = 0
    reward_sum = 0.
    for row in pool.map(trial, jobs, chunksize=3):
        rows.append(row)
        wins += row["success"]
        reward_sum += row["reward"]
        completed = len(rows)
        if completed % 32 == 0 or completed == total:
            progress.show(completed, {"rollout/episodes": completed,
                                      "rollout/success_rate": wins / completed,
                                      "rollout/ep_rew_mean": reward_sum / completed})
    with out.open("x",newline="") as f:
        w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
    return rows

def scores(rows):
    return {p:{s:sum(r["success"] for r in rows if r["scenario"]==s and r["profile"]==p)
               for s in dict.fromkeys(r["scenario"] for r in rows)}
            for p in dict.fromkeys(r["profile"] for r in rows)}

def main():
    started = monotonic()
    ap=argparse.ArgumentParser();ap.add_argument("--out",type=Path,required=True);ap.add_argument("--workers",type=int,default=10)
    a=ap.parse_args();a.out.mkdir(exist_ok=False)
    v2=json.loads((ROOT/"config/baseline_v2.json").read_text())
    base=[v2["actions"][i] for i in v2["selected_by_context"]]
    # Each option is executed by the same IK and two observation-based corrections.
    choices=[(.65,.30,.065,0,0),(.55,.30,.055,0,0),(.75,.30,.065,0,0),
             (.65,.45,.055,0,0),(.60,.42,.050,0,0),(.70,.42,.055,0,0),
             (.65,.35,.045,-.002,.002),(.60,.35,.055,.002,-.002),
             (.60,.30,.045,0,.003),(.72,.25,.055,0,.003)]
    options={}
    for i,(pitch,carry,lift,dx,dy) in enumerate(choices):
        actions=[[x+dx,y+dy,h,pitch,carry,lift] for x,y,h in base]
        options[str(i)]=dict(actions=actions,selected_by_context=[0,1])
    with ProcessPoolExecutor(a.workers,initializer=setup) as pool:
        train=[(s,206000+i*1000,n) for i,(s,n) in enumerate(zip(SCENARIOS,[6,4,8,6,18,26]))]
        rows=run(pool,options,train,a.out/"training.csv")
        actions=[]; winners=[]
        for c in range(2):
            def rank(key):
                subset=[r for r in rows if r["profile"]==key and r["context"]==c]
                return (sum(r["success"] for r in subset),sum(r["reward"] for r in subset))
            k=max(options,key=rank);actions.append(options[k]["actions"][c]);winners.append(k)
        candidate=dict(method="episodic Monte Carlo over randomized grasp and transport primitives",actions=actions,selected_by_context=[0,1])
        save_json(a.out/"candidate.json",candidate)
        print("training selections",winners,actions,flush=True)
        spec=[(s,306000+i*1000,n) for i,(s,n) in enumerate(zip(SCENARIOS,[32,16,16,16,32,48]))]
        val=scores(run(pool,{"v2":v2,"candidate":candidate},spec,a.out/"validation.csv"))
        accept=sum(val["candidate"].values())>sum(val["v2"].values()) and val["candidate"]["nominal"]>=val["v2"]["nominal"]
        selected=candidate if accept else v2
        save_json(a.out/"policy.json",selected)
        print("validation",val,"use candidate",accept,flush=True)
        hold=[(s,406000+i*1000,n) for i,(s,n) in enumerate(zip(SCENARIOS,[64,32,48,32,64,80]))]
        test=scores(run(pool,{"v2":v2,"v3":selected},hold,a.out/"holdout.csv"))
        off=scores(run(pool,{"v2":v2,"v3":selected},[("nominal",0,10)],a.out/"official.csv"))
        save_json(a.out/"summary.json",dict(winners=winners,accepted=accept,validation=val,holdout=test,official=off,
                  counts={s:n for s,_,n in hold}, options=choices))
        print("independent",test,"official",off,flush=True)
    saved(a.out / "policy.json", started)

if __name__=="__main__":main()
