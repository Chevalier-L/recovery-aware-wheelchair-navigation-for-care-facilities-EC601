"""Direct installed executables; no nav2_bringup/nav2_common or robot assets."""
from pathlib import Path
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    root=Path(__file__).resolve().parents[1]
    params=str(root/"config"/"nav2.yaml")
    return LaunchDescription([
        DeclareLaunchArgument("map_enabled",default_value="true"),
        Node(package="nav2_map_server",executable="map_server",name="map_server",
             condition=IfCondition(LaunchConfiguration("map_enabled")),
             parameters=[params,{"yaml_filename":str(root/"maps"/"room.yaml")}],output="screen"),
        Node(package="nav2_loopback_sim",executable="loopback_simulator",
             name="loopback_simulator",parameters=[params],output="screen"),
        Node(package="nav2_controller",executable="controller_server",
             name="controller_server",parameters=[params],output="screen"),
        Node(package="tf2_ros",executable="static_transform_publisher",name="base_scan_tf",
             arguments=["--x","0","--y","0","--z","0.25",
                        "--yaw","0","--pitch","0","--roll","0",
                        "--frame-id","base_link","--child-frame-id","base_scan"],output="screen"),
    ])
