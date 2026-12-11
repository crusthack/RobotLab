import csv, os, sys, multiprocessing as mp
from pathlib import Path
from types import SimpleNamespace
import torch
root=Path.cwd()
label=sys.argv[1]
role={'SubCommon': 'Sub', 'SubFloor': 'Sub', 'SubHeight': 'Sub', 'Teacher': 'Main'}.get(label, label)
folder=next((root/'Simulation').glob(('01' if role=='Main' else '02')+'_*'))
sys.path.insert(0,str(folder))
from pick_place.benchmark import CombinedDetector, CombinedPhysics, Sensor
from pick_place.evaluate import run_episode, load_policy
from pick_place.env import PickPlaceEnv
out=root/'Doc'/sys.argv[2]
if label=='Teacher':
 policy=root/'Doc'/folder.name/'policies'/'teacher_s13_v3_policy_final.zip'
else:
 policy=root/'Model'/folder.name/'policies'/(os.environ.get('MAIN_POLICY','asym_s13_v4l_policy_best.zip') if role=='Main' else 'policy_best.zip')
torch.set_num_threads(1)
def block(arg):
 mode,start,n=arg
 if label in ('SubCommon','SubFloor','SubHeight'):
  import tempfile, yaml
  cfg=yaml.safe_load((folder/'config.yaml').read_text())
  main=next((root/'Simulation').glob('01_*'))
  if label in ('SubCommon','SubFloor'):
   cfg['task']['model_file']=str(main/'models'/'pick_scene.xml')
  if label in ('SubCommon','SubHeight'):
   cfg['task']['workspace']['eef_z']=yaml.safe_load((main/'config.yaml').read_text())['task']['workspace']['eef_z']
  with tempfile.NamedTemporaryFile(mode='w',suffix='.yaml') as tmp:
   yaml.safe_dump(cfg,tmp); tmp.flush(); env=PickPlaceEnv(config_path=tmp.name)
 else:
  env=PickPlaceEnv()
 if mode=='combined':
  detector=CombinedDetector(env.scene,env.perception_config)
  env.detector=detector
  physics=CombinedPhysics(env.scene.model,env.scene.data,env.scene.cube_body)
 actor,_,reset=load_policy(SimpleNamespace(scripted=False,policy=policy),env)
 rows=[]
 for seed in range(start,start+n):
  extra={}
  if mode=='combined':
   mass,friction=physics.apply(seed)
   detector.sensor=Sensor(seed)
   extra=dict(mass_factor=mass,friction_factor=friction)
  rows.append(dict(model=label,test=mode,**extra,**run_episode(env,actor,seed,on_reset=reset)))
 env.close()
 return rows
if __name__=='__main__':
 jobs=[('nominal',0,10)]+[('combined',1700000+i,10) for i in range(0,320,10)]
 with mp.get_context('fork').Pool(6) as pool, (out/(label+'.csv')).open('x',newline='') as stream:
  writer=None
  for rows in pool.imap_unordered(block,jobs):
   if writer is None:
    fields=list(rows[0])
    for k in ('mass_factor','friction_factor'):
     if k not in fields: fields.append(k)
    writer=csv.DictWriter(stream,fieldnames=fields); writer.writeheader()
   writer.writerows(rows); stream.flush()
   print(label, rows[0]['test'],rows[0]['seed'],sum(r['success'] for r in rows),flush=True)

