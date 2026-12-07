"""Compare frozen models under camera latency and lower grip torque on paired new seeds."""
import csv,json
from concurrent.futures import ProcessPoolExecutor
from grasp.pick import ROOT,Task
from experiments import test_transfer

def init():
    test_transfer.task=Task()
    test_transfer.policies={name:json.loads((ROOT/"config"/file).read_text()) for name,file in
                            [("v3","baseline_v3.json"),("v3.1","policy.json")]}

if __name__=="__main__":
    jobs=[(case,seed,profile) for case in ("grip","latency","both") for seed in range(1800000,1800064)
          for profile in ("v3","v3.1")]
    with ProcessPoolExecutor(10,initializer=init) as pool:
        rows=list(pool.map(test_transfer.run,jobs,chunksize=2))
    with (ROOT/"experiment/transfer_recovery.csv").open("x",newline="") as f:
        w=csv.DictWriter(f,fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)
    print({case:{p:sum(r["success"] for r in rows if r["condition"]==case and r["policy"]==p)
          for p in ("v3","v3.1")} for case in ("grip","latency","both")})
