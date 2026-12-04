"""Contact-based pick-and-place on the supplied SO-101 model; distances in metres."""
import itertools
from pathlib import Path

import numpy as np
import mujoco as mj
from scipy.optimize import least_squares

ROOT = Path(__file__).resolve().parents[1]
SURFACE = -0.0048495945
GOAL = np.array([.390, 0.])
HALF = .0125
CORNERS = np.array(list(itertools.product([-HALF, HALF], repeat=3)))
OPEN = 1.7453
DT = .002

def make_model():
    spec = mj.MjSpec.from_file(str(ROOT / 'models/push_scene.xml'))
    spec.delete(spec.body('target_cube'))
    for axis in (0, 1):
        for sign in (-1, 1):
            pos = [*GOAL, SURFACE+.0007]
            pos[axis] += sign*.025
            size = [.025, .025, .0001]
            size[axis] = .0004
            spec.worldbody.add_geom(type=mj.mjtGeom.mjGEOM_BOX, pos=pos, size=size,
                rgba=[1,.6,0,1], contype=0, conaffinity=0)
    model = spec.compile()
    model.actuator_forcerange[5] = [-2.94, 2.94]
    return model

def pose_bin(x,y,yaw):
    # A square repeats every 90 degrees; relate its face to the radial approach.
    angle = yaw - np.arctan2(y,x-.0388353)
    return int(abs(np.cos(2*angle)) < .70710678)

def policy_context(policy,x,y,yaw):
    group = pose_bin(x,y,yaw)
    if not group or policy.get("pose_groups") != "oblique_side_angle":
        return group
    relative = yaw - np.arctan2(y,x-.0388353)
    return 1 + 2*int(y >= 0) + int(np.sin(4*relative) >= 0)


def in_recovery_area(xyz):
    # Only a cube observed back on the pickup side can trigger a second approach.
    return .265 <= xyz[0] <= .335 and abs(xyz[1]) <= .065


def execute_skill(initial,params,feedback,move,observe):
    dx,offset,height=params[:3]
    # v3 learns pickup pitch, transport pitch and lift height with the grasp offset.
    pick_pitch,carry_pitch,lift_z = params[3:] if len(params)==6 else (.65,.30,.065)
    xy=initial[:2].copy()
    xy += [dx,offset]
    move('approach',xy,.060,pick_pitch,.58,.75)
    move('descend',xy,height,pick_pitch,.58,.65)
    move('grasp',xy,height,pick_pitch,-.10,.75)
    move('lift',xy,lift_z,pick_pitch,-.10,.85)
    dest=GOAL.copy()
    if feedback:
        dest+=np.clip(xy-observe()[:2],-.018,.018)
    move('carry',dest,.058,carry_pitch,-.10,1.4)
    if feedback:
        dest+=np.clip(GOAL-observe()[:2],-.012,.012)
    move('lower',dest,height+.001,carry_pitch,-.10,.75)
    move('release',dest,height+.001,carry_pitch,OPEN,.85)
    move('retreat',dest,.065,.25,OPEN,.85)


class Task:
    def __init__(self):
        self.m = make_model()
        self.d = mj.MjData(self.m)
        self.kin = mj.MjData(self.m)
        self.cube = self.m.geom('object_cube_geom').id
        self.cube_dof = int(self.m.joint("object_cube_free").dofadr[0])
        self.floor = self.m.geom('floor').id
        self.fixed = self.m.body('gripper').id
        self.moving = self.m.body('moving_jaw_so101_v1').id
        self.address = self.m.joint('object_cube_free').qposadr[0]
        self.qrange = self.m.actuator_ctrlrange[:5].T
        self.tool_point = np.array([.003, -.0002, -.088])

    def joints(self, xyz, slope, start):
        # Five controlled axes: tool position, radial pitch and horizontal jaw closing line.
        radial = np.array([xyz[0]-.0388353, xyz[1], 0.])
        radial /= np.linalg.norm(radial)
        direction = radial*np.cos(slope) - np.array([0.,0.,np.sin(slope)])
        side = np.cross([0.,0.,1.],radial)
        def residual(q):
            self.kin.qpos[:5] = q
            mj.mj_kinematics(self.m,self.kin)
            r = self.kin.xmat[self.fixed].reshape(3,3)
            point = self.kin.xpos[self.fixed]+r@self.tool_point
            return np.r_[point-xyz, .075*(-r[:,2]-direction), .045*(r[:,0]-side)]
        return least_squares(residual,np.clip(start,*self.qrange),bounds=tuple(self.qrange),
                             max_nfev=65,ftol=1e-8).x

    def reset(self, seed, start=None):
        rng=np.random.default_rng(seed)
        self.start = rng.uniform([.270,-.060,-np.pi],[.330,.060,np.pi])
        if start is not None:
            self.start=np.asarray(start,dtype=float).copy()
        x,y,a=self.start
        mj.mj_resetData(self.m,self.d)
        self.d.qpos[self.address:self.address+7]=[x,y,SURFACE+HALF, np.cos(a/2),0,0,np.sin(a/2)]
        self.d.qpos[:6]=[*self.joints([.245,0,.075],.55, [0,-.8,1.,0,1.5]),OPEN]
        self.d.ctrl[:]=self.d.qpos[:6]
        mj.mj_forward(self.m,self.d)
        self.lifted=False
        self.held=False
        self.transported=False
        self.hold=0
        self.ok=False
        self.maxlift=0.
        self.ticks=0
        self.phase='ready'
        corners = self.position() + CORNERS @ self.d.geom_xmat[self.cube].reshape(3,3).T
        self.goal_overrun_mm = self.footprint_overrun_mm(corners)
        self.first_goal_exit_s = None
        assert not any(self.cube in c.geom for c in self.d.contact if self.floor not in c.geom)

    def position(self):
        return self.d.geom_xpos[self.cube].copy()

    @staticmethod
    def footprint_overrun_mm(corners):
        return 1000 * max(0., float(np.max(np.abs(corners[:,:2]-GOAL))) - .025)

    def inspect(self):
        d=self.d
        peers=[int(c.geom2 if c.geom1==self.cube else c.geom1) for c in d.contact
               if self.cube in c.geom and c.dist<=0]
        bodies=set(self.m.geom_bodyid[peers]) if peers else set()
        grasp=self.fixed in bodies and self.moving in bodies
        on_board=self.floor in peers
        corners=self.position()+CORNERS@d.geom_xmat[self.cube].reshape(3,3).T
        was_inside = self.goal_overrun_mm == 0.
        self.goal_overrun_mm = self.footprint_overrun_mm(corners)
        if was_inside and self.goal_overrun_mm > 0 and self.first_goal_exit_s is None:
            self.first_goal_exit_s = self.ticks * DT
        bottom=corners[:,2].min()-SURFACE
        if grasp:
            self.held=True
            self.maxlift=max(self.maxlift,float(bottom))
            if bottom>.002 and not on_board:
                self.lifted=True
        if self.lifted and grasp and np.linalg.norm(self.position()[:2]-GOAL)<.025 and not on_board:
            self.transported=True
        resting = np.linalg.norm(d.qvel[self.cube_dof:self.cube_dof+3]) <= .01
        placed=(resting and self.transported and on_board and self.fixed not in bodies and self.moving not in bodies
                and d.qpos[5]>=OPEN-.035 and self.goal_overrun_mm == 0.)
        self.hold=self.hold+1 if placed else 0
        self.ok=self.hold>=round(2/DT)

    def rollout(self,seed,params,feedback=True,frame=None,trace=False,*,start=None,sensor=None,grip_scale=1.0):
        self.reset(seed,start)
        record_sensor = getattr(sensor,"record",None)
        if record_sensor: record_sensor(0.,self.position())
        def observe():
            xyz=self.position()
            return sensor.position(xyz) if sensor is not None else xyz
        initial=observe()
        context = None
        recovery = params.get('recovery_action') if isinstance(params,dict) else None
        attempts = 1
        if isinstance(params,dict):
            # Infer a high-level grasp command from the observed pose before motion.
            yaw=sensor.yaw(self.start[2]) if sensor is not None else self.start[2]
            context = policy_context(params,*initial[:2],yaw)
            params = params["actions"][params["selected_by_context"][context]]
        def move(phase,xy,z,slope,opening,seconds):
            self.phase=phase
            first=self.d.ctrl.copy()
            final=np.r_[self.joints([*xy,z],slope,first[:5]),opening]
            steps=round(seconds/DT)
            for i in range(steps):
                t=(i+1)/steps
                self.d.ctrl[:]=first+(final-first)*t*t*(3-2*t)
                self.m.actuator_forcerange[5,0] = grip_scale*(-.40 if self.d.qpos[5]<.30 else -2.94)
                mj.mj_step(self.m,self.d)

                self.ticks+=1
                if record_sensor and self.ticks%25==0: record_sensor(self.ticks*DT,self.position())
                self.inspect()
                if frame and self.ticks%50==0:
                    frame(self)
                if self.ok or self.ticks>=15000:
                    return
            if trace: print(phase,self.position().round(4),self.d.qpos[:6].round(2),self.held,self.lifted)
        if frame: frame(self)
        execute_skill(initial,params,feedback,move,observe)
        if recovery is not None:
            observed = observe()
            on_surface = abs(observed[2]-(SURFACE+HALF)) <= .003
            if in_recovery_area(observed) and on_surface and self.d.qpos[5] >= OPEN-.035:
                attempts += 1
                self.held = self.lifted = self.transported = False
                self.hold = 0
                execute_skill(observed,recovery,feedback,move,observe)
        settle_until = min(15000, self.ticks + round(3./DT)) if attempts == 2 else 5000
        while not self.ok and self.ticks<15000:
            mj.mj_step(self.m,self.d)
            self.ticks+=1
            self.inspect()
            if frame and self.ticks%50==0: frame(self)
            # End failed attempt once retreat and a full settling window have elapsed.
            if self.ticks>=settle_until: break
        distance=float(np.linalg.norm(self.position()[:2]-GOAL))
        reward=2*self.held+4*self.lifted+5*self.transported+10*self.ok-10*distance
        return dict(attempts=attempts,seed=int(seed),context=context,start=self.start.tolist(),success=bool(self.ok),grasp=bool(self.held),
                    lift=bool(self.lifted),carry=bool(self.transported),distance=distance,
                    final_goal_status="outside" if self.goal_overrun_mm else "inside",
                    final_goal_overrun_mm=self.goal_overrun_mm,first_goal_exit_s=self.first_goal_exit_s,
                    seconds=self.ticks*DT, reward=float(reward),hold_seconds=self.hold*DT,
                    reason='placed_2s' if self.ok else 'attempt_ended_after_retreat')

if __name__=='__main__':
    print(Task().rollout(42,[0,0,.011],trace=True))

