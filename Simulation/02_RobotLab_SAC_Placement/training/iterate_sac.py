"""Iterative teacher-labelled rollouts. Standard SAC.load checkpoints, no inference wrapper."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import monotonic
from training_progress import Progress, saved
import json
import multiprocessing
import shutil
import numpy as np
import torch
from stable_baselines3 import SAC
from pick_place.env import PickPlaceEnv
from pick_place.scripted import ScriptedPickPlace
from pick_place.evaluate import sac_policy, run_episode, write_results

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "iterative"
OLD = ROOT / "improved/policy_best.zip"


def setup():
    global env, cached, policy
    torch.set_num_threads(1)
    env = PickPlaceEnv()
    cached = None


def rollout(job):
    global cached, policy
    path, seed, teacher_share = job
    if path != cached:
        policy = sac_policy(SAC.load(path, device="cpu"))
        cached = path
    if teacher_share is None:
        return run_episode(env, policy, seed)
    obs, _ = env.reset(seed=seed)
    teacher = ScriptedPickPlace(env)
    rng = np.random.default_rng(seed)
    xs, ys, phases = [], [], []
    for tick in range(600):
        phase = teacher.phase
        label = teacher(obs).astype(np.float32)
        if phase != "retreat" or teacher.counter < 20:
            xs.append(obs.copy())
            ys.append(label)
            phases.append(phase)
        if tick % 5 == 0:
            use_teacher = rng.random() < teacher_share
        action = label if use_teacher else policy(obs)
        obs, _, done, truncated, info = env.step(action)
        if done or truncated:
            break
    return np.array(xs), np.array(ys), np.array(phases), bool(info["is_success"])


def measure(pool, path, seeds, dest):
    rows = list(pool.map(rollout, [(path, s, None) for s in seeds]))
    for i, row in enumerate(rows, 1):
        row["trial"] = i
    wins = sum(r["success"] for r in rows)
    summary = dict(episodes=len(rows), successes=wins, success_rate=wins/len(rows))
    write_results(summary, rows, dest)
    return wins


def main():
    started = monotonic()
    OUT.mkdir(exist_ok=False)
    torch.set_num_threads(1)
    torch.manual_seed(173)
    rng = np.random.default_rng(173)
    env_local = PickPlaceEnv()
    model = SAC.load(OLD, device="cpu", env=env_local, custom_objects={"buffer_size":1000})
    optimizer = torch.optim.Adam(model.actor.parameters(), lr=.00018)
    batches = []
    selected = OLD
    history = []
    with ProcessPoolExecutor(6, mp_context=multiprocessing.get_context("fork"), initializer=setup) as pool:
        val = range(53000,53024)
        best = measure(pool, OLD, val, OUT / "validation_previous")
        print("previous validation",best,flush=True)
        rounds = Progress("teacher-labelled rounds", 5)
        for rnd, share in enumerate([1., .8, .55, .35, .25],1):
            jobs = [(selected, 120000+rnd*100+i, share) for i in range(64)]
            data = list(pool.map(rollout, jobs))
            # Include recovery labels until release; downweight failed trajectories.
            for x,y,p,ok in data:
                if len(x):
                    batches.append((x,y,p,1. if ok else .18))
            x = torch.from_numpy(np.concatenate([b[0] for b in batches]))
            y = torch.from_numpy(np.concatenate([b[1] for b in batches]))
            phases = np.concatenate([b[2] for b in batches])
            weights = np.concatenate([np.full(len(b[0]),b[3]) for b in batches])
            for phase in np.unique(phases):
                mask = phases==phase
                weights[mask] /= weights[mask].sum()
            weights /= weights.sum()
            model.set_parameters(selected)
            optimizer = torch.optim.Adam(model.actor.parameters(),lr=.00018)
            draws = rng.choice(len(x),size=(1800,256),p=weights)
            for ids in draws:
                pred = model.actor(x[ids],deterministic=True)
                loss = torch.nn.functional.smooth_l1_loss(pred,y[ids])
                optimizer.zero_grad()
                loss.backward()
                optimizer.step()
            path = OUT / f"round_{rnd}.zip"
            model.save(path)
            wins = measure(pool,path,val,OUT/f"validation_{rnd}")
            history.append(dict(round=rnd,teacher_share=share,training_wins=sum(b[3] for b in data),validation_wins=wins))
            rounds.show(rnd, {
                "rollout/episodes": len(data), "rollout/success_rate": history[-1]["training_wins"] / len(data),
                "train/imitation_loss": loss.item(), "train/imitation_updates": rnd * len(draws),
                "train/learning_rate": optimizer.param_groups[0]["lr"], "validation/success_rate": wins / len(val),
            })
            if wins > best:
                best,selected = wins,path
            (OUT/"history.json").write_text(json.dumps(history,indent=2))
        shutil.copyfile(selected, OUT/"policy_best.zip")
        for tag, seeds in [("official",range(10)),("fresh",range(54000,54040))]:
            for name,path in [("previous",OLD),("selected",selected)]:
                print(tag,name,measure(pool,path,seeds,OUT/f"{tag}_{name}"),flush=True)
        (OUT/"selection.json").write_text(json.dumps(dict(checkpoint=selected.name,validation_wins=best,validation_trials=len(val))))
    env_local.close()
    saved(OUT / "policy_best.zip", started)

if __name__ == "__main__":
    main()
