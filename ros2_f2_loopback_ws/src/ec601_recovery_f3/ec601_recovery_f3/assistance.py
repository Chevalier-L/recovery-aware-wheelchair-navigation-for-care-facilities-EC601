"""Synthetic request receipt/completion endpoint. It never clears obstacles."""
import json
import os
import rclpy
from rclpy.node import Node
from rclpy.parameter import Parameter
from std_msgs.msg import String
from .recovery_state import AssistanceRegistry

class AssistanceEndpoint(Node):
 def __init__(self):
  super().__init__('ec601_f3_assistance',parameter_overrides=[Parameter('use_sim_time',value=True)])
  self.registry=AssistanceRegistry(os.environ.get('EC601_ASSISTANCE_LEDGER'))
  self.events=self.create_publisher(String,'/f3/assistance/event',20)
  self.status=self.create_publisher(String,'/f3/assistance/status',10)
  self.create_subscription(String,'/f3/assistance/request',self.request,10)
  self.create_subscription(String,'/f3/assistance/complete',self.complete,10)
  self.create_timer(.1,self.publish_status)
 def now(self):return self.get_clock().now().nanoseconds/1e9
 def request(self,msg):
  try:
   event=self.registry.receive(json.loads(msg.data),self.now());self.events.publish(String(data=json.dumps(event)))
  except (ValueError,TypeError,KeyError) as error:self.get_logger().warning('assistance request rejected: '+str(error))
 def complete(self,msg):
  try:
   event=self.registry.complete(json.loads(msg.data),self.now());self.events.publish(String(data=json.dumps(event)))
  except (ValueError,TypeError,KeyError) as error:self.get_logger().warning('assistance completion rejected: '+str(error))
 def publish_status(self):
  self.status.publish(String(data=json.dumps(dict(stamp=self.now(),logical_requests=self.registry.logical_requests,completions=self.registry.completions,records=self.registry.records))))

def main():
 rclpy.init();node=AssistanceEndpoint()
 try:rclpy.spin(node)
 except KeyboardInterrupt:pass
 finally:node.destroy_node();rclpy.try_shutdown()
if __name__=='__main__':main()
