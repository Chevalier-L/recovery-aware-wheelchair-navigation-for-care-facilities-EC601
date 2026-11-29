"""Publish current synthetic observations, without future clearance information."""
import json
from geometry_msgs.msg import PoseStamped
from rclpy.node import Node
from std_msgs.msg import String


class MockSensor(Node):
    def __init__(self, namespace):
        super().__init__("mock_sensor", namespace=namespace)
        self.status = self.create_publisher(String, "status", 10)
        self.pose = self.create_publisher(PoseStamped, "pose", 10)
        self.sequence = 0
        self.timer = self.create_timer(0.05, self.publish_observation)

    def publish_observation(self):
        self.sequence += 1
        stamp = self.get_clock().now().to_msg()
        status = {"synthetic": True, "blockage": "BLOCKED", "sequence": self.sequence,
                  "stamp": {"sec": stamp.sec, "nanosec": stamp.nanosec}}
        pose = PoseStamped()
        pose.header.frame_id, pose.header.stamp = "synthetic_map", stamp
        pose.pose.position.x, pose.pose.position.y = 1.25, 2.5
        pose.pose.orientation.w = 1.0
        self.status.publish(String(data=json.dumps(status)))
        self.pose.publish(pose)
