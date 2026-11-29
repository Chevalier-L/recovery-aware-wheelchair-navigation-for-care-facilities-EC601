"""F3-only motion permission lease. Existing F2-L3 Gate remains unchanged."""
import math
import re

class MotionLease:
 def __init__(self,nonce):
  self.nonce=nonce;self.owner=None;self.sequence=0;self.generation=0;self.goal_id=None
  self.last_lease=None;self.renewals=0;self.held=True;self.reason='startup_hold';self.not_before=math.inf
 def latch(self,reason):self.held=True;self.reason=reason
 def expire(self,wall):
  if not self.held and (self.last_lease is None or wall-self.last_lease>.3):self.latch('supervisor_lease_expired');return True
  return False
 def apply(self,data,sim,wall):
  self.expire(wall)
  required={'schema_version','op','sequence','generation','goal_id','owner','gate_epoch','stamp'}
  if not isinstance(data,dict) or set(data)!=required or type(data['schema_version']) is not int or data['schema_version']!=1:raise ValueError('invalid motion schema')
  if data['gate_epoch']!=self.nonce:raise ValueError('obsolete gate boot')
  if not isinstance(data['owner'],str) or not 1<=len(data['owner'])<=64:raise ValueError('invalid owner')
  if type(data['sequence']) is not int or data['sequence']<=self.sequence:raise ValueError('stale control sequence')
  if type(data['generation']) is not int or data['generation']<0:raise ValueError('invalid generation')
  if type(data['stamp']) not in (int,float) or not math.isfinite(data['stamp']) or data['stamp']<=0 or not -.03<=sim-data['stamp']<=.25:raise ValueError('stale/future control stamp')
  op=data['op']
  if op not in ('CLAIM','LEASE','HOLD','RELEASE'):raise ValueError('unsupported control')
  if op=='CLAIM':
   if self.owner is not None and self.owner!=data['owner']:raise ValueError('another session owns gate; explicit reconciliation required')
   self.owner=data['owner']
  elif self.owner is None or self.owner!=data['owner']:raise ValueError('unowned control')
  if op=='RELEASE':
   if self.last_lease is None or wall-self.last_lease>.3:raise ValueError('supervisor lease unavailable')
   if data['generation']<=self.generation or not isinstance(data['goal_id'],str) or re.fullmatch('[0-9a-f]{32}',data['goal_id']) is None:raise ValueError('stale release generation or goal')
   self.generation=data['generation'];self.goal_id=data['goal_id'];self.not_before=sim;self.held=False;self.reason='authorized_generation'
  elif op=='HOLD':self.latch('owner_hold')
  elif op=='LEASE':self.last_lease=wall;self.renewals+=1
  self.sequence=data['sequence'];return op


import json
from time import monotonic
import uuid
import rclpy
from std_msgs.msg import String
from std_srvs.srv import SetBool
from ec601_obstacles.nodes import Gate,encode,secs

class LeaseGate(Gate):
 def __init__(self):
  self.lease=MotionLease(uuid.uuid4().hex);self.rejected=0;self.old_commands=0
  super().__init__()
  self.control_ack=self.create_publisher(String,'/f3/control_ack',20)
  self.lease_status=self.create_publisher(String,'/f3/gate_status',20)
  self.create_subscription(String,'/f3/motion_control',self.control,20)
 def set_hold(self,request,response):
  if not request.data:response.success=False;response.message='F3 requires versioned current-session authorization';return response
  self.lease.latch('legacy_stop');return super().set_hold(request,response)
 def command(self,msg):
  if secs(msg.header.stamp)<self.lease.not_before:self.old_commands+=1;return
  super().command(msg)
 def control(self,msg):
  data={};accepted=False;reason=''
  try:
   if len(msg.data)>2048:raise ValueError('oversized motion control')
   data=json.loads(msg.data)
   if data.get('op')=='RELEASE':
    self.sensors()
    if self.monitor_action==1:raise ValueError('Collision Monitor still STOP')
   op=self.lease.apply(data,self.now(),monotonic())
   if op=='HOLD':self.hold=True;self.reason='owner_hold'
   if op=='RELEASE':
    request=SetBool.Request();request.data=False;response=Gate.set_hold(self,request,SetBool.Response())
    if not response.success:self.lease.latch(response.message);self.hold=True;raise ValueError(response.message)
   accepted=True
  except (ValueError,TypeError,KeyError) as error:self.rejected+=1;reason=str(error)
  except Exception as error:self.rejected+=1;self.hold=True;self.lease.latch('control_exception');reason=type(error).__name__+': '+str(error)
  encode(self.control_ack,dict(sequence=data.get('sequence'),owner=data.get('owner'),gate_epoch=self.lease.nonce,op=data.get('op'),accepted=accepted,reason=reason,stamp=self.now()))
 def tick(self):
  if self.lease.expire(monotonic()):self.hold=True;self.reason=self.lease.reason
  if self.hold and not self.lease.held:self.lease.latch(self.reason)
  super().tick()
  if self.hold and not self.lease.held:self.lease.latch(self.reason)
  encode(self.lease_status,dict(stamp=self.now(),gate_epoch=self.lease.nonce,owner=self.lease.owner,sequence=self.lease.sequence,generation=self.lease.generation,goal_id=self.lease.goal_id,held=self.hold,reason=self.reason,lease_age=None if self.lease.last_lease is None else monotonic()-self.lease.last_lease,renewals=self.lease.renewals,rejected=self.rejected,old_commands_dropped=self.old_commands,not_before=None if not math.isfinite(self.lease.not_before) else self.lease.not_before))

def main():
 rclpy.init();node=LeaseGate()
 try:rclpy.spin(node)
 except KeyboardInterrupt:pass
 finally:node.destroy_node();rclpy.try_shutdown()
if __name__=='__main__':main()
