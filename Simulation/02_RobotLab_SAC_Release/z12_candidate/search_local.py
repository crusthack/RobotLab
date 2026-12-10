"""Local reward search centred on a calibrated four-action policy."""
import numpy as np
import search_target as core
from search_calibrated import mapped

if __name__=='__main__':
    core.install=mapped
    core.SCALE=np.array([.9,.9,1.,.15,.7,.65,.55,.5,.7,.7,.12,.12,.12,.16,1.,1.,1.,1.,2.,1.,.36,.30,.28,.22,.18,.2,1.3,1.,1.0])
    core.BASE=core.ROOT/'Model/02_RobotLab_SAC_Release/policies/policy_best.zip'
    core.OUT=core.OUT.with_name('z12_local90')
    core.main()
