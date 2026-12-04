"""Fit a contextual grasp table using paired MuJoCo episodes. Run in a fresh output folder."""
import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import monotonic
from grasp.training_progress import Progress, saved

import numpy as np

from grasp.pick import ROOT, Task, pose_bin


def start_worker():
    global task
    task = Task()


def episode(job):
    seed, action = job
    return task.rollout(seed, action, feedback=True)


def context(seed):
    pose = np.random.default_rng(seed).uniform(
        [.270, -.060, -np.pi], [.330, .060, np.pi])
    return pose_bin(*pose)


def balanced_seeds(first, per_context):
    groups = [[], []]
    seed = first
    while min(map(len, groups)) < per_context:
        group = groups[context(seed)]
        if len(group) < per_context:
            group.append(seed)
        seed += 1
    return groups


def neighbours(center):
    yield center
    for axis, delta in enumerate([.004, .004, .002]):
        for sign in [-1, 1]:
            action = list(center)
            action[axis] = round(action[axis] + sign * delta, 6)
            yield action


def score(rows):
    return (sum(r["success"] for r in rows), sum(r["reward"] for r in rows))


def save(path, value):
    path.write_text(json.dumps(value, indent=2), encoding="utf-8")


def main():
    started = monotonic()
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    old = json.loads((ROOT / "config/policy.json").read_text())
    actions = list(old["actions"])
    choices = []
    training = []
    groups = balanced_seeds(1000, 1 if args.smoke else 12)
    with ProcessPoolExecutor(args.workers, initializer=start_worker) as pool:
        total = sum(7 * len(group_seeds) for group_seeds in groups)
        progress = Progress("grasp candidate episodes", total)
        completed = 0
        for group, seeds in enumerate(groups):
            center = actions[old["selected_by_context"][group]]
            ranked = []
            for action in neighbours(center):
                rows = list(pool.map(episode, [(s, action) for s in seeds]))
                assert all(pose_bin(*r["start"]) == group for r in rows)
                training.append(dict(context=group, action=action, episodes=rows))
                wins, reward_sum = score(rows)
                ranked.append((action, (wins, reward_sum)))
                completed += len(rows)
                progress.show(completed, {"train/context": group, "rollout/episodes": len(rows),
                                          "rollout/success_rate": wins / len(rows),
                                          "rollout/ep_rew_mean": reward_sum / len(rows)})
            best = max(ranked, key=lambda pair: pair[1])[0]
            if best not in actions:
                actions.append(best)
            choices.append(actions.index(best))
            print("context", group, "selected", best, flush=True)
        candidate = dict(actions=actions, selected_by_context=choices,
                         method="paired local Monte Carlo grasp search")
        save(args.out / "candidate.json", candidate)
        save(args.out / "training_v2.json", training)
        test = range(2000, 2000 + (2 if args.smoke else 40))
        paired = {}
        validation = Progress("paired validation policies", 2)
        for name, policy in [("original", old), ("candidate", candidate)]:
            paired[name] = list(pool.map(episode, [(s, policy) for s in test]))
            validation.show(len(paired), {"validation/policy": name, "validation/success_rate": score(paired[name])[0] / len(test)})
        original, improved = (score(rows)[0] for rows in paired.values())
        adopt = improved > original and not args.smoke
        save(args.out / "comparison.json", dict(episodes=paired, original=original,
             candidate=improved, trials=len(test), adopt_candidate=adopt))
        save(args.out / "policy.json", candidate if adopt else old)
        print(f"Original {original}/{len(test)}, candidate {improved}/{len(test)}. "
              f"Selected: {'candidate' if adopt else 'original'}.")


    saved(args.out / "policy.json", started)

if __name__ == "__main__":
    main()
