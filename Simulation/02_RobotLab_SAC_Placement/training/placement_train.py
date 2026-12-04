"""Refine the existing SAC actor using successful, placement-diverse teacher rollouts."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import monotonic
from training_progress import Progress, saved
from types import SimpleNamespace
import json
import shutil
import multiprocessing
import numpy as np
import torch
from stable_baselines3 import SAC
from iterate_sac import ROOT, setup, measure
from pick_place.env import PickPlaceEnv
from pick_place.scripted import ScriptedPickPlace

OUT=ROOT/"placement_v3"
BASE=ROOT/"refined/policy_best.zip"


def collect(seed):
    env=PickPlaceEnv()
    rng=np.random.default_rng(seed)
    obs,_=env.reset(seed=seed)
    # Perturb only the demonstrator's aim. Environment observations and scoring use the original goal.
    proxy=SimpleNamespace(controller=env.controller,scene=env.scene,cube_estimate=env.cube_estimate,
                          _goal_xyz=env._goal_xyz+np.r_[rng.uniform([-.009,-.006],[.003,.006]),0.])
    teacher=ScriptedPickPlace(proxy)
    teacher.HOVER_Z+=rng.uniform(-.003,.003)
    xs,ys,phases=[],[],[]
    while True:
        phase=teacher.phase
        action=teacher(obs).astype(np.float32)
        if phase!="retreat" or teacher.counter<12:
            xs.append(obs.copy());ys.append(action);phases.append(phase)
        obs,_,end,timeout,info=env.step(action)
        if end or timeout:break
    env.close()
    return np.stack(xs),np.stack(ys),np.array(phases),info["is_success"]


def main():
    started = monotonic()
    OUT.mkdir(exist_ok=False)
    torch.set_num_threads(1)
    torch.manual_seed(732)
    rng=np.random.default_rng(732)
    model=SAC.load(BASE,device="cpu")
    val=range(63000,63032)
    with ProcessPoolExecutor(8,mp_context=multiprocessing.get_context("fork"),initializer=setup) as pool:
        best=measure(pool,BASE,val,OUT/"validation_previous")
        selected=BASE
        print("baseline",best,flush=True)
        demos = Progress("placement demonstrations", 240)
        data = []
        for i, demo in enumerate(pool.map(collect,range(170000,170240),chunksize=3), 1):
            if demo[-1]:
                data.append(demo)
            if i % 24 == 0:
                demos.show(i, {"rollout/episodes": i, "rollout/success_rate": len(data) / i})
        print("successful demonstrations",len(data),"/ 240",flush=True)
        x=torch.from_numpy(np.concatenate([d[0] for d in data]))
        y=torch.from_numpy(np.concatenate([d[1] for d in data]))
        phases=np.concatenate([d[2] for d in data])
        weights=np.ones(len(x))
        for p in np.unique(phases):
            mask=phases==p
            weights[mask]=(1.6 if p in ("carry","lower","release") else 1.)/sum(mask)
        weights/=weights.sum()
        optimizer=torch.optim.Adam(model.actor.parameters(),lr=.00012)
        history=[]
        candidates = Progress("placement candidates", 6)
        for k in range(1,7):
            for ids in rng.choice(len(x),size=(1100,256),p=weights):
                pred=model.actor(x[ids],deterministic=True)
                loss=torch.nn.functional.smooth_l1_loss(pred,y[ids])
                optimizer.zero_grad();loss.backward();optimizer.step()
            path=OUT/f"candidate_{k}.zip";model.save(path)
            wins=measure(pool,path,val,OUT/f"validation_{k}")
            candidates.show(k, {
                "train/imitation_loss": loss.item(), "train/imitation_updates": k * 1100,
                "train/learning_rate": optimizer.param_groups[0]["lr"], "validation/success_rate": wins / len(val),
            })
            history.append(wins)
            if wins>best: best,selected=wins,path
        shutil.copyfile(selected,OUT/"policy_best.zip")
        (OUT/"selection.json").write_text(json.dumps(dict(source=str(selected),validation=best,candidates=history,demonstrations=len(data))))
        for label,seeds in [("official",range(10)),("fresh",range(64000,64040))]:
            for name,path in [("old",BASE),("selected",selected)]:
                print(label,name,measure(pool,path,seeds,OUT/f"{label}_{name}"),flush=True)
    saved(OUT / "policy_best.zip", started)

if __name__=="__main__":main()
