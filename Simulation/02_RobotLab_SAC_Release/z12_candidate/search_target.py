"""Search sensor-conditioned Sub policy coefficients at the 12 mm floor."""
import csv
import json
import os, hashlib
from pathlib import Path
from multiprocessing import get_context
import numpy as np
import torch
from stable_baselines3 import SAC
from setup_env import ROOT, environment
from train import scene
from pick_place.direct_actor import PHASES
from pick_place.fused_tracker import configure_observer
from pick_place.sensor_history import HistoryActor
from pick_place.evaluate import run_episode
from pick_place.benchmark import Sensor

BASE=ROOT/'Model/02_RobotLab_SAC_Release/candidates/z12/policies/policy_z12_refined.zip'
OUT=ROOT/'Doc/02_RobotLab_SAC_Release/z12_target90'
# carry/lower xyz offsets, jaw-axis planar gains, descend offsets, release movement, timing and speed.
SCALE=np.array([2.,2.,1.5,3.,3.,1.3,1.4,1.,2.,2.,.25,.2,.16,.16])
def init():
    global model, affine0, state0, rates0
    torch.set_num_threads(1)
    model=SAC.load(BASE,device='cpu')
    state0={k:v.clone() for k,v in model.actor.state_dict().items()}
    affine0=model.memory_weights['affine'].copy()
    rates0=model.memory_weights['duration_rates'].copy()

def install(v):
    model.actor.load_state_dict(state0)
    w=model.memory_weights
    w['affine']=affine0.copy()
    w['duration_rates']=rates0.copy()
    with torch.no_grad():
        for phase in ('carry','lower','descend','close','release'):
            i=PHASES.index(phase)
            xyz=(v[0],v[1],v[2] if phase=='lower' else 0) if phase in ('carry','lower') else ((v[5],v[6],v[7]) if phase in ('close','descend') else (v[8],v[9],0))
            delta=np.array(xyz)/[115,120,34]
            model.actor.pose_bias.bias[3*i:3*i+3]+=torch.tensor(delta)
            w['affine'][i,-1]+=delta
            if phase in ('carry','lower'):
                for axis,scale in enumerate([115,120]):
                    d=v[3+axis]/scale
                    model.actor.jaw_pose.weight[3*i+axis,axis]+=d
                    w['affine'][i,6+axis,axis]+=d
        for name,idx in [('lower',10),('release',11)]:
            i=PHASES.index(name);w['duration_rates'][i]*=np.exp(v[idx])
        for name,idx in [('lower',12),('carry',13)]:
            model.actor.speed_limit[PHASES.index(name),:2]+=v[idx]

def trial(job):
    vec,mode,seeds=job
    install(vec)
    env,d,p=scene() if mode=='combined' else (environment(),None,None)
    configure_observer(env,model.observer_settings)
    actor=HistoryActor(model)
    rows=[]
    try:
        for seed in seeds:
            extra={}
            if d:
                m,f=p.apply(seed);d.sensor=Sensor(seed)
                extra=dict(mass_factor=m,friction_factor=f)
            rows.append(dict(test=mode,**extra,**run_episode(env,actor,seed,on_reset=actor.reset)))
    finally:env.close()
    return rows
def evaluate(pool,vecs,mode,start,n):
    seeds=list(range(start,start+n))
    groups=[seeds[i:i+4] for i in range(0,n,4)]
    results=pool.map(trial,[(v,mode,s) for v in vecs for s in groups],chunksize=1)
    return [[r for batch in results[i:i+len(groups)] for r in batch] for i in range(0,len(results),len(groups))]
def wins(rows):return sum(r['success'] for r in rows)
def save_csv(p,rows):
    with p.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def main():
    OUT.mkdir(exist_ok=True)
    state=OUT/'state.json'
    old=json.loads(state.read_text()) if state.exists() else {}
    if old.get('complete'):return
    init()
    center=np.array(old.get('center',[0.]*len(SCALE)))
    best=old.get('best',-1)
    epoch=old.get('epoch',0)
    with get_context('fork').Pool(12) as pool:
        attempts=OUT/'audited_vectors.jsonl'
        audited={hashlib.sha256(np.round(np.zeros(len(SCALE)),8).tobytes()).hexdigest()}
        if attempts.exists():
            audited.update(json.loads(line)['key'] for line in attempts.read_text().splitlines())
        while True:
            epoch+=1
            rng=np.random.default_rng(9181+epoch)
            width=[1.,.65,.42,1.25][(epoch-1)%4]
            vs=[center]+[np.clip(center+rng.normal(size=len(SCALE))*SCALE*width,-4*SCALE,4*SCALE) for _ in range(15)]
            nominal=evaluate(pool,vs,'nominal',0,10)
            development=evaluate(pool,vs,'combined',22000000+64*epoch,16)
            ranked=sorted(range(len(vs)),key=lambda i:(wins(development[i])+1.45*wins(nominal[i]),-sum(r['robot_floor_contact_steps'] for r in development[i])),reverse=True)
            finalists=list(dict.fromkeys([0]+ranked[:3]+sorted(range(len(vs)),key=lambda i:(wins(nominal[i]),wins(development[i])),reverse=True)[:2]))
            checks=evaluate(pool,[vs[i] for i in finalists],'combined',26000000+epoch*128,64)
            scores=[wins(c)+3*wins(nominal[i]) for i,c in zip(finalists,checks)]
            j=max(range(len(scores)),key=scores.__getitem__)
            i=finalists[j];center=vs[i]
            print('round',epoch,'basic',wins(nominal[i]),'development',wins(checks[j]),flush=True)
            data=dict(epoch=epoch,center=center.tolist(),basic=wins(nominal[i]),dev=wins(checks[j]),best=max(best,scores[j]))
            if scores[j]>best or not (OUT/'best.zip').exists():
                best=scores[j];install(center);model.save(OUT/'best.zip')
            for k,c in zip(finalists,checks):
                if wins(nominal[k])!=10 or wins(c)<55:continue
                key=hashlib.sha256(np.round(vs[k],8).tobytes()).hexdigest()
                if key in audited:continue
                audited.add(key)
                with attempts.open('a') as log:log.write(json.dumps(dict(key=key,epoch=epoch,index=k))+'\n')
                # Each finalist sees a fresh, disjoint holdout only once.
                start=(82000000 if OUT.name=="z12_local90" else 32000000)+epoch*8192+k*384
                test=evaluate(pool,[vs[k]],'combined',start,320)[0]
                print('holdout',epoch,k,wins(test),flush=True)
                if wins(test)>=288:
                    install(vs[k]);model.save(OUT/'accepted.zip')
                    save_csv(OUT/'independent.csv',test);save_csv(OUT/'nominal.csv',nominal[k])
                    fixed=evaluate(pool,[vs[k]],'combined',1700000,320)[0]
                    save_csv(OUT/'fixed.csv',fixed)
                    data.update(complete=True,accepted=vs[k].tolist(),holdout_start=start,holdout=wins(test),fixed=wins(fixed))
                    state.write_text(json.dumps(data,indent=2));return
            temp=state.with_suffix('.tmp');temp.write_text(json.dumps(data));os.replace(temp,state)
            with (OUT/'history.jsonl').open('a') as f:
                f.write(json.dumps(data)+'\n')
if __name__=='__main__':main()

