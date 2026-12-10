"""Learn an episode-initial SAC expert selector using measured cube coordinates only."""
import argparse, copy, csv, json
from multiprocessing import get_context
from pathlib import Path
import numpy as np
import torch
from sklearn.ensemble import ExtraTreesRegressor
from stable_baselines3 import SAC
from setup_env import ROOT, environment
import search_target as core
from search_calibrated import mapped
from train import scene
from pick_place.sensor_history import HistoryActor,initial_expert
from pick_place.evaluate import run_episode
from pick_place.benchmark import Sensor
from pick_place.fused_tracker import configure_observer

def rollout(job):
    index,combined,seeds=job
    m=experts[index]; actor=HistoryActor(m)
    e,d,p=scene() if combined else (environment(),None,None)
    configure_observer(e,m.observer_settings)
    rows=[]
    for seed in seeds:
        if combined:
            p.apply(seed);d.sensor=Sensor(seed)
        first=[]
        def act(obs):
            if not first:first.extend(obs[[10,11,13,14]].tolist())
            return actor(obs)
        row=run_episode(e,act,seed,on_reset=actor.reset)
        rows.append((first,int(row['success'])))
    e.close()
    return rows

def collect(pool,combined,start,n):
    batches=[range(i,min(i+6,start+n)) for i in range(start,start+n,6)]
    jobs=[(j,combined,seeds) for j in range(len(experts)) for seeds in batches]
    results=pool.map(rollout,jobs,chunksize=1)
    pairs=np.array([[x[1] for batch in results[k:k+len(batches)] for x in batch] for k in range(0,len(results),len(batches))]).T
    data=np.array([x[0] for batch in results[:len(batches)] for x in batch],np.float32)
    return data,pairs

def choose(router,data,y):
    obs=np.zeros(26,np.float32)
    selected=[]
    for x in data:
        obs[[10,11,13,14]]=x
        selected.append(initial_expert(router,obs))
    return int(y[np.arange(len(y)),selected].sum())

def main():
    global experts
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--train',type=int,default=288)
    a=parser.parse_args();out=a.out;out.mkdir(parents=True,exist_ok=False)
    core.BASE=ROOT/'Model/02_RobotLab_SAC_Release/policies/policy_best.zip'
    core.init()
    base=np.array(json.loads((out.parent/'z12_calibrated90/history.jsonl').read_text().splitlines()[2])['center'])
    profiles=[base.copy(),np.zeros(29)]
    for idx,delta in [(26,-2),(26,2),(5,-2),(14,3),(14,-3),(3,3),(20,-.65)]:
        new=base.copy();new[idx]+=delta;profiles.append(new)
    experts=[]
    for v in profiles:
        mapped(v);experts.append(copy.deepcopy(core.model))
    np.save(out/'profiles.npy',profiles)
    with get_context('fork').Pool(10) as pool:
        X,Y=collect(pool,True,51000000,a.train)
        print('training',Y.sum(axis=0).tolist(),flush=True)
        V,Z=collect(pool,True,52000000,128)
        N,B=collect(pool,False,0,10)
        np.savez_compressed(out/'training.npz',X=X,Y=Y,V=V,Z=Z,N=N,B=B)
        ranked=[]
        for depth in (2,3,4,6,9):
            estimator=ExtraTreesRegressor(n_estimators=48,max_depth=depth,min_samples_leaf=5,random_state=127,n_jobs=1).fit(X,Y)
            trees=[]
            for e in estimator.estimators_:
                t=e.tree_
                trees.append((t.feature,t.threshold,t.children_left,t.children_right,t.value[:,:,0]))
            for prior_strength in (0,5,16,40):
                router=dict(trees=trees,prior=prior_strength*Y.mean(axis=0))
                basic=choose(router,N,B);val=choose(router,V,Z)
                ranked.append(((basic==10,val,basic),router,depth,prior_strength))
        metric,router,depth,prior=max(ranked,key=lambda k:k[0])
        print('validation',metric,'depth',depth,'prior',prior,flush=True)
        keys={k for k,v in experts[0].actor.state_dict().items() if any(not torch.equal(v,m.actor.state_dict()[k]) for m in experts[1:])}
        router['experts']=[dict(memory=m.memory_weights,actor={k:v for k,v in m.actor.state_dict().items() if k in keys}) for m in experts]
        m=experts[0];m.sub_router=router;m.save(out/'policy_router.zip')
    from train import evaluate
    from refine import save_rows
    with get_context('fork').Pool(10) as pool:
        for name,mode,start,n in [('nominal','nominal',0,10),('independent','combined',57000000,320),('fixed','combined',1700000,320)]:
            rows=evaluate(pool,out/'policy_router.zip',mode,range(start,start+n))
            save_rows(out/(name+'.csv'),rows)
            print(name,sum(r['success'] for r in rows),flush=True)
if __name__=='__main__':main()

