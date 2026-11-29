"""A synthetic receipt acknowledgment; never a clearance observation."""
import json
from rclpy.node import Node
from std_srvs.srv import Trigger


class MockAssistance(Node):
    def __init__(self, namespace):
        super().__init__("mock_assistance", namespace=namespace)
        self.service = self.create_service(Trigger, "request_assistance", self.acknowledge)

    def acknowledge(self, request, response):
        ack = {"synthetic": True, "acknowledged": True, "obstacle_cleared": False}
        print(json.dumps({"kind": "assistance_received", **ack}), flush=True)
        response.success, response.message = True, json.dumps(ack)
        return response
