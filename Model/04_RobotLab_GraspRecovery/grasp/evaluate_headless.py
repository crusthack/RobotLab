"""Run the included policy without a display or ROS."""
import json
from pathlib import Path
from tempfile import mkdtemp
from grasp.pick import ROOT, Task

def main():
    policy = json.loads((ROOT / "policies/policy.json").read_text())
    task = Task()
    trials = []
    for seed in range(10):
        result = task.rollout(seed, policy)
        trials.append(result)
        print(f"Seed {seed}: {result['reason']} ({result['seconds']:.2f} s) "
              f"goal={result['final_goal_status']} overrun={result['final_goal_overrun_mm']:.2f} mm "
              f"first_exit_s={result['first_goal_exit_s']}", flush=True)
    output = ROOT / "outputs"
    output.mkdir(exist_ok=True)
    path = Path(mkdtemp(prefix="evaluation_", dir=output)) / "evaluation.json"
    wins = sum(r["success"] for r in trials)
    path.write_text(json.dumps(dict(successes=wins, episodes=len(trials), final=trials), indent=2))
    print(f"Success {wins}/{len(trials)} | {path}")

if __name__ == "__main__":
    main()
