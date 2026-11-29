"""Injected ordering tests exercise the production supervisor without Nav2 startup."""
from os import environ
from concurrent.futures import Future
import json
from types import SimpleNamespace
from time import monotonic
import uuid
import pytest
from std_msgs.msg import String
from tf2_ros import TransformException

@pytest.fixture
def actor(tmp_path,monkeypatch):
 import rclpy
 from ec601_recovery_f3.supervisor import Supervisor
 assert hasattr(Supervisor,'apply_decision'),'B2 WAIT/REQUEST execution is missing'
 monkeypatch.setenv('ROS_DOMAIN_ID','178');monkeypatch.setenv('ROS_LOG_DIR',str(tmp_path/'roslogs'))
 rclpy.init(args=[]);node=Supervisor(uuid.uuid4().hex,tmp_path,fixture_id='bridge-restricted-v1')
 node.now=lambda:2.
 node.routes=node.policy.query('plan',.5,state='IDLE',blockage='CLEAR')['data']
 node.observation_context.accept('BLOCKED',1.);node.window.blocked(1.)
 node.sensing_ready=lambda required=None:required in (None,'BLOCKED')
 node.state='HOLD_PENDING';commands=[];node.send_control=lambda op:commands.append(op);node.test_commands=commands
 try:yield node
 finally:node.close();node.destroy_node();rclpy.try_shutdown()

def test_wait_holds_before_cancelling_and_waits_for_real_terminal(actor):
 n=actor;g=n.goal_owner.begin('original');n.goal_owner.accept(g,'a'*32,True);n.goal_kind='original'
 order=[];n.assert_hold=lambda why:order.append('HOLD');n.cancel_current=lambda:order.append('CANCEL')
 reply=n.policy.query('decide',2.,origin=1.)
 n.apply_decision(reply)
 assert reply['decision']=='WAIT' and order==['HOLD','CANCEL'] and n.state=='RETIRING_WAIT'
 assert not n.goal_owner.terminal and n.assistance.count==0

def test_repeated_request_outputs_publish_one_stable_logical_request(actor):
 n=actor;n.now=lambda:21.1;n.state='WAITING'
 reply=n.policy.query('decide',21.1,origin=1.)
 n.apply_decision(reply);first=dict(n.assistance.request)
 n.apply_decision(reply)
 assert n.assistance.count==1 and n.assistance.request==first and n.state=='ASSISTANCE_WAIT'
 assert 'RELEASE' not in n.test_commands
 events=[e for e in n.events if e['kind']=='assistance_requested'];assert len(events)==1
 n.now=lambda:21.3
 ack={**first,'status':'ACKNOWLEDGED','stamp':21.2}
 n.on_assistance(String(data=json.dumps(ack)));n.on_assistance(String(data=json.dumps(ack)))
 assert n.assistance.status=='ACKNOWLEDGED' and n.state=='ASSISTANCE_WAIT' and 'RELEASE' not in n.test_commands
 n.on_assistance(String(data=json.dumps({**first,'status':'COMPLETED','stamp':21.3})))
 assert n.assistance.status=='COMPLETED' and n.state=='ASSISTANCE_WAIT' and 'RELEASE' not in n.test_commands

def test_unknown_during_wait_is_recoverable_and_origin_does_not_reset(actor):
 n=actor;n.state='WAITING';n.unknown('scan_timeout')
 assert n.state=='SENSING_HELD' and n.observation_context.status=='UNKNOWN' and n.observation_context.origin==1.
 assert n.assistance.count==0 and 'RELEASE' not in n.test_commands
 n.unknown('TF unavailable');assert n.observation_context.origin==1.

def test_clear_during_wait_retirement_cannot_submit_before_terminal(actor):
 n=actor;g=n.goal_owner.begin('original');n.goal_owner.accept(g,'a'*32,True);n.goal_kind='original';n.state='RETIRING_WAIT'
 n.buffer=SimpleNamespace(lookup_transform=lambda *a:None)
 observation=dict(source='modified_laserscan_tf',region_id='straight-corridor-critical',observed_at=1.9,published_at=2.,status='CLEAR',valid=True,fresh=True)
 n.on_observation(String(data=json.dumps(observation)))
 assert n.state=='RETIRING_WAIT' and not n.goal_owner.terminal and 'RELEASE' not in n.test_commands

def test_tf_loss_does_not_manufacture_clear_or_destroy_wait_episode(actor):
 n=actor;n.state='WAITING'
 def missing(*a):raise TransformException('missing stamped TF')
 n.buffer=SimpleNamespace(lookup_transform=missing)
 n.on_observation(String(data=json.dumps(dict(source='modified_laserscan_tf',region_id='straight-corridor-critical',observed_at=1.9,published_at=2.,status='CLEAR',valid=True,fresh=True))))
 assert n.observation_context.status!='CLEAR' and n.window.terminal is None
 assert 'RELEASE' not in n.test_commands

def test_late_clear_after_deadline_cannot_resume(actor):
 n=actor;n.window.expire(241.01);n.state='DEADLINE_HELD';n.now=lambda:242.
 n.buffer=SimpleNamespace(lookup_transform=lambda *a:None)
 n.on_observation(String(data=json.dumps(dict(source='modified_laserscan_tf',region_id='straight-corridor-critical',observed_at=241.9,published_at=242.,status='CLEAR',valid=True,fresh=True))))
 assert n.state=='DEADLINE_HELD' and n.window.terminal=='UNRESOLVED' and 'RELEASE' not in n.test_commands

def test_request_response_at_deadline_is_not_committed(actor):
 n=actor;n.now=lambda:241.;n.state='WAITING'
 reply=n.policy.query('decide',21.,origin=1.);n.apply_decision(reply)
 assert n.assistance.count==0 and 'RELEASE' not in n.test_commands

def test_clear_public_evidence_wins_before_request_commit(actor):
 n=actor;n.now=lambda:21.;n.state='WAITING';reply=n.policy.query('decide',21.,origin=1.)
 n.observation_context.accept('CLEAR',20.9);n.sensing_ready=lambda required=None:required in (None,'CLEAR')
 n.apply_decision(reply)
 assert n.assistance.count==0

def test_stale_costmap_after_clear_prevents_resume(actor):
 n=actor;n.state='WAITING';n.observation_context.accept('CLEAR',1.9)
 n.sensing_ready=lambda required=None:required in (None,'CLEAR');n.measured_pose=lambda:(-2.625,-2.,0.)
 n.costmap=None;n.costmap_wall=0.
 assert n.check_path(n.routes['original_route'],'resume') is None
 assert n.goal_owner.terminal and 'RELEASE' not in n.test_commands

def test_worker_crash_while_waiting_is_terminal_infrastructure_hold(actor):
 n=actor;n.state='WAITING';n.claimed=False;n.obs_wall=monotonic();n.policy.process.kill();n.policy.process.wait()
 n.tick();assert n.state=='FAULT_HELD' and n.infrastructure_failure is not None
 assert 'RELEASE' not in n.test_commands

def test_worker_timeout_during_request_cannot_commit(actor):
 n=actor;n.state='WAITING';future=Future();future.set_exception(TimeoutError('policy IPC watchdog'))
 key=(n.observation_context.key(21.,n.routes['original_route']['id']),0)
 n.pending=(future,'decide',key,{'request_id':'r000002'})
 n.consume_policy();assert n.state=='FAULT_HELD' and n.assistance.count==0 and 'RELEASE' not in n.test_commands

def test_release_ack_after_observation_loss_cannot_navigate(actor):
 n=actor;n.state='AUTHORIZING';n.unknown('sensor lost before release acknowledgement')
 n.controls[42]=('RELEASE',monotonic());n.on_ack(String(data=json.dumps(dict(owner=n.session,sequence=42,accepted=True,stamp=2.))))
 assert n.state!='NAVIGATING' and 'HOLD' in n.test_commands

def test_startup_tf_unavailable_does_not_skip_initialization(actor):
 n=actor;n.state='INITIALIZING';n.unknown('TF not ready at startup')
 assert n.state=='INITIALIZING' and n.window.terminal is None

def test_unknown_during_pending_cancellation_keeps_goal_owned(actor):
 n=actor;g=n.goal_owner.begin('original');n.goal_owner.accept(g,'a'*32,True);n.goal_owner.cancel(g);n.state='RETIRING_WAIT'
 n.unknown('sensor timeout during cancellation')
 assert n.state=='RETIRING_WAIT' and not n.goal_owner.terminal and n.goal_owner.current['uuid']=='a'*32
 assert 'RELEASE' not in n.test_commands

def test_observation_loss_before_resume_commit_prevents_action_submission(actor):
 n=actor;n.state='VALIDATING_RESUME';n.observation_context.status='UNKNOWN';n.obs_wall=monotonic()
 n.sensing_ready=lambda required=None:False
 n.tick();assert n.state=='SENSING_HELD' and n.goal_owner.generation==0 and 'RELEASE' not in n.test_commands

def test_controller_abort_is_fault_and_never_arrival(actor):
 n=actor;g=n.goal_owner.begin('original');n.goal_owner.accept(g,'a'*32,True);n.goal_kind='original';n.state='NAVIGATING'
 future=Future();future.set_result(SimpleNamespace(status=6,result=SimpleNamespace(error_code=104,error_msg='progress checker abort')))
 n.on_result(g,'a'*32,future)
 assert n.state=='FAULT_HELD' and n.window.terminal!='ARRIVED' and n.goal_owner.terminal
 assert 'HOLD' in n.test_commands

def test_late_worker_reply_after_unknown_is_discarded(actor):
 n=actor;n.now=lambda:21.;reply=n.policy.query('decide',21.,origin=1.)
 key=(n.observation_context.key(21.,n.routes['original_route']['id']),0);n.unknown('sensor loss')
 future=Future();future.set_result(reply);n.pending=(future,'decide',key,{'request_id':reply['request_id']})
 n.consume_policy();assert n.assistance.count==0 and n.state=='SENSING_HELD'
 assert any(e['kind']=='policy_ignored' for e in n.events)

def test_release_rejection_is_fault_held_and_not_navigation(actor):
 n=actor;n.state='AUTHORIZING';n.controls[42]=('RELEASE',monotonic())
 n.on_ack(String(data=json.dumps(dict(owner=n.session,sequence=42,accepted=False,reason='fresh scan unavailable',stamp=2.))))
 assert n.state=='FAULT_HELD' and 'HOLD' in n.test_commands and 'RELEASE' not in n.test_commands

def test_restart_recovers_request_identity_but_quarantines_unknown_goal(actor,tmp_path):
 from ec601_recovery_f3.supervisor import Supervisor
 n=actor;n.now=lambda:21.;n.state='WAITING';n.apply_decision(n.policy.query('decide',21.,origin=1.))
 g=n.goal_owner.begin('old-route');n.goal_owner.accept(g,'a'*32,True);n.checkpoint()
 restarted=Supervisor(n.episode,tmp_path/'restart',fixture_id=n.fixture_id,recover_state=n.output/'episode_state.json')
 try:
  assert restarted.state=='FAULT_HELD' and restarted.assistance.request==n.assistance.request
  assert restarted.restart_record['goal']['uuid']=='a'*32 and restarted.goal_owner.current is None
  assert restarted.window.origin==n.observation_context.origin==1.
  assert not any(e['kind']=='goal_sent' for e in restarted.events)
 finally:restarted.close();restarted.destroy_node()

def test_startup_sensing_loss_sends_no_unowned_motion_control(actor):
 n=actor;n.state='INITIALIZING';n.claimed=False;n.unknown('startup TF listener not ready')
 assert n.test_commands==[] and n.state=='INITIALIZING'

def test_new_clear_requires_new_acquisition_not_relabelled_old_scan(actor):
 n=actor;n.state='WAITING';n.now=lambda:1.1;n.buffer=SimpleNamespace(lookup_transform=lambda *a:None)
 n.on_observation(String(data=json.dumps(dict(source='modified_laserscan_tf',region_id='straight-corridor-critical',observed_at=1.,published_at=1.1,status='CLEAR',valid=True,fresh=True))))
 assert n.observation_context.status=='BLOCKED' and 'RELEASE' not in n.test_commands

def test_expiry_invalidates_pending_release_and_goal_commit(actor):
 n=actor;n.state='AUTHORIZING';n.now=lambda:241.01;n.obs_wall=monotonic()
 n.tick();assert n.state=='DEADLINE_HELD' and n.pending is None and 'HOLD' in n.test_commands
 assert not n.send_goal(n.routes['original_route'],'resume') and n.goal_owner.generation==0

def refresh_actor(n,cells=((95,60),),origin=(-2.9,-3.),transform=(-2.7,-2.,0.)):
 from geometry_msgs.msg import TransformStamped
 from nav2_msgs.msg import Costmap
 import math
 m=Costmap();m.header.frame_id='odom';m.header.stamp.sec=2;m.metadata.size_x=m.metadata.size_y=120;m.metadata.resolution=.05
 m.metadata.origin.position.x=origin[0];m.metadata.origin.position.y=origin[1];m.metadata.origin.orientation.w=1.;m.data=[0]*14400
 for ix,iy in cells:m.data[iy*120+ix]=254
 tf=TransformStamped();tf.header.stamp.sec=2;tf.transform.translation.x=transform[0];tf.transform.translation.y=transform[1];tf.transform.rotation.z=math.sin(transform[2]/2);tf.transform.rotation.w=math.cos(transform[2]/2)
 n.buffer=SimpleNamespace(lookup_transform=lambda *a:tf);n.on_costmap(m);n.costmap_resolution=.05
 n.state='WAITING';n.gate={'held':True};n.gate_wall=monotonic();n.clear_since=1.;n.now=lambda:2.;n.zero_samples=3
 n.observation_context.accept('CLEAR',1.9);n.obs_wall=monotonic();n.obs={'observed_at':1.9,'published_at':1.95};n.measured_pose=lambda:(-2.6,-2.,0.)
 # TF and receipt freshness remain real sensing_ready preconditions.
 n.sensing_ready=lambda required=None:required in (None,'CLEAR')
 calls=[];future=Future();n.costmap_refresh_client=SimpleNamespace(service_is_ready=lambda:True,call_async=lambda req:(calls.append(req) or future))
 return calls,future

def test_residual_grid_refresh_requires_sustained_clear_and_targets_only_obstacle_layer(actor):
 n=actor;calls,future=refresh_actor(n)
 n.sensing_ready=lambda required=None:False
 n.refresh_residual_cell([(95,60)]);assert calls==[]
 n.sensing_ready=lambda required=None:True
 n.refresh_residual_cell([(95,60)]);assert len(calls)==1
 request=calls[0];assert request.plugins==['obstacle_layer'] and request.reset_distance==pytest.approx(.1)
 assert request.pose.header.frame_id=='odom' and request.pose.pose.position.x==pytest.approx(1.875)
 n.refresh_residual_cell([(95,60)]);assert len(calls)==1 and 'RELEASE' not in n.test_commands
 future.set_result(SimpleNamespace(success=True));assert n.refresh_barrier>n.now()
 assert not n.clearance_ready() and 'RELEASE' not in n.test_commands

def test_grid_refresh_cannot_clear_unobserved_region_or_static_map(actor):
 n=actor;calls,_=refresh_actor(n,((94,60),))
 n.refresh_residual_cell([(94,60)]);assert calls==[]

def test_adjacent_residual_cells_fit_one_bounded_refresh_square(actor):
 n=actor;calls,_=refresh_actor(n,((95,60),(96,60)))
 n.costmap.data[61*120+95]=253;n.costmap.data[61*120+96]=253
 n.refresh_residual_cell([(95,60),(96,60)])
 assert len(calls)==1 and calls[0].reset_distance==pytest.approx(.125)
 event=next(e for e in n.events if e['kind']=='costmap_refresh_requested')
 assert event['geometry']['selected']==[[95,60],[96,60]]
 assert calls[0].plugins==['obstacle_layer'] and 'RELEASE' not in n.test_commands

def test_scattered_or_large_residuals_are_not_automatically_erased(actor):
 n=actor;calls,_=refresh_actor(n)
 n.refresh_residual_cell([(95,54),(95,66)])
 n.refresh_residual_cell([(95,60+i) for i in range(5)])
 assert calls==[]

def test_delayed_resume_release_ack_rechecks_costmap_readiness(actor):
 n=actor;n.state='AUTHORIZING';n.goal_kind='resume';n.sensing_ready=lambda required=None:required in (None,'CLEAR')
 n.clearance_ready=lambda:False;n.controls[42]=('RELEASE',monotonic())
 n.on_ack(String(data=json.dumps(dict(owner=n.session,sequence=42,accepted=True,stamp=2.))))
 assert n.state!='NAVIGATING' and 'HOLD' in n.test_commands

def test_edge_cell_refresh_contains_real_nav2_grid_index_range(actor):
 n=actor;calls,_=refresh_actor(n)
 n.refresh_residual_cell([(95,60)]);assert len(calls)==1
 request=calls[0]
 from ec601_recovery_f3.supervisor import clear_mask
 for res in (.05,.05000000074505806):
  first,last,selected=clear_mask((request.pose.pose.position.x,request.pose.pose.position.y),request.reset_distance,(-2.9,-3.),res,(120,120))
  assert first[0]<95<last[0] and first[1]<60<last[1]
  assert selected==[(95,60)]
 # Nominal excluded border padding may extend beyond ROI; the written cell may not.
 assert request.pose.pose.position.x-2.7-request.reset_distance/2<-.85

def test_fresh_blocked_and_current_grid_restore_waiting_after_unknown(actor):
 from nav2_msgs.msg import Costmap
 n=actor;n.unknown('scan timeout');n.now=lambda:2.;n.observation_context.accept('BLOCKED',1.9);n.obs_wall=monotonic();n.last_policy_epoch=0
 m=Costmap();m.header.frame_id='odom';m.header.stamp.sec=2;n.on_costmap(m)
 n.gate={'held':True};n.gate_wall=monotonic();n.sensing_ready=lambda required=None:required in (None,'BLOCKED')
 n.tick();assert n.state=='WAITING' and n.window.origin==1. and n.goal_owner.terminal
 assert 'RELEASE' not in n.test_commands

def test_unknown_to_new_clear_and_clear_grid_prepares_resume_without_oracle(actor):
 from geometry_msgs.msg import TransformStamped
 from nav2_msgs.msg import Costmap
 n=actor;n.unknown('scan timeout');n.now=lambda:2.;n.buffer=SimpleNamespace(lookup_transform=lambda *a:tf)
 tf=TransformStamped();tf.transform.rotation.w=1.
 n.on_observation(String(data=json.dumps(dict(source='modified_laserscan_tf',region_id='straight-corridor-critical',observed_at=1.9,published_at=2.,status='CLEAR',valid=True,fresh=True))))
 n.sensing_ready=lambda required=None:required in (None,'CLEAR');n.measured_pose=lambda:(-2.625,-2.,0.)
 m=Costmap();m.header.frame_id='map';m.header.stamp.sec=2;m.metadata.size_x=120;m.metadata.size_y=120;m.metadata.resolution=.05;m.metadata.origin.position.x=-5.;m.metadata.origin.position.y=-5.;m.data=[0]*14400;n.on_costmap(m)
 n.gate={'held':True};n.gate_wall=monotonic();n.tick()
 assert n.state=='VALIDATING_RESUME' and n.goal_owner.generation==0 and n.assistance.count==0
 assert n.clearance_evidence['blocked_or_unknown_cells']==0 and 'RELEASE' not in n.test_commands


@pytest.mark.parametrize('center,size,want',[
 ((1.9001,.025),.1,[(96,60)]), # actual excluded lower-x target (95,60)
 ((1.875,.0501),.1,[(95,61)]), # lower y excluded
 ((1.825,.025),.1,[(94,60)]), # upper x target excluded
 ((1.875,-.025),.1,[(95,59)]), # upper y target excluded
 ((1.875,.025),.1,[(95,60)]),
 ((1.875,.025),.05,[]),
 ((-2.925,.025),.1,[]), # clipped index zero has no strict interior
])
def test_installed_strict_mask_contract(center,size,want):
 from ec601_recovery_f3.supervisor import clear_mask
 first,last,selected=clear_mask(center,size,(-2.9,-3.),.05,(120,120))
 assert selected==want
 if center==(1.9001,.025):assert first==[95,59] and last==[97,61] and (95,60) not in selected

@pytest.mark.parametrize('held,origin,targets',[
 (-2.275,(-2.6,-3.),(89,90)),(-2.625,(-2.95,-3.),(96,97)),
 (-2.610,(-2.95,-3.),(96,97)),(-2.575,(-2.9,-3.),(95,96)),
 (-2.635,(-2.95,-3.),(96,97)),(-2.600,(-2.9,-3.),(95,96)),
])
@pytest.mark.parametrize('which',[0,1,'both'])
def test_recorded_residuals_replayed_against_reconstructed_rolling_grid(held,origin,targets,which):
 from nav2_msgs.msg import Costmap
 from ec601_recovery_f3.supervisor import refresh_geometry
 m=Costmap();m.header.frame_id='odom';m.metadata.size_x=m.metadata.size_y=120;m.metadata.resolution=.05;m.metadata.origin.position.x=origin[0];m.metadata.origin.position.y=origin[1];m.metadata.origin.orientation.w=1.;m.data=[0]*14400
 indices=[(i,60) for i in targets] if which=='both' else [(targets[which],60)]
 for x,y in indices:m.data[y*120+x]=254
 plan=refresh_geometry(m,(-2.7,-2.,0.),indices,.05)
 assert plan['target_indices']==[list(p) for p in indices]
 for item in plan['bounds']:
  assert all(item['start'][0]<ix<item['end'][0] and item['start'][1]<iy<item['end'][1] for ix,iy in indices)
 assert {tuple(p) for p in plan['selected']} >= set(indices)
 positions=[p[0] for p in plan['target_world']]
 assert positions==pytest.approx([-.825,-.775] if which=='both' else [[-.825,-.775][which]])
 assert len(plan['selected'])<=4
 # Held pose labels historical geometry; it is not sufficient to infer private grid phase.
 assert held< -2.

@pytest.mark.parametrize('condition',['unknown','inscribed','stale_clear','stale_grid','missing_tf','nan_tf','rotated_origin','outside_mask','wrong_resolution','moving_grid','stale_observation'])
def test_refresh_rejects_unsafe_or_ambiguous_evidence(actor,condition):
 n=actor;calls,_=refresh_actor(n)
 if condition=='unknown':n.costmap.data[60*120+95]=255
 elif condition=='inscribed':n.costmap.data[60*120+95]=253
 elif condition=='stale_clear':n.clear_since=1.9
 elif condition=='stale_grid':n.costmap.header.stamp.sec=1
 elif condition=='missing_tf':
  def missing(*a):raise TransformException('no stamped transform')
  n.buffer=SimpleNamespace(lookup_transform=missing)
 elif condition=='nan_tf':n.buffer.lookup_transform().transform.translation.x=float('nan')
 elif condition=='rotated_origin':n.costmap.metadata.origin.orientation.z=.1
 elif condition=='outside_mask':n.costmap.metadata.origin.position.x-=.025
 elif condition=='wrong_resolution':n.costmap_resolution=.06
 elif condition=='moving_grid':n.zero_samples=0
 elif condition=='stale_observation':
  from ec601_recovery_f3.supervisor import Supervisor
  n.sensing_ready=Supervisor.sensing_ready.__get__(n);n.observation_context.stamp=1.
 n.refresh_residual_cell([(95,60)])
 assert not calls and 'RELEASE' not in n.test_commands

@pytest.mark.parametrize('response',['failure','exception','timeout','unchanged','unknown','free','stale'])
def test_refresh_ack_never_substitutes_for_independent_grid_evidence(actor,response):
 n=actor;calls,future=refresh_actor(n);n.refresh_residual_cell([(95,60)]);assert len(calls)==1
 if response=='timeout':
  n.refresh_started=monotonic()-2;n.obs_wall=monotonic();n.tick()
  assert n.state=='FAULT_HELD'
 elif response=='exception':future.set_exception(RuntimeError('transport failed'));assert n.state=='FAULT_HELD'
 elif response=='failure':future.set_result(SimpleNamespace(success=False));assert n.state=='FAULT_HELD'
 else:
  future.set_result(SimpleNamespace(success=True));assert not n.clearance_ready()
  n.now=lambda:2.5;n.observation_context.stamp=2.5;n.gate_wall=monotonic();n.obs_wall=monotonic()
  n.costmap.header.stamp.sec=2;n.costmap.header.stamp.nanosec=500000000
  if response=='unknown':n.costmap.data[60*120+95]=255
  elif response in ('free','stale'):n.costmap.data[60*120+95]=0
  if response=='stale':n.costmap.header.stamp.nanosec=200000000
  n.costmap_wall=monotonic()
  assert n.clearance_ready()==(response=='free')
 assert 'RELEASE' not in n.test_commands


def test_rotated_frame_refresh_uses_grid_axes_and_rejects_unverified_square():
 from nav2_msgs.msg import Costmap
 from ec601_recovery_f3.supervisor import refresh_geometry
 import math
 m=Costmap();m.header.frame_id='odom';m.metadata.size_x=m.metadata.size_y=120;m.metadata.resolution=.05;m.metadata.origin.position.x=m.metadata.origin.position.y=-3.;m.metadata.origin.orientation.w=1.;m.data=[0]*14400;m.data[60*120+60]=254
 # A rotated costmap frame centered in public region: all four target corners verified.
 plan=refresh_geometry(m,(-.7,-2.,math.pi/12),[(60,60)],.05)
 assert plan['selected']==[[60,60]]
 with pytest.raises(ValueError):refresh_geometry(m,(-.845,-2.,math.pi/12),[(60,60)],.05)


def test_clipped_last_cell_is_selected_but_first_cell_is_excluded():
 from ec601_recovery_f3.supervisor import clear_mask
 first,last,selected=clear_mask((3.075,.025),.1,(-2.9,-3.),.05,(120,120))
 assert first==[118,59] and last==[120,61] and selected==[(119,60)]
 assert clear_mask((-2.875,.025),.1,(-2.9,-3.),.05,(120,120))[2]==[]

@pytest.mark.parametrize('allowed',[True,False])
def test_new_evidence_root_is_accepted_without_weakening_containment(monkeypatch,allowed):
 import sys
 from ec601_recovery_f3 import supervisor
 path=environ['EC601_WORKSPACE_ROOT'] + '/ros2_f2_loopback_ws/results/f3b2_2/guard-check' if allowed else '/tmp/invalid-f3-output'
 monkeypatch.setattr(sys,'argv',['supervisor','--episode','guard-check','--output',path])
 def reached():raise RuntimeError('initialization reached')
 monkeypatch.setattr(supervisor.rclpy,'init',reached)
 with pytest.raises(RuntimeError if allowed else ValueError,match='initialization reached' if allowed else 'containment'):supervisor.main()


def test_inscribed_cost_elsewhere_does_not_suppress_narrow_lethal_refresh(actor):
 n=actor;calls,_=refresh_actor(n)
 # A ghost lethal cell inflates surrounding master cells to 253. Those cells
 # still prevent release, but must not suppress maintenance of the lethal cell.
 n.costmap.data[60*120+96]=253
 assert not n.clearance_ready()
 assert len(calls)==1 and 'RELEASE' not in n.test_commands
 assert next(e for e in n.events if e['kind']=='costmap_refresh_requested')['geometry']['selected']==[[95,60]]


@pytest.mark.parametrize('origin,targets,neighbors,start,end,world_center',[
 ((-2.9,-3.),[(95,60),(96,60)],[(95,61),(96,61)],[94,59],[97,61],(-.8,-1.975)),
 ((-2.9,-3.),[(95,60),(95,61)],[(96,60),(96,61)],[94,59],[96,62],(-.825,-1.95)),
 ((-2.95,-3.),[(96,60),(97,60)],[(96,61),(97,61)],[95,59],[98,61],(-.8,-1.975)),
 ((-2.95,-3.),[(96,60),(96,61)],[(97,60),(97,61)],[95,59],[97,62],(-.825,-1.95)),
])
@pytest.mark.parametrize('neighbor_cost',[253,255])
@pytest.mark.parametrize('wire_resolution',[.05,.05000000074505806])
def test_adjacent_pair_refresh_masks_are_exact(origin,targets,neighbors,start,end,world_center,neighbor_cost,wire_resolution):
 from nav2_msgs.msg import Costmap
 from ec601_recovery_f3.supervisor import refresh_geometry
 m=Costmap();m.header.frame_id='odom';m.metadata.size_x=m.metadata.size_y=120;m.metadata.resolution=wire_resolution;m.metadata.origin.position.x=origin[0];m.metadata.origin.position.y=origin[1];m.metadata.origin.orientation.w=1.;m.data=[0]*14400
 for ix,iy in targets:m.data[iy*120+ix]=254
 for ix,iy in neighbors:m.data[iy*120+ix]=neighbor_cost
 plan=refresh_geometry(m,(-2.7,-2.,0.),targets,.05)
 assert plan['selected']==[list(p) for p in targets]
 assert plan['reset_distance']==pytest.approx(.125)
 assert plan['center_map']==pytest.approx(world_center)
 assert len(plan['bounds'])==2
 for bounds in plan['bounds']:
  assert bounds['start']==start and bounds['end']==end
 assert not set(neighbors)&{tuple(p) for p in plan['selected']}
