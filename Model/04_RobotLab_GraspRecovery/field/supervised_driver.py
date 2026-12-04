"""Transport-independent field adapter. A verified device-side stop/watchdog remains mandatory."""
import math
import time
import numpy as np
from grasp.pick import OPEN, in_recovery_area
from field.field_limits import vector
from grasp.goal_margin import goal_margin_mm


class SupervisedDriver:
    """io supplies read_state(), send_joint_positions(q), and stop(). No automatic arming."""
    def __init__(self,io,*,max_state_age,tracking_error_rad,period_s,xy_bound_mm,yaw_bound_deg,
                 surface_z,rest_height_tol_m,max_rest_speed_m_s,max_tilt_rad):
        self.io=io
        self.lift_seen=False
        self.carry_seen=False
        self.max_state_age=max_state_age
        self.tracking=vector(tracking_error_rad,6)
        self.period=period_s
        self.xy_bound=xy_bound_mm
        self.yaw_bound=yaw_bound_deg
        self.surface=surface_z
        self.height_tol=rest_height_tol_m
        self.rest_speed=max_rest_speed_m_s
        self.tilt=max_tilt_rad
        vals=[max_state_age,period_s,xy_bound_mm,yaw_bound_deg,surface_z,rest_height_tol_m,max_rest_speed_m_s,max_tilt_rad]
        if (not np.isfinite(vals).all() or not 0<period_s<max_state_age or min(xy_bound_mm,yaw_bound_deg)<0
                or min(rest_height_tol_m,max_rest_speed_m_s,max_tilt_rad)<=0 or np.any(self.tracking<=0)):
            raise ValueError("invalid site measurements")
    def read_state(self):
        return self.io.read_state()
    def check(self,deadline):
        s=self.read_state()
        now=time.monotonic()
        if now>=deadline or not s["armed"] or s["fault"] or not s["path_clear"]:
            raise RuntimeError("deadline, disarmed, fault or unsafe path")
        for field in ("camera_timestamp","joint_timestamp","safety_timestamp"):
            age=now-float(s[field])
            if not 0<=age<=self.max_state_age:raise RuntimeError("expired "+field)
        vector(s["q"],6);vector(s["cube_xyz"],3)
        if not math.isfinite(s["yaw"]):raise RuntimeError("invalid yaw")
        lifted_now=(s["placement_observed"] and s["pinched_verified"] and
                    np.isfinite(s["cube_bottom_z"]) and s["cube_bottom_z"]>self.surface+self.height_tol)
        if lifted_now:
            self.lift_seen=True
            if np.max(np.abs(np.asarray(s["cube_xyz"][:2])-[.390,0.]))*1000+self.xy_bound<=25:
                self.carry_seen=True
        return s
    def begin(self,deadline):
        self.lift_seen=self.carry_seen=False
        s=self.check(deadline)
        if not s["ready"] or s["pinched_verified"] or s["robot_cube_contact"] is not False:
            raise RuntimeError("empty ready pose not verified")
    def segment(self,phase,command,seconds,deadline):
        goal=vector(command,6)
        start=time.monotonic()
        if not math.isfinite(seconds) or seconds<=0 or start+seconds>deadline:raise RuntimeError("invalid segment duration")
        q0=vector(self.check(deadline)["q"],6).copy()
        last=q0
        while True:
            state=self.check(deadline)
            if np.any(np.abs(vector(state["q"],6)-last)>self.tracking):
                raise RuntimeError("joint tracking error during "+phase)
            u=min(1.,(time.monotonic()-start)/seconds)
            cmd=q0+(goal-q0)*u*u*(3-2*u)
            self.io.send_joint_positions(cmd.copy())
            last=cmd
            if u>=1.:break
            time.sleep(self.period)
    def confirm_recovery(self,deadline):
        # Require independent evidence the released cube is stationary and visible.
        first=None
        previous=None
        anchor=None
        while True:
            s=self.check(deadline)
            xyz=vector(s["cube_xyz"],3)
            if not (s["placement_observed"] and s["robot_cube_contact"] is False
                    and not s["pinched_verified"] and s["q"][5]>=OPEN-.035
                    and in_recovery_area(xyz)
                    and abs(s["cube_bottom_z"]-self.surface)<=self.height_tol
                    and abs(s["cube_tilt_rad"])<=self.tilt
                    and 0<=s["cube_speed_m_s"]<=self.rest_speed):
                raise RuntimeError("recovery pose not verified")
            stamp=float(s["camera_timestamp"])
            if previous is not None and (stamp<previous or stamp-previous>self.max_state_age):
                raise RuntimeError("discontinuous recovery observations")
            if first is None:
                first,anchor=stamp,xyz.copy()
            elif np.linalg.norm(xyz-anchor)>.004:
                raise RuntimeError("unstable recovery pose")
            elif stamp-first>=.20:
                self.lift_seen=self.carry_seen=False
                return vector(s["q"],6),xyz,float(s["yaw"])
            previous=stamp
            time.sleep(self.period)

    def observe_released(self,seconds,deadline):
        # Hold at the final measured arm position. Use unique camera acquisitions for timing.
        state=self.check(deadline)
        last_command=vector(state["q"],6).copy()
        first=None;previous=None
        while True:
            s=self.check(deadline)
            if np.any(np.abs(vector(s["q"],6)-last_command)>self.tracking):raise RuntimeError("hold tracking error")
            self.io.send_joint_positions(last_command.copy())
            stamp=float(s["camera_timestamp"])
            if previous is not None and (stamp<previous or stamp-previous>self.max_state_age):first=None
            # Cube square projection requires uprightness; an independently observed footprint
            # is required as well so tilt, tilt uncertainty or occlusion cannot imply success.
            fields=[s["cube_tilt_rad"],s["cube_bottom_z"],s["cube_speed_m_s"],s["footprint_margin_mm"]]
            ok=(self.lift_seen and self.carry_seen and np.isfinite(fields).all() and bool(s["placement_observed"]) and s["robot_cube_contact"] is False
                and s["q"][5]>=OPEN-.035 and abs(s["cube_tilt_rad"])<=self.tilt
                and abs(s["cube_bottom_z"]-self.surface)<=self.height_tol
                and 0<=s["cube_speed_m_s"]<=self.rest_speed and s["footprint_margin_mm"]>=self.xy_bound
                and goal_margin_mm(s["cube_xyz"][:2],s["yaw"],self.xy_bound,self.yaw_bound)>=0)
            if not ok:first=None
            elif first is None:first=stamp
            elif stamp-first>=seconds:return True
            previous=stamp
            time.sleep(self.period)
    def stop(self):
        self.io.stop()
