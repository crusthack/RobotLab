"""Independent paired evaluation of one observed-pose recovery, using frozen v3 first grasp."""
from train_v3 import run,scores
from grasp.robust_env import setup
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import monotonic
from grasp.training_progress import saved
import argparse,json

def main():
    started = monotonic()
    ap=argparse.ArgumentParser()
    ap.add_argument("out",type=Path)
    args=ap.parse_args()
    args.out.mkdir(exist_ok=False,parents=True)
    base=json.loads((Path(__file__).resolve().parent / "config" / "baseline_v3.json").read_text())
    improved=dict(base,recovery_action=[.014,-.018,.010,.60,.42,.050])
    (args.out/"policy.json").write_text(json.dumps(improved,indent=2))
    spec=[("combined",1700000,320),("friction",1710000,96),("nominal",1720000,64),
          ("boundary",1730000,48),("camera",1740000,48),("mass",1750000,48),("nominal",0,10)]
    with ProcessPoolExecutor(12,initializer=setup) as pool:
        rows=run(pool,{"v3":base,"recovery":improved},spec,args.out/"holdout.csv")
    print(scores(rows),flush=True)
    saved(args.out / "policy.json", started)

if __name__=="__main__":main()
