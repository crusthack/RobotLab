"""Select height and transport corrections by rollouts at the 12 mm control floor."""
import json
from multiprocessing import get_context
import numpy as np
import torch
import search_target as core
from search_calibrated import mapped

def main():
    out=core.ROOT/'Doc/02_RobotLab_SAC_Release/z12_speed90'
    out.mkdir(exist_ok=False,parents=True)
    core.BASE=core.ROOT/'Model/02_RobotLab_SAC_Release/policies/policy_best.zip'
    core.init();core.install=mapped
    source=out.parent/'z12_router90/profiles.npy'
    origin=np.load(source)[0]
    rng=np.random.default_rng(3811)
    vs=[]
    for speed in (-.30,-.65,-1.0,-1.35):
        for low in (0,-1.5,-2.7):
            v=origin.copy();v[20]+=speed;v[26]+=low;vs.append(v)
    with get_context('fork').Pool(12) as pool:
        for epoch in range(1000):
            n=core.evaluate(pool,vs,'nominal',0,10)
            scores=core.evaluate(pool,vs,'combined',61000000+epoch*128,32)
            best=sorted(range(len(vs)),key=lambda i:(core.wins(scores[i])+1.4*core.wins(n[i]),core.wins(n[i])),reverse=True)
            ten=[i for i in best if core.wins(n[i])==10]
            print('epoch',epoch,[(i,core.wins(n[i]),core.wins(scores[i])) for i in best[:5]],flush=True)
            logged=[]
            for i in ten[:3]:
                if core.wins(scores[i])<27:continue
                valid=core.evaluate(pool,[vs[i]],'combined',62000000+epoch*256,128)[0]
                logged.append((i,core.wins(valid)))
                if core.wins(valid)<114:continue
                start=71000000+8192*epoch+384*i
                ind=core.evaluate(pool,[vs[i]],'combined',start,320)[0]
                print('holdout',i,core.wins(ind),flush=True)
                if core.wins(ind)>=288:
                    mapped(vs[i]);core.model.save(out/'accepted.zip')
                    core.save_csv(out/'independent.csv',ind);core.save_csv(out/'nominal.csv',n[i])
                    fixed=core.evaluate(pool,[vs[i]],'combined',1700000,320)[0]
                    core.save_csv(out/'fixed.csv',fixed)
                    (out/'result.json').write_text(json.dumps(dict(vector=vs[i].tolist(),holdout_seed=start,fixed=core.wins(fixed),independent=core.wins(ind))))
                    return
            with (out/'history.jsonl').open('a') as f:
                f.write(json.dumps(dict(epoch=epoch,vectors=[v.tolist() for v in vs],basic=[core.wins(r) for r in n],screen=[core.wins(r) for r in scores],validation=logged))+'\n')
            pool_v=[vs[j] for j in best[:3]]
            scale=np.array([.65,.65,.7,.65,.65,.65,.55,.4,.55,.5,.07,.07,.08,.08,1.,1.,1.,1.,1.,.7,.22,.2,.15,.16,.1,.12,.9,.65,.5])
            vs=[pool_v[j%3]+rng.normal(size=29)*scale for j in range(12)]
if __name__=='__main__':main()

