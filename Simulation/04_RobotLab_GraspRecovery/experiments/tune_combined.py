"""Compare grasp and transport settings on paired, independently seeded suites."""
import argparse
import json
from copy import deepcopy
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from grasp.robust_env import setup
from train_v3 import run, scores

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, default=10)
    args = parser.parse_args()
    args.output.mkdir(exist_ok=False, parents=True)
    base = json.loads((Path(__file__).resolve().parents[1] / "config" / "policy.json").read_text())
    options = {"v3": base}
    # Only the oblique orientation group exhibited combined failures in the old suite.
    for label, changes in {
        "lower": {2: .006}, "offset": {0: .011, 1: -.008},
        "flat": {3: .50, 4: .45}, "level": {4: .58},
        "low_offset": {0: .011, 1: -.008, 2: .006},
        "low_level": {2: .006, 4: .55},
        "offset_level": {0: .011, 1: -.008, 4: .55},
    }.items():
        policy = deepcopy(base)
        action = policy["actions"][policy["selected_by_context"][1]]
        for index, value in changes.items():
            action[index] = value
        options[label] = policy
    with ProcessPoolExecutor(args.workers, initializer=setup) as pool:
        train = run(pool, options, [("combined", 821000, 48)], args.output/"search.csv")
        def rank(label):
            rows = [r for r in train if r["profile"] == label and r["context"] == 1]
            return sum(r["success"] for r in rows), sum(r["reward"] for r in rows)
        best = max(options, key=rank)
        print("selected", best, "training", scores(train), flush=True)
        compare = {"v3": base, "candidate": options[best]}
        tests = [("combined", 921000, 160), ("nominal", 922000, 64),
                 ("boundary", 923000, 32), ("friction", 924000, 48),
                 ("camera", 925000, 32), ("mass", 926000, 32), ("nominal", 0, 10)]
        rows = run(pool, compare, tests, args.output/"test.csv")
        summary = dict(selected=best, training=scores(train),
                       holdout=scores([r for r in rows if r["seed"] >= 921000]),
                       official=scores([r for r in rows if r["seed"] < 10]))
        (args.output/"summary.json").write_text(json.dumps(summary, indent=2))
        (args.output/"candidate.json").write_text(json.dumps(options[best], indent=2))
        print(summary, flush=True)

if __name__ == "__main__":
    main()
