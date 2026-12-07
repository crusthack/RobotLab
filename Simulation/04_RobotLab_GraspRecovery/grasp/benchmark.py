"""Evaluate a frozen policy with simultaneous camera, mass and friction perturbations."""
import argparse
import csv
import json
from pathlib import Path
from tempfile import mkdtemp

from . import robust_env

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=320, help="number of seeds (default: 320, quick check: 10)")
    parser.add_argument("--start-seed", type=int, default=1700000)
    parser.add_argument("--policy", type=Path, default=Path(__file__).resolve().parents[1] / "config/policy.json")
    args = parser.parse_args()
    if args.trials < 1 or args.start_seed < 0:
        parser.error("--trials must be positive and --start-seed nonnegative")
    policy = json.loads(args.policy.read_text())
    robust_env.setup()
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
            row = robust_env.trial(("combined", seed, "selected", index, policy))
            mass, friction, reason = row["mass_factor"], row["friction_factor"], row["reason"]
            wins += int(row["success"])
            done = index + 1
            writer.writerow(dict(seed=seed, mass_factor=mass, friction_factor=friction,
                                 success=row["success"], reason=reason))
            stream.flush()
            print(f"[{done}/{args.trials}] seed={seed} {reason} | 성공 {wins}/{done} ({wins/done:.1%})", flush=True)
    print(f"복합 시험 최종 성공 {wins}/{args.trials} ({wins/args.trials:.1%})", flush=True)


if __name__ == "__main__":
    main()
