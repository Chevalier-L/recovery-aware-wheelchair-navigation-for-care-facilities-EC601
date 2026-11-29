"""F2-L3 overlay: protected endpoint is the sole Loopback velocity input."""
from pathlib import Path
from launch import LaunchDescription
from launch_ros.actions import Node
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration

def generate_launch_description():
 root=Path(__file__).resolve().parents[1];old=root.parent/'ec601_loopback';params=str(root/'config/protection.yaml')
 nodes=[Node(package='nav2_map_server',executable='map_server',name='map_server',parameters=[params,{'yaml_filename':str(old/'maps/room.yaml')}]),
 Node(package='nav2_loopback_sim',executable='loopback_simulator',name='loopback_simulator',parameters=[params],remappings=[('/scan','/scan_raw'),('/cmd_vel','/cmd_vel_protected'),('/tf',LaunchConfiguration('loopback_tf_topic'))]),
 Node(package='nav2_controller',executable='controller_server',name='controller_server',parameters=[params],remappings=[('/cmd_vel','/cmd_vel_raw')]),
 Node(package='nav2_collision_monitor',executable='collision_monitor',name='collision_monitor',parameters=[params]),
 Node(package='tf2_ros',executable='static_transform_publisher',name='base_scan_tf',arguments=['--x','0','--y','0','--z','0.25','--yaw','0','--pitch','0','--roll','0','--frame-id','base_link','--child-frame-id','base_scan'])]
 for role in ['scenario','compositor','observation','gate']:
  nodes.append(Node(package='ec601_obstacles',executable='ec601-'+role,output='screen'))
 nodes.append(Node(package='ec601_obstacles',executable='ec601-tf-fixture',condition=IfCondition(LaunchConfiguration('tf_relay'))))
 nodes.append(Node(package='rviz2',executable='rviz2',name='rviz2',additional_env={'QT_QPA_PLATFORM':'xcb'},condition=IfCondition(LaunchConfiguration('rviz')),arguments=['-d',str(root/'config/obstacles.rviz')],parameters=[{'use_sim_time':True}]))
 return LaunchDescription([DeclareLaunchArgument('rviz',default_value='false'),DeclareLaunchArgument('loopback_tf_topic',default_value='/tf'),DeclareLaunchArgument('tf_relay',default_value='false'),*nodes])
