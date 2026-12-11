import json,sys,numpy as np
for f in sys.argv[1:]:
    R=json.load(open(f)); g=[r for r in R if r["grasp_to_goal_mm"] is not None]
    a=lambda k,rs=g: np.array([r[k] for r in rs],float)
    tot=a("slide_mm")+a("low_mm")+a("lifted_mm")
    frac=a("slide_mm")/np.maximum(tot,1e-9)
    print(f"== {f}: success {sum(r['success'] for r in R)}/{len(R)}, grasped {len(g)}")
    print(f"  pinched travel before carried: total med {np.median(tot):.0f} mm | slide(<2mm) med {np.median(a('slide_mm')):.0f}, mean {a('slide_mm').mean():.0f} | 2-5mm med {np.median(a('low_mm')):.0f} | >=5mm med {np.median(a('lifted_mm')):.0f}")
    print(f"  slide fraction: median {np.median(frac):.2f}, episodes with slide>50% of travel: {(frac>0.5).sum()}/{len(g)}, slide>30mm: {(a('slide_mm')>30).sum()}")
    print(f"  max lift height while pinched: median {np.median(a('max_h_mm')):.1f} mm, p10 {np.percentile(a('max_h_mm'),10):.1f}, p90 {np.percentile(a('max_h_mm'),90):.1f}")
    print(f"  median height while pinched (per ep, then median): {np.median(a('median_h_mm')):.1f} mm")
    c=[r["carried_h_mm"] for r in g if r["carried_h_mm"] is not None]
    print(f"  height when carried latched: median {np.median(c):.1f} mm (n={len(c)})")
    worst=sorted(g,key=lambda r:-r["slide_mm"])[:5]
    for r in worst: print("   ", {k:(round(v,1) if isinstance(v,float) else v) for k,v in r.items()})
