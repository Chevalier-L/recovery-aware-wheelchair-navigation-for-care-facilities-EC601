from os import environ
import importlib.util
import pytest

def module(name):
 assert importlib.util.find_spec('ec601_recovery_f3.'+name) is not None,name+' is not implemented'
 return __import__('ec601_recovery_f3.'+name,fromlist=['unused'])

def command(op,seq,generation=0,goal=None,owner='owner-1',nonce='boot-1',stamp=1.):
 return dict(schema_version=1,op=op,sequence=seq,generation=generation,goal_id=goal,owner=owner,gate_epoch=nonce,stamp=stamp)

def test_lease_expiry_requires_new_generation_and_explicit_release():
 m=module('motion_gate');lease=m.MotionLease('boot-1')
 assert lease.held
 lease.apply(command('CLAIM',1),1.,10.)
 lease.apply(command('LEASE',2),1.,10.)
 lease.apply(command('RELEASE',3,1,'a'*32),1.,10.)
 assert not lease.held
 assert lease.expire(10.31) and lease.held
 lease.apply(command('LEASE',4,1,'a'*32),1.,10.32)
 assert lease.held
 with pytest.raises(ValueError):lease.apply(command('RELEASE',5,1,'a'*32),1.,10.32)
 lease.apply(command('RELEASE',6,2,'b'*32),1.,10.33)
 assert not lease.held

@pytest.mark.parametrize('change',[{'owner':'other'},{'gate_epoch':'old-boot'},{'stamp':0.1},{'sequence':1}])
def test_stale_session_release_rejected(change):
 m=module('motion_gate');lease=m.MotionLease('boot-1');lease.apply(command('CLAIM',1),1.,10.);lease.apply(command('LEASE',2),1.,10.)
 data=command('RELEASE',3,1,'a'*32);data.update(change)
 with pytest.raises(ValueError):lease.apply(data,1.,10.)
 assert lease.held

def test_restart_is_held_and_old_boot_cannot_rearm():
 m=module('motion_gate');lease=m.MotionLease('boot-2')
 with pytest.raises(ValueError):lease.apply(command('RELEASE',3,1,'a'*32),1.,10.)
 assert lease.held

def test_cancel_ack_is_not_terminal_and_old_results_are_ignored():
 m=module('supervisor');goals=m.GoalOwnership();g=goals.begin('original');goals.accept(g,'a'*32,True);goals.cancel(g)
 with pytest.raises(RuntimeError):goals.begin('replacement')
 assert not goals.terminal
 assert goals.finish(g,'a'*32,5,0)
 g2=goals.begin('alternative');goals.accept(g2,'b'*32,True)
 assert not goals.finish(g,'a'*32,4,0) and not goals.terminal
 assert goals.finish(g2,'b'*32,4,0) and goals.terminal

def test_unknown_clear_and_duplicate_blocked_invalidate_only_meaningful_context():
 m=module('supervisor');state=m.ObservationContext()
 state.accept('BLOCKED',1.)
 key=state.key(1.1,'route')
 state.accept('BLOCKED',1.1)
 assert state.key(1.2,'route')==key
 state.accept('CLEAR',1.2)
 assert state.key(1.2,'route')!=key
 assert state.origin==1.
 state.accept('UNKNOWN',1.3)
 assert state.status=='UNKNOWN' and state.origin==1.


def test_late_heartbeat_cannot_hide_already_expired_lease():
 m=module('motion_gate');lease=m.MotionLease('boot-1');lease.apply(command('CLAIM',1),1.,10.);lease.apply(command('LEASE',2),1.,10.);lease.apply(command('RELEASE',3,1,'a'*32),1.,10.)
 lease.apply(command('LEASE',4,1,'a'*32),1.,10.31)
 assert lease.held,'late heartbeat must latch expiry before renewal'


def test_duplicate_terminal_cannot_complete_twice():
 m=module('supervisor');g=m.GoalOwnership();n=g.begin('route');g.accept(n,'a'*32,True)
 assert g.finish(n,'a'*32,4,0)
 assert not g.finish(n,'a'*32,4,0)

def test_old_velocity_is_discarded_after_authorization_boundary():
 from types import SimpleNamespace
 from geometry_msgs.msg import TwistStamped
 m=module('motion_gate');fake=SimpleNamespace(lease=SimpleNamespace(not_before=2.),old_commands=0,raw=None)
 msg=TwistStamped();msg.header.stamp.sec=1;msg.twist.linear.x=.25
 m.LeaseGate.command(fake,msg)
 assert fake.raw is None and fake.old_commands==1


def test_supervisor_does_not_assign_readonly_node_properties():
 import ast
 from pathlib import Path
 from rclpy.node import Node
 source=Path(environ['EC601_WORKSPACE_ROOT'] + '/ros2_f2_loopback_ws/src/ec601_recovery_f3/ec601_recovery_f3/supervisor.py').read_text()
 readonly={name for base in Node.__mro__ for name,value in vars(base).items() if isinstance(value,property)}
 assignments={node.attr for node in ast.walk(ast.parse(source)) if isinstance(node,ast.Attribute) and isinstance(node.ctx,ast.Store) and isinstance(node.value,ast.Name) and node.value.id=='self'}
 assert not assignments&readonly


def test_real_supervisor_constructs_without_navigation_stack(tmp_path,monkeypatch):
 import rclpy
 import uuid
 m=module('supervisor')
 monkeypatch.setenv('ROS_DOMAIN_ID','179');monkeypatch.setenv('ROS_LOG_DIR',str(tmp_path/'roslogs'))
 rclpy.init(args=[]);node=m.Supervisor.__new__(m.Supervisor)
 try:
  m.Supervisor.__init__(node,uuid.uuid4().hex,tmp_path)
  assert node.state=='INITIALIZING' and node.policy.process.poll() is None
 finally:
  if hasattr(node,'pool'):node.close()
  if hasattr(node,'_context'):node.destroy_node()
  if rclpy.ok():rclpy.shutdown()


def test_blocked_inflight_original_acceptance_cannot_release_motion():
 from types import SimpleNamespace
 from rclpy.task import Future
 from unique_identifier_msgs.msg import UUID
 m=module('supervisor');ownership=m.GoalOwnership();generation=ownership.begin('original');commands=[];terminal=Future()
 handle=SimpleNamespace(accepted=True,goal_id=UUID(uuid=[1]*16),get_result_async=lambda:terminal)
 future=Future();future.set_result(handle)
 fake=SimpleNamespace(goal_owner=ownership,obsolete=0,goal_kind='original',goal_handle=None,route={},state='SENDING',observation_context=SimpleNamespace(status='BLOCKED'),log=lambda *a,**k:None,on_result=lambda *a:None,sensing_ready=lambda required=None:required in (None,'BLOCKED'),check_path=lambda *a:None,send_control=lambda op:commands.append(op),assert_hold=lambda why:commands.append('HOLD'),cancel_current=lambda:None,fail=lambda why:commands.append('FAULT'))
 def transition(state,reason):fake.state=state
 fake.transition=transition
 m.Supervisor.on_accepted(fake,generation,future)
 assert ownership.current['uuid']=='01'*16 and not ownership.terminal
 assert 'RELEASE' not in commands and fake.state=='HOLD_PENDING'

def test_inflight_goal_remains_owned_until_real_terminal():
 m=module('supervisor');goals=m.GoalOwnership();n=goals.begin('route')
 with pytest.raises(RuntimeError):goals.begin('replacement')
 assert not goals.finish(n,'a'*32,5,0)
 assert goals.accept(n,'a'*32,True)
 assert not goals.terminal


def test_initial_claim_waits_for_control_channel_discovery(tmp_path,monkeypatch):
 import rclpy
 import uuid
 from rclpy.time import Time
 m=module('supervisor');monkeypatch.setenv('ROS_DOMAIN_ID','179');monkeypatch.setenv('ROS_LOG_DIR',str(tmp_path/'roslogs'))
 rclpy.init(args=[]);node=m.Supervisor(uuid.uuid4().hex,tmp_path)
 try:
  node.get_clock().set_ros_time_override(Time(seconds=1))
  node.gate={'gate_epoch':'boot','owner':None,'held':True,'stamp':1.};node.gate_epoch='boot'
  assert node.control.get_subscription_count()==0
  node.tick()
  assert not node.claim_sent,'CLAIM must wait for the actual command subscriber'
 finally:node.close();node.destroy_node();rclpy.shutdown()


def test_path_preparation_waits_held_for_fresh_costmap():
 from types import SimpleNamespace
 m=module('supervisor');paths=module('paths')
 fake=SimpleNamespace(measured_pose=lambda:(-2.7,-2.,0.),grid=paths.load_map(),costmap=None,costmap_wall=0.,prepared_path=None,grid_wait_started=None,now=lambda:1.,log=lambda *a,**k:None)
 route=dict(id='public-route',revision='a'*64,critical_known=True,positions=[[-2.7,-2.],[.2,-2.],[1.5,-2.]])
 assert m.Supervisor.check_path(fake,route,'original') is None
 assert fake.prepared_path is not None


def test_clear_during_retirement_invalidates_prepared_replacement_without_release():
 import json
 from types import SimpleNamespace
 from std_msgs.msg import String
 m=module('supervisor');context=m.ObservationContext();context.accept('BLOCKED',1.);commands=[];events=[]
 fake=SimpleNamespace(observation_context=context,state='RETIRING',replacement=({'id':'alternative'},'old-context'),buffer=SimpleNamespace(lookup_transform=lambda *a:None),now=lambda:1.2,log=lambda *a,**k:events.append((a,k)),send_control=lambda op:commands.append(op),fail=lambda why:commands.append('FAULT'))
 message=String(data=json.dumps(dict(source='modified_laserscan_tf',region_id='straight-corridor-critical',observed_at=1.1,published_at=1.15,status='CLEAR',valid=True,fresh=True)))
 m.Supervisor.on_observation(fake,message)
 assert fake.replacement is None and fake.state=='RETIRING' and commands==[]
 assert context.origin==1. and any(e[0][0]=='replacement_invalidated' for e in events)

def test_indeterminate_route_is_rejected_before_goal_submission():
 from types import SimpleNamespace
 m=module('supervisor');goals=m.GoalOwnership();fake=SimpleNamespace(goal_owner=goals)
 fake.check_path=lambda route,kind:m.Supervisor.check_path(fake,route,kind)
 with pytest.raises(ValueError,match='indeterminate'):m.Supervisor.send_goal(fake,{'critical_known':False},'alternative')
 assert goals.current is None and goals.generation==0
