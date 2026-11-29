from setuptools import setup
setup(name="ec601_loopback",version="0.1.0",packages=["ec601_loopback"],
 data_files=[("share/ament_index/resource_index/packages",["resource/ec601_loopback"]),
 ("share/ec601_loopback",["package.xml"]),
 ("share/ec601_loopback/launch",["launch/minimal.launch.py"]),
 ("share/ec601_loopback/config",["config/nav2.yaml"]),
 ("share/ec601_loopback/maps",["maps/room.yaml","maps/room.pgm"])],
 install_requires=["setuptools"],zip_safe=True,
 maintainer="EC601",maintainer_email="maintainers@example.invalid",license="Apache-2.0",
 description="Minimal software navigation verification",
 entry_points={"console_scripts":["ec601-loopback-check=ec601_loopback.runner:main"]})
