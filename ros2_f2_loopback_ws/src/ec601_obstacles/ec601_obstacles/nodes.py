"""Small separate ROS processes; scenario truth is not an observation input."""
from os import environ
from copy import deepcopy
import json
import math
from time import monotonic
import rclpy
from rclpy.node import Node
from rclpy.clock import Clock, ClockType
from rclpy.time import Time
from rclpy.duration import Duration
from rclpy.parameter import Parameter
from rclpy.qos import qos_profile_sensor_data, QoSProfile, DurabilityPolicy
from geometry_msgs.msg import PointStamped, TwistStamped
from sensor_msgs.msg import LaserScan
from std_msgs.msg import String
from std_srvs.srv import Trigger, SetBool
from nav2_msgs.msg import CollisionMonitorState
from tf2_ros import Buffer, TransformListener, TransformException
from .geometry import validate_rectangle, validate_scan, compose_ranges, classify_region

REGION=(-.85,-.35,-2.5,-1.5)
SCENARIO='f2l3-corridor'
LATCHED=QoSProfile(depth=1,durability=DurabilityPolicy.TRANSIENT_LOCAL)

def secs(stamp):return stamp.sec+stamp.nanosec/1e9

def encode(pub,value):pub.publish(String(data=json.dumps(value,allow_nan=False,separators=(',',':'))))

def planar(tf):
 q=tf.transform.rotation
 if not all(math.isfinite(v) for v in (tf.transform.translation.x,tf.transform.translation.y,q.x,q.y,q.z,q.w)):raise ValueError('invalid TF')
 # This fixture only supports planar transforms.
 if abs(q.x)>1e-5 or abs(q.y)>1e-5 or abs(q.x*q.x+q.y*q.y+q.z*q.z+q.w*q.w-1)>.01:raise ValueError('non-planar/invalid TF rotation')
 return tf.transform.translation.x,tf.transform.translation.y,math.atan2(2*q.w*q.z,1-2*q.z*q.z)

class Base(Node):
 def __init__(self,name):
  super().__init__(name,parameter_overrides=[Parameter('use_sim_time',value=True)])
  self.buffer=Buffer(cache_time=Duration(seconds=3));self.listener=TransformListener(self.buffer,self)
  self.steady=Clock(clock_type=ClockType.STEADY_TIME)
 def now(self):return self.get_clock().now().nanoseconds/1e9
 def timer(self,period,callback):return self.create_timer(period,callback,clock=self.steady)
 def pose(self,frame,stamp):return planar(self.buffer.lookup_transform('map',frame,Time.from_msg(stamp)))
 def fresh(self,stamp,limit=.35):
  age=self.now()-secs(stamp)
  if not (-.03<=age<=limit) or secs(stamp)<=0:raise ValueError('stale/future/zero timestamp')

class Scenario(Base):
 def __init__(self):
  super().__init__('obstacle_scenario');self.revision=0;self.active=False;self.x=-.6;self.y=-2.;self.length=.4;self.width=1.2;self.changed=0.
  self.pub=self.create_publisher(String,'/scenario/state',LATCHED);self.ack=self.create_publisher(String,'/scenario/ack',10)
  self.create_subscription(String,'/scenario/command',self.command,10)
  self.create_subscription(PointStamped,'/clicked_point',self.click,10)
  self.create_service(Trigger,'/scenario/query',self.query);self.timer(.1,self.publish)
 def state(self):return dict(scenario_id=SCENARIO,obstacle_id='rectangle-1',revision=self.revision,frame='map',x=self.x,y=self.y,length=self.length,width=self.width,active=self.active,changed_at=self.changed,stamp=self.now())
 def publish(self):encode(self.pub,self.state())
 def query(self,req,res):res.success=True;res.message=json.dumps(self.state());return res
 def apply(self,data):
  op=data.get('op')
  if op not in ('activate','move','remove','query'):raise ValueError('unknown operation')
  if op in ('activate','move'):
   if data.get('frame','map')!='map':raise ValueError('CLI geometry requires map frame')
   x,y=data.get('x',self.x),data.get('y',self.y);length,width=data.get('length',self.length),data.get('width',self.width)
   validate_rectangle(x,y,length,width);self.x,self.y,self.length,self.width=x,y,length,width
  if op!='query':self.active=op!='remove';self.revision+=1;self.changed=self.now()
  self.publish()
 def command(self,msg):
  request_id=None
  try:
   data=json.loads(msg.data);request_id=data.get('request_id');self.apply(data)
   encode(self.ack,dict(request_id=request_id,ok=True,state=self.state()))
  except (ValueError,TypeError,AttributeError) as e:encode(self.ack,dict(request_id=request_id,ok=False,reason=str(e)))
 def click(self,msg):
  try:
   self.fresh(msg.header.stamp)
   if not msg.header.frame_id:raise ValueError('missing click frame')
   xyz=(msg.point.x,msg.point.y,msg.point.z)
   if not all(math.isfinite(v) for v in xyz) or abs(msg.point.z)>.5:raise ValueError('invalid point coordinates')
   x,y=xyz[:2]
   if msg.header.frame_id!='map':
    px,py,a=self.pose(msg.header.frame_id,msg.header.stamp);x,y=px+math.cos(a)*x-math.sin(a)*y,py+math.sin(a)*x+math.cos(a)*y
   self.apply(dict(op='activate',x=x,y=y));encode(self.ack,dict(request_id='click',ok=True,state=self.state()))
  except (ValueError,TransformException) as e:encode(self.ack,dict(request_id='click',ok=False,reason=str(e)))

class Sensor(Base):
 def __init__(self,name,topic):
  super().__init__(name);self.pending=None;self.last_good=0.;self.last_good_stamp=0.;self.last_received=0.;self.last_stamp=None;self.reason='no_scan';self.clock_last=None;self.clock_wall=monotonic();self.quarantine_until=0.
  self.create_subscription(LaserScan,topic,self.receive,qos_profile_sensor_data);self.timer(.02,self.tick)
 def receive(self,msg):
  stamp=secs(msg.header.stamp)
  if stamp==self.last_stamp:return
  if self.last_stamp is not None and stamp<self.last_stamp:self.invalid('scan_time_jump');self.last_good=0.;self.quarantine_until=monotonic()+.5
  self.last_stamp=stamp;self.pending=msg;self.last_received=monotonic()
 def invalid(self,reason):self.reason=reason
 def process(self,msg,pose):raise NotImplementedError
 def tick(self):
  now=self.now();wall=monotonic()
  if self.clock_last is None or now!=self.clock_last:
   if self.clock_last is not None and (now<self.clock_last or now-self.clock_last>.5):self.last_good=0.;self.invalid('clock_jump');self.quarantine_until=wall+.5
   self.clock_last=now;self.clock_wall=wall
  if wall-self.clock_wall>.4:self.invalid('clock_stalled');return
  if wall<self.quarantine_until:self.pending=None;self.invalid('time_jump_quarantine');return
  if self.pending is not None:
   msg=self.pending
   try:
    self.fresh(msg.header.stamp)
    if not msg.header.frame_id:raise ValueError('missing_scan_frame')
    validate_scan(msg.ranges,msg.angle_min,msg.angle_max,msg.angle_increment,msg.range_min,msg.range_max)
    pose=self.pose(msg.header.frame_id,msg.header.stamp)
    self.process(msg,pose);self.pending=None
   except TransformException:
    if now-self.last_good_stamp>.2:self.invalid('missing_stamped_TF')
   except ValueError as e:self.pending=None;self.invalid(str(e))
  if wall-self.last_good>.4 or now-self.last_good_stamp>.35:self.invalid(self.reason if 'TF' in self.reason else 'scan_unavailable_or_stale')

class Compositor(Sensor):
 def __init__(self):
  self.state=None;self.state_wall=0.;self.valid=False;self.last_output=0.;self.box=None
  super().__init__('obstacle_compositor','/scan_raw')
  self.out=self.create_publisher(LaserScan,'/scan',qos_profile_sensor_data)
  self.health=self.create_publisher(String,'/scan/health',10)
  self.create_subscription(String,'/scenario/state',self.scenario,LATCHED);self.timer(.05,self.health_tick)
 def scenario(self,msg):
  try:
   data=json.loads(msg.data)
   if data['frame']!='map' or data['obstacle_id']!='rectangle-1' or not isinstance(data['active'],bool) or not isinstance(data['revision'],int) or data['revision']<0:raise ValueError('invalid scenario schema')
   box=validate_rectangle(data['x'],data['y'],data['length'],data['width'])
   if self.state and data['revision']<self.state['revision']:raise ValueError('scenario revision went backwards')
   self.state=data;self.box=box;self.state_wall=monotonic()
  except (KeyError,TypeError,ValueError) as e:self.state=None;self.invalid('invalid_scenario:'+str(e))
 def invalid(self,reason):super().invalid(reason);self.valid=False
 def process(self,msg,pose):
  if self.state is None or monotonic()-self.state_wall>.4 or not (-.03<=self.now()-self.state['stamp']<=.35):raise ValueError('scenario_unavailable_or_stale')
  if self.state['active'] and self.box[0]<=pose[0]<=self.box[1] and self.box[2]<=pose[1]<=self.box[3]:raise ValueError('sensor_inside_obstacle')
  out=deepcopy(msg);out.ranges=compose_ranges(msg.ranges,msg.angle_min,msg.angle_increment,pose,self.box if self.state['active'] else None,msg.range_min,msg.range_max)
  self.out.publish(out);self.last_good=monotonic();self.last_good_stamp=secs(msg.header.stamp);self.last_output=self.last_good_stamp;self.reason='valid';self.valid=True
 def health_tick(self):
  if self.state is None or monotonic()-self.state_wall>.4:self.invalid('scenario_unavailable_or_stale')
  encode(self.health,dict(stamp=self.now(),scan_stamp=self.last_output,valid=self.valid,reason=self.reason,source='scan_compositor'))

class Observation(Sensor):
 def __init__(self):
  self.health=None;self.health_wall=0.;self.status='UNKNOWN';self.candidate=None;self.consistent=0;self.evidence={};self.valid=False
  super().__init__('obstacle_observation','/scan')
  self.out=self.create_publisher(String,'/observation',10)
  self.create_subscription(String,'/scan/health',self.on_health,10);self.timer(.05,self.publish)
 def on_health(self,msg):
  try:self.health=json.loads(msg.data);self.health_wall=monotonic()
  except ValueError:self.health=None
  if self.health is None or not self.health.get('valid'):self.invalid('compositor_unavailable:'+str((self.health or {}).get('reason')))
 def invalid(self,reason):
  super().invalid(reason);self.status='UNKNOWN';self.valid=False;self.consistent=0;self.candidate=None
 def process(self,msg,pose):
  if not self.health or not self.health['valid'] or monotonic()-self.health_wall>.3:raise ValueError('compositor_health_unavailable')
  angles=[msg.angle_min+i*msg.angle_increment for i in range(len(msg.ranges))]
  status,evidence=classify_region(msg.ranges,angles,pose,REGION)
  self.last_good=monotonic();self.last_good_stamp=secs(msg.header.stamp);self.evidence=evidence
  if status==self.candidate:self.consistent+=1
  else:self.candidate=status;self.consistent=1
  self.status=status if self.consistent>=2 else 'UNKNOWN';self.valid=self.status!='UNKNOWN'
  self.reason='two_fresh_consistent_scans' if self.valid else 'insufficient_coverage_or_consistency'
 def publish(self):
  if monotonic()-self.health_wall>.3:self.invalid('compositor_health_stale')
  encode(self.out,dict(observed_at=self.last_good_stamp,published_at=self.now(),episode_id=SCENARIO,region_id='straight-corridor-critical',region=list(REGION),source='modified_laserscan_tf',status=self.status,valid=self.valid,fresh=self.now()-self.last_good_stamp<=.35 and monotonic()-self.last_good<=.4,tf_valid=self.valid or self.reason=='insufficient_coverage_or_consistency',reason=self.reason,evidence=self.evidence))

class Gate(Base):
 def __init__(self):
  super().__init__('protection_gate');self.hold=True;self.reason='manual_hold';self.raw=None;self.raw_wall=0.;self.scan=None;self.scan_wall=0.;self.health=None;self.health_wall=0.;self.monitor_action=0
  self.pub=self.create_publisher(TwistStamped,'/cmd_vel_validated',10);self.status=self.create_publisher(String,'/protection/status',10)
  self.create_subscription(TwistStamped,'/cmd_vel_raw',self.command,10)
  self.create_subscription(LaserScan,'/scan',self.on_scan,qos_profile_sensor_data)
  self.create_subscription(String,'/scan/health',self.on_health,10)
  self.create_subscription(CollisionMonitorState,'/collision_monitor_state',self.monitor_state,10)
  self.create_service(SetBool,'/protection/hold',self.set_hold);self.timer(.05,self.tick)
 def command(self,msg):self.raw=msg;self.raw_wall=monotonic()
 def on_scan(self,msg):self.scan=msg;self.scan_wall=monotonic()
 def on_health(self,msg):
  try:self.health=json.loads(msg.data);self.health_wall=monotonic()
  except ValueError:self.health=None
 def monitor_state(self,msg):
  self.monitor_action=msg.action_type
  if msg.action_type==CollisionMonitorState.STOP:self.hold=True;self.reason='collision_monitor_stop'
 def sensors(self):
  if not self.health or not self.health.get('valid') or monotonic()-self.health_wall>.3:raise ValueError('invalid_compositor_health')
  if self.scan is None or monotonic()-self.scan_wall>.35:raise ValueError('scan_watchdog')
  self.fresh(self.scan.header.stamp);scan_pose=self.pose(self.scan.header.frame_id,self.scan.header.stamp)
  angles=[self.scan.angle_min+i*self.scan.angle_increment for i in range(len(self.scan.ranges))]
  region_status,_=classify_region(self.scan.ranges,angles,scan_pose,REGION)
  if region_status=='UNKNOWN':raise ValueError('critical_region_unobservable')
  tf=self.buffer.lookup_transform('map','base_link',Time())
  self.fresh(tf.header.stamp);planar(tf)
 def set_hold(self,req,res):
  if req.data:self.hold=True;self.reason='manual_hold';res.success=True
  else:
   try:
    self.sensors()
    if self.monitor_action==CollisionMonitorState.STOP:raise ValueError('collision monitor still STOP')
    self.hold=False;self.raw=None;self.raw_wall=0.;self.reason='released';res.success=True
   except (ValueError,TransformException) as e:res.success=False;res.message=str(e)
  return res
 def tick(self):
  sensor_ok=True;cmd_ok=False;fault=None
  try:self.sensors()
  except (ValueError,TransformException) as e:sensor_ok=False;fault='sensor_or_tf:'+str(e)
  if self.raw is not None:
   try:
    self.fresh(self.raw.header.stamp,.25)
    if monotonic()-self.raw_wall>.25:raise ValueError('command_wall_timeout')
    if self.raw.header.frame_id!='base_link':raise ValueError('invalid_command_frame')
    t=self.raw.twist
    vals=(t.linear.x,t.linear.y,t.linear.z,t.angular.x,t.angular.y,t.angular.z)
    if not all(math.isfinite(v) for v in vals) or max(abs(v) for v in vals[1:5])>1e-6 or abs(t.linear.x)>.27 or abs(t.angular.z)>.55:raise ValueError('invalid_command_velocity')
    cmd_ok=True
   except ValueError as e:fault=fault or 'command:'+str(e)
  if fault and not self.hold:self.hold=True;self.reason=fault
  out=TwistStamped();out.header.stamp=self.get_clock().now().to_msg();out.header.frame_id='base_link'
  if not self.hold and sensor_ok and cmd_ok:out=deepcopy(self.raw)
  self.pub.publish(out)
  encode(self.status,dict(stamp=self.now(),hold=self.hold,reason=self.reason,sensors_valid=sensor_ok,command_valid=cmd_ok,raw_stamp=secs(self.raw.header.stamp) if self.raw else None,monitor_action=self.monitor_action,output_v=out.twist.linear.x,output_w=out.twist.angular.z))

def run(cls):
 rclpy.init();node=cls()
 try:rclpy.spin(node)
 except KeyboardInterrupt:pass
 finally:node.destroy_node();rclpy.try_shutdown()
def scenario_main():run(Scenario)
def compositor_main():run(Compositor)
def observation_main():run(Observation)
def gate_main():run(Gate)

class TFFaultRelay(Node):
 """Test-only fault fixture: withhold map->odom while preserving odom->base_link."""
 def __init__(self):
  from tf2_msgs.msg import TFMessage
  super().__init__('tf_fault_fixture');self.drop=False;self.TFMessage=TFMessage
  self.out=self.create_publisher(TFMessage,'/tf',100)
  self.create_subscription(TFMessage,'/tf_loopback',self.receive,100)
  self.create_service(SetBool,'/fixture/drop_map_tf',self.set_drop)
 def set_drop(self,req,res):self.drop=req.data;res.success=True;return res
 def receive(self,msg):
  out=self.TFMessage();out.transforms=[t for t in msg.transforms if not (self.drop and t.header.frame_id=='map' and t.child_frame_id=='odom')]
  if out.transforms:self.out.publish(out)
def tf_fixture_main():run(TFFaultRelay)


def control_main():
 """Bounded manual client for installations without ros2topic/ros2service."""
 import argparse
 import os
 from pathlib import Path
 import uuid
 parser=argparse.ArgumentParser(description='Manual scenario controls; never publishes velocity')
 parser.add_argument('operation',choices=['activate','move','remove','query','observation','status','hold','release'])
 for name in ['x','y','length','width']:parser.add_argument('--'+name,type=float)
 parser.add_argument('--domain',type=int,default=174)
 args=parser.parse_args();rid=uuid.uuid4().hex
 output=Path(environ['EC601_WORKSPACE_ROOT'] + '/ros2_f2_loopback_ws/results/f2l3/manual-controls')/rid;output.mkdir(parents=True)
 os.environ.update(ROS_DOMAIN_ID=str(args.domain),ROS_AUTOMATIC_DISCOVERY_RANGE='LOCALHOST',ROS_LOG_DIR=str(output/'roslogs'))
 rclpy.init(args=[]);node=Node('ec601_manual_'+rid[:8]);result=None
 def wait(predicate):
  deadline=monotonic()+4
  while monotonic()<deadline:
   if predicate():return
   rclpy.spin_once(node,timeout_sec=.03)
  raise TimeoutError('manual control discovery/response timeout')
 try:
  if args.operation in ('query','hold','release'):
   typ=Trigger if args.operation=='query' else SetBool
   name='/scenario/query' if args.operation=='query' else '/protection/hold'
   client=node.create_client(typ,name);wait(client.service_is_ready);request=typ.Request()
   if typ is SetBool:request.data=args.operation=='hold'
   future=client.call_async(request);wait(future.done);response=future.result()
   result=dict(ok=response.success,state=json.loads(response.message)) if typ is Trigger and response.success else dict(ok=response.success,reason=response.message)
  elif args.operation in ('observation','status'):
   messages=[];topic='/observation' if args.operation=='observation' else '/protection/status'
   node.create_subscription(String,topic,lambda msg:messages.append(json.loads(msg.data)),10);wait(lambda:bool(messages));result=dict(ok=True,message=messages[-1])
  else:
   acknowledgements=[]
   def ack(msg):
    data=json.loads(msg.data)
    if data.get('request_id')==rid:acknowledgements.append(data)
   node.create_subscription(String,'/scenario/ack',ack,10);pub=node.create_publisher(String,'/scenario/command',10);wait(lambda:pub.get_subscription_count()>0)
   command=dict(op=args.operation,request_id=rid)
   for name in ['x','y','length','width']:
    if getattr(args,name) is not None:command[name]=getattr(args,name)
   pub.publish(String(data=json.dumps(command,allow_nan=False)));wait(lambda:bool(acknowledgements));result=acknowledgements[0]
 except (ValueError,TimeoutError) as error:result=dict(ok=False,reason=str(error))
 finally:
  node.destroy_node();rclpy.try_shutdown()
 (output/'result.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
 print(json.dumps(result,indent=2,allow_nan=False));raise SystemExit(0 if result['ok'] else 2)

if __name__=='__main__':control_main()
