"""끌기 지표: 쥔 뒤 운반 인정 전까지 큐브가 밑면 2 mm 미만(slide)·2–5 mm·5 mm 이상에서 움직인 수평 거리.

    PYTHONPATH=. python tools/drag_check.py <policy.zip> 0 100 config > drag.json   # config = 속도 제한 그대로, off = 제한 해제
    python3 tools/summ.py drag.json
"""
import sys, json
from multiprocessing import Pool
import numpy as np

POLICY = sys.argv[1]
SEEDS = list(range(int(sys.argv[2]), int(sys.argv[3])))
MAX_SPEED = sys.argv[4] if len(sys.argv) > 4 else "config"

def run(seeds):
    import torch; torch.set_num_threads(1)
    from stable_baselines3 import SAC
    from pick_place.env import PickPlaceEnv
    env = PickPlaceEnv()
    if MAX_SPEED == "off":
        env.controller.max_step_rad = np.full(6, np.inf)
    model = SAC.load(POLICY, device="cpu")
    env.set_observation_mode(getattr(model, "observation_mode", "student"), getattr(model, "student_history", 1))
    out = []
    for seed in seeds:
        obs, info = env.reset(seed=seed)
        prev_xy = info["cube_position"][:2].copy()
        start_xy = prev_xy.copy()
        d = {"slide": 0.0, "low": 0.0, "lifted": 0.0}
        heights_pinched, carried_h = [], None
        first_grasp_xy = None
        done = False
        carried = False
        while not done:
            act, _ = model.predict(obs, deterministic=True)
            obs, r, term, trunc, info = env.step(act)
            done = term or trunc
            j = info["judge"]
            xy = info["cube_position"][:2].copy()
            step = float(np.linalg.norm(xy - prev_xy)); prev_xy = xy
            h = j["bottom_height"]
            if j["grasped"] and not carried:
                if first_grasp_xy is None: first_grasp_xy = xy.copy()
                heights_pinched.append(h)
                key = "slide" if h < 0.002 else ("low" if h < 0.005 else "lifted")
                d[key] += step
            if j["carried"] and not carried:
                carried = True; carried_h = h
        hp = np.array(heights_pinched) if heights_pinched else np.array([0.0])
        out.append({"seed": seed, "success": bool(info["is_success"]), "stage": int(info["stage"]),
                    "slide_mm": 1000*d["slide"], "low_mm": 1000*d["low"], "lifted_mm": 1000*d["lifted"],
                    "max_h_mm": 1000*float(hp.max()), "median_h_mm": 1000*float(np.median(hp)),
                    "carried_h_mm": None if carried_h is None else 1000*carried_h,
                    "grasp_to_goal_mm": None if first_grasp_xy is None else 1000*float(np.linalg.norm(
                        first_grasp_xy - env.judge.cfg.goal_center_xy))})
    env.close()
    return out

if __name__ == "__main__":
    chunks = [SEEDS[i::8] for i in range(8)]
    with Pool(8) as p:
        rows = sorted(sum(p.map(run, chunks), []), key=lambda r: r["seed"])
    print(json.dumps(rows))
