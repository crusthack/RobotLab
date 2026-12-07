"""Validate real-arm targets and pace cubic joint interpolation against site limits."""
import json
from pathlib import Path
import numpy as np
import mujoco as mj

from field.field_limits_names import NAMES

def vector(values, n):
    a=np.asarray(values,dtype=float)
    if a.shape!=(n,) or not np.isfinite(a).all():
        raise ValueError("missing or non-finite vector")
    return a

class SiteLimits:
    def __init__(self,path):
        cfg=json.loads(Path(path).read_text(encoding="utf-8-sig"))
        self.pose=cfg["pose"]
        self.joints=np.array([vector(cfg["joint_limits"][n],2) for n in NAMES])
        self.speed=vector([cfg["max_speed"][n] for n in NAMES],6)
        for key in ("x","y","z","pitch","radius"):
            lo,hi=vector(self.pose[key],2)
            if lo>=hi:raise ValueError("invalid pose limits")
        if np.any(self.joints[:,0]>=self.joints[:,1]) or np.any(self.speed<=0):
            raise ValueError("invalid joint limits")
        self.max_ik_error=float(cfg["max_ik_error_m"])
        if not np.isfinite(self.max_ik_error) or self.max_ik_error<=0:
            raise ValueError("invalid IK tolerance")

    def plan(self,task,q,xy,z,slope,opening,seconds):
        q=vector(q,6)
        xyz=vector([*xy,z],3)
        violations=[]
        for key,val in zip(("x","y","z","pitch","radius"),[*xyz,slope,np.linalg.norm(xyz[:2])]):
            lo,hi=self.pose[key]
            if not lo<=val<=hi:violations.append(f"{key}={val:.4f} outside [{lo},{hi}]")
        goal=vector([*task.joints(xyz,slope,q[:5]),opening],6)
        for i,name in enumerate(NAMES):
            lo,hi=self.joints[i]
            if not (lo<=q[i]<=hi and lo<=goal[i]<=hi):violations.append(f"{name} outside joint limits")
        task.kin.qpos[:5]=goal[:5]
        mj.mj_kinematics(task.m,task.kin)
        rotation=task.kin.xmat[task.fixed].reshape(3,3)
        achieved=task.kin.xpos[task.fixed]+rotation@task.tool_point
        residual=float(np.linalg.norm(achieved-xyz))
        if residual>self.max_ik_error:violations.append(f"IK error {residual*1000:.1f} mm")
        # Cubic smoothstep has peak slope 1.5, not 1.0.
        duration=max(seconds,float(np.max(1.5*np.abs(goal-q)/self.speed)))
        return goal,duration,residual,violations

