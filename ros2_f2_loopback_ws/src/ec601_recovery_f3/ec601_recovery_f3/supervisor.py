"""Single-owner real Nav2 execution; recovery selection stays in the venv worker."""
from os import environ
import math

class GoalOwnership:
 def __init__(self):self.generation=0;self.current=None
 @property
 def terminal(self):return self.current is None or self.current['state']=='TERMINAL'
 def begin(self,route):
  if not self.terminal:raise RuntimeError('old goal is not terminal')
  self.generation+=1;self.current=dict(generation=self.generation,route=route,uuid=None,state='SENDING',status=None,error=None);return self.generation
 def accept(self,generation,uuid,accepted):
  if self.current is None or generation!=self.generation:return False
  self.current.update(uuid=uuid,state='ACCEPTED' if accepted else 'TERMINAL');return True
 def cancel(self,generation):
  if generation==self.generation and not self.terminal:self.current['state']='CANCELING'
 def finish(self,generation,uuid,status,error):
  if self.current is None or self.terminal or generation!=self.generation or uuid!=self.current['uuid']:return False
  if status not in (4,5,6):raise ValueError('result is not terminal')
  self.current.update(state='TERMINAL',status=status,error=error);return True

class ObservationContext:
 def __init__(self):self.status='UNKNOWN';self.revision=0;self.origin=None;self.stamp=0.
 def accept(self,status,stamp):
  if status not in ('UNKNOWN','CLEAR','BLOCKED') or not math.isfinite(stamp) or stamp<self.stamp:return False
  if stamp==self.stamp and status!='UNKNOWN' and status!=self.status:return False
  if status!=self.status:self.revision+=1
  self.status=status;self.stamp=stamp
  if status=='BLOCKED' and self.origin is None:self.origin=stamp
  return True
 def key(self,now,route):return (math.floor((now-self.origin)/10) if self.origin is not None else None,self.revision,route)


import argparse
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
from time import monotonic
import uuid
import rclpy
from rclpy.action import ActionClient
from rclpy.clock import Clock,ClockType
from rclpy.node import Node
from rclpy.parameter import Parameter
from rclpy.qos import QoSProfile,DurabilityPolicy
from rclpy.time import Time
from rclpy.duration import Duration
from geometry_msgs.msg import PoseStamped
from nav_msgs.msg import Odometry
from nav2_msgs.action import FollowPath
from nav2_msgs.msg import Costmap
from nav2_msgs.srv import ClearCostmapAroundPose
from std_msgs.msg import String
from std_srvs.srv import SetBool
from tf2_ros import Buffer,TransformListener,TransformException
from ec601_obstacles.nodes import planar,REGION,secs
from .paths import PACKAGE,load_fixture,load_map,densify,connect,validate_path,validate_rotation,validate_local,continuation
sys.path.insert(0,environ['EC601_WORKSPACE_ROOT'] + '/ros2_f1_ws/src/ec601_ros_f1b')
from ec601_ros_f1b.policy_bridge import PolicyClient,VENV_PYTHON

from .recovery_state import RecoveryWindow,AssistanceHistory

def clear_mask(center,size,origin,resolution,dimensions):
 """Installed Nav2 1.5.2: truncate world indices, clip, select strict interior."""
 if not all(math.isfinite(v) for v in (*center,size,*origin,resolution)) or resolution<=0 or size<=0:raise ValueError('invalid clearing geometry')
 start=[max(0,min(n,int((v-size/2-o)/resolution))) for v,o,n in zip(center,origin,dimensions)]
 end=[max(0,min(n,int((v+size/2-o)/resolution))) for v,o,n in zip(center,origin,dimensions)]
 selected=[(x,y) for y in range(start[1]+1,end[1]) for x in range(start[0]+1,end[0])]
 return start,end,selected

def refresh_geometry(costmap,transform,targets,resolution):
 """Validate a <=2x2 effective mask in the public CLEAR region, never its padding.

 The public master grid reconstructs the request; private layer alignment at
 service execution is unavailable. Post-ack scan/master-grid checks are mandatory.
 """
 import struct
 m=costmap.metadata;origin=(m.origin.position.x,m.origin.position.y);q=m.origin.orientation
 if not costmap.header.frame_id or not all(math.isfinite(v) for v in (*origin,*transform,resolution,m.resolution)) or resolution<=0:raise ValueError('invalid frame/grid geometry')
 if (q.x,q.y,q.z,q.w)!=(0.,0.,0.,1.):raise ValueError('rotated/invalid grid origin unsupported')
 serialized=struct.unpack('f',struct.pack('f',resolution))[0]
 if m.resolution not in (resolution,serialized):raise ValueError('configured/serialized resolution mismatch')
 if len(costmap.data)!=m.size_x*m.size_y or not 1<=len(targets)<=4:raise ValueError('invalid grid/target count')
 if any(type(x) is not int or type(y) is not int or not 0<=x<m.size_x or not 0<=y<m.size_y for x,y in targets):raise ValueError('target index outside grid')
 if len(set(targets))!=len(targets):raise ValueError('duplicate target index')
 xs,ys=zip(*targets);span=max(max(xs)-min(xs),max(ys)-min(ys))
 if span>1:raise ValueError('scattered residual cells')
 # Center on the target bounding box. Quarter-cell request edges select
 # adjacent pairs without adding an unnecessary row or column.
 center=[origin[0]+(min(xs)+max(xs)+1)*resolution/2,origin[1]+(min(ys)+max(ys)+1)*resolution/2];size=(2 if span==0 else 2.5)*resolution
 tx,ty,a=transform;c,s=math.cos(a),math.sin(a)
 def world(x,y):return [tx+c*x-s*y,ty+s*x+c*y]
 bounds=[];selected=None
 for r in dict.fromkeys((resolution,serialized)):
  start,end,mask=clear_mask(center,size,origin,r,(m.size_x,m.size_y))
  if not mask or not set(targets)<=set(mask) or len(mask)>4:raise ValueError('target excluded by strict/clipped bounds')
  if selected is not None and mask!=selected:raise ValueError('ambiguous serialized/native effective mask')
  selected=mask;bounds.append(dict(resolution=r,start=start,end=end))
  # Allow only representational uncertainty at a shared metric boundary.
  tolerance=abs(r-resolution)*max(m.size_x,m.size_y)+8*math.ulp(max(1.,abs(tx),abs(ty),*map(abs,origin)))
  for ix,iy in mask:
   if costmap.data[iy*m.size_x+ix] in (253,255):raise ValueError('selected unknown/inscribed cell')
   for dx,dy in ((0,0),(1,0),(0,1),(1,1)):
    x,y=world(origin[0]+(ix+dx)*r,origin[1]+(iy+dy)*r)
    if not REGION[0]-tolerance<=x<=REGION[1]+tolerance or not REGION[2]-tolerance<=y<=REGION[3]+tolerance:raise ValueError('effective mask outside public observed region')
 if any(costmap.data[y*m.size_x+x]!=254 for x,y in targets):raise ValueError('target is not a residual lethal cell')
 return dict(center=center,center_map=world(*center),reset_distance=size,bounds=bounds,selected=[list(p) for p in selected],target_indices=[list(p) for p in targets],target_world=[world(origin[0]+(x+.5)*resolution,origin[1]+(y+.5)*resolution) for x,y in targets],transform_map_from_costmap=list(transform),grid=dict(frame=costmap.header.frame_id,stamp=secs(costmap.header.stamp),map_load_time=secs(m.map_load_time),update_time=secs(m.update_time),layer=m.layer,origin=list(origin),origin_orientation=[q.x,q.y,q.z,q.w],resolution=m.resolution,native_resolution=resolution,dimensions=[m.size_x,m.size_y]),private_layer_alignment='not directly observed; reconstructed from stationary master grid')

class Supervisor(Node):
 def __init__(self,episode,output,fixture_id='bridge-v1',recover_state=None):
  super().__init__('ec601_f3_supervisor',parameter_overrides=[Parameter('use_sim_time',value=True)])
  self.episode=episode;self.session=uuid.uuid4().hex;self.output=Path(output);self.output.mkdir(parents=True,exist_ok=True)
  self.fixture_id=fixture_id;self.window=RecoveryWindow();self.assistance=AssistanceHistory(episode);self.last_policy_epoch=None;self.clear_since=None;self.clearance_evidence=None;self.infrastructure_failure=None;self.navigation_started=None;self.arrival_pending=None;self.zero_samples=0;self.last_assistance_send=0.;self.assistance_transmissions=0;self.restart_record=None
  if recover_state:
   self.restart_record=json.loads(Path(recover_state).read_text())
   if self.restart_record['episode_id']!=episode:raise ValueError('restart episode mismatch')
   self.assistance.restore(self.restart_record['assistance'])
  self.state='INITIALIZING';self.reason='awaiting fresh interfaces';self.events=[];self.sequence=0
  self.observation_context=ObservationContext()
  if self.restart_record and self.restart_record['recovery_origin'] is not None:
   self.observation_context.origin=self.restart_record['recovery_origin'];self.window.blocked(self.observation_context.origin)
  self.refresh_attempted=False;self.refresh_pending=None;self.refresh_started=None;self.refresh_barrier=0.;self.refresh_rejection=None
  import yaml
  self.costmap_resolution=float(yaml.safe_load((PACKAGE.parent/'ec601_obstacles/config/protection.yaml').read_text())['local_costmap']['local_costmap']['ros__parameters']['resolution'])
  self.obs=None;self.obs_wall=0.;self.obs_accepted_at=None;self.odom=None;self.costmap=None;self.costmap_wall=0.;self.gate=None;self.gate_wall=0.
  self.goal_owner=GoalOwnership();self.goal_handle=None;self.route=None;self.execution_path=None;self.goal_kind=None;self.cancel_sent=False;self.cancel_wall=0.;self.send_wall=0.
  self.claimed=False;self.claim_sent=False;self.control_sequence=0;self.controls={};self.gate_epoch=None;self.released_at=None;self.hold_confirmed=False
  self.routes=None;self.pending=None;self.replacement=None;self.decision_pending=False;self.recovery_started=False;self.decisions=0;self.last_heartbeat=0.;self.heartbeat_count=0;self.finished_wall=None;self.feedback_count=0;self.obsolete=0;self._closed=False
  self.prepared_path=None;self.grid_wait_started=None;self.release_pending=False
  self.grid=load_map();self.fixture=load_fixture(fixture_id);self.buffer=Buffer(cache_time=Duration(seconds=5));self.listener=TransformListener(self.buffer,self)
  self.costmap_refresh_client=self.create_client(ClearCostmapAroundPose,'/local_costmap/clear_around_pose_local_costmap')
  self.action=ActionClient(self,FollowPath,'/follow_path');self.control=self.create_publisher(String,'/f3/motion_control',20)
  self.status_pub=self.create_publisher(String,'/f3/status',10);self.events_pub=self.create_publisher(String,'/f3/events',QoSProfile(depth=128,durability=DurabilityPolicy.TRANSIENT_LOCAL))
  self.create_subscription(String,'/f3/gate_status',self.on_gate,20);self.control_ack_subscription=self.create_subscription(String,'/f3/control_ack',self.on_ack,20)
  self.create_subscription(String,'/observation',self.on_observation,20);self.create_subscription(Odometry,'/odom',self.on_odom,10)
  self.create_subscription(Costmap,'/local_costmap/costmap_raw',self.on_costmap,QoSProfile(depth=1,durability=DurabilityPolicy.TRANSIENT_LOCAL))
  self.assistance_pub=self.create_publisher(String,'/f3/assistance/request',10)
  self.create_subscription(String,'/f3/assistance/event',self.on_assistance,20)
  self.policy=PolicyClient(episode,fixture_id,self.output/'policy.stderr',command=[VENV_PYTHON,'-I','-B',str(PACKAGE/'ec601_recovery_f3/worker.py')])
  self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='f3-policy')
  self.timer=self.create_timer(.02,self.tick,clock=Clock(clock_type=ClockType.STEADY_TIME))
  self.log('started',worker_pid=self.policy.process.pid,fixture_id=fixture_id)
  if self.restart_record:self.fail('restart unresolved: previous action/session requires explicit reconciliation')
 def now(self):return self.get_clock().now().nanoseconds/1e9
 def log(self,kind,**data):
  if len(self.events)>=1800:raise RuntimeError('bounded supervisor event capacity')
  event=dict(sequence=len(self.events)+1,kind=kind,stamp=self.now(),wall=monotonic(),episode_id=self.episode,session=self.session,state=self.state,generation=self.goal_owner.generation,goal_id=self.goal_owner.current['uuid'] if self.goal_owner.current else None,**data)
  self.events.append(event);self.events_pub.publish(String(data=json.dumps(event,allow_nan=False)))
  if kind in ('state','goal_accepted','terminal_result','assistance_requested','assistance_event'):self.checkpoint()
 def transition(self,state,reason):
  if self.state==state and self.reason==reason:return
  self.state=state;self.reason=reason;self.log('state',reason=reason)
 def checkpoint(self):
  record=dict(episode_id=self.episode,session=self.session,fixture_id=self.fixture_id,state=self.state,goal=self.goal_owner.current,recovery_origin=self.observation_context.origin,assistance=self.assistance.record(),restart_unresolved=self.restart_record)
  temp=self.output/'episode_state.tmp';temp.write_text(json.dumps(record,indent=2,allow_nan=False)+'\n');temp.replace(self.output/'episode_state.json')
 def on_odom(self,msg):
  self.odom=msg
  self.zero_samples=self.zero_samples+1 if abs(msg.twist.twist.linear.x)<.01 and abs(msg.twist.twist.angular.z)<.02 else 0
 def on_costmap(self,msg):self.costmap=msg;self.costmap_wall=monotonic()
 def on_gate(self,msg):
  self.gate=json.loads(msg.data);self.gate_wall=monotonic()
  if self.gate_epoch is None:self.gate_epoch=self.gate['gate_epoch']
  if self.gate['gate_epoch']!=self.gate_epoch:self.fail('gate restarted; reconciliation required')
  if self.gate['owner'] not in (None,self.session):self.fail('another supervisor session owns gate')
 def on_observation(self,msg):
  try:
   data=json.loads(msg.data)
   if data.get('source')!='modified_laserscan_tf' or data.get('region_id')!='straight-corridor-critical':raise ValueError('unexpected observation source/region')
   stamp=data['observed_at']
   if type(stamp) not in (int,float) or not math.isfinite(stamp) or stamp<=0 or stamp<self.observation_context.stamp or not -.03<=self.now()-stamp<=.35:return
   status=data['status'] if data['valid'] and data['fresh'] else 'UNKNOWN'
   if status!='UNKNOWN':self.buffer.lookup_transform('map','base_link',Time(seconds=stamp))
   previous=self.observation_context.status
   if not self.observation_context.accept(status,stamp):return
   self.obs=data;self.obs_wall=monotonic();self.obs_accepted_at=self.now()
   if status=='BLOCKED' and hasattr(self,'window'):self.window.blocked(self.observation_context.origin)
   if status=='CLEAR' and previous!='CLEAR':self.clear_since=stamp
   elif status!='CLEAR':self.clear_since=None
   if previous!=self.observation_context.status:self.log('observation_transition',observation=deepcopy(data),accepted_status=self.observation_context.status,receipt_stamp=self.now(),receipt_wall=monotonic())
   if self.state in ('ARRIVED','FAULT_HELD','DEADLINE_HELD','ARRIVAL_PENDING'):return
   if self.state in ('SENDING','NAVIGATING','AUTHORIZING') and status in ('UNKNOWN','BLOCKED'):
    if self.goal_kind=='alternative':
     if status=='UNKNOWN':self.unknown('alternative observation unavailable')
    else:
     if status=='BLOCKED':self.recovery_started=True
     self.assert_hold('new obstacle evidence' if status=='BLOCKED' else 'observation uncertainty')
     self.transition('HOLD_PENDING','awaiting fresh blocked evidence and held motion')
   if self.state=='HOLD_PENDING' and status=='BLOCKED':self.recovery_started=True
   if self.state=='RETIRING' and status!='BLOCKED' and self.replacement is not None:
    self.replacement=None;self.log('replacement_invalidated',reason='observation changed during retirement')
  except TransformException:
   if hasattr(self,'window'):self.unknown('missing observation stamped TF')
   return
  except (ValueError,TypeError,KeyError) as error:self.fail('invalid observation: '+str(error))
 def sensing_ready(self,required=None):
  if not self.obs or self.observation_context.status=='UNKNOWN' or (required is not None and self.observation_context.status!=required):return False
  if not -.03<=self.now()-self.observation_context.stamp<=.35 or monotonic()-self.obs_wall>.3:return False
  self.buffer.lookup_transform('map','base_link',Time(seconds=self.observation_context.stamp))
  tf=self.buffer.lookup_transform('map','base_link',Time())
  if self.now()-secs(tf.header.stamp)>.3:return False
  return True
 def measured_pose(self):return planar(self.buffer.lookup_transform('map','base_link',Time()))
 def send_control(self,op):
  if not self.gate_epoch:return None
  self.control_sequence+=1;goal=self.goal_owner.current
  data=dict(schema_version=1,op=op,sequence=self.control_sequence,owner=self.session,gate_epoch=self.gate_epoch,stamp=self.now(),generation=self.goal_owner.generation,goal_id=goal['uuid'] if goal else None)
  self.control.publish(String(data=json.dumps(data,allow_nan=False)))
  if op=='LEASE':self.heartbeat_count+=1
  if op!='LEASE':self.controls[data['sequence']]=(op,monotonic());self.log('control_sent',control=data)
  return data
 def on_ack(self,msg):
  data=json.loads(msg.data)
  if data.get('owner')!=self.session:return
  pending=self.controls.pop(data.get('sequence'),None)
  if pending is None:return
  self.log('control_ack',ack=data)
  if not data['accepted']:self.fail('motion control rejected: '+data['reason']);return
  op=pending[0]
  if op=='CLAIM':self.claimed=True;self.send_control('LEASE');self.last_heartbeat=monotonic()
  elif op=='HOLD':self.hold_confirmed=True
  elif op=='RELEASE' and self.state=='AUTHORIZING':
   if not self.window.can_commit(self.now()) or not self.sensing_ready('CLEAR' if self.goal_kind!='alternative' else None):self.unknown('authorization context lost before release acknowledgement');return
   if self.goal_kind=='resume' and not self.clearance_ready():self.unknown('Costmap clearance lost before release acknowledgement');return
   self.released_at=data['stamp'];self.transition('NAVIGATING','current generation explicitly released')
 def assert_hold(self,reason):
  self.hold_confirmed=False;self.send_control('HOLD');self.log('hold_asserted',reason=reason)
 def query(self,op):
  stamp=self.now();origin=self.observation_context.origin
  request=dict(schema_version=1,request_id=f'r{self.policy.counter+1:06d}',episode_id=self.episode,sim_time=stamp,origin=origin,state='IDLE' if op=='plan' else 'HOLDING',op=op,fixture_id=self.fixture_id,request_sent=bool(self.assistance.count),observation=dict(synthetic=True,blockage='CLEAR' if op=='plan' else 'BLOCKED'))
  key=None if op=='plan' else (self.observation_context.key(stamp,self.routes['original_route']['id']),self.goal_owner.generation)
  future=self.pool.submit(self.policy.query,op,stamp,origin=origin,state=request['state'],blockage=request['observation']['blockage'],request_sent=bool(self.assistance.count))
  self.pending=(future,op,key,request);self.log('policy_input',request=request)
 def consume_policy(self):
  if self.pending is None or not self.pending[0].done():return
  future,op,key,request=self.pending;self.pending=None
  try:reply=future.result()
  except Exception as error:self.fail('policy worker failure: '+str(error));return
  self.log('policy_output',response=reply,request_id=request['request_id'])
  if self.state in ('FAULT_HELD','DEADLINE_HELD','ARRIVED'):self.log('policy_ignored',reason='execution already held/terminal');return
  if op=='plan':
   self.routes=reply['data'];source=Path(environ['EC601_WORKSPACE_ROOT'] + '/src/wheelchair_navigation')
   for field,name in [('policy_sha256','recovery_experiment.py'),('recovery_sha256','recovery.py'),('routing_sha256','routing.py')]:
    if hashlib.sha256((source/name).read_bytes()).hexdigest()!=self.routes['provenance'][field]:self.fail('policy source provenance mismatch');return
   self.transition('HELD_READY','original worker supplied immutable public route facts');return
  current=(self.observation_context.key(self.now(),self.routes['original_route']['id']),self.goal_owner.generation)
  if key!=current or not self.sensing_ready('BLOCKED'):
   self.decision_pending=False;self.log('policy_ignored',reason='semantic decision context obsolete');return
  data=reply['data']
  if any(data[k]!=self.routes[k] for k in ['original_route','alternative_route','facts','connector_valid']):self.fail('worker route facts changed');return
  self.last_policy_epoch=data['policy_epoch'];self.apply_decision(reply)
 def apply_decision(self,reply):
  if not self.window.can_commit(self.now()) or self.state in ('FAULT_HELD','DEADLINE_HELD','ARRIVED'):return
  if self.sensing_ready('CLEAR'):return  # Public clearance already known wins before a new request.
  if not self.sensing_ready('BLOCKED'):return
  data=reply['data'];self.decisions+=1;self.log('policy_decision',decision=reply['decision'],data=data)
  if reply['decision']=='REROUTE':
   key=(self.observation_context.key(self.now(),self.routes['original_route']['id']),self.goal_owner.generation)
   self.replacement=(data['alternative_route'],key);self.transition('VALIDATING_DETOUR','C20 selected alternative; awaiting metric/grid validation')
  elif reply['decision']=='WAIT':
   self.assert_hold('C20 WAIT; retire real action before progress timeout')
   if not self.goal_owner.terminal:self.transition('RETIRING_WAIT','WAIT awaiting actual navigation terminal result');self.cancel_current()
   else:self.transition('ASSISTANCE_WAIT' if self.assistance.count else 'WAITING','C20 WAIT; sensing and recovery clock continue')
  elif reply['decision']=='REQUEST':
   if not self.goal_owner.terminal:self.fail('REQUEST commit requires safely retired navigation');return
   if self.window.choose(self.now(),clear_ready=self.sensing_ready('CLEAR'),request_due=True)!='REQUEST':return
   if not self.assistance.count:
    request=self.assistance.initiate(self.now());self.log('assistance_requested',request=request,elapsed=self.now()-self.observation_context.origin)
    self.publish_assistance()
   self.transition('ASSISTANCE_WAIT','C20 requested assistance; acknowledgement is not clearance')
  self.decision_pending=False
 def publish_assistance(self):
  if self.assistance.request is None or not self.window.can_commit(self.now()):return
  self.assistance_pub.publish(String(data=json.dumps(self.assistance.request,allow_nan=False)))
  self.last_assistance_send=monotonic();self.assistance_transmissions+=1
 def on_assistance(self,msg):
  try:
   event=json.loads(msg.data)
   if event.get('stamp',0)>self.now()+.03:raise ValueError('future assistance event')
   if self.assistance.apply(event,terminal=self.state in ('ARRIVED','FAULT_HELD','DEADLINE_HELD')):self.log('assistance_event',event=event,status=self.assistance.status)
  except (ValueError,TypeError,KeyError) as error:self.log('assistance_rejected',reason=str(error))
 def unknown(self,reason):
  if self.state in ('FAULT_HELD','DEADLINE_HELD','ARRIVED','ARRIVAL_PENDING'):return
  if self.state in ('INITIALIZING','HELD_READY'):
   if self.claimed:self.assert_hold(reason)
   return
  if self.observation_context.status!='UNKNOWN':
   self.observation_context.status='UNKNOWN';self.observation_context.revision+=1;self.clear_since=None
   self.log('observation_unavailable',reason=reason,last_acquisition=self.observation_context.stamp)
  self.replacement=None;self.decision_pending=False;self.assert_hold(reason)
  if self.goal_owner.terminal:self.transition('SENSING_HELD',reason)
  else:self.transition('RETIRING_WAIT',reason);self.cancel_current()
 def clearance_ready(self):
  if not self.sensing_ready('CLEAR') or not self.gate or monotonic()-self.gate_wall>.3:return False
  if self.refresh_pending is not None and not self.refresh_pending.done():return False
  if self.now()<self.refresh_barrier or self.observation_context.stamp<self.refresh_barrier:return False
  if self.clear_since is None or self.costmap is None or monotonic()-self.costmap_wall>.35 or not -.03<=self.now()-secs(self.costmap.header.stamp)<=.35 or secs(self.costmap.header.stamp)<max(self.clear_since,self.refresh_barrier):return False
  tf=planar(self.buffer.lookup_transform('map',self.costmap.header.frame_id,Time.from_msg(self.costmap.header.stamp)))
  tx,ty,a=tf;c,s=math.cos(a),math.sin(a);m=self.costmap.metadata;count=blocked=0;lethal=[]
  # Require complete critical-region coverage in the current local grid.
  corners=[(x,y) for x in REGION[:2] for y in REGION[2:]]
  for x,y in corners:
   lx=c*(x-tx)+s*(y-ty);ly=-s*(x-tx)+c*(y-ty)
   if not (m.origin.position.x<=lx<m.origin.position.x+m.size_x*m.resolution and m.origin.position.y<=ly<m.origin.position.y+m.size_y*m.resolution):return False
  for iy in range(m.size_y):
   for ix in range(m.size_x):
    lx=m.origin.position.x+(ix+.5)*m.resolution;ly=m.origin.position.y+(iy+.5)*m.resolution
    x,y=tx+c*lx-s*ly,ty+s*lx+c*ly
    if REGION[0]<=x<=REGION[1] and REGION[2]<=y<=REGION[3]:
     value=self.costmap.data[iy*m.size_x+ix];count+=1;blocked+=int(value>=253)
     if value==254:lethal.append((ix,iy))
  if count<12 or blocked:
   if count>=12 and blocked:self.refresh_residual_cell(lethal)
   return False
  self.clearance_evidence=dict(clear_acquisition=self.clear_since,costmap_stamp=secs(self.costmap.header.stamp),costmap_receipt_age=monotonic()-self.costmap_wall,covered_cells=count,blocked_or_unknown_cells=blocked,pose=list(self.measured_pose()))
  return True
 def refresh_residual_cell(self,cells):
  if self.refresh_attempted or not 1<=len(cells)<=4 or self.state not in ('WAITING','SENSING_HELD','ASSISTANCE_WAIT','VALIDATING_RESUME') or not self.goal_owner.terminal:return
  if not self.gate or not self.gate['held'] or monotonic()-self.gate_wall>.3 or self.zero_samples<3 or self.clear_since is None or self.now()-self.clear_since<.5:return
  try:
   if not self.sensing_ready('CLEAR') or self.costmap is None or monotonic()-self.costmap_wall>.35 or not -.03<=self.now()-secs(self.costmap.header.stamp)<=.35 or secs(self.costmap.header.stamp)<self.clear_since:return
   tf=planar(self.buffer.lookup_transform('map',self.costmap.header.frame_id,Time.from_msg(self.costmap.header.stamp)))
   geometry=refresh_geometry(self.costmap,tf,cells,self.costmap_resolution)
  except (ValueError,TransformException) as error:
   reason=str(error)
   if reason!=self.refresh_rejection:self.log('costmap_refresh_rejected',reason=reason,target_indices=[list(p) for p in cells]);self.refresh_rejection=reason
   return
  if not self.costmap_refresh_client.service_is_ready():return
  request=ClearCostmapAroundPose.Request();request.pose.header.frame_id=self.costmap.header.frame_id;request.pose.header.stamp=self.get_clock().now().to_msg();request.pose.pose.position.x,request.pose.pose.position.y=geometry['center'];request.pose.pose.orientation.w=1.;request.reset_distance=geometry['reset_distance'];request.plugins=['obstacle_layer']
  self.refresh_attempted=True;self.refresh_started=monotonic();self.refresh_pending=self.costmap_refresh_client.call_async(request)
  self.log('costmap_refresh_requested',cell=geometry['center_map'],reset_distance=request.reset_distance,plugins=request.plugins,clear_since=self.clear_since,clear_acquisition=self.observation_context.stamp,clear_acceptance_wall=self.obs_wall,clear_acceptance_stamp=self.obs_accepted_at,pose=list(self.measured_pose()),geometry=geometry,service_request=dict(frame=request.pose.header.frame_id,stamp=secs(request.pose.header.stamp),center=geometry['center'],orientation=[0.,0.,0.,1.],reset_distance=request.reset_distance,plugins=request.plugins))
  self.refresh_pending.add_done_callback(self.on_refresh_done)
 def on_refresh_done(self,future):
  try:
   if not future.result().success:self.fail('bounded residual obstacle-layer refresh rejected');return
   self.refresh_barrier=self.now()+.3;self.log('costmap_refresh_ack',success=True,new_scan_grid_barrier=self.refresh_barrier)
  except Exception as error:self.fail('residual obstacle-layer refresh failed: '+str(error))
 def check_path(self,route,kind):
  if not route['critical_known']:raise ValueError('execution-critical accessibility indeterminate')
  pose=self.measured_pose();key=(route['id'],kind,tuple(round(v,5) for v in pose))
  if self.prepared_path is None or self.prepared_path[0]!=key:
   catalog=densify([tuple(p) for p in route['positions']]);points=continuation(pose,catalog) if kind=='resume' else connect(pose,catalog);forbidden=REGION if kind=='alternative' else None
   sweep=validate_path(points,self.grid,obstacle=forbidden);rotation=validate_rotation(pose,points[0][2],self.grid,obstacle=forbidden)
   evidence=dict(route_id=route['id'],route_revision=route['revision'],pose=list(pose),catalog_start=list(catalog[0]),connector_offset=math.dist(pose[:2],catalog[0][:2]),sweep=sweep,initial_rotation=rotation)
   self.prepared_path=(key,points,evidence);self.grid_wait_started=monotonic()
   return None  # Let ROS deliver a current grid after the static sweep.
  _,points,evidence=self.prepared_path
  if self.costmap is None or monotonic()-self.costmap_wall>.35 or not -.03<=self.now()-secs(self.costmap.header.stamp)<=.35:
   if self.grid_wait_started is None:self.grid_wait_started=monotonic()
   if monotonic()-self.grid_wait_started>3:raise ValueError('local costmap did not become fresh while held')
   return None
  tf=self.buffer.lookup_transform('map',self.costmap.header.frame_id,Time.from_msg(self.costmap.header.stamp))
  covered=validate_local(points,self.costmap,planar(tf));self.grid_wait_started=None;evidence={**evidence,'local_checked_poses':covered,'costmap_stamp':secs(self.costmap.header.stamp)}
  self.log('path_validated',validation=evidence,kind_of_route=kind);return points,evidence
 def send_goal(self,route,kind):
  if not self.goal_owner.terminal:raise RuntimeError('cannot replace an unresolved goal')
  if hasattr(self,'window') and not self.window.can_commit(self.now()):return False
  prepared=self.check_path(route,kind)
  if prepared is None:return False
  points,validation=prepared
  request=FollowPath.Goal();request.controller_id='FollowPath';request.goal_checker_id='goal_checker';request.progress_checker_id='progress_checker';request.path_handler_id='PathHandler';request.path.header.frame_id='map';request.path.header.stamp=self.get_clock().now().to_msg()
  for x,y,a in points:
   pose=PoseStamped();pose.header=deepcopy(request.path.header);pose.pose.position.x=x;pose.pose.position.y=y;pose.pose.orientation.z=math.sin(a/2);pose.pose.orientation.w=math.cos(a/2);request.path.poses.append(pose)
  generation=self.goal_owner.begin(route['id']);self.released_at=None;self.release_pending=False;self.route=route;self.execution_path=points;self.goal_kind=kind;self.goal_handle=None;self.cancel_sent=False;self.send_wall=monotonic()
  self.transition('SENDING','submitting '+kind+' metric FollowPath');self.log('goal_sent',kind_of_route=kind,route_id=route['id'],execution_points=points,validation=validation)
  self.action.send_goal_async(request,feedback_callback=lambda m:self.on_feedback(generation,m)).add_done_callback(lambda f:self.on_accepted(generation,f))
  return True
 def on_accepted(self,generation,future):
  if generation!=self.goal_owner.generation:self.obsolete+=1;return
  try:
   handle=future.result();goal=bytes(handle.goal_id.uuid).hex();self.goal_owner.accept(generation,goal,handle.accepted)
   self.log('goal_accepted',accepted=handle.accepted,actual_goal_id=goal,kind_of_route=self.goal_kind)
   if not handle.accepted:self.fail('real Nav2 goal rejected');return
   self.goal_handle=handle;handle.get_result_async().add_done_callback(lambda f:self.on_result(generation,goal,f))
   if self.state in ('FAULT_HELD','DEADLINE_HELD','HOLD_PENDING','RETIRING','RETIRING_WAIT','SENSING_HELD'):
    if self.state in ('FAULT_HELD','DEADLINE_HELD','RETIRING','RETIRING_WAIT','SENSING_HELD'):self.cancel_current()
    return
   if not self.sensing_ready('CLEAR' if self.goal_kind!='alternative' else None):self.assert_hold('sensing changed during goal acceptance');self.transition('HOLD_PENDING','accepted goal stays held');return
   if getattr(self,'navigation_started',None) is None:self.navigation_started=self.now()
   self.release_pending=False;self.transition('AUTHORIZING','awaiting fresh path/grid and current-generation authorization')
  except Exception as error:self.fail('goal acceptance/authorization failed: '+str(error))
 def on_feedback(self,generation,msg):
  goal=bytes(msg.goal_id.uuid).hex()
  if generation!=self.goal_owner.generation or self.goal_owner.current is None or goal!=self.goal_owner.current['uuid']:self.obsolete+=1;return
  self.feedback_count+=1
 def cancel_current(self):
  if self.goal_handle is None or self.goal_owner.terminal or self.cancel_sent:return
  self.cancel_sent=True;self.cancel_wall=monotonic();generation=self.goal_owner.generation;goal=self.goal_owner.current['uuid'];self.goal_owner.cancel(generation);self.log('cancel_requested')
  self.goal_handle.cancel_goal_async().add_done_callback(lambda f:self.on_cancel(generation,goal,f))
 def on_cancel(self,generation,goal,future):
  if generation!=self.goal_owner.generation or self.goal_owner.current['uuid']!=goal:self.obsolete+=1;return
  try:
   result=future.result();accepted=result.return_code==0 and any(bytes(v.goal_id.uuid).hex()==goal for v in result.goals_canceling)
   self.log('cancel_ack',accepted=accepted,return_code=result.return_code)
   if not accepted and not self.goal_owner.terminal:self.fail('cancellation not accepted; no replacement permission')
  except Exception as error:self.fail('ambiguous cancellation: '+str(error))
 def on_result(self,generation,goal,future):
  try:response=future.result()
  except Exception as error:self.fail('result transport failure: '+str(error));return
  if not self.goal_owner.finish(generation,goal,response.status,response.result.error_code):self.obsolete+=1;return
  self.goal_handle=None;self.log('terminal_result',status=response.status,error_code=response.result.error_code,error_msg=response.result.error_msg,actual_goal_id=goal,kind_of_route=self.goal_kind)
  if self.state in ('FAULT_HELD','DEADLINE_HELD'):return
  if response.status==4 and response.result.error_code==0:
   pose=self.measured_pose();last=self.execution_path[-1];error=math.dist(pose[:2],last[:2]);angle=abs(math.atan2(math.sin(pose[2]-last[2]),math.cos(pose[2]-last[2])))
   if error>.15 or angle>.174533 or not self.sensing_ready():self.fail('success lacks fresh final-pose evidence');return
   self.arrival_pending=dict(result_received_at=self.now(),pose=list(pose),position_error=error,heading_error=angle)
   self.assert_hold('real success awaiting stationary completion evidence');self.transition('ARRIVAL_PENDING','qualified result requires fresh pose and stationary evidence')
  elif self.state=='RETIRING_WAIT' and response.status==5:self.transition('ASSISTANCE_WAIT' if self.assistance.count else 'WAITING','old goal terminal CANCELED; recovery clock continues')
  elif self.state=='RETIRING' and response.status==5 and self.replacement is not None:self.transition('VALIDATING_REPLACEMENT','old goal reached terminal CANCELED')
  elif self.state=='RETIRING' and response.status==5:self.transition('POLICY_HELD','retired goal; changed observation requires B2 handling')
  else:self.fail('Nav2 terminal failure '+str(response.status)+'/'+str(response.result.error_code))
 def fail(self,reason):
  if self.state in ('FAULT_HELD','DEADLINE_HELD','ARRIVED'):return
  self.infrastructure_failure=reason;self.replacement=None;self.pending=None;self.assert_hold(reason);self.transition('FAULT_HELD',reason);self.cancel_current()
 def tick(self):
  if self._closed:return
  try:
   wall=monotonic();now=self.now()
   if now<=0:return
   if self.gate is not None and not self.claim_sent and self.state=='INITIALIZING' and self.control.get_subscription_count()==1 and self.control_ack_subscription.get_publisher_count()==1:self.claim_sent=True;self.send_control('CLAIM')
   if self.claimed and wall-self.last_heartbeat>=.1:self.send_control('LEASE');self.last_heartbeat=wall
   if self.policy.process.poll() is not None:self.fail('policy worker exited unexpectedly')
   # Qualified completion has inclusive H precedence; no command/request can commit at H.
   if self.state=='ARRIVAL_PENDING' and self.zero_samples>=3 and self.sensing_ready():
    pose=self.measured_pose();last=self.execution_path[-1]
    angle=abs(math.atan2(math.sin(pose[2]-last[2]),math.cos(pose[2]-last[2])))
    if math.dist(pose[:2],last[:2])<=.15 and angle<=.174533 and self.window.complete(now,qualified=True):
     self.log('completion_qualified',result=self.arrival_pending,pose=list(pose),stationary_samples=self.zero_samples,observable_completion_rule='receipt of real success + fresh terminal pose + three stationary odometry samples')
     self.transition('ARRIVED','real success, fresh terminal pose and stationary evidence')
   if self.state not in ('FAULT_HELD','ARRIVED','DEADLINE_HELD') and self.window.expire(now):
    self.replacement=None;self.pending=None;self.assert_hold('episode deadline');self.transition('DEADLINE_HELD','original blockage-origin horizon expired');self.cancel_current()
   if self.refresh_pending is not None and not self.refresh_pending.done() and wall-self.refresh_started>1.:self.fail('bounded Costmap refresh timeout')
   self.consume_policy()
   if self.state in ('ARRIVED','FAULT_HELD','DEADLINE_HELD'):
    self.cancel_current()
    if self.goal_owner.terminal and self.finished_wall is None:self.finished_wall=wall
   else:
    if any(wall-start>1. for op,start in self.controls.values()):self.fail('motion-control acknowledgement timeout')
    unavailable=wall-self.obs_wall>.4 or not -.03<=now-self.observation_context.stamp<=.4
    if self.state not in ('INITIALIZING','HELD_READY','ARRIVAL_PENDING') and unavailable and self.observation_context.status!='UNKNOWN':self.unknown('observation watchdog; recoverable sensing loss')
    if self.state in ('NAVIGATING','AUTHORIZING') and self.gate and self.gate['held'] and self.released_at is not None and self.gate['stamp']>self.released_at+.05:
     if 'lease' in self.gate['reason']:self.fail('gate latched HOLD: '+self.gate['reason'])
     else:self.unknown('protection held: '+self.gate['reason'])
    if self.goal_owner.current is not None and self.goal_owner.current['state']=='SENDING' and wall-self.send_wall>2:self.fail('goal acceptance timeout')
    if self.cancel_sent and not self.goal_owner.terminal and wall-self.cancel_wall>3:self.fail('terminal cancellation unresolved; execution quarantined')
    if self.assistance.count and self.assistance.acknowledged_at is None and self.assistance_transmissions<3 and wall-self.last_assistance_send>.5:self.publish_assistance()
    if self.state=='INITIALIZING' and self.claimed and self.pending is None and self.sensing_ready('CLEAR'):self.query('plan')
    elif self.state=='HELD_READY' and self.claimed and self.sensing_ready('CLEAR') and self.action.server_is_ready():self.send_goal(self.routes['original_route'],'original')
    elif self.state in ('HOLD_PENDING','WAITING','SENSING_HELD','ASSISTANCE_WAIT'):
     if self.state=='SENSING_HELD' and self.goal_owner.terminal and self.sensing_ready('BLOCKED') and self.costmap is not None and monotonic()-self.costmap_wall<=.35 and -.03<=now-secs(self.costmap.header.stamp)<=.35 and self.gate and self.gate['held']:
      self.transition('ASSISTANCE_WAIT' if self.assistance.count else 'WAITING','fresh BLOCKED and current grid restored; safe waiting continues')
     if self.goal_owner.terminal and self.clearance_ready() and self.window.can_commit(now):
      self.resume_route=self.route or self.routes['original_route'];self.log('clearance_qualified',evidence=self.clearance_evidence)
      if self.assistance.count:self.assistance.cleared_at=now
      self.transition('VALIDATING_RESUME','fresh public CLEAR, updated clear grid and retired action')
     elif self.sensing_ready('BLOCKED') and self.gate and self.gate['held'] and self.odom and abs(self.odom.twist.twist.linear.x)<.01 and abs(self.odom.twist.twist.angular.z)<.02 and self.pending is None and self.window.can_commit(now):
      epoch=math.floor((now-self.observation_context.origin)/10)*10
      if epoch!=self.last_policy_epoch and (not self.decision_pending or self.state!='HOLD_PENDING'):self.decision_pending=True;self.query('decide')
     elif unavailable and not self.goal_owner.terminal:self.unknown('persistent sensing loss during hold')
    elif self.state=='VALIDATING_RESUME':
     if not self.sensing_ready('CLEAR'):self.unknown('clearance lost before resumed submission')
     elif self.clearance_ready() and self.send_goal(self.resume_route,'resume'):self.log('resume_submitted',evidence=self.clearance_evidence)
    elif self.state=='AUTHORIZING' and not self.release_pending:
     safe=self.sensing_ready('CLEAR' if self.goal_kind!='alternative' else None)
     if self.goal_kind=='resume':safe=safe and self.clearance_ready()
     if self.window.can_commit(now) and safe and self.check_path(self.route,self.goal_kind) is not None:
      self.send_control('LEASE');self.send_control('RELEASE');self.release_pending=True
    elif self.state in ('VALIDATING_DETOUR','VALIDATING_REPLACEMENT'):
     if self.replacement is None:self.transition('WAITING','replacement context invalidated; await public evidence')
     else:
      route,key=self.replacement;current=(self.observation_context.key(now,self.routes['original_route']['id']),self.goal_owner.generation)
      if current!=key or not self.sensing_ready('BLOCKED'):self.unknown('replacement commit context stale')
      elif self.window.can_commit(now) and self.check_path(route,'alternative') is not None:
       if self.state=='VALIDATING_DETOUR':self.transition('RETIRING','C20 alternative metric path validated');self.cancel_current()
       elif self.send_goal(route,'alternative'):self.replacement=None
  except TransformException:self.unknown('TF unavailable; awaiting fresh localization')
  except Exception as error:self.fail(type(error).__name__+': '+str(error))
  self.status_pub.publish(String(data=json.dumps(dict(episode_id=self.episode,session=self.session,state=self.state,reason=self.reason,stamp=self.now(),generation=self.goal_owner.generation,goal=self.goal_owner.current,worker_pid=self.policy.process.pid,observation=self.observation_context.status,recovery_origin=self.observation_context.origin,deadline_origin=self.window.origin,assistance=self.assistance.record(),feedback_count=self.feedback_count),allow_nan=False)))
 def close(self):
  if self._closed:return
  self._closed=True;self.pool.shutdown(wait=True,cancel_futures=True);self.policy.close();self.action.destroy()
  (self.output/'supervisor_report.json').write_text(json.dumps(dict(episode_id=self.episode,session=self.session,state=self.state,reason=self.reason,events=self.events,public_routes=self.routes,feedback_count=self.feedback_count,heartbeat_count=self.heartbeat_count,obsolete_callbacks=self.obsolete,worker_pid=self.policy.process.pid,worker_reaped=self.policy.process.poll() is not None,assistance_requests=self.assistance.count,assistance=self.assistance.record(),assistance_transmissions=self.assistance_transmissions,fixture_id=self.fixture_id,navigation_started=self.navigation_started,outcome=self.window.metrics(self.routes['facts']['original_time'] if self.routes else 8.4,self.assistance.count),infrastructure_failure=self.infrastructure_failure,restart_unresolved=self.restart_record),indent=2,allow_nan=False)+'\n')

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--episode',required=True);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--fixture',default='bridge-v1');parser.add_argument('--recover-state',type=Path);args=parser.parse_args()
 if not any(args.output.resolve().is_relative_to(Path(environ['EC601_WORKSPACE_ROOT'] + '/ros2_f2_loopback_ws/results')/stage) for stage in ['f3b1','f3b2','f3b2_2','f3b2_3','f3b2_5b','f3_final']):raise ValueError('F3 results containment')
 rclpy.init();node=Supervisor(args.episode,args.output,args.fixture,args.recover_state)
 try:
  while rclpy.ok():
   rclpy.spin_once(node,timeout_sec=.02)
   if node.finished_wall is not None and monotonic()-node.finished_wall>.2:break
 except KeyboardInterrupt:
  if node.state in ('WAITING','SENSING_HELD','ASSISTANCE_WAIT') and node.goal_owner.terminal:node.assert_hold('bounded evaluation stopped while held');node.log('evaluation_stop',outcome='held/pending; not a deadline outcome')
  else:node.fail('owned stage shutdown')
  until=monotonic()+2
  while not node.goal_owner.terminal and monotonic()<until:rclpy.spin_once(node,timeout_sec=.02)
 finally:node.close();node.destroy_node();rclpy.try_shutdown()
if __name__=='__main__':main()
