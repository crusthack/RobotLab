"""Reward-based refinement of the frozen 12 mm Release actor. Run in the WSL training environment."""
import argparse
import csv
import json
import shutil
import tempfile
from multiprocessing import get_context
from pathlib import Path

import numpy as np
import torch
from stable_baselines3 import SAC
from setup_env import ROOT
from train import score
from pick_place.direct_actor import PHASES

BASE=ROOT/'Model/02_RobotLab_SAC_Release/candidates/z12/policies/policy_z12.zip'
SCALE=np.array([3.2,2.3,2.0,.30,1.6,1.0,1.4])
LIMIT=np.array([8,6,5,.65,4,3,3])
def make_policy(path,vector):
    model=SAC.load(BASE,device='cpu')
    dx,dy,dz,clock,grasp,release_x,close_z=vector
    weights=model.memory_weights
    rates=np.array(weights.get('duration_rates',np.ones(len(PHASES))),copy=True)
    rates[PHASES.index('lower')]*=np.exp(clock)
    weights['duration_rates']=rates
    with torch.no_grad():
        for phase,offset in [('carry',(dx,dy,0)),('lower',(dx,dy,dz)),('release',(release_x,0,0)),('descend',(grasp,0,close_z)),('close',(grasp,0,0))]:
            i=PHASES.index(phase)
            change=np.array(offset)/[115.,120.,34.]
            model.actor.pose_bias.bias[3*i:3*i+3]+=torch.as_tensor(change,dtype=torch.float32)
            weights['affine'][i,-1]+=change
    model.save(path)

def evaluate_set(pool,paths,seeds,mode='combined'):
    jobs=[(path,mode,seeds[i:i+4]) for path in paths for i in range(0,len(seeds),4)]
    results=pool.map(score,jobs,chunksize=1)
    n=(len(seeds)+3)//4
    return [[row for chunk in results[j:j+n] for row in chunk] for j in range(0,len(results),n)]

def metrics(rows):
    return (sum(r['success'] for r in rows),-sum(r['robot_floor_contact_steps'] for r in rows),sum(r['return'] for r in rows))

def save_rows(file,rows):
    with file.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',required=True,type=Path)
    out=parser.parse_args().out
    out.mkdir(parents=True,exist_ok=False)
    rng=np.random.default_rng(817)
    center=np.zeros(len(SCALE)); elite=[center.copy()]
    history=[]
    with tempfile.TemporaryDirectory() as tmp,get_context('fork').Pool(12) as pool:
        scratch=Path(tmp)
        for iteration in range(3):
            vectors=[center]+[np.clip(center+rng.normal(size=len(center))*SCALE*(.75**iteration),-LIMIT,LIMIT) for _ in range(9)]
            paths=[scratch/f'{i}.zip' for i in range(len(vectors))]
            for path,v in zip(paths,vectors):make_policy(path,v)
            start=8130000+100*iteration
            scores=[metrics(rows) for rows in evaluate_set(pool,paths,range(start,start+16))]
            order=sorted(range(len(paths)),key=scores.__getitem__,reverse=True)
            elite+= [vectors[i] for i in order[:2]]
            center=np.mean([vectors[i] for i in order[:3]],axis=0)
            history.append(dict(seed=start,vectors=[v.tolist() for v in vectors],scores=scores))
            print('Search',iteration+1,'best',scores[order[0]],flush=True)
        elite=np.unique(np.round(elite,8),axis=0)
        paths=[scratch/f'finalist_{i}.zip' for i in range(len(elite))]
        for path,v in zip(paths,elite):make_policy(path,v)
        scores=[metrics(rows) for rows in evaluate_set(pool,paths,range(8140000,8140064))]
        best=max(range(len(paths)),key=scores.__getitem__)
        output=out/'policy_refined.zip';shutil.copy2(paths[best],output)
        (out/'selection.json').write_text(json.dumps(dict(history=history,finalists=elite.tolist(),scores=scores,selected=best),indent=2))
        print('Selected',scores[best],flush=True)
        for title,models,seeds,mode in [('fixed',[output],range(1700000,1700320),'combined'),('nominal',[output],range(10),'nominal'),('independent',[BASE,output],range(8150000,8150320),'combined')]:
            results=evaluate_set(pool,models,seeds,mode)
            for path,rows in zip(models,results):
                save_rows(out/(title+'_'+path.stem+'.csv'),rows)
                print(title,path.stem,metrics(rows),flush=True)

if __name__=='__main__':
    main()

