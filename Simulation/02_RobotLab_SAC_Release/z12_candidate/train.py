"""Refit the deployed Release actor at the Main board's 12 mm command floor."""
import csv
from multiprocessing import get_context
from types import SimpleNamespace
import numpy as np
import torch
from sklearn.tree import DecisionTreeClassifier
from stable_baselines3 import SAC
from setup_env import ROOT, SOURCE, environment
from pick_place.benchmark import CombinedPhysics, CombinedDetector, Sensor
from pick_place.direct_actor import PHASES
from pick_place.evaluate import load_policy, run_episode
from pick_place.fused_tracker import configure_observer
from pick_place.learned_memory import teacher_features, tree_features, direction_design
from pick_place.placement_teacher import PlacementTeacher
from pick_place.sensor_history import Frames
from pathlib import Path
import argparse
torch.set_num_threads(1)

def scene():
    env=environment()
    detector=CombinedDetector(env.scene,env.perception_config)
    env.detector=detector
    physics=CombinedPhysics(env.scene.model,env.scene.data,env.scene.cube_body)
    return env,detector,physics

def collect(seed):
    env,det,phys=scene()
    configure_observer(env,settings)
    det.sensor=Sensor(seed)
    phys.apply(seed)
    obs,_=env.reset(seed=seed)
    teacher=PlacementTeacher(env,grasp_z=.005,short_retreat=True)
    teacher.reset()
    frames=Frames(True,None)
    sequence=[]
    while True:
        phase=PHASES.index(teacher.phase)
        action=teacher(obs)
        sequence.append((frames.append(obs)[:52],phase,teacher.target_xyz.copy()))
        obs,_,done,timeout,info=env.step(action)
        if done or timeout:break
    env.close()
    return sequence,info['is_success']

def fit(samples):
    model=SAC.load(SOURCE,device='cpu')
    w=model.memory_weights
    hist,labels,poses=map(np.asarray,zip(*(r for trajectory,_ in samples for r in trajectory)))
    prior,_=teacher_features(labels,[len(t) for t,_ in samples])
    # Preserve planar control and fit each pose head's height in the new observation coordinates.
    axis=direction_design(hist[:,:5],w['jaw_projection'])@w['jaw_map']
    design=np.column_stack((hist[:,6:9],hist[:,10:13],axis,np.ones(len(hist))))
    height=(poses[:,2]-.046)/.034
    with torch.no_grad():
        model.actor.step_to_normalized[2]=.006/.034
        for i in range(len(PHASES)):
            use=labels==i
            if use.sum()<20:continue
            x=design[use]; y=height[use]
            coef=np.linalg.solve(x.T@x+.02*np.eye(x.shape[1]),x.T@y)
            w['affine'][i,:,2]=coef
            k=i*3+2
            model.actor.pose_linear.weight[k].copy_(torch.tensor(coef[:6]))
            model.actor.jaw_pose.weight[k].copy_(torch.tensor(coef[6:8]))
            model.actor.pose_bias.weight[k].zero_()
            model.actor.pose_bias.bias[k]=float(coef[-1])
    features=tree_features(hist,prior,w['affine'],w,True)
    classifier=DecisionTreeClassifier(max_depth=23,min_samples_leaf=4,random_state=712)
    classifier.fit(features,labels)
    tree=classifier.tree_
    w.update(left=tree.children_left,right=tree.children_right,columns=tree.feature,threshold=tree.threshold,
             values=classifier.classes_[tree.value[:,0].argmax(axis=1)])
    return model

def score(job):
    path,mode,seeds=job
    env,det,phys=scene() if mode=='combined' else (environment(),None,None)
    actor,_,reset=load_policy(SimpleNamespace(scripted=False,policy=path),env)
    rows=[]
    for seed in seeds:
        extra={}
        if det:
            m,f=phys.apply(seed);det.sensor=Sensor(seed)
            extra=dict(mass_factor=m,friction_factor=f)
        rows.append(dict(test=mode,**extra,**run_episode(env,actor,seed,on_reset=reset)))
    env.close()
    return rows

def evaluate(pool,path,mode,seeds):
    jobs=[(path,mode,seeds[i:i+4]) for i in range(0,len(seeds),4)]
    return [r for block in pool.map(score,jobs) for r in block]

if __name__=='__main__':
    import tempfile,shutil,json
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,required=True)
    OUT=parser.parse_args().out.resolve()
    OUT.mkdir(parents=True,exist_ok=False)
    settings=SAC.load(SOURCE,device='cpu').observer_settings
    with get_context('fork').Pool(10) as pool:
        samples=pool.map(collect,range(5421000,5421128))
        print('Training demonstrations:',len(samples),'successful:',sum(w for _,w in samples),flush=True)
        base=fit(samples)
        candidates=[]
        with tempfile.TemporaryDirectory() as scratch:
            for i,dx in enumerate([0,-2,2,-4,4]):
                model=fit(samples) if i else base
                with torch.no_grad():
                    for phase in ('descend','close'):
                        j=PHASES.index(phase)
                        model.actor.pose_bias.bias[j*3]+=dx/115.
                        model.memory_weights['affine'][j,-1,0]+=dx/115.
                path=Path(scratch)/f'{i}.zip';model.save(path)
                rows=evaluate(pool,path,'combined',range(6472000,6472024))
                result=(sum(r['success'] for r in rows),sum(r['return'] for r in rows))
                candidates.append((result,dx,path))
                print('Development',dx,result,flush=True)
            _,dx,path=max(candidates,key=lambda v:v[0])
            output=OUT/'policy_z12.zip';shutil.copy2(path,output)
        result=evaluate(pool,output,'combined',range(1700000,1700320))+evaluate(pool,output,'nominal',range(10))
        with (OUT/'evaluation.csv').open('w',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(result[0]));writer.writeheader();writer.writerows(result)
        (OUT/'training.json').write_text(json.dumps(dict(demonstrations=len(samples),successful_demos=sum(bool(w) for _,w in samples),transitions=sum(len(t) for t,_ in samples),selected_dx_mm=dx,development=[(v,d) for v,d,_ in candidates]),indent=2))

