"""Train a SAC policy.

    python -m pick_place.train --run-name shaped_s13
    python -m pick_place.train --reward baseline --run-name baseline_s13   # 비교실험
    python -m pick_place.train --steps 20000 --n-envs 2 --run-name smoke    # 동작 확인용

outputs/<run>/ 에 config_used.yaml, reward_used.py, policy_best.zip, policy_final.zip,
checkpoints/, tensorboard/, training.monitor.csv, evaluations/history.csv, metrics.json 저장.
"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime
import json
import shutil
import time
from pathlib import Path

import yaml

from . import ENVIRONMENT_VERSION
from .env import PickPlaceEnv, load_config
from .evaluate import evaluate, outputs_directory, sac_policy
from .scene import project_directory


def _format_seconds(seconds: float) -> str:
    minutes, secs = divmod(max(0, int(seconds)), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h {minutes:02d}m {secs:02d}s" if hours else f"{minutes}m {secs:02d}s"


DEMO_SEED_START = 100_000       # 평가(0~9)·검증(validation_seed~) Seed와 겹치지 않게


def prefill_with_demonstrations(model, n_envs: int, episodes: int, reward_type: str) -> dict:
    """scripted 정책의 시연을 SAC replay buffer에 넣는다 (탐색만으로는 파지·운반을 찾기 어려움).

    replay buffer는 (n_envs, ...) 단위로 저장하므로 단일 env n_envs개를 같은 박자로 돌린다.
    성공·실패 회차를 모두 넣는다 (실패 회차도 파지·들어 올림 구간을 담고 있음).
    """
    import numpy as np
    from .scripted import ScriptedPickPlace

    envs = [PickPlaceEnv(reward_type=reward_type) for _ in range(n_envs)]
    policies = [ScriptedPickPlace(env) for env in envs]
    next_seed = DEMO_SEED_START
    observations = []
    for env, policy in zip(envs, policies):
        observation, _ = env.reset(seed=next_seed)
        next_seed += 1
        policy.reset()
        observations.append(observation)

    started = time.monotonic()
    next_report = min(10, episodes)
    finished = successes = transitions = 0
    while finished < episodes:
        actions = np.stack([policy(o) for policy, o in zip(policies, observations)]).astype(np.float32)
        current = np.stack(observations)
        next_observations, rewards, dones, infos = [], [], [], []
        for i, (env, policy) in enumerate(zip(envs, policies)):
            observation, reward, terminated, truncated, info = env.step(actions[i])
            next_observations.append(observation)          # 종료 시에도 reset 전 마지막 관측
            rewards.append(reward)
            dones.append(terminated or truncated)
            infos.append({"TimeLimit.truncated": bool(truncated and not terminated)})
            if terminated or truncated:
                finished += 1
                successes += int(info["is_success"])
                observation, _ = env.reset(seed=next_seed)
                next_seed += 1
                policy.reset()
            observations[i] = observation
        model.replay_buffer.add(current, np.stack(next_observations), actions,
                                np.asarray(rewards, dtype=np.float32), np.asarray(dones), infos)
        transitions += n_envs
        if finished >= next_report:
            elapsed = time.monotonic() - started
            remaining = max(0, episodes - finished) * elapsed / finished
            print(f"[{finished}/{episodes}] demonstrations success={successes/finished:.1%} "
                  f"| transitions={transitions} | elapsed {_format_seconds(elapsed)} "
                  f"ETA {_format_seconds(remaining)}", flush=True)
            next_report = min(finished + 10, episodes)
    for env in envs:
        env.close()
    return {"episodes": finished, "successes": successes, "transitions": transitions}


def main() -> None:
    import torch
    from stable_baselines3 import SAC
    from stable_baselines3.common.callbacks import BaseCallback, CallbackList, CheckpointCallback
    from stable_baselines3.common.env_util import make_vec_env
    from stable_baselines3.common.vec_env import DummyVecEnv, SubprocVecEnv

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run-name", default=None)
    parser.add_argument("--reward", choices=("baseline", "shaped"), default=None)
    parser.add_argument("--steps", type=int, default=None)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--n-envs", type=int, default=None)
    parser.add_argument("--threads", type=int, default=1, help="torch threads for gradient updates")
    parser.add_argument("--demo-episodes", type=int, default=None,
                        help="scripted 시연 회차 수를 replay buffer에 미리 넣음 (기본: config training.demo_episodes)")
    args = parser.parse_args()

    config = load_config()
    training = config["training"]
    reward_type = args.reward or config["reward"]["type"]
    total_steps = int(args.steps or training["total_timesteps"])
    seed = int(training["seed"] if args.seed is None else args.seed)
    n_envs = int(args.n_envs or training["n_envs"])
    demo_episodes = int(training.get("demo_episodes", 0) if args.demo_episodes is None else args.demo_episodes)
    torch.set_num_threads(args.threads)
    device = str(training.get("device", "cpu"))
    if device.startswith("cuda") and not torch.cuda.is_available():
        # SB3는 이 경우 경고 없이 CPU로 바꿔 버리므로 여기서 멈춘다.
        parser.error(f"device={device} 이지만 torch가 CUDA를 못 찾습니다 "
                     f"(torch {torch.__version__}, 빌드 CUDA={torch.version.cuda}). "
                     "CUDA 빌드 torch 설치와 NVIDIA 드라이버를 확인하세요.")

    run_name = args.run_name or f"{reward_type}_{datetime.now():%Y%m%d_%H%M%S}"
    if Path(run_name).name != run_name or run_name in (".", "..", "latest"):
        parser.error("--run-name must be a plain directory name other than 'latest'")
    run_directory = outputs_directory() / run_name
    if run_directory.exists():
        parser.error(f"Run already exists: {run_directory}")
    (run_directory / "checkpoints").mkdir(parents=True)
    (run_directory / "evaluations").mkdir()
    shutil.copyfile(project_directory() / "config.yaml", run_directory / "config_used.yaml")
    shutil.copyfile(Path(__file__).with_name("reward.py"), run_directory / "reward_used.py")
    (run_directory / "run_effective.yaml").write_text(yaml.safe_dump({
        "reward_type": reward_type, "total_timesteps": total_steps, "seed": seed,
        "n_envs": n_envs, "demo_episodes": demo_episodes, "environment_version": ENVIRONMENT_VERSION,
    }, sort_keys=False), encoding="utf-8")

    env = make_vec_env(
        PickPlaceEnv, n_envs=n_envs, seed=seed,
        env_kwargs={"reward_type": reward_type},
        vec_env_cls=SubprocVecEnv if n_envs > 1 else DummyVecEnv,
        monitor_dir=str(run_directory / "monitor"),
        monitor_kwargs={"info_keywords": ("is_success", "termination_reason", "stage")},
    )
    validation_env = PickPlaceEnv(reward_type=reward_type)
    validation_seeds = list(range(int(training["validation_seed"]),
                                  int(training["validation_seed"]) + int(training["validation_episodes"])))

    class ProgressAndValidation(BaseCallback):
        def __init__(self) -> None:
            super().__init__()
            self.started = time.monotonic()
            self.interval = int(training["validation_interval"])
            self.next_validation = self.interval
            self.best = (-1.0, -1.0)
            self.validation_seconds = 0.0
            self.history = run_directory / "evaluations" / "history.csv"
            with self.history.open("w", newline="", encoding="utf-8") as stream:
                csv.writer(stream).writerow(["timesteps", "success_rate", "mean_stage", "elapsed_s"])

        def _on_step(self) -> bool:
            if self.num_timesteps < self.next_validation:
                return True
            self.next_validation += self.interval
            started = time.monotonic()
            summary, rows = evaluate(validation_env, sac_policy(self.model), validation_seeds)
            from .judge import Stage
            mean_stage = sum(Stage[r["stage_reached"]] for r in rows) / len(rows)
            elapsed = time.monotonic() - self.started
            with self.history.open("a", newline="", encoding="utf-8") as stream:
                csv.writer(stream).writerow([self.num_timesteps, summary["success_rate"], mean_stage, round(elapsed)])
            score = (summary["success_rate"], mean_stage)
            if score > self.best:
                self.best = score
                self.model.save(str(run_directory / "policy_best"))
            self.logger.record("validation/success_rate", summary["success_rate"])
            self.logger.record("validation/mean_stage", mean_stage)
            rate = self.num_timesteps / max(elapsed, 1e-9)
            print(f"[{self.num_timesteps}/{total_steps}] validation success={summary['success_rate']:.0%} "
                  f"mean_stage={mean_stage:.2f} | updates={self.model._n_updates} | elapsed {_format_seconds(elapsed)} "
                  f"ETA {_format_seconds((total_steps - self.num_timesteps) / max(rate, 1e-9))}", flush=True)
            self.validation_seconds += time.monotonic() - started
            return True

    model = SAC(
        "MlpPolicy", env,
        learning_rate=float(training["learning_rate"]),
        buffer_size=int(training["buffer_size"]),
        learning_starts=int(training["learning_starts"]),
        batch_size=int(training["batch_size"]),
        gamma=float(training["gamma"]),
        tau=float(training["tau"]),
        ent_coef=training["ent_coef"],
        train_freq=int(training["train_freq"]),
        gradient_steps=int(training["gradient_steps"]),
        policy_kwargs={"net_arch": list(training["network_architecture"])},
        tensorboard_log=str(run_directory / "tensorboard"),
        seed=seed, device=device, verbose=1,
    )
    model.environment_version = ENVIRONMENT_VERSION
    demonstrations = None
    if demo_episodes > 0:
        demo_started = time.monotonic()
        print(f"Collecting {demo_episodes} scripted demonstration episodes...", flush=True)
        demonstrations = prefill_with_demonstrations(model, n_envs, demo_episodes, reward_type)
        print(f"Demonstrations: {demonstrations['successes']}/{demonstrations['episodes']} success, "
              f"{demonstrations['transitions']} transitions | {_format_seconds(time.monotonic() - demo_started)}",
              flush=True)
    progress = ProgressAndValidation()
    callbacks = CallbackList([
        progress,
        CheckpointCallback(save_freq=max(1, int(training["checkpoint_frequency"]) // n_envs),
                           save_path=str(run_directory / "checkpoints"), name_prefix="sac_pick_place"),
    ])

    started = time.monotonic()
    try:
        print(f"Run: {run_name} | reward={reward_type} | steps={total_steps} | envs={n_envs} | seed={seed}")
        model.learn(total_timesteps=total_steps, callback=callbacks,
                    log_interval=int(training["log_interval"]), tb_log_name="sac")
        model.save(str(run_directory / "policy_final"))
        (outputs_directory() / "latest_run.txt").write_text(run_name, encoding="utf-8")
        elapsed = time.monotonic() - started
        metrics = {
            "run_name": run_name, "reward_type": reward_type, "total_timesteps": int(model.num_timesteps),
            "training_seconds": elapsed, "validation_seconds": progress.validation_seconds,
            "steps_per_second": model.num_timesteps / max(elapsed, 1e-9),
            "gradient_updates": int(model._n_updates),
            "best_validation": {"success_rate": progress.best[0], "mean_stage": progress.best[1]},
            "demonstrations": demonstrations,
        }
        (run_directory / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
        print(f"Saved: {run_directory / 'policy_final.zip'} | time {_format_seconds(elapsed)}")
    finally:
        env.close()
        validation_env.close()


if __name__ == "__main__":
    main()
