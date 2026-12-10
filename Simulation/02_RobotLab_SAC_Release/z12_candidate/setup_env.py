import sys,tempfile
from pathlib import Path
import yaml
ROOT=Path(__file__).resolve().parents[3]
SUB=ROOT/'Simulation/02_RobotLab_SAC_Release'
MAIN=ROOT/'Simulation/01_RobotLab_SAC_Curriculum'
SOURCE=ROOT/'Model/02_RobotLab_SAC_Release/policies/policy_best.zip'
sys.path.insert(0,str(SUB))
from pick_place.env import PickPlaceEnv
def environment():
    cfg=yaml.safe_load((SUB/'config.yaml').read_text())
    cfg['task']['workspace']['eef_z']=[.012,.080]
    cfg['task']['model_file']=str(MAIN/'models/pick_scene.xml')
    with tempfile.NamedTemporaryFile(mode='w',suffix='.yaml') as stream:
        yaml.safe_dump(cfg,stream)
        stream.flush()
        return PickPlaceEnv(config_path=stream.name)
