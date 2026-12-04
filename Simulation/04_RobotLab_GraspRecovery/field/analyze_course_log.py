"""Analyze the actual week-5 joint_plotter CSV in radians; no ROS or motors required."""
import argparse,csv,json,math
from pathlib import Path
import numpy as np
from field.field_limits_names import NAMES

def analyze(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        reader=csv.DictReader(f)
        columns=["time_s"]+[f"{n}_{suffix}" for n in NAMES for suffix in ("current","requested")]
        if not set(columns)<=set(reader.fieldnames or []): raise ValueError("expected week-5 joint_plotter columns")
        rows=list(reader)
    if len(rows)<2:raise ValueError("need at least two measured samples")
    t=np.array([float(r["time_s"]) for r in rows])
    if not np.isfinite(t).all() or np.any(np.diff(t)<0):raise ValueError("invalid timestamps")
    data={}
    for n in NAMES:
        error=[]
        for r in rows:
            try: a,b=(float(r[n+"_"+s]) for s in ("current","requested"))
            except (TypeError,ValueError):continue
            if math.isfinite(a) and math.isfinite(b):error.append(a-b)
        if not error: data[n]={"valid_samples":0};continue
        e=np.array(error)
        data[n]={"valid_samples":len(e),"rmse_rad":float(np.sqrt(np.mean(e**2))),
                 "max_abs_rad":float(max(abs(e))),"bias_rad":float(np.mean(e))}
    return dict(samples=len(rows),duration_s=float(t[-1]-t[0]),max_sample_gap_s=float(max(np.diff(t))),joints=data)

if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("csv",type=Path);args=ap.parse_args()
    print(json.dumps(analyze(args.csv),indent=2))
