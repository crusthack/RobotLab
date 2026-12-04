"""Evaluate a frozen policy with simultaneous camera, mass and friction perturbations."""
import argparse
import csv
import json
from pathlib import Path
from tempfile import mkdtemp

import mujoco as mj
import numpy as np
from .pick import Task

class Sensor:
    def __init__(self, seed):
        self.rng = np.random.default_rng(seed + 700000)
        self.bias = self.rng.uniform(-.003, .003, size=2)

    def position(self, xyz):
        xyz[:2] += self.bias + self.rng.normal(0., .001, size=2)
        return xyz

    def yaw(self, yaw):
        return yaw + self.rng.normal(0., np.deg2rad(3.))


class CombinedPhysics:
    def __init__(self, model, data, body):
        self.model = model
        self.data = data
        self.body = body
        self.mass = model.body_mass[body]
        self.inertia = model.body_inertia[body].copy()
        self.friction = model.geom_friction[:, 0].copy()

    def apply(self, seed):
        rng = np.random.default_rng(seed + 800000)
        mass = rng.uniform(.7, 1.3)
        friction = rng.uniform(.65, .90)
        self.model.body_mass[self.body] = self.mass * mass
        self.model.body_inertia[self.body] = self.inertia * mass
        self.model.geom_friction[:, 0] = self.friction * friction
        mj.mj_setConst(self.model, self.data)
        return mass, friction


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=320, help="number of seeds (default: 320, quick check: 10)")
    parser.add_argument("--start-seed", type=int, default=1700000)
    parser.add_argument("--policy", type=Path, default=Path(__file__).resolve().parents[1] / "config/policy.json")
    args = parser.parse_args()
    if args.trials < 1 or args.start_seed < 0:
        parser.error("--trials must be positive and --start-seed nonnegative")
    policy = json.loads(args.policy.read_text())
    task = Task()
    physics = CombinedPhysics(task.m, task.d, task.m.geom_bodyid[task.cube])
    root = Path("outputs/combined")
    root.mkdir(parents=True, exist_ok=True)
    output = Path(mkdtemp(prefix="run_", dir=root))
    print(f"Policy: {args.policy.resolve()} | CSV: {output / 'trials.csv'}", flush=True)
    wins = 0
    with (output / "trials.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["seed", "mass_factor", "friction_factor", "success", "reason"])
        writer.writeheader()
        for index in range(args.trials):
            seed = args.start_seed + index
            mass, friction = physics.apply(seed)
            row = task.rollout(seed, policy, sensor=Sensor(seed))
            reason = row["reason"]
            wins += int(row["success"])
            done = index + 1
            writer.writerow(dict(seed=seed, mass_factor=mass, friction_factor=friction,
                                 success=row["success"], reason=reason))
            stream.flush()
            print(f"[{done}/{args.trials}] seed={seed} {reason} | 성공 {wins}/{done} ({wins/done:.1%})", flush=True)
    print(f"복합 시험 최종 성공 {wins}/{args.trials} ({wins/args.trials:.1%})", flush=True)


if __name__ == "__main__":
    main()
