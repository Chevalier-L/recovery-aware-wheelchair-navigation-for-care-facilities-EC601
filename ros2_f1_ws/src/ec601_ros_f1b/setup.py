from setuptools import setup
setup(name="ec601_ros_f1b",version="0.1.0",packages=["ec601_ros_f1b"],
      data_files=[("share/ament_index/resource_index/packages",["resource/ec601_ros_f1b"]),
                  ("share/ec601_ros_f1b",["package.xml"])],
      install_requires=["setuptools"],zip_safe=True,maintainer="EC601",maintainer_email="maintainers@example.invalid",
      description="Synthetic existing-policy ROS integration",license="Apache-2.0",
      entry_points={"console_scripts":["ec601-f1b-demo = ec601_ros_f1b.scenarios:main"]})
