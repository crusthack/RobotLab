"""Paired stress tests. All policy observations can be perturbed; scoring always uses true physics."""
from pathlib import Path
import numpy as np
import mujoco as mj
from grasp.pick import Task

ROOT = Path(__file__).resolve().parents[1]
SCENARIOS = ("nominal", "boundary", "camera", "mass", "friction", "combined")


class Sensor:
    def __init__(self, seed):
        self.rng = np.random.default_rng(seed + 700000)
        self.bias = self.rng.uniform(-.003, .003, size=2)

    def position(self, xyz):
        xyz[:2] += self.bias + self.rng.normal(0., .001, size=2)
        return xyz

    def yaw(self, yaw):
        return yaw + self.rng.normal(0., np.deg2rad(3.))


def setup():
    global task, friction, mass, inertia, body
    task = Task()
    body = task.m.geom_bodyid[task.cube]
    friction = task.m.geom_friction[:,0].copy()
    mass = task.m.body_mass[body]
    inertia = task.m.body_inertia[body].copy()


def trial(job):
    scenario, seed, profile, index, actions = job
    rng = np.random.default_rng(seed+800000)
    mass_factor = rng.uniform(.7,1.3) if scenario in ("mass","combined") else 1.
    friction_factor = rng.uniform(.65,.90) if scenario in ("friction","combined") else 1.
    task.m.body_mass[body] = mass*mass_factor
    task.m.body_inertia[body] = inertia*mass_factor
    task.m.geom_friction[:,0] = friction*friction_factor
    mj.mj_setConst(task.m,task.d)
    start = None
    if scenario == "boundary":
        # Four exact legal corners, uniformly spaced orientations; disjoint offsets by suite.
        start = [.330 if index%2 else .270, .060 if index%4>=2 else -.060,
                 -np.pi + (index//4)*np.pi/4 + (seed-index)%11*.017]
        start[2] = (start[2]+np.pi)%(2*np.pi)-np.pi
    sensor = Sensor(seed) if scenario in ("camera","combined") else None
    row=task.rollout(seed,actions,start=start,sensor=sensor)
    xyz=row.pop("start")
    return dict(scenario=scenario,profile=profile,index=index,x=xyz[0],y=xyz[1],yaw=xyz[2],
                mass_factor=mass_factor,friction_factor=friction_factor,**row)


