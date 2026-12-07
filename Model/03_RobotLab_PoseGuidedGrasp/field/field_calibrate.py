"""Estimate camera extrinsics from surveyed board landmarks; verify on separate points."""
import argparse,json
from pathlib import Path
import cv2,numpy as np

def fit(K,distortion,train,check):
    def split(rows):
        a=np.asarray(rows,np.float64)
        if a.ndim!=2 or a.shape[1]!=5 or not np.isfinite(a).all():raise ValueError("rows must be X,Y,Z,u,v")
        return np.ascontiguousarray(a[:,:3]),np.ascontiguousarray(a[:,3:])
    xyz,uv=split(train);test,pixels=split(check)
    if len(xyz)<4 or len(test)<2 or np.linalg.matrix_rank(xyz-xyz.mean(axis=0))<2:
        raise ValueError("supply >=4 distributed board landmarks and >=2 independent checks")
    if any(np.min(np.linalg.norm(xyz-p,axis=1))<1e-6 for p in test):
        raise ValueError("check landmarks must be independent")
    K=np.array(K,float);dist=np.array(distortion,float)
    ok,r,t=cv2.solvePnP(xyz,uv,K,dist,flags=cv2.SOLVEPNP_ITERATIVE)
    if not ok:raise ValueError("fit failed")
    R=cv2.Rodrigues(r)[0]
    if np.any((np.vstack([xyz,test])@R.T+t.ravel())[:,2]<=0):raise ValueError("landmarks behind camera")
    pred=cv2.projectPoints(test,r,t,K,dist)[0].reshape(-1,2)
    transform=np.eye(4);transform[:3,:3]=R.T;transform[:3,3]=-R.T@t.ravel()
    return transform,np.linalg.norm(pixels-pred,axis=1)

if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("site",type=Path);ap.add_argument("points",type=Path)
    ap.add_argument("output",type=Path);ap.add_argument("--max-check-px",required=True,type=float)
    a=ap.parse_args();cfg=json.loads(a.site.read_text(encoding="utf-8-sig"))
    pts=json.loads(a.points.read_text(encoding="utf-8-sig"))
    tf,err=fit(cfg["K"],cfg["distortion"],pts["fit"],pts["check"])
    print("independent reprojection errors (pixels):",err)
    if not np.isfinite(err).all() or not np.isfinite(a.max_check_px) or a.max_check_px<=0 or max(err)>a.max_check_px:
        raise SystemExit("check threshold exceeded")
    cfg["base_from_camera"]=tf.tolist()
    with a.output.open("x",encoding="utf-8") as f:json.dump(cfg,f,indent=2)
