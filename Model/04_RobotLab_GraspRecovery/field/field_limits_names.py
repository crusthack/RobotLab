"""ROS Python does not need the simulation dependencies to reorder a sample."""
from math import isfinite
NAMES=("shoulder_pan","shoulder_lift","elbow_flex","wrist_flex","wrist_roll","gripper")
def ordered_sample(names,positions):
    if len(names)!=6 or set(names)!=set(NAMES) or len(positions)!=6 or not all(map(isfinite,positions)):
        raise ValueError("expected six named finite joint positions in radians")
    return [positions[names.index(n)] for n in NAMES]
