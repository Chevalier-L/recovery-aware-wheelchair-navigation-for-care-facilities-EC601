"""Bounded real ROS integration checks, with separate truth/sensor/protection evidence."""
from os import environ
import argparse
from copy import deepcopy
import json
import math
import os
from pathlib import Path
import signal
import subprocess
from time import monotonic
import traceback
import uuid
import rclpy
from rclpy.qos import qos_profile_sensor_data
from rclpy.time import Time
from geometry_msgs.msg import PointStamped, TwistStamped, PoseStamped
from nav_msgs.msg import Path as NavigationPath
from visualization_msgs.msg import Marker
from sensor_msgs.msg import LaserScan
from std_msgs.msg import String
from std_srvs.srv import SetBool, Trigger
from nav2_msgs.msg import Costmap, CollisionMonitorState
from ec601_loopback.probe import Probe, seconds
from .geometry import compose_ranges, validate_rectangle
from .nodes import LATCHED, REGION, planar

WORKSPACE=Path(environ['EC601_WORKSPACE_ROOT'] + '/ros2_f2_loopback_ws')
PACKAGE=WORKSPACE/'src/ec601_obstacles'

class ObstacleProbe(Probe):
 def __init__(self,monitor):
  super().__init__(monitor)
  # Remove the old harness manual publisher. No velocity publisher in this runner.
  self.destroy_publisher(self.command_pub)
  self.create_subscription(TwistStamped,'/cmd_vel_protected',self.on_command,10)
  self.channels={k:[] for k in ['truth','observations','health','gate','monitor','raw_commands','validated_commands','protected_commands','scan_pairs','costmap']}
  self.truth=None;self.observation=None;self.gate=None;self.health=None;self.costmap=None;self.raw_scans={};self.acks={};self.monitor_state=None
  self.route_pub=self.create_publisher(NavigationPath,'/demo/path',LATCHED);self.trajectory_pub=self.create_publisher(NavigationPath,'/demo/trajectory',LATCHED);self.marker_pub=self.create_publisher(Marker,'/demo/status',10);self.trajectory=NavigationPath();self.trajectory.header.frame_id='map';self.last_trajectory=0.
  self.cmd=self.create_publisher(String,'/scenario/command',10);self.click=self.create_publisher(PointStamped,'/clicked_point',10)
  self.create_subscription(String,'/scenario/state',self.on_truth,LATCHED)
  self.create_subscription(String,'/scenario/ack',lambda m:self.acks.update({json.loads(m.data).get('request_id'):json.loads(m.data)}),10)
  for topic,key,attr in [('/observation','observations','observation'),('/scan/health','health','health'),('/protection/status','gate','gate')]:
   self.create_subscription(String,topic,lambda m,k=key,a=attr:self.record_json(m,k,a),10)
  self.create_subscription(CollisionMonitorState,'/collision_monitor_state',self.on_monitor,10)
  for topic,key in [('/cmd_vel_raw','raw_commands'),('/cmd_vel_validated','validated_commands'),('/cmd_vel_protected','protected_commands')]:
   self.create_subscription(TwistStamped,topic,lambda m,k=key:self.record(k,dict(t=seconds(m.header.stamp),received=self.sim,frame=m.header.frame_id,v=m.twist.linear.x,w=m.twist.angular.z)),10)
  self.create_subscription(LaserScan,'/scan_raw',self.on_raw,qos_profile_sensor_data)
  self.create_subscription(LaserScan,'/scan',self.on_modified,qos_profile_sensor_data)
  self.create_subscription(Costmap,'/local_costmap/costmap_raw',self.on_costmap,LATCHED)
 def record(self,key,value):
  if len(self.channels[key])>=4500:raise RuntimeError('bounded '+key+' log capacity')
  self.channels[key].append(value)
 def record_json(self,msg,key,attr):
  d=json.loads(msg.data);d['received']=self.sim;setattr(self,attr,d);self.record(key,d)
  if key in ('observations','gate'):
   m=Marker();m.header.frame_id='map';m.header.stamp=self.get_clock().now().to_msg();m.ns=key;m.id=0;m.type=Marker.TEXT_VIEW_FACING;m.pose.orientation.w=1.;m.pose.position.x=-1.5;m.pose.position.y=-.5 if key=='observations' else 0.;m.pose.position.z=.3;m.scale.z=.18;m.color.a=1.;m.color.r=1.;m.color.g=.8
   m.text=(d['status']+': '+d['reason']) if key=='observations' else ('HOLD ' if d['hold'] else 'RELEASED ')+d['reason']
   self.marker_pub.publish(m)
 def on_odom(self,msg):
  super().on_odom(msg)
  if not hasattr(self,'trajectory') or self.sim-self.last_trajectory<.2:return
  try:x,y,a=self.map_pose()
  except Exception:return
  pose=PoseStamped();pose.header.frame_id='map';pose.header.stamp=msg.header.stamp;pose.pose.position.x=x;pose.pose.position.y=y;pose.pose.orientation.z=math.sin(a/2);pose.pose.orientation.w=math.cos(a/2)
  self.trajectory.poses.append(pose);self.trajectory.poses=self.trajectory.poses[-400:];self.trajectory.header.stamp=msg.header.stamp;self.trajectory_pub.publish(self.trajectory);self.last_trajectory=self.sim
 def initialize(self):
  self.trajectory.poses=[]
  return super().initialize()
 def send(self,request):
  self.route_pub.publish(request.path)
  return super().send(request)
 def on_truth(self,msg):
  d=json.loads(msg.data)
  if self.truth is None or d['revision']!=self.truth['revision']:self.record('truth',dict(received=self.sim,**d))
  self.truth=d
 def on_monitor(self,msg):
  d=dict(t=self.sim,action_type=msg.action_type,polygon=msg.polygon_name);self.monitor_state=d;self.record('monitor',d)
 def on_raw(self,msg):
  self.raw_scans[seconds(msg.header.stamp)]=msg
  while len(self.raw_scans)>20:self.raw_scans.pop(next(iter(self.raw_scans)))
 def on_modified(self,msg):
  stamp=seconds(msg.header.stamp)
  raw=self.raw_scans.get(stamp)
  if raw is None:return
  try:pose=planar(self.buffer.lookup_transform('map',msg.header.frame_id,Time.from_msg(msg.header.stamp)))
  except Exception:return
  truth=self.truth
  box=validate_rectangle(truth['x'],truth['y'],truth['length'],truth['width']) if truth and truth['active'] else None
  expected=compose_ranges(raw.ranges,raw.angle_min,raw.angle_increment,pose,box,raw.range_min,raw.range_max)
  diffs=[abs(a-b) for a,b in zip(msg.ranges,expected) if math.isfinite(a) and math.isfinite(b)]
  changed=[i for i,(a,b) in enumerate(zip(raw.ranges,msg.ranges)) if a!=b]
  self.record('scan_pairs',dict(t=stamp,raw_stamp=seconds(raw.header.stamp),modified_stamp=stamp,revision=truth['revision'] if truth else None,active=bool(box),changed_beams=len(changed),max_geometry_error=max(diffs,default=0),metadata_equal=raw.header==msg.header and raw.angle_min==msg.angle_min and raw.angle_max==msg.angle_max and raw.angle_increment==msg.angle_increment and raw.range_min==msg.range_min and raw.range_max==msg.range_max and raw.time_increment==msg.time_increment and raw.scan_time==msg.scan_time,first_changed=None if not changed else dict(index=changed[0],raw=raw.ranges[changed[0]],modified=msg.ranges[changed[0]],expected=expected[changed[0]]),pose=list(pose),forward_beam=dict(index=round(-raw.angle_min/raw.angle_increment),raw=float(raw.ranges[round(-raw.angle_min/raw.angle_increment)]) if math.isfinite(raw.ranges[round(-raw.angle_min/raw.angle_increment)]) else None,modified=float(msg.ranges[round(-raw.angle_min/raw.angle_increment)]) if math.isfinite(msg.ranges[round(-raw.angle_min/raw.angle_increment)]) else None,expected_front_distance=(truth['x']-truth['length']/2-pose[0])/math.cos(pose[2]) if box and abs(pose[2])<.01 else None)))
 def on_costmap(self,msg):
  self.costmap=msg
  try:self.record('costmap',dict(t=self.sim,stamp=seconds(msg.header.stamp),**self.region_costs()))
  except Exception:pass
 def region_costs(self):
  m=self.costmap
  if m is None:return dict(lethal=-1,free=0,static_lethal=0,marked_positions=[])
  tf=self.buffer.lookup_transform('map',m.header.frame_id,Time());tx,ty,a=planar(tf);res=m.metadata.resolution;origin=m.metadata.origin.position
  lethal=free=static=0;positions=[]
  for iy in range(m.metadata.size_y):
   for ix in range(m.metadata.size_x):
    x0=origin.x+(ix+.5)*res;y0=origin.y+(iy+.5)*res
    x=tx+math.cos(a)*x0-math.sin(a)*y0;y=ty+math.sin(a)*x0+math.cos(a)*y0
    value=m.data[iy*m.metadata.size_x+ix]
    if -.95<=x<=-.25 and -2.7<=y<=-1.3:
     if value==254:lethal+=1;positions.append([round(x,3),round(y,3)])
     if value==0:free+=1
    if -2.5<=x<=-1.5 and -4.95<=y<=-4.8 and value==254:static+=1
  return dict(lethal=lethal,free=free,static_lethal=static,marked_positions=positions)
 def operation(self,op,**kwargs):
  rid=uuid.uuid4().hex;msg=String(data=json.dumps(dict(op=op,request_id=rid,**kwargs)))
  self.wait(lambda:self.cmd.get_subscription_count()>0,3,'scenario command subscriber')
  self.cmd.publish(msg);self.wait(lambda:rid in self.acks,3,'scenario ack');ack=self.acks.pop(rid)
  if not ack['ok']:raise ValueError(ack['reason'])
  revision=ack['state']['revision'];self.wait(lambda:self.truth and self.truth['revision']==revision,2,'scenario state revision')
  return deepcopy(ack['state'])
 def hold(self,value):
  c=self.service('/protection/hold',SetBool);self.wait(c.service_is_ready,3,'HOLD service');req=SetBool.Request();req.data=value;res=self.result(c.call_async(req))
  if not res.success:raise RuntimeError('HOLD release refused: '+res.message)
 def drop_tf(self,value):
  c=self.service('/fixture/drop_map_tf',SetBool);self.wait(c.service_is_ready,3,'TF fixture service');req=SetBool.Request();req.data=value;assert self.result(c.call_async(req)).success
 def status(self,status):return self.observation is not None and self.observation['status']==status and self.sim-self.observation['observed_at']<.4 if status!='UNKNOWN' else self.observation is not None and self.observation['status']=='UNKNOWN'
 def reset(self):
  self.hold(True);self.operation('remove');self.initialize();self.spin_for(.5)
  self.wait(lambda:self.status('CLEAR') and self.health and self.health['valid'],4,'clear fresh sensor readiness')
 def moving(self):
  self.reset();self.hold(False);mark=len(self.samples['odom']);handle=self.send(self.request('cancel'));assert handle.accepted
  self.wait(lambda:any(v['v']>.05 and v['x']>-1.83 for v in self.samples['odom'][mark:]),4,'protected motion did not start')
  return handle
 def cancel(self,handle,fault=False):
  res=self.result(handle.cancel_goal_async());terminal=self.await_terminal(handle,5)
  if fault:
   assert terminal.status in (5,6)
   if terminal.status==6:assert terminal.result.error_code!=0
  else:assert res.return_code==0 and terminal.status==5
  return dict(status=terminal.status,error_code=terminal.result.error_code,error_msg=terminal.result.error_msg,cancel_return_code=res.return_code,goal_id=self.goal_id)
 def fault_stop(self,since):
  self.wait(lambda:self.gate and self.gate['hold'] and self.gate['stamp']>=since,2,'protection did not hold')
  self.wait(lambda:self.status('UNKNOWN'),2,'no UNKNOWN after unavailable sensing')
  window=self.stopped_samples(since,3)
  return dict(unknown=deepcopy(self.observation),gate=deepcopy(self.gate),stopped_at=self.sim,stationary_window=window)

def run_suite(output,case='all',domain=174,manual_seconds=0,rviz=False):
 output=Path(output).resolve()
 if not output.is_relative_to(WORKSPACE/'results/f2l3'):raise ValueError('F2-L3 results containment')
 output.mkdir(parents=True,exist_ok=True);(output/'tmp').mkdir(exist_ok=True)
 keys=['ROS_DOMAIN_ID','ROS_AUTOMATIC_DISCOVERY_RANGE','ROS_LOG_DIR','RCUTILS_COLORIZED_OUTPUT','ROS_DISTRO','TMPDIR','AMENT_PREFIX_PATH'];old={k:os.environ.get(k) for k in keys}
 os.environ.update(ROS_DOMAIN_ID=str(domain),ROS_AUTOMATIC_DISCOVERY_RANGE='LOCALHOST',ROS_LOG_DIR=str(output/'roslogs'),RCUTILS_COLORIZED_OUTPUT='0',ROS_DISTRO='lyrical',TMPDIR=str(output/'tmp'),AMENT_PREFIX_PATH=str(WORKSPACE/'install/ec601_obstacles')+':'+os.environ.get('AMENT_PREFIX_PATH',''))
 proc=None;p=None;owned={};peak=0;started=monotonic();last_measure=0.;paused=set();log=None
 report=dict(passed=False,case=case,cases={},errors=[],synthetic=True,physical_safety_validated=False)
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
  if proc:
   for pid in descendants(proc.pid):
    token=identity(pid)
    if token is not None:owned.setdefault(pid,token)
 def live(pid):return owned.get(pid) is not None and identity(pid)==owned[pid]
 def monitor():
  nonlocal peak,last_measure
  if monotonic()-started>275:raise TimeoutError('bounded suite deadline')
  if proc and proc.poll() is not None:raise RuntimeError('owned launch exited')
  if monotonic()-last_measure>.25:
   remember();last_measure=monotonic();rss=0
   for pid in set(owned)|{os.getpid()}:
    try:rss+=int(Path(f'/proc/{pid}/statm').read_text().split()[1])*os.sysconf('SC_PAGE_SIZE')
    except OSError:pass
   peak=max(peak,rss)
 def pause(executable):
  remember();matches=[]
  for pid in owned:
   if not live(pid):continue
   try:args=Path(f'/proc/{pid}/cmdline').read_bytes().replace(b'\0',b' ').decode()
   except OSError:continue
   if executable in args and 'ros2 launch' not in args:matches.append(pid)
  if len(matches)!=1:raise RuntimeError('ambiguous owned fault target: '+str(matches))
  pid=matches[0];os.kill(pid,signal.SIGSTOP);paused.add(pid);return pid
 def resume(pid):
  if live(pid):os.kill(pid,signal.SIGCONT)
  paused.discard(pid)
 try:
  rclpy.init(args=[]);p=ObstacleProbe(monitor);p.spin_for(.25)
  if p.get_publishers_info_by_topic('/clock'):raise RuntimeError('another clock publisher in isolated domain')
  log=(output/'launch.log').open('w');proc=subprocess.Popen(['/opt/ros/lyrical/bin/ros2','launch',str(PACKAGE/'launch/obstacles.launch.py'),*(['loopback_tf_topic:=/tf_loopback','tf_relay:=true'] if not manual_seconds else []),*(['rviz:=true'] if rviz else [])],stdout=log,stderr=subprocess.STDOUT,start_new_session=True,env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1'});remember()
  for node in ['map_server','loopback_simulator']:
   p.lifecycle(node,1);p.lifecycle(node,3)
  p.wait(lambda:p.sim>0,4,'clock');p.initialize()
  p.wait(lambda:p.status('CLEAR') and p.scan is not None,5,'scan/observation readiness')
  for node in ['collision_monitor','controller_server']:
   p.lifecycle(node,1);p.lifecycle(node,3)
  p.wait(p.action.server_is_ready,5,'real controller unavailable');p.wait(lambda:p.costmap is not None,4,'numerical costmap unavailable')
  report['startup_wall_seconds']=monotonic()-started
  pubs=p.get_publishers_info_by_topic('/cmd_vel_protected');subs=p.get_subscriptions_info_by_topic('/cmd_vel_protected')
  report['command_graph']=dict(protected_publishers=[v.node_name for v in pubs],protected_subscribers=[v.node_name for v in subs],raw_publishers=[v.node_name for v in p.get_publishers_info_by_topic('/cmd_vel_raw')])
  assert len(pubs)==1 and pubs[0].node_name=='collision_monitor'
  assert any(v.node_name=='loopback_simulator' for v in subs)
  if manual_seconds:
   p.reset();p.hold(False);handle=p.send(p.request('cancel'));terminal_future=handle.get_result_async();print('READY domain',domain,'bounded manual FollowPath; Ctrl-C ends owned processes',flush=True)
   p.spin_for(min(manual_seconds,80));p.hold(True)
   if p.active:
    if terminal_future.done():report['manual_action_status']=p.await_terminal(handle,2).status
    else:
     p.result(handle.cancel_goal_async());report['manual_action_status']=p.await_terminal(handle,3).status
   report['cases']['manual']=dict(passed=True)
  else:
   if case in ('all','baseline'):
    p.reset();p.hold(False);start=p.sim;report['cases']['baseline']=p.navigation('straight',output)
    pairs=[v for v in p.channels['scan_pairs'] if v['t']>=start]
    obs=[v for v in p.channels['observations'] if v['published_at']>=start]
    assert pairs and all(v['changed_beams']==0 and v['metadata_equal'] for v in pairs)
    assert not any(v['status']=='BLOCKED' for v in obs)
    report['cases']['baseline']['raw_modified_agree']=True
   if case in ('all','obstacle'):
    handle=p.moving();truth=p.operation('activate');t=truth['changed_at']
    p.wait(lambda:any(v['t']>=t and v['active'] and v['changed_beams']>=3 for v in p.channels['scan_pairs']),3,'no numerical injected scan')
    p.wait(lambda:p.status('BLOCKED'),3,'sensor-only blockage missing')
    observation=deepcopy(p.observation)
    p.wait(lambda:p.region_costs()['lethal']>=5,3,'costmap failed marking');marked=p.region_costs();mark_t=p.sim
    p.wait(lambda:p.monitor_state and p.monitor_state['action_type']==1,2,'installed Collision Monitor STOP missing')
    p.wait(lambda:p.gate and p.gate['hold'],2,'STOP did not latch HOLD')
    decision=deepcopy(next(v for v in p.channels['gate'] if v['stamp']>=t and v['hold'] and v['reason']=='collision_monitor_stop'));window=p.stopped_samples(t,3);stopconfirmed=p.sim
    protected=[v for v in p.channels['protected_commands'] if v['received']>=t]
    zero=next(v for v in protected if abs(v['v'])<.001 and abs(v['w'])<.001)
    odoms=[v for v in p.samples['odom'] if v['t']>=t]
    first_zero=next(v for v in odoms if abs(v['v'])<=.01 and abs(v['w'])<=.02)
    detection_pose=min(odoms,key=lambda v:abs(v['t']-observation['observed_at']))
    residual=max(v['x'] for v in odoms)-detection_pose['x']
    assert max(v['x']+.57 for v in odoms)<REGION[0], 'footprint entered critical region'
    pairs=[v for v in p.channels['scan_pairs'] if v['t']>=t and v['active']]
    assert pairs and max(v['max_geometry_error'] for v in pairs)<2e-5
    assert marked['static_lethal']>5,'static wall disappeared'
    clearance=p.operation('remove');ct=clearance['changed_at']
    p.wait(lambda:p.status('CLEAR') and p.observation['observed_at']>=ct,3,'no sensor-derived clearing')
    clear_obs=deepcopy(p.observation)
    p.wait(lambda:p.region_costs()['lethal']==0,3,'temporary lethal costmap cells stale');clear_t=p.sim;cleared=p.region_costs()
    p.wait(lambda:any(v['t']>=ct and not v['active'] and v['changed_beams']==0 for v in p.channels['scan_pairs']),2,'background not restored')
    p.spin_for(.7);assert p.gate['hold'];assert abs(p.odom.twist.twist.linear.x)<.01
    action=p.cancel(handle)
    report['cases']['obstacle']=dict(passed=True,truth=truth,observation=observation,stop_decision=decision,zero_protected=zero,zero_odometry=first_zero,stabilized_at=stopconfirmed,residual_after_observation_m=residual,mark_latency=next(v['t'] for v in p.channels['costmap'] if v['t']>=t and v['lethal']>=5)-t,marked=marked,clear_truth=clearance,clear_observation=clear_obs,clear_latency=next(v['t'] for v in p.channels['costmap'] if v['t']>=ct and v['lethal']==0)-ct,cleared=cleared,geometry_sample=pairs[0],max_geometry_error=max(v['max_geometry_error'] for v in pairs),first_injected_scan_at=pairs[0]['t'],activation_to_zero_odom=first_zero['t']-t,residual_after_activation_m=max(v['x'] for v in odoms)-odoms[0]['x'],action=action,no_auto_resume=True)
    repeated=[]
    for i in range(2):
     state=p.operation('activate',x=-.6+i*.05);at=state['changed_at'];p.wait(lambda:p.status('BLOCKED') and p.region_costs()['lethal']>=5,3,'repeat marking')
     mt=p.sim;state=p.operation('remove');rt=state['changed_at'];p.wait(lambda:p.status('CLEAR') and p.region_costs()['lethal']==0,3,'repeat clearing')
     repeated.append(dict(activate_revision=state['revision']-1,remove_revision=state['revision'],mark_latency=mt-at,clear_latency=p.sim-rt))
    report['cases']['repeated']=dict(passed=True,cycles=repeated)
    # Click validation does not use any velocity publisher.
    revision=p.truth['revision'];msg=PointStamped();msg.header.frame_id='missing_click_frame';msg.header.stamp=p.get_clock().now().to_msg();msg.point.x=0.;p.click.publish(msg)
    p.wait(lambda:'click' in p.acks,2,'click error ack');assert not p.acks.pop('click')['ok'] and p.truth['revision']==revision
    msg.header.frame_id='map';msg.point.x=8.;msg.header.stamp=p.get_clock().now().to_msg();p.click.publish(msg);p.wait(lambda:'click' in p.acks,2,'bounds error ack');assert not p.acks.pop('click')['ok']
    # Reject stale and nonfinite points, then verify a valid point in odom.
    msg.header.frame_id='map';msg.header.stamp.sec=0;msg.header.stamp.nanosec=0;msg.point.x=0.;p.click.publish(msg);p.wait(lambda:'click' in p.acks,2,'stale click ack');assert not p.acks.pop('click')['ok']
    msg.header.stamp=p.get_clock().now().to_msg();msg.point.x=math.nan;p.click.publish(msg);p.wait(lambda:'click' in p.acks,2,'nonfinite click ack');assert not p.acks.pop('click')['ok']
    tf=p.buffer.lookup_transform('map','odom',Time());tx,ty,angle=planar(tf)
    msg.header.frame_id='odom';msg.header.stamp=tf.header.stamp;msg.point.x=math.cos(angle)*(-.6-tx)+math.sin(angle)*(-2-ty);msg.point.y=-math.sin(angle)*(-.6-tx)+math.cos(angle)*(-2-ty)
    p.click.publish(msg);p.wait(lambda:'click' in p.acks,2,'transformed click ack');ack=p.acks.pop('click');assert ack['ok'] and abs(ack['state']['x']+.6)<.02 and abs(ack['state']['y']+2)<.02
    p.wait(lambda:p.truth['revision']==ack['state']['revision'],2,'clicked revision')
    moved=p.operation('move',x=-.55,y=-2.);assert moved['active'] and moved['obstacle_id']=='rectangle-1'
    query=p.service('/scenario/query',Trigger);p.wait(query.service_is_ready,2,'query service');queried=p.result(query.call_async(Trigger.Request()));assert queried.success and json.loads(queried.message)['revision']==moved['revision']
    before=p.truth['revision']
    try:p.operation('activate',length=-1);raise AssertionError('invalid dimensions accepted')
    except ValueError:pass
    assert p.truth['revision']==before
    p.operation('remove');p.wait(lambda:p.status('CLEAR') and p.region_costs()['lethal']==0,3,'clicked object clearing')
    report['cases']['click_validation']=dict(passed=True,checks=['absent_frame','out_of_bounds','zero_stamp','nonfinite','odom_to_map_transform','move','query','invalid_dimensions'])
   if case in ('all','faults'):
    handle=p.moving();t=p.sim;pid=pause('/lib/ec601_obstacles/ec601-compositor')
    try:result=p.fault_stop(t)
    finally:resume(pid)
    result.update(passed=True,action=p.cancel(handle,fault=True),fault_at=t);report['cases']['sensor_loss']=result
    p.wait(lambda:p.status('CLEAR'),4,'sensor recovery')
    handle=p.moving();t=p.sim;p.drop_tf(True)
    try:result=p.fault_stop(t)
    finally:p.drop_tf(False)
    result.update(passed=True,action=p.cancel(handle,fault=True),fault_at=t,method='test-only relay withholds actual map->odom TF; scans and odom->base_link continue');report['cases']['tf_loss']=result
    p.wait(lambda:p.status('CLEAR'),4,'TF recovery')
    handle=p.moving();t=p.sim;pid=pause('/lib/nav2_controller/controller_server')
    try:
     p.wait(lambda:p.gate['hold'] and p.gate['reason'].startswith('command:'),2,'controller loss not detected')
     window=p.stopped_samples(t,3);result=dict(passed=True,fault_at=t,gate=deepcopy(p.gate),stopped_at=p.sim,stationary_window=window)
    finally:resume(pid)
    result['action']=p.cancel(handle,fault=True);report['cases']['controller_loss']=result
    handle=p.moving();t=p.sim;startpose=p.map_pose();pid=pause('/lib/ec601_obstacles/ec601-gate')
    try:
     p.wait(lambda:abs(p.odom.twist.twist.linear.x)<.01 and p.sim-t>.7,3,'Loopback watchdog failed after protection process loss')
     window=p.stopped_samples(t,3);last=[v for v in p.channels['protected_commands'] if v['received']>=t-.15]
     nonzero=[v for v in last if abs(v['v'])>.05];firststop=next(v for v in p.samples['odom'] if v['t']>=t and abs(v['v'])<.01)
     result=dict(passed=True,fault_at=t,last_nonzero_protected=nonzero[-1] if nonzero else None,zero_odometry=firststop,stabilized_at=p.sim,residual_m=p.map_pose()[0]-startpose[0],stationary_window=window,explicit_zero_after_loss=any(abs(v['v'])<.001 for v in last if v['received']>t+.1),limitation='Collision Monitor is input-driven; no guaranteed zero on upstream process death. Loopback retains last command until its 1-second watchdog.')
     result['action']=p.cancel(handle)
    finally:resume(pid)
    p.hold(True);report['cases']['protection_loss']=result
  report['passed']=all(v['passed'] for v in report['cases'].values())
 except (Exception,KeyboardInterrupt) as e:
  report['errors'].append(type(e).__name__+': '+str(e));(output/'traceback.txt').write_text(traceback.format_exc())
 finally:
  for pid in list(paused):resume(pid)
  if p:
   try:p.hold(True)
   except Exception:pass
   errors=[]
   for node in ['controller_server','collision_monitor','loopback_simulator','map_server']:
    try:
     if p.states.get(node)==3:p.lifecycle(node,4)
     if p.states.get(node)==2:p.lifecycle(node,2)
     if p.states.get(node)==1:p.lifecycle(node,5)
    except Exception as e:errors.append(node+': '+str(e))
   report['lifecycle_shutdown_errors']=errors;report['states']=p.states
   report['events']=p.events;report['channels']=p.channels;report['odometry']=p.samples['odom'];report['feedback']=p.samples['feedback'];report['action_status']=p.status_records
  forced=[]
  if proc:
   remember()
   if proc.poll() is None:
    proc.send_signal(signal.SIGINT)
    try:proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
     proc.terminate()
     try:proc.wait(timeout=2)
     except subprocess.TimeoutExpired:proc.kill();forced.append(proc.pid);proc.wait(timeout=1)
   for pid in owned:
    if live(pid):
     try:os.kill(pid,signal.SIGKILL);forced.append(pid)
     except ProcessLookupError:pass
  report['cleanup']=dict(owned_start_ticks=owned,forced_kills=forced,unreaped=[pid for pid in owned if live(pid)])
  if p:p.destroy_node()
  if rclpy.ok():rclpy.shutdown()
  if log:log.close()
  for k,v in old.items():
   if v is None:os.environ.pop(k,None)
   else:os.environ[k]=v
  report['wall_seconds']=monotonic()-started;report['peak_owned_process_rss_bytes']=peak
  report['passed']=bool(report['passed']) and not report['errors'] and not report['cleanup']['unreaped'] and not forced and not report.get('lifecycle_shutdown_errors')
  (output/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
 return report

def main():
 a=argparse.ArgumentParser();a.add_argument('--output',type=Path,required=True);a.add_argument('--case',choices=['all','baseline','obstacle','faults'],default='all');a.add_argument('--domain',type=int,default=174);a.add_argument('--manual-seconds',type=int,default=0);a.add_argument('--rviz',action='store_true');args=a.parse_args()
 r=run_suite(args.output,args.case,args.domain,args.manual_seconds,args.rviz);print(json.dumps({k:v for k,v in r.items() if k not in ['channels','odometry','feedback','events','action_status']},indent=2));raise SystemExit(0 if r['passed'] else 1)
if __name__=='__main__':main()
