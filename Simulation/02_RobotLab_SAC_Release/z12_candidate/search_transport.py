"""Explore transport speed and jaw-dependent corrections using sensor-only Sub actions."""
import numpy as np
import torch
from pathlib import Path
import search_target as core
from pick_place.direct_actor import PHASES

base_install=core.install
def expanded(v):
    base_install(v[:14])
    a=core.model.actor
    w=core.model.memory_weights
    with torch.no_grad():
        for phase in ('descend','close','hover','release'):
            i=PHASES.index(phase)
            gain=v[14:16] if phase!='release' else v[16:18]
            for axis,g in enumerate(gain):
                scale=(115,120)[axis]
                a.jaw_pose.weight[i*3+axis,axis]+=g/scale
                w['affine'][i,6+axis,axis]+=g/scale
        for phase,dz in [('carry',v[18]),('release',v[19])]:
            i=PHASES.index(phase)
            a.pose_bias.bias[3*i+2]+=dz/34
            w['affine'][i,-1,2]+=dz/34
        for phase, speed in [('carry',v[20]),('lift',v[21]),('release',v[22]),('descend',v[23])]:
            a.speed_limit[PHASES.index(phase)]*=np.exp(speed)
        for phase,rate in [('close',v[24]),('descend',v[25])]:
            w['duration_rates'][PHASES.index(phase)]*=np.exp(rate)

if __name__=='__main__':
    core.install=expanded
    core.SCALE=np.r_[core.SCALE,[3.,3.,3.,3.,4.,2.,.65,.55,.45,.4,.45,.3]]
    core.OUT=core.OUT.with_name('z12_transport90')
    core.main()

