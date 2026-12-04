"""Render one paired diagnostic replay selected from previously known failures."""
import argparse
from grasp.record_preview import PreviewWriter, add_preview_options
import os
os.environ.setdefault("MUJOCO_GL","egl")
from functools import partial
import json
import cv2
import mujoco as mj
import numpy as np
from evaluate import label
from grasp.pick import ROOT
from experiments.refine_grasp import FAILURES
from grasp import robust_env

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_preview_options(parser)
    args = parser.parse_args()
    robust_env.setup()
    policies={name:json.loads((ROOT/"config"/file).read_text()) for name,file in
              [("V3","baseline_v3.json"),("V3.1","policy.json")]}
    def trial(seed,name):
        return robust_env.trial(("combined",seed,name,0,policies[name]))
    seed=next(s for s in FAILURES if not trial(s,"V3")["success"] and trial(s,"V3.1")["success"])
    task=robust_env.task
    path=ROOT/"experiment"/"recovery_example.mp4"
    writer=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*"mp4v"),10,(512,384))
    if not writer.isOpened():raise RuntimeError("encoder unavailable")
    writer = PreviewWriter(writer, args.preview)
    original=task.rollout
    results={}
    try:
        with mj.Renderer(task.m,336,512) as renderer:
            cam=mj.MjvCamera()
            cam.lookat[:]=[.33,0,.032]
            cam.distance=.35
            cam.azimuth=116
            cam.elevation=-23
            for name in policies:
                def frame(env):
                    renderer.update_scene(env.d,camera=cam)
                    canvas=np.zeros((384,512,3),np.uint8)
                    canvas[48:]=renderer.render()[:,:,::-1]
                    label(canvas,f"{name}   Combined condition   Seed {seed}",(12,20))
                    label(canvas,f"{env.phase}   {env.ticks*.002:.2f} s",(12,42))
                    writer.write(canvas)
                task.rollout=partial(original,frame=frame)
                results[name]=trial(seed,name)
                card=np.zeros((384,512,3),np.uint8)
                label(card,f"{name}: "+("PASS" if results[name]["success"] else "FAIL"),(35,180),1.)
                for _ in range(15):writer.write(card)
    finally:
        task.rollout=original
        writer.release()
    (path.with_suffix(".json")).write_text(json.dumps(results,indent=2))
    print(seed,flush=True)
if __name__=="__main__":main()
