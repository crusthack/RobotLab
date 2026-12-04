"""Fine-tune a trained SB3 SAC actor with simulator demonstrations and SAC replay updates.
Run from RobotLab/simulation with PYTHONPATH=. (see README). No teacher at evaluation.
"""
import json
from pathlib import Path
from time import monotonic
from training_progress import Progress, saved

import numpy as np
import torch
from stable_baselines3 import SAC

from pick_place.env import PickPlaceEnv
from pick_place.evaluate import evaluate, sac_policy, write_results
from pick_place.scripted import ScriptedPickPlace

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "improved"


def main():
    started = monotonic()
    OUT.mkdir(exist_ok=False)
    torch.set_num_threads(1)
    torch.manual_seed(73)
    np.random.seed(73)
    rng = np.random.default_rng(73)
    env = PickPlaceEnv()
    model = SAC.load(ROOT / "original/policy_final.zip", env=env, device="cpu",
                     custom_objects={"buffer_size": 32000})
    model.set_logger(__import__("stable_baselines3.common.logger", fromlist=["configure"]).configure(format_strings=[]))
    teacher = ScriptedPickPlace(env)
    observations, targets = [], []
    successes = 0
    demos = Progress("scripted demonstrations", 64)
    for seed in range(110000, 110064):
        obs, _ = env.reset(seed=seed)
        teacher.reset()
        trajectory = []
        while True:
            action = teacher(obs).astype(np.float32)
            following, reward, done, truncated, info = env.step(action)
            model.replay_buffer.add(obs, following, action, np.array([reward]),
                                    np.array([done or truncated]),
                                    [{"TimeLimit.truncated": truncated and not done}])
            trajectory.append((obs.copy(), action))
            obs = following
            if done or truncated:
                break
        if info["is_success"]:
            successes += 1
            for obs, action in trajectory:
                observations.append(obs)
                targets.append(action)
        completed = seed - 110000 + 1
        if completed % 8 == 0:
            demos.show(completed, {"rollout/episodes": completed, "rollout/success_rate": successes / completed})
    if not successes:
        raise RuntimeError("No successful demonstrations")
    x = torch.tensor(np.stack(observations))
    y = torch.tensor(np.stack(targets))
    optimizer = torch.optim.Adam(model.actor.parameters(), lr=0.0003)
    best_score = (-1, -1.)
    history = []
    epochs = Progress("SAC and imitation epochs", 4)
    for epoch in range(1, 5):
        # Update actor and critics using the original SAC loss, then reinforce demonstrated actions.
        model.train(gradient_steps=64, batch_size=256)
        for _ in range(1200):
            idx = rng.integers(len(x), size=256)
            prediction = model.actor(x[idx], deterministic=True)
            loss = torch.nn.functional.smooth_l1_loss(prediction, y[idx])
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
        summary, rows = evaluate(env, sac_policy(model), list(range(51000, 51010)))
        score = (summary["successes"], np.mean([r["return"] for r in rows]))
        history.append({"epoch":epoch,"validation":summary})
        epochs.show(epoch, {
            **model.logger.name_to_value,
            "train/imitation_loss": loss.item(),
            "train/imitation_updates": epoch * 1200,
            "validation/success_rate": summary["success_rate"],
            "validation/ep_rew_mean": float(score[1]),
        })
        if score > best_score:
            best_score = score
            model.save(OUT / "policy_best.zip")
        (OUT/"history.json").write_text(json.dumps(dict(demonstrations=64,successes=successes,history=history),indent=2))
    model.save(OUT / "policy_final.zip")
    selected = SAC.load(OUT / "policy_best.zip", device="cpu")
    for name, seeds in [("official",range(10)),("holdout", range(52000,52020))]:
        summary, rows = evaluate(env,sac_policy(selected),list(seeds))
        write_results(summary,rows,OUT/name)
        print(name,summary,flush=True)
    env.close()
    saved(OUT / "policy_best.zip", started)


if __name__ == "__main__":
    main()
