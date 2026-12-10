"""Learn additional planar corrections from simulated post-release displacement."""
import csv, json, hashlib, shutil
from multiprocessing import get_context
from pathlib import Path
import numpy as np
import torch
from stable_baselines3 import SAC
from setup_env import ROOT
from train import scene, evaluate
from refine import evaluate_set,save_rows
from pick_place.benchmark import Sensor
from pick_place.sensor_history import HistoryActor
from pick_place.fused_tracker import configure_observer
from pick_place.learned_memory import landing_features
from pick_place.direct_actor import PHASES
OUT=ROOT/'Doc/02_RobotLab_SAC_Release/z12_reland90'
PH=('carry','lower','release')
def collect(seed):
    e,d,p=scene(); a=HistoryActor(source)
    configure_observer(e,source.observer_settings);p.apply(seed);d.sensor=Sensor(seed)
    o,info=e.reset(seed=seed); recorded={}; samples=[]; release=-1
    for tick in range(600):
        action=a(o); phase=PHASES[a.frames.memory.mode]
        if phase=='hover' and release<0:recorded.clear()
        if phase in PH and release<0:
            recorded[phase]=a.frames.data[-1].copy()
            if phase=='release':release=tick
        o,_,done,to,info=e.step(action)
        if release>=0 and (tick-release>=14 or done or to):
            error=1000*(np.asarray(info['cube_position'][:2])-e._goal_xyz[:2])
            samples.append((dict(recorded),error));recorded.clear();release=-1
            break
        if done or to:break
    e.close()
    return samples

def residuals(data,model):
    w=model.memory_weights
    result=np.zeros_like(w['landing_weights'])
    for phase in PH:
        pairs=[(xs[phase],error) for xs,error in data if phase in xs and np.abs(error).max()<40]
        X,E=map(np.stack,zip(*pairs))
        A=landing_features(X,w['landing_center'],w['landing_spread']).astype(float)
        weight=np.ones((len(E),1))
        for _ in range(5):
            lhs=A.T*weight.T
            coeff=np.linalg.solve(lhs@A+12*np.eye(A.shape[1]),-lhs@E)
            weight=np.minimum(1,6/np.maximum(1e-6,np.linalg.norm(A@coeff+E,axis=1,keepdims=True)))
        result[PHASES.index(phase)]=coeff
    return result

def main():
    global source
    OUT.mkdir(exist_ok=True)
    start=OUT/'source.zip'
    if not start.exists():shutil.copy2(OUT.parent/'z12_calibrated90/best.zip',start)
    torch.set_num_threads(1);source=SAC.load(start,device='cpu')
    with get_context('fork').Pool(10) as pool:
        samples=[x for s in pool.map(collect,range(48000000,48000384),chunksize=4) for x in s]
        delta=residuals(samples,source);print('landings',len(samples),flush=True)
        rng=np.random.default_rng(103)
        choices=[np.array([.5,.5,.25]),np.ones(3),np.array([0.,.75,0.])]+[rng.uniform(-.35,1.8,size=3) for _ in range(11)]
        paths=[]
        for i,gains in enumerate(choices):
            m=SAC.load(start,device='cpu')
            for phase,gain in zip(PH,gains):
                j=PHASES.index(phase);dw=gain*delta[j]
                m.memory_weights['landing_weights'][j]+=dw
                with torch.no_grad():m.actor.landing_head.weight[2*j:2*j+2]+=torch.from_numpy(dw.T)
            path=OUT/f'candidate_{i}.zip';m.save(path);paths.append(path)
        basic=evaluate_set(pool,paths,range(10),'nominal')
        dev=evaluate_set(pool,paths,range(48100000,48100048))
        wins=lambda rows:sum(r['success'] for r in rows)
        order=sorted(range(len(paths)),key=lambda i:(wins(basic[i])==10,wins(dev[i]),wins(basic[i])),reverse=True)
        print('scores',[(i,wins(basic[i]),wins(dev[i])) for i in order],flush=True)
        (OUT/'search.json').write_text(json.dumps([dict(index=i,gains=choices[i].tolist(),nominal=wins(basic[i]),dev=wins(dev[i])) for i in order]))
        for i in order[:3]:
            if wins(basic[i])!=10 or wins(dev[i])<40:continue
            rows=evaluate(pool,paths[i],'combined',range(48200000+400*i,48200320+400*i))
            print('holdout',i,wins(rows),flush=True)
            if wins(rows)>=288:
                shutil.copy2(paths[i],OUT/'accepted.zip');save_rows(OUT/'independent.csv',rows);save_rows(OUT/'nominal.csv',basic[i])
                fixed=evaluate(pool,paths[i],'combined',range(1700000,1700320));save_rows(OUT/'fixed.csv',fixed)
                break
if __name__=='__main__':main()

