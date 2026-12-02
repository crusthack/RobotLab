"""Launch the top camera publisher and the cube detector with a selected Python runtime."""

from pathlib import Path
import sys
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    share = Path(get_package_share_directory("cube_vision"))
    return LaunchDescription([
        DeclareLaunchArgument("config_path", default_value=str(share / "config/vision.yaml")),
        DeclareLaunchArgument("model_path", default_value=str(share / "models/cube_pose_best.pt")),
        DeclareLaunchArgument("calibration_path", default_value=str(share / "config/top_camera_calibration.yaml")),
        DeclareLaunchArgument("python_executable", default_value=sys.executable),
        Node(
            package="cube_vision",
            executable="top_camera_publisher",
            name="top_camera_publisher",
            output="screen",
            parameters=[{"config_path": LaunchConfiguration("config_path")}],
        ),
        ExecuteProcess(
            cmd=[
                LaunchConfiguration("python_executable"),
                "-m",
                "cube_vision.yolo_object_detector",
                "--ros-args",
                "-p", ["config_path:=", LaunchConfiguration("config_path")],
                "-p", ["model_path:=", LaunchConfiguration("model_path")],
                "-p", ["calibration_path:=", LaunchConfiguration("calibration_path")],
            ],
            output="screen",
        ),
    ])
