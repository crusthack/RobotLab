"""Conservative placement margin for an upright square; measured geometry, not a release detector."""
import numpy as np

def goal_margin_mm(xy,yaw,xy_error_mm=0.,yaw_error_deg=0.):
    value=np.asarray([*xy,yaw,xy_error_mm,yaw_error_deg],float)
    if value.shape!=(5,) or not np.isfinite(value).all() or min(xy_error_mm,yaw_error_deg)<0:
        raise ValueError("invalid observation or uncertainty")
    angle=float(yaw); d=np.deg2rad(yaw_error_deg)
    # Peak projected half-width occurs at 45 degrees modulo 90.
    distance_to_peak=abs((angle-np.pi/4+np.pi/4)%(np.pi/2)-np.pi/4)
    gap=max(0.,distance_to_peak-d)
    half_width=12.5*np.sqrt(2)*np.cos(gap)
    return float(25.-np.max(abs(np.asarray(xy)-[.390,0.]))*1000-half_width-xy_error_mm)
