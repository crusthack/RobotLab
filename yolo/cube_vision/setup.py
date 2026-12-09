from glob import glob
import os

from setuptools import find_packages, setup

package_name = "cube_vision"

setup(
    name=package_name,
    version="2.0.0",
    packages=find_packages(),
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + package_name]),
        ("share/" + package_name, ["package.xml"]),
        (os.path.join("share", package_name, "config"), glob("config/*.yaml")),
        (os.path.join("share", package_name, "launch"), glob("launch/*.launch.py")),
    ],
    install_requires=["setuptools", "numpy", "PyYAML"],
    zip_safe=True,
    maintainer="Embedded Design Lab TA",
    maintainer_email="ta@example.com",
    description="Cube base_link pose (/vision/cube/pose) on top of the week07_vision_control YOLO detector",
    license="Apache-2.0",
    entry_points={
        "console_scripts": [
            "cube_pose_detector = cube_vision.cube_pose_detector:main",
        ],
    },
)
