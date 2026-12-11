"""쥔 뒤 운반 인정 전, 밑면 15 mm 아래 구간에서 학생 행동과 선생 정답(같은 상태)을 비교한다.

    PYTHONPATH=$PWD .venv/bin/python tools/lift_gap.py <학생 policy.zip> <첫 시드> <끝 시드(미포함)>

성공/끌기 실패 회차별로 수평·z 명령 평균과 MSE를 출력한다. 선생은 outputs/teacher_s13_v4_long/policy_final.zip.
"""
import sys, numpy as np
from stable_baselines3 import SAC
from pick_place.env import PickPlaceEnv
student = SAC.load(sys.argv[1], device="cpu"); teacher = SAC.load("outputs/teacher_s13_v4_long/policy_final.zip", device="cpu")
env = PickPlaceEnv(observation_mode="student", student_history=getattr(student, "student_history", 4))
rows = []
for seed in range(int(sys.argv[2]), int(sys.argv[3])):
    env.reset(seed=seed); done = False; info = {}
    ep = []
    while not done:
        v = env.last_observations(); j = env.judge_state()
        a_s = student.predict(v["student"], deterministic=True)[0]; a_t = teacher.predict(v["teacher"], deterministic=True)[0]
        if j.grasped and not j.carried:
            ep.append((j.bottom_height * 1000, a_s[:3].copy(), a_t[:3].copy(), j.low_travel_mm))
        _, _, te, tr, info = env.step(a_s); done = te or tr
    rows.append((seed, info["termination_reason"], ep))
def summ(sel, name):
    pts = [p for _, r, ep in rows if sel(r) for p in ep if p[0] < 15]
    if not pts: return
    s = np.array([p[1] for p in pts]); t = np.array([p[2] for p in pts])
    hs, ht = np.linalg.norm(s[:, :2], axis=1), np.linalg.norm(t[:, :2], axis=1)
    print(f"{name}: n={len(pts)} below 15 mm | horiz cmd student {hs.mean():.2f} teacher {ht.mean():.2f} | "
          f"z cmd student {s[:,2].mean():+.2f} teacher {t[:,2].mean():+.2f} | MSE {((s-t)**2).mean():.3f} | "
          f"steps below 15mm per ep {len(pts)/max(1,sum(sel(r) for _,r,_ in rows)):.1f}")
summ(lambda r: r == "success", "success")
summ(lambda r: r == "cube_dragged", "dragged")
