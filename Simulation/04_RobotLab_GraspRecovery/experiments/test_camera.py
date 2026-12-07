"""Synthetic RGB camera and fault-injection checks; no motors are accessed."""
from pathlib import Path
from time import monotonic
import json
import cv2
import numpy as np
from field.vision import detect_top_face, observe_cube




def camera_checks():
    out = []
    K = np.array([[800.,0,320],[0,800,240],[0,0,1]])
    T = np.diag([1.,-1.,-1.,1.])
    T[:3,3] = [.32,0,.40]
    roi = np.full((480,640),255,np.uint8)
    for color,bgr,h in [("red",(0,0,255),0),("green",(0,255,0),60),("blue",(255,0,0),120)]:
        ranges=[([max(0,h-6),120,80],[h+6,255,255])]
        cfg=dict(K=K,distortion=np.zeros(5),base_from_camera=T,hsv_ranges=ranges,
                 roi_mask=roi,area_limits=[1500,5000],max_reprojection_px=1.)
        for angle in [0.,.31,.72]:
            center=np.array([.30,.024,.0125])
            face=np.array([[-1,-1],[1,-1],[1,1],[-1,1]])*.0125
            c,s=np.cos(angle),np.sin(angle)
            xy=center[:2]+face@np.array([[c,s],[-s,c]])
            camera=(np.column_stack((xy,np.full(4,.025)))-T[:3,3])@T[:3,:3]
            px=camera@K.T
            frame=np.zeros((480,640,3),np.uint8)
            cv2.fillConvexPoly(frame,np.rint(px[:,:2]/px[:,2:]).astype('int32'),bgr)
            xyz,yaw=observe_cube(frame,cfg)
            err=np.linalg.norm(xyz[:2]-center[:2])*1000
            ang=abs(np.degrees((yaw-angle+np.pi/4)%(np.pi/2)-np.pi/4))
            out.append(dict(color=color,angle=angle,xy_mm=round(err,2),yaw_error_deg=round(ang,2)))
            assert err<3 and ang<3,(color,err,ang)
        for invalid in [dict(max_reprojection_px=float("nan")),
                        dict(base_from_camera=np.diag([2.,-1.,-1.,1.])),
                        dict(base_from_camera=np.diag([1.,1.,-1.,1.]))]:
            try: observe_cube(frame,dict(cfg,**invalid))
            except ValueError: pass
            else: raise AssertionError("Invalid calibration accepted")
        for bad in [np.zeros_like(frame),cv2.rectangle(frame.copy(),(420,80),(468,128),bgr,-1)]:
            try: detect_top_face(bad,ranges,roi,cfg["area_limits"])
            except ValueError: pass
            else: raise AssertionError("Ambiguous/absent detection accepted")
    return out



if __name__=="__main__":
    rows=camera_checks()
    print(json.dumps(rows,indent=2))
