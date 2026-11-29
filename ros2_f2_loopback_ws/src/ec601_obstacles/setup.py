from setuptools import setup
setup(name='ec601_obstacles',version='0.1.0',packages=['ec601_obstacles'],
 data_files=[('share/ament_index/resource_index/packages',['resource/ec601_obstacles']),('share/ec601_obstacles',['package.xml']),('share/ec601_obstacles/launch',['launch/obstacles.launch.py']),('share/ec601_obstacles/config',['config/protection.yaml','config/obstacles.rviz'])],
 install_requires=['setuptools'],zip_safe=True,maintainer='EC601',maintainer_email='maintainers@example.invalid',license='Apache-2.0',description='Synthetic obstacle and protective stopping experiment',
 entry_points={'console_scripts':['ec601-scenario=ec601_obstacles.nodes:scenario_main','ec601-compositor=ec601_obstacles.nodes:compositor_main','ec601-observation=ec601_obstacles.nodes:observation_main','ec601-gate=ec601_obstacles.nodes:gate_main','ec601-obstacle=ec601_obstacles.nodes:control_main','ec601-tf-fixture=ec601_obstacles.nodes:tf_fixture_main','ec601-obstacle-check=ec601_obstacles.runner:main']})
