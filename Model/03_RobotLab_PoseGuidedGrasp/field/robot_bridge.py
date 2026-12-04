"""Shared policy interface. A site driver must implement the supervised hardware contract."""
import json
from time import monotonic
import numpy as np
from grasp.pick import Task, ROOT, pose_bin, execute_skill, OPEN

from field.field_limits import SiteLimits
from field.field_preflight import inspect_plan

def run_trial(driver, limits_path=None):
    """Driver validates joint, velocity, effort, swept path and watchdog limits on device.
    read_state returns camera_timestamp and joint_timestamp (acquisition times in host monotonic), cube_xyz, yaw, q, ready, armed, fault.
    begin must leave the robot stopped until a validated command is received.
    segment performs position interpolation and continuously monitors feedback, sensor
    freshness, hardware stop and deadline. stop must work independently of perception.
    """
    limits = SiteLimits(limits_path or ROOT/"config/course_example_limits.json")
    task=Task()
    policy=json.loads((ROOT/'policies/policy.json').read_text())
    def state():
        s=driver.read_state()
        clock = monotonic()
        # Independent sensor ages prevent a fresh joint update hiding a frozen image.
        ages = [clock-s[k] for k in ('camera_timestamp','joint_timestamp')]
        age = max(ages)
        if not all(np.isfinite(v) and 0<=v<=driver.max_state_age for v in ages):
            raise RuntimeError("stale camera or joint state")
        if not (0<=age<=driver.max_state_age and s['armed'] and not s['fault']):
            raise RuntimeError("stale observation or hardware fault")
        q=np.asarray(s['q'],float)
        cube=np.asarray(s['cube_xyz'],float)
        if q.shape!=(6,) or cube.shape!=(3,) or not np.isfinite(np.r_[q,cube,s['yaw']]).all():
            raise ValueError("invalid joint or pose observation")
        if monotonic()>=deadline: raise TimeoutError("trial time exhausted")
        return q,cube,float(s['yaw']),s['ready']
    deadline=monotonic()+30
    try:
        driver.begin(deadline)
        q,cube,yaw,ready=state()
        if not ready or q[5]<OPEN-.035: raise RuntimeError("empty open gripper and ready pose required")
        if not (.265<=cube[0]<=.335 and abs(cube[1])<=.065): raise ValueError("unexpected start region")
        action=policy['actions'][policy['selected_by_context'][pose_bin(*cube[:2],yaw)]]
        preview = inspect_plan(task,limits,q,cube,yaw,action)
        violations = [(r["phase"],r["violations"]) for r in preview if r["violations"]]
        if violations or sum(r["seconds"] for r in preview)+2 > deadline-monotonic():
            raise RuntimeError(f"preflight rejected: {violations}")
        def move(phase,xy,z,slope,opening,seconds):
            q,_,_,_=state()
            command,duration,_,violations=limits.plan(task,q,xy,z,slope,opening,seconds)
            if violations or monotonic()+duration>deadline:
                raise RuntimeError(f"target rejected at {phase}: {violations}")
            if not np.all(np.isfinite(command)): raise ValueError('invalid command')
            driver.segment(phase,command,duration,deadline)
        execute_skill(cube,action,True,move,lambda:state()[1])
        if driver.observe_released(seconds=2.,deadline=deadline) is not True or monotonic()>deadline:
            raise RuntimeError("release/hold not confirmed before deadline")
    finally:
        driver.stop()

