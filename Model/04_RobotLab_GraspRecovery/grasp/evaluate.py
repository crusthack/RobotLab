"""Run the locked policy on seeds 0..9, render the entire final test at 10 Hz."""
from pathlib import Path
from tempfile import mkdtemp
import argparse
from grasp.record_preview import PreviewWriter, add_preview_options
import os
if os.name != "nt":
    os.environ.setdefault("MUJOCO_GL","egl")
import json
import cv2
import numpy as np
import mujoco as mj
from grasp.pick import Task, ROOT

def label(img,text,xy,scale=.55):
    cv2.putText(img,text,xy,cv2.FONT_HERSHEY_SIMPLEX,scale,(10,10,10),4,cv2.LINE_AA)
    cv2.putText(img,text,xy,cv2.FONT_HERSHEY_SIMPLEX,scale,(245,245,245),1,cv2.LINE_AA)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_preview_options(parser)
    args = parser.parse_args()
    policy=json.loads((ROOT/"policies/policy.json").read_text())
    action=policy
    task=Task()
    base=json.loads((ROOT/"policies/baseline_v3.json").read_text())
    basic=[task.rollout(s,base,True) for s in range(10)]
    outputs = ROOT / "outputs"
    outputs.mkdir(exist_ok=True)
    output = Path(mkdtemp(prefix="video_", dir=outputs))
    writer=cv2.VideoWriter(str(output/'simulation.mp4'),cv2.VideoWriter_fourcc(*'mp4v'),10,(800,328))
    if not writer.isOpened(): raise RuntimeError('MP4 encoder unavailable')
    writer = PreviewWriter(writer, args.preview)
    renderer=mj.Renderer(task.m,280,400)
    side=mj.MjvCamera()
    side.lookat[:]=[.33,0,.032]
    side.distance=.35
    side.azimuth=116
    side.elevation=-19
    top=mj.MjvCamera()
    top.lookat[:]=[.32,0,.025]
    top.distance=.40
    top.azimuth=0
    top.elevation=-89.9
    final=[]
    try:
        for seed in range(10):
            def frame(env):
                canvas=np.zeros((328,800,3),np.uint8)
                for i,camera in enumerate((top,side)):
                    renderer.update_scene(env.d,camera=camera)
                    canvas[48:,400*i:400*(i+1)]=renderer.render()[:,:,::-1]
                label(canvas,f"Trial {seed+1:02d}/10   Seed {seed}   Physics {env.ticks*.002:05.2f} s   {env.phase}",(12,20))
                label(canvas,f"Lift {int(env.lifted)}   Carried {int(env.transported)}   Released in goal {env.hold*.002:.2f} s",(12,42))
                status = "OUT" if env.goal_overrun_mm else "IN"
                note = f"Goal: {status} {env.goal_overrun_mm:.2f} mm"
                if env.first_goal_exit_s is not None:
                    note += f" | first exit {env.first_goal_exit_s:.2f} s"
                label(canvas,note,(410,42),.48)
                writer.write(canvas)
            final.append(task.rollout(seed,action,True,frame=frame))
            if task.ticks%50:
                frame(task)  # Preserve the exact terminal state between 10 Hz samples.
            print(f'Seed {seed}: {final[-1]}',flush=True)
        slate=np.zeros((328,800,3),np.uint8)
        label(slate,'RobotLab Grasp Recovery | 10 trials',(26,38),.9)
        for j,r in enumerate(final):
            label(slate,f"Seed {j}: {'PASS' if r['success'] else 'FAIL'}  {r['seconds']:.2f}s goal {r['final_goal_status']} {r['final_goal_overrun_mm']:.1f}mm",(28+380*(j//5),80+37*(j%5)),.52)
        wins=sum(r['success'] for r in final)
        label(slate,f"Success {wins}/10  ({wins*10}%)",(26,294),.9)
        for _ in range(40): writer.write(slate)
    finally:
        renderer.close()
        writer.release()
    (output/'evaluation.json').write_text(json.dumps(dict(baseline=basic,final=final),indent=2))
    print(f"Video: {output / 'simulation.mp4'}", flush=True)

if __name__=='__main__': main()

