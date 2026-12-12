from glob import glob
import os
from setuptools import find_packages, setup

package_name = "so101_driver"

setup(
    name=package_name,
    version="0.1.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + package_name]),
        ("share/" + package_name, ["package.xml"]),
        (os.path.join("share", package_name, "config"), glob("config/*.yaml")),
    ],
    install_requires=["setuptools", "PyYAML"],
    zip_safe=True,
    maintainer="Team 13",
    maintainer_email="team13@example.com",
    description="SO-101 Feetech servo driver (class week 6 arm_driver, driver parts only)",
    license="License not specified in supplied teaching materials",
    entry_points={
        "console_scripts": [
            "arm_driver = so101_driver.arm_driver:main",
        ],
    },
)
