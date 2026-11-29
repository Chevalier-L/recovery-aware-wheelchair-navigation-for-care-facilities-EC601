from setuptools import setup

setup(
    name="ec601_ros_f1a", version="0.1.0", packages=["ec601_ros_f1a"],
    data_files=[("share/ament_index/resource_index/packages", ["resource/ec601_ros_f1a"]),
                ("share/ec601_ros_f1a", ["package.xml"])],
    install_requires=["setuptools"], zip_safe=True,
    maintainer="EC601", maintainer_email="maintainers@example.invalid",
    description="Synthetic ROS communication and mock navigation only", license="Apache-2.0",
    entry_points={"console_scripts": [
        "ec601-f1a-demo = ec601_ros_f1a.communication_demo:main",
        "ec601-f1a-client = ec601_ros_f1a.navigation_test_client:main",
    ]},
)
