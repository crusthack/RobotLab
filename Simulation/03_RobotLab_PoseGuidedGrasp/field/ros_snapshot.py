"""Read-only ROS 2: save a fresh paired camera/joint sample for offline preflight."""
import argparse,json,time
from pathlib import Path
import cv2
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image,JointState
from cv_bridge import CvBridge
from field.field_limits_names import ordered_sample

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("out",type=Path)
    parser.add_argument("--image",default="/top_cam")
    parser.add_argument("--joints",default="/joint_states")
    args=parser.parse_args()
    if args.out.exists(): raise FileExistsError(args.out)
    rclpy.init()
    node=Node("v2_read_only_snapshot")
    bridge=CvBridge()
    pair={}
    def cache(key,msg):
        ns=msg.header.stamp.sec*10**9+msg.header.stamp.nanosec
        pair[key]=(ns,msg)
    node.create_subscription(Image,args.image,lambda msg:cache("image",msg),qos_profile_sensor_data)
    node.create_subscription(JointState,args.joints,lambda msg:cache("joints",msg),qos_profile_sensor_data)
    try:
        end=time.monotonic()+15
        while time.monotonic()<end:
            rclpy.spin_once(node,timeout_sec=.1)
            if len(pair)!=2:continue
            it,image=pair["image"];jt,joints=pair["joints"];now=node.get_clock().now().nanoseconds
            if not (0<=now-it<=250_000_000 and 0<=now-jt<=250_000_000 and abs(it-jt)<=100_000_000):continue
            q=ordered_sample(list(joints.name),list(joints.position))
            frame=bridge.imgmsg_to_cv2(image,desired_encoding="bgr8")
            args.out.mkdir(parents=True)
            if not cv2.imwrite(str(args.out/"frame.png"),frame):raise IOError("image write failed")
            (args.out/"joints.json").write_text(json.dumps(dict(q=q,camera_stamp_ns=it,joint_stamp_ns=jt,frame_id=image.header.frame_id)))
            print(args.out);return
        raise RuntimeError("No fresh synchronized sample; inspect topics, headers and clock synchronization")
    finally:
        node.destroy_node();rclpy.shutdown()
if __name__=="__main__":main()
