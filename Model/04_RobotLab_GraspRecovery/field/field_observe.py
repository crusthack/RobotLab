"""Measure cube pose in a captured ROS frame, optionally compare against a surveyed pose."""
from pathlib import Path
import argparse,json
import cv2
import numpy as np
from field.vision import observe_cube
from grasp.goal_margin import goal_margin_mm
from field.field_limits import vector

def estimate(frame,cfg):
    if list(frame.shape[1::-1])!=cfg["image_size"]:raise ValueError("calibration resolution mismatch")
    data=dict(cfg)
    for key in ("K","distortion","base_from_camera"):
        data[key]=np.asarray(data[key],np.float64)
        if not np.isfinite(data[key]).all():raise ValueError("non-finite calibration")
    K=data["K"]
    if K.shape!=(3,3) or min(K[0,0],K[1,1])<=0:raise ValueError("invalid intrinsics")
    mask=np.zeros(frame.shape[:2],np.uint8)
    polygon=np.asarray(data["roi_polygon_px"],int)
    if polygon.ndim!=2 or polygon.shape[1]!=2 or len(polygon)<3:raise ValueError("invalid ROI")
    cv2.fillPoly(mask,[polygon.astype(np.int32)],255)
    data["roi_mask"]=mask
    return observe_cube(frame,data)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("sample",type=Path);ap.add_argument("calibration",type=Path)
    ap.add_argument("--reference-xy",type=float,nargs=2,metavar=("X","Y"))
    ap.add_argument("--reference-yaw",type=float)
    ap.add_argument("--xy-bound-mm",type=float,help="field-measured per-axis error bound")
    ap.add_argument("--yaw-bound-deg",type=float,help="field-measured yaw error bound")
    args=ap.parse_args()
    if (args.xy_bound_mm is None)!=(args.yaw_bound_deg is None):
        ap.error("supply both measured bounds")
    cfg=json.loads(args.calibration.read_text(encoding="utf-8-sig"))
    joints=json.loads((args.sample/"joints.json").read_text())
    if not cfg.get("frame_id") or joints["frame_id"]!=cfg["frame_id"]:
        raise ValueError("camera frame ID mismatch")
    image=cv2.imread(str(args.sample/"frame.png"))
    if image is None:raise ValueError("unreadable frame")
    xyz,yaw=estimate(image,cfg)
    out=dict(q=vector(joints["q"],6).tolist(),cube_xyz=xyz.tolist(),yaw=float(yaw))
    out["upright_geometric_margin_mm"]=goal_margin_mm(xyz[:2],yaw)
    if args.xy_bound_mm is not None:
        out["conservative_upright_margin_mm"]=goal_margin_mm(xyz[:2],yaw,args.xy_bound_mm,args.yaw_bound_deg)
    if args.reference_xy:out["xy_error_mm"]=((xyz[:2]-args.reference_xy)*1000).tolist()
    if args.reference_yaw is not None:out["yaw_error_deg_mod90"]=float(np.degrees((yaw-args.reference_yaw+np.pi/4)%(np.pi/2)-np.pi/4))
    (args.sample/"state.json").write_text(json.dumps(out,indent=2))
    print(json.dumps(out,indent=2))
if __name__=="__main__":main()
