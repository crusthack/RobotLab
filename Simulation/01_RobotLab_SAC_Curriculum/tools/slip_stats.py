"""시드 0~99에서 학생을 돌리며 종료 사유별로 (1) 15 mm를 넘었다가 12 mm 아래로 떨어진 미끄러짐,
(2) 선생은 그리퍼를 열려는데 학생은 닫고 있는 상태(다시 잡기 불일치)를 센다.

    PYTHONPATH=$PWD .venv/bin/python tools/slip_stats.py <학생 policy.zip>
"""
import sys, numpy as np
from stable_baselines3 import SAC
from pick_place.env import PickPlaceEnv
student = SAC.load(sys.argv[1], device="cpu"); teacher = SAC.load("outputs/teacher_s13_v4_long/policy_final.zip", device="cpu")
env = PickPlaceEnv(observation_mode="student", student_history=4)
res = {}
for seed in range(100):
    env.reset(seed=seed); done=False; peak=0; slip=False; regrasp=0; n_grasped=0
    while not done:
        v=env.last_observations(); j=env.judge_state()
        a_s=student.predict(v["student"],deterministic=True)[0]
        if j.grasped and not j.carried:
            a_t=teacher.predict(v["teacher"],deterministic=True)[0]
            n_grasped+=1
            if a_t[4] < 0 and a_s[4] > 0: regrasp+=1          # teacher wants to open, student keeps closed
            h=j.bottom_height*1000; peak=max(peak,h)
            if peak>=15 and h<12: slip=True
        _,_,te,tr,info=env.step(a_s); done=te or tr
    r=info["termination_reason"]; res.setdefault(r,[]).append((slip, regrasp>0, regrasp))
for r,v in res.items():
    v=np.array(v,dtype=float)
    print(f"{r:14s} n={len(v):3d}  slip(>=15 then <12 mm) {int(v[:,0].sum()):3d}  teacher-wants-open-while-student-closed {int(v[:,1].sum()):3d} (steps mean {v[:,2].mean():.1f})")
