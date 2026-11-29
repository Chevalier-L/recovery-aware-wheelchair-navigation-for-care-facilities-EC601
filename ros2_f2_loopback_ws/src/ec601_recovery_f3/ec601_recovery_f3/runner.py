"""Evaluation-only owned-process runner. Private obstacle timing never enters policy IPC."""
from os import environ
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
from time import monotonic,sleep
import traceback
import uuid
import rclpy
from rclpy.time import Time
from geometry_msgs.msg import PoseWithCovarianceStamped
from std_msgs.msg import String
from std_srvs.srv import SetBool
from ec601_obstacles.runner import ObstacleProbe
from ec601_obstacles.nodes import REGION,planar,secs
from ec601_loopback.fixture import corridor_error,pose_error
from .paths import PACKAGE,load_fixture,load_map,catalog_path,validate_path,validate_rotation,footprint,polygons_intersect,rectangle

WORKSPACE=Path(environ['EC601_WORKSPACE_ROOT'] + '/ros2_f2_loopback_ws')

class EvaluationProbe(ObstacleProbe):
 def __init__(self,monitor):
  super().__init__(monitor);self.f3_status=None;self.f3_gate=None;self.lease_samples=[];self.assistance_events=[];self.control_acks=[];self.status_by_session={};self.assistance_status=None;self.assistance_responses=[]
  self.refresh_diagnostics=[];self.latest_scan_pair=None
  self.create_subscription(String,'/f3/events',self.on_f3_event,128)
  self.create_subscription(String,'/f3/status',self.on_f3,20)
  self.create_subscription(String,'/f3/gate_status',self.on_f3_gate,20)
  self.create_subscription(String,'/f3/control_ack',lambda m:self.control_acks.append(json.loads(m.data)),20)
  self.create_subscription(String,'/f3/assistance/request',lambda m:self.assistance_events.append(json.loads(m.data)),10)
  self.create_subscription(String,'/f3/assistance/status',lambda m:setattr(self,'assistance_status',json.loads(m.data)),10)
  self.create_subscription(String,'/f3/assistance/event',lambda m:self.assistance_responses.append(json.loads(m.data)),20)
  self.assistance_retry=self.create_publisher(String,'/f3/assistance/request',10);self.assistance_complete=self.create_publisher(String,'/f3/assistance/complete',10)
  self.f3_control=self.create_publisher(String,'/f3/motion_control',20)
 def grid_diagnostic(self):
  if self.costmap is None:return None
  cm=self.costmap;m=cm.metadata;o=m.origin.position;q=m.origin.orientation
  record=dict(header_stamp=secs(cm.header.stamp),snapshot_clock=self.sim,receipt_clock=getattr(self,'costmap_received_clock',None),receipt_wall=getattr(self,'costmap_received_wall',None),frame=cm.header.frame_id,origin=[o.x,o.y,o.z],origin_orientation=[q.x,q.y,q.z,q.w],resolution=m.resolution,dimensions=[m.size_x,m.size_y],map_load_time=secs(m.map_load_time),update_time=secs(m.update_time),layer=m.layer,update_time_semantics='recorded only; does not establish consumed scan')
  try:
   tx,ty,a=planar(self.buffer.lookup_transform('map',cm.header.frame_id,Time.from_msg(cm.header.stamp)));c,s=math.cos(a),math.sin(a);cells=[]
   for iy in range(m.size_y):
    for ix in range(m.size_x):
     lx=o.x+(ix+.5)*m.resolution;ly=o.y+(iy+.5)*m.resolution;x,y=tx+c*lx-s*ly,ty+s*lx+c*ly
     if REGION[0]<=x<=REGION[1] and REGION[2]<=y<=REGION[3]:cells.append([ix,iy,int(cm.data[iy*m.size_x+ix])])
   record.update(transform_map_from_costmap=[tx,ty,a],region_cells=cells,lethal=sum(v==254 for _,_,v in cells),unknown=sum(v==255 for _,_,v in cells),blocked=sum(v>=253 for _,_,v in cells))
  except Exception as error:record['transform_error']=str(error)
  return record
 def on_f3_event(self,msg):
  event=json.loads(msg.data);kind=event['kind']
  if kind=='costmap_refresh_requested':
   if len(self.refresh_diagnostics)>=2:raise RuntimeError('bounded refresh evidence capacity')
   self.refresh_diagnostics.append(dict(request=event,before=self.grid_diagnostic(),scan_at_request=self.latest_scan_pair,post=[]))
  elif self.refresh_diagnostics:
   d=self.refresh_diagnostics[-1]
   if kind=='costmap_refresh_ack':d['ack']=event;d['scan_at_ack']=self.latest_scan_pair
   elif kind=='clearance_qualified':d['qualified']=dict(event=event,grid=self.grid_diagnostic())
   elif kind=='control_sent' and event['control']['op']=='RELEASE':d['release']=dict(event=event,grid=self.grid_diagnostic())
   elif kind=='state' and event['state'] in ('ARRIVED','FAULT_HELD','SENSING_HELD'):d['outcome']=event
 def on_costmap(self,msg):
  self.costmap_received_clock=self.sim;self.costmap_received_wall=monotonic()
  super().on_costmap(msg)
  if not getattr(self,'refresh_diagnostics',None):return
  d=self.refresh_diagnostics[-1];post=d['post'];stamp=secs(msg.header.stamp)
  if len(post)<8 and stamp>=d['request']['stamp'] and (not post or stamp-post[-1]['grid']['header_stamp']>=.15):post.append(dict(grid=self.grid_diagnostic(),scan=self.latest_scan_pair,hold=self.f3_gate['held'] if self.f3_gate else None))
 def on_modified(self,msg):
  super().on_modified(msg)
  raw=self.raw_scans.get(secs(msg.header.stamp))
  if raw is None:return
  # One latest pair, copied into at most ten bounded diagnostic snapshots.
  self.latest_scan_pair=dict(stamp=secs(msg.header.stamp),frame=msg.header.frame_id,angle_min=msg.angle_min,angle_increment=msg.angle_increment,range_min=msg.range_min,range_max=msg.range_max,raw=[float(v) if math.isfinite(v) else None for v in raw.ranges],modified=[float(v) if math.isfinite(v) else None for v in msg.ranges])
 def on_f3(self,msg):
  d=json.loads(msg.data);self.f3_status=d;self.status_by_session[d['session']]=d
 def on_f3_gate(self,msg):
  self.f3_gate={**json.loads(msg.data),'received_wall':monotonic()}
  if not self.lease_samples or self.sim-self.lease_samples[-1]['stamp']>=.09:
   if len(self.lease_samples)>=1500:raise RuntimeError('bounded lease sample capacity')
   self.lease_samples.append(dict(self.f3_gate))
 def on_odom(self,msg):
  before=len(self.samples['odom']);super().on_odom(msg)
  if len(self.samples['odom'])>before:self.samples['odom'][-1]['wall_received']=monotonic()
 def initialize_bridge(self):
  msg=PoseWithCovarianceStamped();msg.header.frame_id='map';msg.header.stamp=self.get_clock().now().to_msg();msg.pose.pose.position.x=-2.7;msg.pose.pose.position.y=-2.;msg.pose.pose.orientation.w=1.;self.initial_pub.publish(msg)
  self.wait(lambda:self.odom is not None and math.dist(self.map_pose()[:2],(-2.7,-2))<.03,5,'initial bridge pose')
  self.spin_for(.4)

def geometry_evidence():
 f=load_fixture();grid=load_map();original=catalog_path(f,'original');alternative=catalog_path(f,'alternative');box=(-.8,-.4,-2.4,-1.6)
 report=dict(fixture_sha256=hashlib.sha256((PACKAGE/'config/bridge_fixture.json').read_bytes()).hexdigest(),original=validate_path(original,grid),alternative=validate_path(alternative,grid,obstacle=box),anchors={})
 for n in f['nodes']:report['anchors'][n['id']]=validate_rotation((n['x'],n['y'],0.),math.pi,grid)
 try:validate_path(original,grid,obstacle=box)
 except ValueError:report['original_obstacle_intersection_rejected']=True
 else:raise AssertionError('original route does not meet the declared obstruction')
 return report

def wait_acceptance(events,odometry):
 """Associate one WAIT recovery by recorded identities; never use scenario truth."""
 assert events and len({e['episode_id'] for e in events})==1 and len({e['session'] for e in events})==1,'mixed or missing recovery identity'
 assert all(math.isfinite(e['stamp']) for e in events),'invalid event clock'
 assert all(a['sequence']<b['sequence'] and a['stamp']<=b['stamp'] for a,b in zip(events,events[1:])),'ambiguous event order'
 def only(rows,label):
  assert len(rows)==1,'missing or ambiguous '+label
  return rows[0]
 def key(e):
  assert type(e['generation']) is int and e['generation']>0 and e['goal_id'],'missing goal identity'
  assert e.get('actual_goal_id',e['goal_id'])==e['goal_id'],'conflicting actual Goal UUID'
  return e['generation'],e['goal_id']
 waits=[e for e in events if e['kind']=='policy_decision' and e['decision']=='WAIT']
 assert waits and len({key(e) for e in waits})==1,'missing or ambiguous C20 WAIT goal'
 wait=waits[0];goal=key(wait);session=wait['session']
 observed=[e for e in events if e['kind']=='observation_transition' and e['sequence']<wait['sequence']]
 assert observed,'missing accepted BLOCKED observation'
 blocked=observed[-1]
 assert blocked['accepted_status']=='BLOCKED' and key(blocked)==goal and blocked['observation']['valid'] and blocked['observation']['fresh'],'WAIT is not associated with accepted BLOCKED'
 accepted=[e for e in events if e['kind']=='goal_accepted' and e['accepted'] and e['sequence']<wait['sequence']]
 only([e for e in accepted if key(e)==goal],'WAIT goal acceptance')
 assert not any(e['kind']=='terminal_result' and key(e)==goal and e['sequence']<wait['sequence'] for e in events),'WAIT goal was already terminal'
 for e in accepted:
  if key(e)!=goal:assert any(t['kind']=='terminal_result' and key(t)==key(e) and t['status'] in (4,5,6) and t['sequence']<wait['sequence'] for t in events),'unresolved earlier goal'
 cancel=only([e for e in events if e['kind']=='cancel_requested' and e['sequence']>wait['sequence'] and key(e)==goal],'C20 cancellation request')
 hold=only([e for e in events if e['kind']=='hold_asserted' and wait['sequence']<e['sequence']<cancel['sequence'] and key(e)==goal],'C20 HOLD assertion')
 only([e for e in events if e['kind']=='control_sent' and e['control']['op']=='HOLD' and wait['sequence']<e['sequence']<hold['sequence'] and key(e)==goal],'C20 HOLD command')
 retired=only([e for e in events if e['kind']=='terminal_result' and e['sequence']>cancel['sequence'] and key(e)==goal],'C20 cancellation terminal result')
 assert retired['status']==5 and retired['error_code']==0,'WAIT goal did not terminate CANCELED'
 resumed=only([e for e in events if e['kind']=='goal_accepted' and e['accepted'] and e['sequence']>retired['sequence']],'continuation goal acceptance')
 resume_goal=key(resumed)
 assert resumed['kind_of_route']=='resume' and resume_goal[0]>goal[0],'invalid continuation generation'
 clearance=only([e for e in events if e['kind']=='clearance_qualified' and retired['sequence']<e['sequence']<resumed['sequence'] and key(e)==goal],'post-WAIT clearance qualification')
 assert clearance['evidence']['blocked_or_unknown_cells']==0,'occupied clearance evidence'
 observed=[e for e in events if e['kind']=='observation_transition' and e['sequence']<clearance['sequence']]
 assert observed and observed[-1]['accepted_status']=='CLEAR' and observed[-1]['observation']['valid'] and observed[-1]['observation']['fresh'],'missing accepted CLEAR'
 sent=only([e for e in events if e['kind']=='goal_sent' and e['generation']==resume_goal[0] and e['kind_of_route']=='resume' and clearance['sequence']<e['sequence']<resumed['sequence']],'validated continuation submission')
 release=only([e for e in events if e['kind']=='control_sent' and e['control']['op']=='RELEASE' and e['sequence']>wait['sequence']],'authorized continuation RELEASE')
 control=release['control']
 assert key(release)==resume_goal and control['generation']==resume_goal[0] and control['goal_id']==resume_goal[1] and control['owner']==session,'RELEASE goal/session mismatch'
 assert any(e['kind']=='path_validated' and resumed['sequence']<e['sequence']<release['sequence'] and e['kind_of_route']=='resume' and key(e)==resume_goal for e in events),'missing current-goal path validation'
 assert not any(e['kind'] in ('cancel_requested','terminal_result') and key(e)==resume_goal and resumed['sequence']<e['sequence']<release['sequence'] for e in events),'continuation retired before RELEASE'
 ack=only([e for e in events if e['kind']=='control_ack' and e['ack'].get('op')=='RELEASE' and e['ack']['sequence']==control['sequence'] and e['sequence']>release['sequence']],'RELEASE acknowledgement')
 assert key(ack)==resume_goal and ack['ack']['accepted'] and ack['ack']['owner']==session and ack['ack']['gate_epoch']==control['gate_epoch'],'invalid RELEASE acknowledgement'
 start=retired['stamp']+.15;end=ack['ack']['stamp']
 assert math.isfinite(end) and release['stamp']<=end and start<end,'invalid WAIT interval'
 # Preserve the existing .15 s stopping allowance and .01/.02 motion limits.
 # Require coverage within three existing .05 s odometry sample periods.
 assert odometry and all(math.isfinite(v[k]) for v in odometry for k in ('t','v','w')),'missing/invalid odometry'
 assert all(a['t']<b['t'] for a,b in zip(odometry,odometry[1:])),'unordered odometry'
 held=[v for v in odometry if start<=v['t']<end]
 assert len(held)>=3,'insufficient WAIT odometry'
 gaps=[b['t']-a['t'] for a,b in zip(held,held[1:])]
 assert held[0]['t']-start<=.15 and end-held[-1]['t']<=.15 and max(gaps)<=.15,'incomplete WAIT odometry coverage'
 assert all(abs(v['v'])<=.01 and abs(v['w'])<=.02 for v in held),'unauthorized motion during WAIT'
 return dict(wait_decision=wait,retired=retired,clearance_qualified=clearance,replacement_sent=sent,replacement_accepted=resumed,held_samples_checked=len(held),wait_interval=dict(episode_id=wait['episode_id'],session=session,policy_epoch=wait['data']['policy_epoch'],decision_sequence=wait['sequence'],blocked_sequence=blocked['sequence'],hold_sequence=hold['sequence'],cancel_sequence=cancel['sequence'],generation=goal[0],goal_id=goal[1],retired_at=retired['stamp'],start=start,end=end,release_requested_at=release['stamp'],release_ack_sequence=ack['sequence'],checked_samples=len(held),maximum_sample_gap=max(gaps)))

def run_case(output,case='baseline',domain=176,held_pose_x=None,wall_limit=105,request_completion=True):
 output=Path(output).resolve()
 if not any(output.is_relative_to(WORKSPACE/'results'/stage) for stage in ['f3b1','f3b2','f3b2_2','f3b2_3','f3b2_5b','f3_final']):raise ValueError('F3 output containment')
 output.mkdir(parents=True,exist_ok=True);(output/'tmp').mkdir(exist_ok=True)
 keys=['ROS_DOMAIN_ID','ROS_AUTOMATIC_DISCOVERY_RANGE','ROS_LOG_DIR','RCUTILS_COLORIZED_OUTPUT','ROS_DISTRO','TMPDIR','AMENT_PREFIX_PATH','EC601_ASSISTANCE_LEDGER'];old={k:os.environ.get(k) for k in keys}
 os.environ.update(ROS_DOMAIN_ID=str(domain),ROS_AUTOMATIC_DISCOVERY_RANGE='LOCALHOST',ROS_LOG_DIR=str(output/'roslogs'),RCUTILS_COLORIZED_OUTPUT='0',ROS_DISTRO='lyrical',TMPDIR=str(output/'tmp'),EC601_ASSISTANCE_LEDGER=str(output/'assistance-ledger.json'),AMENT_PREFIX_PATH=str(WORKSPACE/'install/ec601_recovery_f3')+':'+str(WORKSPACE/'install/ec601_obstacles')+':'+os.environ.get('AMENT_PREFIX_PATH',''))
 started=monotonic();p=None;stack=None;supervisor=None;roots=[];owned={};paused=set();logs=[];peak=0;last_measure=0.;episode=uuid.uuid4().hex
 report=dict(case=case,episode_id=episode,passed=False,errors=[],assistance_requests=0,initial_pose=[-2.7,-2.,0.],requested_held_x=held_pose_x,wall_limit=wall_limit)
 if held_pose_x is not None and (case!='wait' or not -2.65<=held_pose_x<=-2.55):raise ValueError('bounded WAIT held-pose target')
 def identity(pid):
  try:return Path(f'/proc/{pid}/stat').read_text().rpartition(')')[2].split()[19]
  except (OSError,IndexError):return None
 def descendants(pid):
  found={pid}
  try:
   for child in Path(f'/proc/{pid}/task/{pid}/children').read_text().split():found.update(descendants(int(child)))
  except OSError:pass
  return found
 def remember():
  for proc in roots:
   for pid in descendants(proc.pid):
    token=identity(pid)
    if token is not None:owned.setdefault(pid,token)
 def live(pid):return pid in owned and identity(pid)==owned[pid]
 def monitor():
  nonlocal peak,last_measure
  if monotonic()-started>wall_limit:raise TimeoutError('F3 case wall deadline')
  if stack is not None and stack.poll() is not None:raise RuntimeError('owned stack exited')
  if monotonic()-last_measure>.25:
   remember();last_measure=monotonic();rss=0
   for pid in set(owned)|{os.getpid()}:
    try:rss+=int(Path(f'/proc/{pid}/statm').read_text().split()[1])*os.sysconf('SC_PAGE_SIZE')
    except OSError:pass
   peak=max(peak,rss)
 def launch_supervisor(folder,ep):
  folder.mkdir(parents=True,exist_ok=True);log=(folder/'console.txt').open('w');logs.append(log)
  fixture='bridge-restricted-v1' if case in ('wait','request','unknown','worker_wait') else 'bridge-v1'
  args=[sys.executable,'-u','-B','-m','ec601_recovery_f3.supervisor','--episode',ep,'--output',str(folder),'--fixture',fixture]
  if folder.name=='restart' and output.is_relative_to(WORKSPACE/'results/f3b2'):args+=['--recover-state',str(output/'actor/episode_state.json')]
  proc=subprocess.Popen(args,stdout=log,stderr=subprocess.STDOUT,start_new_session=True);roots.append(proc);remember();return proc
 def await_report(proc,folder,timeout=80):
  p.wait(lambda:proc.poll() is not None and (folder/'supervisor_report.json').exists(),timeout,'owned supervisor did not terminate with evidence')
  return json.loads((folder/'supervisor_report.json').read_text())
 def pause(proc):
  remember();assert live(proc.pid);os.kill(proc.pid,signal.SIGSTOP);paused.add(proc.pid)
 def resume(pid):
  if live(pid):os.kill(pid,signal.SIGCONT)
  paused.discard(pid)
 def first_zero(at):return next(v for v in p.samples['odom'] if v['t']>=at and abs(v['v'])<=.01 and abs(v['w'])<=.02)
 try:
  report['geometry']=geometry_evidence();(output/'geometry.json').write_text(json.dumps(report['geometry'],indent=2)+'\n')
  rclpy.init(args=[]);p=EvaluationProbe(monitor);p.spin_for(.25)
  if p.get_publishers_info_by_topic('/clock'):raise RuntimeError('domain already has a clock publisher')
  log=(output/'launch.log').open('w');logs.append(log);stack=subprocess.Popen(['/opt/ros/lyrical/bin/ros2','launch',str(PACKAGE/'launch/f3.launch.py')],stdout=log,stderr=subprocess.STDOUT,start_new_session=True,env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1'});roots.append(stack);remember()
  for node in ['map_server','loopback_simulator']:
   p.lifecycle(node,1);p.lifecycle(node,3)
  p.wait(lambda:p.sim>0,4,'Loopback clock startup');p.initialize_bridge();p.wait(lambda:p.status('CLEAR'),5,'initial sensor-derived clearance')
  for node in ['collision_monitor','controller_server']:
   p.lifecycle(node,1);p.lifecycle(node,3)
  p.wait(p.action.server_is_ready,5,'real FollowPath server');p.wait(lambda:p.costmap is not None and p.f3_gate and p.f3_gate['held'],4,'held gate/costmap readiness')
  graph={topic:[x.node_name for x in p.get_publishers_info_by_topic(topic)] for topic in ['/cmd_vel_raw','/cmd_vel_validated','/cmd_vel_protected','/scan','/clock']}
  assert graph['/cmd_vel_raw']==['controller_server'] and graph['/cmd_vel_validated']==['protection_gate'] and graph['/cmd_vel_protected']==['collision_monitor'] and graph['/scan']==['obstacle_compositor']
  report['command_graph']=graph;report['startup_wall_seconds']=monotonic()-started
  actor=output/'actor';supervisor=launch_supervisor(actor,episode)
  p.wait(lambda:any(v['v']>.05 and math.dist((v['x'],v['y']),(-2.7,-2))>=.04 and (held_pose_x is None or v['x']>=held_pose_x-.035) for v in p.samples['odom']),8,'no measured original-goal motion')
  if case in ('baseline','lease','worker'):p.wait(lambda:p.f3_status and p.f3_status['episode_id']==episode and p.f3_status['state']=='NAVIGATING',5,'supervisor never reported authorized navigation')
  motion=math.dist(p.map_pose()[:2],(-2.7,-2));report['original_motion_before_obstacle']=motion
  if case in ('reroute','wait','request','unknown','worker_wait'):
   truth=p.operation('activate',x=-.6,y=-2.,length=.4,width=.8);report['ground_truth']=truth
   p.wait(lambda:p.status('BLOCKED') and p.region_costs()['lethal']>=3,4,'sensor blockage and actual costmap marking')
   report['costmap_lethal']=p.region_costs()['lethal'];pairs=[v for v in p.channels['scan_pairs'] if v['t']>=truth['changed_at'] and v['active'] and v['changed_beams']>=3]
   p.wait(lambda:bool([v for v in p.channels['scan_pairs'] if v['t']>=truth['changed_at'] and v['active'] and v['changed_beams']>=3]),2,'numerical scan injection')
   pairs=[v for v in p.channels['scan_pairs'] if v['t']>=truth['changed_at'] and v['active'] and v['changed_beams']>=3];report['scan_changed_beams']=pairs[0]['changed_beams'];report['scan_geometry_sample']=pairs[0]
   if case!='reroute':
    p.wait(lambda:p.f3_status and p.f3_status['state'] in ('WAITING','SENSING_HELD') and p.f3_status['goal'] and p.f3_status['goal']['state']=='TERMINAL',5,'WAIT never retired real original goal')
    report['wait_pose']=list(p.map_pose());report['recovery_origin']=p.f3_status['recovery_origin'];report['no_active_goal_while_waiting']=p.f3_status['goal']['state']=='TERMINAL'
    p.stopped_samples(p.sim,3)
    if case=='worker_wait':
     report['fault_at']=p.sim;report['fault_wall']=monotonic();worker=p.f3_status['worker_pid'];remember()
     if not live(worker):raise RuntimeError('WAIT worker PID ownership not confirmed')
     os.kill(worker,signal.SIGKILL)
    elif case=='request':
     p.wait(lambda:p.f3_status['state']=='ASSISTANCE_WAIT' and p.f3_status['assistance']['acknowledged_at'] is not None,28,'real 20-second C20 request/ack missing')
     request=dict(p.f3_status['assistance']['request']);report['request_elapsed']=request['initiated_at']-report['recovery_origin'];report['request']=request
     assert 20<=report['request_elapsed']<21.5
     for _ in range(3):p.assistance_retry.publish(String(data=json.dumps(request)));p.spin_for(.12)
     p.wait(lambda:p.assistance_status and p.assistance_status['records'][request['request_id']]['deliveries']>=2,2,'assistance duplicate did not reach endpoint')
     report['endpoint_logical_requests']=p.assistance_status['logical_requests'];report['duplicate_deliveries']=p.assistance_status['records'][request['request_id']]['deliveries']
     report['acknowledgements_correlated']=any(e['status']=='ACKNOWLEDGED' and e['request_id']==request['request_id'] and e['episode_id']==episode for e in p.assistance_responses)
     if request_completion:
      p.assistance_complete.publish(String(data=json.dumps({**request,'status':'COMPLETED','stamp':p.sim})))
      p.wait(lambda:p.f3_status['assistance']['completed_at'] is not None,2,'declared completion not correlated')
     p.spin_for(.4);report['held_after_ack']=p.f3_gate['held'] and p.f3_status['state']=='ASSISTANCE_WAIT';report['blocked_at_end']=p.status('BLOCKED')
     if request_completion:report['held_after_ack_and_completion']=report['held_after_ack']
     report['assistance_completed']=request_completion;p.stopped_samples(p.sim,3)
     assert report['held_after_ack'] and report['blocked_at_end'] and report['endpoint_logical_requests']==1
     supervisor.send_signal(signal.SIGINT)
    else:
     if case=='unknown':
      remember();compositors=[]
      for pid in owned:
       try:
        if live(pid) and b'ec601-compositor' in Path(f'/proc/{pid}/cmdline').read_bytes():compositors.append(pid)
       except OSError:pass
      assert len(compositors)==1,compositors
      sensor_pid=compositors[0];os.kill(sensor_pid,signal.SIGSTOP);paused.add(sensor_pid)
      p.wait(lambda:p.status('UNKNOWN') and p.f3_status['observation']=='UNKNOWN',2,'sensor loss not UNKNOWN')
      report['unknown_observed']=True;report['held_during_unknown']=p.f3_gate['held'];p.spin_for(.45)
      resume(sensor_pid);p.wait(lambda:p.status('BLOCKED') and p.f3_status['observation']=='BLOCKED',4,'fresh scan evidence did not recover')
      report['fresh_blocked_restored']=True
      p.wait(lambda:p.f3_status['state']=='WAITING' and p.f3_status['goal']['state']=='TERMINAL' and p.region_costs()['lethal']>=3,3,'fresh sensing/grid did not restore controlled WAITING')
      report['controlled_state']='WAITING';report['restored_costmap']=p.region_costs();report['no_active_goal_after_restore']=p.f3_status['goal']['state']=='TERMINAL'
      p.stopped_samples(p.sim,3);supervisor.send_signal(signal.SIGINT)
     else:
      p.wait(lambda:p.sim-report['recovery_origin']>=3,4,'bounded natural-clearance delay')
      report['private_removal']=p.operation('remove')
  elif case in ('lease','worker'):
   fault_at=p.sim;report['fault_at']=fault_at;report['fault_wall']=monotonic()
   if case=='worker':
    worker=p.f3_status['worker_pid'];remember()
    if not live(worker):raise RuntimeError('worker PID ownership not confirmed')
    os.kill(worker,signal.SIGKILL)
   else:
    owner=p.f3_status['session'];pause(supervisor)
    p.wait(lambda:p.f3_gate['held'] and p.f3_gate['reason']=='supervisor_lease_expired',2,'lease did not expire')
    report['gate_reason']=p.f3_gate['reason'];report['lease_expired_observed_wall']=p.f3_gate['received_wall'];p.stopped_samples(fault_at,3)
    report['zero_latency']=first_zero(fault_at)['t']-fault_at
    client=p.service('/protection/hold',SetBool);req=SetBool.Request();req.data=False;response=p.result(client.call_async(req));report['legacy_release_rejected']=not response.success
    rejected=p.f3_gate['rejected'];data=dict(schema_version=1,op='RELEASE',sequence=1,generation=1,goal_id='a'*32,owner=owner,gate_epoch='old-boot',stamp=p.sim);p.f3_control.publish(String(data=json.dumps(data)))
    p.wait(lambda:p.f3_gate['rejected']>rejected,2,'stale release was not rejected');report['stale_release_rejected']=True
    restart=output/'restart';new=launch_supervisor(restart,episode if output.is_relative_to(WORKSPACE/'results/f3b2') else uuid.uuid4().hex);restarted=await_report(new,restart,6)
    report['restart_held']=p.f3_gate['held'] and restarted['state']=='FAULT_HELD' and not any(e['kind']=='goal_sent' for e in restarted['events'])
    report['restart_report']=restarted;resume(supervisor.pid)
  actor_report=await_report(supervisor,actor,75 if case=='reroute' else 38 if case in ('wait','unknown') else 35);report['supervisor']=actor_report
  p.stopped_samples(p.sim,3)
  if case in ('baseline','reroute','wait'):
   assert actor_report['state']=='ARRIVED',actor_report['reason']
   events=actor_report['events'];arrivals=[e for e in events if e['kind']=='terminal_result' and e['status']==4 and e['error_code']==0];assert arrivals
   report['arrival']=arrivals[-1];goal=(1.5,-2.,-math.pi/2 if case=='reroute' else 0.)
   final=p.map_pose();report['final_pose']=list(final);report['position_error'],report['heading_error']=pose_error(final,goal);assert report['position_error']<=.15 and report['heading_error']<=math.radians(10)
   report['measured_motion']=max(math.dist((v['x'],v['y']),(-2.7,-2)) for v in p.samples['odom'])
   active=[{v['goal_id'] for v in s['entries'] if v['status'] in (1,2,3)} for s in p.status_records];report['max_active_goals']=max(map(len,active),default=0);assert report['max_active_goals']==1
   report['blocked_observations']=sum(v['status']=='BLOCKED' for v in p.channels['observations'])
   if case=='baseline':assert report['blocked_observations']==0
   elif case=='reroute':
    report['policy_decision']=next(e for e in events if e['kind']=='policy_decision');assert report['policy_decision']['decision']=='REROUTE'
    report['retired']=next(e for e in events if e['kind']=='terminal_result' and e['kind_of_route']=='original');report['replacement_sent']=next(e for e in events if e['kind']=='goal_sent' and e['kind_of_route']=='alternative');report['replacement_accepted']=next(e for e in events if e['kind']=='goal_accepted' and e['kind_of_route']=='alternative' and e['accepted'])
    assert report['retired']['status']==5 and report['retired']['sequence']<report['replacement_sent']['sequence']<report['replacement_accepted']['sequence']
    samples=[v for v in p.samples['odom'] if v['t']>=report['replacement_accepted']['stamp']];route=report['replacement_sent']['execution_points']
    report['max_y']=max(v['y'] for v in samples);report['max_corridor_error']=max(corridor_error((v['x'],v['y']),route) for v in samples)
    report['forbidden_footprint_entries']=sum(polygons_intersect(footprint((v['x'],v['y'],v['yaw'])),rectangle(REGION)) for v in p.samples['odom'] if v['t']>=report['ground_truth']['changed_at'])
    assert report['max_y']>-.35 and report['max_corridor_error']<=.35 and report['forbidden_footprint_entries']==0
   if case=='wait':
    report.update(wait_acceptance(events,p.samples['odom']))
    report['actual_resume_time']=report['arrival']['stamp']-report['replacement_accepted']['stamp']
    assert actor_report['assistance_requests']==0
   motion_start=next(e['stamp'] for e in events if e['kind']=='goal_accepted' and e['accepted']);report['actual_total_goal_time']=report['arrival']['stamp']-motion_start
   if case=='reroute':report['actual_alternative_time']=report['arrival']['stamp']-report['replacement_accepted']['stamp']
  elif case=='unknown':
   report['wait_decision']=next(e for e in actor_report['events'] if e['kind']=='policy_decision' and e['decision']=='WAIT')
   active=[{v['goal_id'] for v in entry['entries'] if v['status'] in (1,2,3)} for entry in p.status_records];report['max_active_goals']=max(map(len,active),default=0)
   assert actor_report['state']=='WAITING' and report['no_active_goal_after_restore'] and report['max_active_goals']==1 and actor_report['assistance_requests']==0
   assert sum(e['kind']=='control_sent' and e['control']['op']=='RELEASE' for e in actor_report['events'])==1
  elif case=='request':
   report['wait_decision']=next(e for e in actor_report['events'] if e['kind']=='policy_decision' and e['decision']=='WAIT')
   report['request_decision']=next(e for e in actor_report['events'] if e['kind']=='policy_decision' and e['decision']=='REQUEST')
   assert actor_report['state']=='ASSISTANCE_WAIT' and actor_report['assistance_requests']==1 and actor_report['outcome']['unresolved'] is None
  else:
   if case=='worker_wait':report['wait_decision']=next(e for e in actor_report['events'] if e['kind']=='policy_decision' and e['decision']=='WAIT')
   assert actor_report['state']=='FAULT_HELD',actor_report['reason'];report['final_state']=actor_report['state'];report['policy_decisions']=sum(e['kind']=='policy_decision' for e in actor_report['events']);report['zero_latency']=first_zero(report['fault_at'])['t']-report['fault_at'];report['zero_latency_wall']=first_zero(report['fault_at'])['wall_received']-report['fault_wall'];assert report['zero_latency']<=.6
   if case=='lease':assert report['restart_held'] and report['legacy_release_rejected'] and report['stale_release_rejected']
   elif case=='worker':assert report['policy_decisions']==0
  report['passed']=True
 except Exception as error:
  report['errors'].append(type(error).__name__+': '+str(error));(output/'traceback.txt').write_text(traceback.format_exc())
 finally:
  for pid in list(paused):resume(pid)
  if p:
   try:
    client=p.service('/protection/hold',SetBool);request=SetBool.Request();request.data=True
    if client.service_is_ready():p.result(client.call_async(request),1)
   except Exception:pass
  for proc in roots[1:]:
   if proc.poll() is None:
    proc.send_signal(signal.SIGINT)
    try:proc.wait(timeout=4)
    except subprocess.TimeoutExpired:proc.terminate();proc.wait(timeout=2)
  errors=[]
  if p:
   if p.costmap is not None:
    cm=p.costmap;m=cm.metadata
    report['last_costmap']=dict(stamp=cm.header.stamp.sec+cm.header.stamp.nanosec/1e9,frame=cm.header.frame_id,size_x=m.size_x,size_y=m.size_y,resolution=m.resolution,origin=[m.origin.position.x,m.origin.position.y],data=list(cm.data))
   for node in ['controller_server','collision_monitor','loopback_simulator','map_server']:
    try:
     if p.states.get(node)==3:p.lifecycle(node,4)
     if p.states.get(node)==2:p.lifecycle(node,2)
     if p.states.get(node)==1:p.lifecycle(node,5)
    except Exception as error:errors.append(node+': '+str(error))
   report['refresh_diagnostics']=p.refresh_diagnostics;report['final_grid_diagnostic']=p.grid_diagnostic();report['lease_samples']=p.lease_samples;report['assistance_requests']=len({e['request_id'] for e in p.assistance_events});report['assistance_events']=p.assistance_events;report['assistance_responses']=p.assistance_responses;report['assistance_endpoint']=p.assistance_status
   report['channels']=p.channels;report['odometry']=p.samples['odom'];report['action_status']=p.status_records;report['lifecycle_states']=p.states
  forced=[]
  if stack:
   remember()
   if stack.poll() is None:
    stack.send_signal(signal.SIGINT)
    try:stack.wait(timeout=5)
    except subprocess.TimeoutExpired:stack.terminate();stack.wait(timeout=2)
  for pid in owned:
   if live(pid):
    try:os.kill(pid,signal.SIGKILL);forced.append(pid)
    except ProcessLookupError:pass
  report['cleanup']=dict(owned_start_ticks=owned,forced_kills=forced,unreaped=[pid for pid in owned if live(pid)],lifecycle_errors=errors)
  report['passed']=report['passed'] and not forced and not report['cleanup']['unreaped'] and not errors
  if p:p.destroy_node()
  if rclpy.ok():rclpy.shutdown()
  for log in logs:log.close()
  for k,v in old.items():
   if v is None:os.environ.pop(k,None)
   else:os.environ[k]=v
  report['wall_seconds']=monotonic()-started;report['peak_aggregate_rss_bytes']=peak
  (output/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
 return report

def run_batch(output):
 output=Path(output);output.mkdir(parents=True,exist_ok=True);start=monotonic();cases={}
 for case in ['baseline','reroute','lease','worker']:
  if monotonic()-start>250:raise TimeoutError('bounded F3 batch deadline')
  cases[case]=run_case(output/case,case)
  if not cases[case]['passed']:break
 report=dict(passed=len(cases)==4 and all(c['passed'] for c in cases.values()),cases=cases,wall_seconds=monotonic()-start)
 (output/'batch.json').write_text(json.dumps({k:v if k!='cases' else {name:{x:c[x] for x in ['passed','errors','wall_seconds']} for name,c in v.items()} for k,v in report.items()},indent=2)+'\n');return report

def run_b2_batch(output):
 output=Path(output);output.mkdir(parents=True,exist_ok=True);start=monotonic();cases={}
 for case in ['wait','request','unknown','worker_wait']:
  if monotonic()-start>250:raise TimeoutError('bounded B2 batch deadline')
  cases[case]=run_case(output/case,case,177)
  if not cases[case]['passed']:break
 report=dict(passed=len(cases)==4 and all(c['passed'] for c in cases.values()),cases=cases,wall_seconds=monotonic()-start)
 (output/'batch.json').write_text(json.dumps({k:v if k!='cases' else {name:{x:c[x] for x in ['passed','errors','wall_seconds']} for name,c in v.items()} for k,v in report.items()},indent=2)+'\n');return report

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);parser.add_argument('--case',choices=['baseline','reroute','lease','worker','wait','request','unknown','worker_wait','all','b2'],default='all');parser.add_argument('--domain',type=int,default=176);parser.add_argument('--held-pose-x',type=float);parser.add_argument('--wall-limit',type=float,default=105);args=parser.parse_args()
 report=run_b2_batch(args.output) if args.case=='b2' else run_batch(args.output) if args.case=='all' else run_case(args.output,args.case,args.domain,args.held_pose_x,args.wall_limit)
 print(json.dumps({k:v for k,v in report.items() if k in ['passed','errors','wall_seconds','case']},indent=2));raise SystemExit(0 if report['passed'] else 1)
if __name__=='__main__':main()
