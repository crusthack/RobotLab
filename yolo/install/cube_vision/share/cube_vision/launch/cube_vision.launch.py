"""Launch the week7 top camera publisher and the cube pose detector (week7 YOLO + base_link pose)."""

from pathlib import Path
import sys
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    week7 = Path(get_package_share_directory("week07_vision_control"))
    share = Path(get_package_share_directory("cube_vision"))
    return LaunchDescription([
        # 클래스·카메라·추론 설정과 모델은 week07_vision_control 것을 쓴다.
        DeclareLaunchArgument("config_path", default_value=str(week7 / "config/vision.yaml")),
        DeclareLaunchArgument("model_path", default_value=str(week7 / "models/vision_pose_best.pt")),
        DeclareLaunchArgument("cube_config_path", default_value=str(share / "config/cube_pose.yaml")),
        DeclareLaunchArgument("calibration_path", default_value=str(share / "config/top_camera_calibration.yaml")),
        DeclareLaunchArgument("python_executable", default_value=sys.executable),
        Node(
            package="week07_vision_control",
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
            ],
            output="screen",
        ),
    ])
