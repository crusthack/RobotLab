"""Launch the yolo_vision top camera publisher and the cube pose detector (yolo_vision YOLO + base_link pose)."""

from pathlib import Path
import sys
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    vision_share = Path(get_package_share_directory("yolo_vision"))
    share = Path(get_package_share_directory("cube_vision"))
    return LaunchDescription([
        # 클래스·카메라·추론 설정과 모델은 yolo_vision 것을 쓴다.
        DeclareLaunchArgument("config_path", default_value=str(vision_share / "config/vision.yaml")),
        DeclareLaunchArgument("model_path", default_value=str(vision_share / "models/vision_pose_best.pt")),
        DeclareLaunchArgument("cube_config_path", default_value=str(share / "config/cube_pose.yaml")),
        DeclareLaunchArgument("calibration_path", default_value=str(share / "config/top_camera_calibration.yaml")),
        DeclareLaunchArgument("python_executable", default_value=sys.executable),
        # true: 팔에 가려 색상 분할이 실패해도 YOLO Box 중심 + 직전 yaw로 pose를 낸다 (01v2 실물용, 기본 꺼짐)
        DeclareLaunchArgument("occlusion_fallback", default_value="false"),
        Node(
            package="yolo_vision",
            executable="top_camera_publisher",
            name="top_camera_publisher",
            output="screen",
            parameters=[{"config_path": LaunchConfiguration("config_path")}],
        ),
        ExecuteProcess(
            cmd=[
                LaunchConfiguration("python_executable"),
                "-m",
                "cube_vision.cube_pose_detector",
                "--ros-args",
                "-r", "__node:=cube_pose_detector",
                "-p", ["config_path:=", LaunchConfiguration("config_path")],
                "-p", ["model_path:=", LaunchConfiguration("model_path")],
                "-p", ["cube_config_path:=", LaunchConfiguration("cube_config_path")],
                "-p", ["calibration_path:=", LaunchConfiguration("calibration_path")],
                "-p", ["occlusion_fallback:=", LaunchConfiguration("occlusion_fallback")],
            ],
            output="screen",
        ),
    ])
