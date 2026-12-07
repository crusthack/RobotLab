"""Episode-return search over four SAC actor output biases; keep all candidate selection off test seeds."""
from pathlib import Path
from time import monotonic
from training_progress import Progress, saved
from concurrent.futures import ProcessPoolExecutor
import multiprocessing
import json
import shutil
import tempfile
import numpy as np
import torch
from stable_baselines3 import SAC
from iterate_sac import ROOT, OLD, setup, rollout, measure

def main():
    started = monotonic()
    torch.set_num_threads(1)
    src = ROOT/"iterative/policy_best.zip"
    out = ROOT/"refined"
    out.mkdir(exist_ok=False)
    rng = np.random.default_rng(9381)
    model = SAC.load(src,device="cpu")
    orig = model.actor.mu.bias.detach().clone()
    history = []
    with tempfile.TemporaryDirectory() as td, ProcessPoolExecutor(6, mp_context=multiprocessing.get_context("fork"),initializer=setup) as pool:
        center = np.zeros(4)
        selected = src
        champion = None
        rounds = Progress("actor bias validation rounds", 2)
        search = Progress("actor bias candidates", 20)
        for rnd,scale in enumerate([.25,.12],1):
            offsets = [center, *[center+rng.normal(size=4)*scale for _ in range(9)]]
            seeds = range(140000+100*rnd,140016+100*rnd)
            candidates = []
            for j,off in enumerate(offsets):
                path = Path(td)/f"{rnd}_{j}.zip"
                with torch.no_grad():
                    model.actor.mu.bias.copy_(orig+torch.tensor(off,dtype=orig.dtype))
                model.save(path)
                rows = list(pool.map(rollout,[(path,s,None) for s in seeds]))
                wins=sum(r["success"] for r in rows)
                search.show((rnd-1)*10+j+1, {"rollout/episodes": len(rows), "rollout/success_rate": wins / len(rows)})
                candidates.append((wins,j,path,off))
            wins,j,path,off=max(candidates,key=lambda c:c[0])
            val=range(53000,53024)
            if champion is None:
                champion=measure(pool,src,val,out/"validation_start")
            score=measure(pool,path,val,out/f"validation_{rnd}")
            if score>champion:
                center,selected,champion=off,path,score
            history.append(dict(round=rnd,search_wins=[c[0] for c in candidates],candidate_delta=off.tolist(),validation=score,retained=champion))
            rounds.show(rnd, {"validation/success_rate": score / len(val),
                              "validation/best_success_rate": champion / len(val)})
        dest=out/"policy_best.zip"
        shutil.copyfile(selected,dest)
        (out/"search.json").write_text(json.dumps(history,indent=2))
        for name,seeds in [("official",range(10)),("fresh",range(55000,55040))]:
            for label,path in ([("selected",dest)] if name=="official" else [("previous",OLD),("selected",dest)]):
                print(name,label,measure(pool,path,seeds,out/f"{name}_{label}"),flush=True)

    saved(dest, started)

if __name__=='__main__':
    main()
