"""Fit Sub's observation calibration and action coefficients for a 12 mm workspace."""
import numpy as np
import search_target as core
from search_transport import expanded

def mapped(vector):
    expanded(vector[:26])
    core.model.memory_weights['height_adapter_mm']=(np.array([5.,1.,0.])+vector[26:29]).tolist()

if __name__=='__main__':
    core.install=mapped
    core.SCALE=np.r_[core.SCALE,[3.,3.,3.,3.,4.,2.,.65,.55,.45,.4,.45,.3,2.5,1.6,2.]]
    core.BASE=core.ROOT/'Model/02_RobotLab_SAC_Release/policies/policy_best.zip'
    core.OUT=core.OUT.with_name('z12_calibrated90')
    core.main()
