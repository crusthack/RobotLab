"""끌기 누적이 시작되는 시점 전후 30스텝의 판정 상태, 큐브 위치, 학생 행동(S)과 선생 정답(T)을 출력한다.

    PYTHONPATH=$PWD .venv/bin/python tools/drag_trace.py <학생 policy.zip> <시드> [<시드> ...]
"""
import sys, numpy as np
from stable_baselines3 import SAC
from pick_place.env import PickPlaceEnv
student = SAC.load(sys.argv[1], device="cpu"); teacher = SAC.load("outputs/teacher_s13_v4_long/policy_final.zip", device="cpu")
env = PickPlaceEnv(observation_mode="student", student_history=4)
np.set_printoptions(precision=2, suppress=True, sign='+')
for seed in map(int, sys.argv[2:]):
    env.reset(seed=seed); done=False; prev=0.0; k=0; out=[]
    while not done:
        v=env.last_observations(); j=env.judge_state()
        a_s=student.predict(v["student"],deterministic=True)[0]; a_t=teacher.predict(v["teacher"],deterministic=True)[0]
        cube=env.scene.cube_position()
        out.append(f"  t={k*0.05:4.2f} st={j.stage} g={int(j.grasped)} h={j.bottom_height*1000:5.1f} low={j.low_travel_mm:5.1f} cube=({cube[0]*1000:.0f},{cube[1]*1000:.0f}) S={a_s} T={a_t}")
        _,_,te,tr,info=env.step(a_s); done=te or tr; k+=1
        if info["judge"]["low_travel_mm"]>0 and j.low_travel_mm==0: first=k
    print(f"seed {seed}: {info['termination_reason']}")
    lo=max(0,first-8); print("\n".join(out[lo:lo+30]))
