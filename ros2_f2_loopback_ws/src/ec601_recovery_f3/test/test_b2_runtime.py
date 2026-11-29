"""New B2 scenarios share one bounded real-Nav2 batch at the final checkpoint."""
from os import environ
from pathlib import Path
import json
import os
import pytest

@pytest.fixture(scope='module')
def evidence(tmp_path_factory):
 from ec601_recovery_f3 import runner
 if os.environ.get('EC601_B2_EVIDENCE'):
  manifest=Path(os.environ['EC601_B2_EVIDENCE']).resolve();root=Path(environ['EC601_WORKSPACE_ROOT'] + '/ros2_f2_loopback_ws/results/f3b2')
  assert manifest.is_relative_to(root)
  references=json.loads(manifest.read_text());assert set(references)=={'wait','request','unknown','worker_wait'}
  cases={}
  for name,value in references.items():
   path=Path(value).resolve();assert path.is_relative_to(root)
   cases[name]=json.loads(path.read_text());assert cases[name]['case']==name
  return dict(passed=all(c['passed'] for c in cases.values()),cases=cases)
 assert hasattr(runner,'run_b2_batch'),'bounded B2 real-navigation scenarios are missing'
 return runner.run_b2_batch(tmp_path_factory.mktemp('b2-closed-loop'))

def test_real_wait_clear_resume(evidence):
 c=evidence['cases']['wait'];assert c['passed'],c['errors']
 assert c['wait_decision']['decision']=='WAIT' and c['retired']['status']==5
 assert c['retired']['sequence']<c['clearance_qualified']['sequence']<c['replacement_accepted']['sequence']
 assert c['clearance_qualified']['evidence']['blocked_or_unknown_cells']==0
 assert c['arrival']['status']==4 and c['position_error']<=.15 and c['heading_error']<=.174533
 assert c['assistance_requests']==0 and c['max_active_goals']==1

def test_real_twenty_second_request_and_assistance_idempotency(evidence):
 c=evidence['cases']['request'];assert c['passed'],c['errors']
 assert c['request_decision']['data']['policy_epoch']==20
 assert 20<=c['request_elapsed']<21.5
 assert c['assistance_requests']==1 and c['endpoint_logical_requests']==1
 assert c['duplicate_deliveries']>=2 and c['acknowledgements_correlated']
 assert c['held_after_ack_and_completion'] and c['blocked_at_end']
 assert c['supervisor']['outcome']['unresolved'] is None

def test_real_unknown_during_wait_recovers_from_new_scan(evidence):
 c=evidence['cases']['unknown'];assert c['passed'],c['errors']
 assert c['unknown_observed'] and c['held_during_unknown'] and c['fresh_blocked_restored']
 assert c['controlled_state']=='WAITING' and c['no_active_goal_after_restore']
 assert c['restored_costmap']['lethal']>=3 and c['assistance_requests']==0 and c['max_active_goals']==1

def test_real_worker_failure_while_waiting(evidence):
 c=evidence['cases']['worker_wait'];assert c['passed'],c['errors']
 assert c['wait_decision']['decision']=='WAIT' and c['final_state']=='FAULT_HELD'
 assert c['assistance_requests']==0 and c['supervisor']['infrastructure_failure']

def test_b2_cleanup_and_bounded_batch(evidence):
 assert evidence['passed']
 for c in evidence['cases'].values():assert not c['cleanup']['unreaped'] and not c['cleanup']['forced_kills'] and not c['cleanup']['lifecycle_errors']


# Pure event/odometry acceptance checks: none of these request the live fixture.
def _wait_trace(earlier=0):
 events=[];episode='offline-episode';session='offline-session'
 def add(kind,stamp,generation,goal,**fields):
  e=dict(kind=kind,stamp=stamp,episode_id=episode,session=session,generation=generation,goal_id=goal,**fields);events.append(e);return e
 for i in range(earlier):
  g=i+1;goal=f'{g:032x}';t=.1+i*.2
  add('goal_accepted',t,g,goal,actual_goal_id=goal,accepted=True,kind_of_route='original' if i==0 else 'resume')
  add('observation_unavailable',t+.02,g,goal,reason='missing observation stamped TF')
  add('terminal_result',t+.1,g,goal,actual_goal_id=goal,status=5,error_code=0,kind_of_route='original' if i==0 else 'resume')
 g=earlier+1;goal=f'{g:032x}';newg=g+1;newgoal=f'{newg:032x}'
 add('goal_accepted',2.,g,goal,actual_goal_id=goal,accepted=True,kind_of_route='original' if not earlier else 'resume')
 add('observation_transition',3.,g,goal,accepted_status='BLOCKED',observation=dict(status='BLOCKED',observed_at=2.95,valid=True,fresh=True,tf_valid=True))
 add('policy_decision',3.1,g,goal,decision='WAIT',data={'policy_epoch':0})
 add('control_sent',3.1,g,goal,control=dict(op='HOLD',sequence=100,owner=session,gate_epoch='boot',generation=g,goal_id=goal,stamp=3.1))
 add('hold_asserted',3.1,g,goal,reason='C20 WAIT; retire real action before progress timeout')
 add('cancel_requested',3.1,g,goal)
 add('cancel_ack',3.15,g,goal,accepted=True,return_code=0)
 add('terminal_result',3.2,g,goal,actual_goal_id=goal,status=5,error_code=0,kind_of_route='original' if not earlier else 'resume')
 add('observation_transition',4.2,g,goal,accepted_status='CLEAR',observation=dict(status='CLEAR',observed_at=4.15,valid=True,fresh=True,tf_valid=True))
 add('clearance_qualified',4.3,g,goal,evidence=dict(blocked_or_unknown_cells=0,covered_cells=200))
 add('goal_sent',4.35,newg,None,kind_of_route='resume')
 add('goal_accepted',4.4,newg,newgoal,actual_goal_id=newgoal,accepted=True,kind_of_route='resume')
 add('path_validated',4.45,newg,newgoal,kind_of_route='resume')
 add('control_sent',5.,newg,newgoal,control=dict(op='RELEASE',sequence=200,owner=session,gate_epoch='boot',generation=newg,goal_id=newgoal,stamp=5.))
 add('control_ack',5.03,newg,newgoal,ack=dict(op='RELEASE',sequence=200,owner=session,gate_epoch='boot',accepted=True,stamp=5.02))
 add('terminal_result',6.,newg,newgoal,actual_goal_id=newgoal,status=4,error_code=0,kind_of_route='resume')
 add('completion_qualified',6.1,newg,newgoal,stationary_samples=3)
 _number_wait_events(events)
 odom=[dict(t=i/20,v=.25 if i/20<3.3 or i/20>=5.05 else 0.,w=0.) for i in range(131)]
 return events,odom


def _number_wait_events(events):
 events.sort(key=lambda e:e['stamp'])
 for i,e in enumerate(events,1):e['sequence']=i


@pytest.mark.parametrize('earlier',[0,1,4])
def test_wait_acceptance_binds_real_goal_and_excludes_earlier_navigation(earlier):
 from ec601_recovery_f3.runner import wait_acceptance
 events,odom=_wait_trace(earlier);result=wait_acceptance(events,odom)
 assert result['retired']['goal_id']==f'{earlier+1:032x}'
 assert result['retired']['stamp']==3.2 and result['wait_interval']['start']==pytest.approx(3.35)
 assert result['wait_interval']['end']==5.02 and result['held_samples_checked']==34
 assert result['replacement_accepted']['goal_id']==f'{earlier+2:032x}'


@pytest.mark.parametrize('field,value,stamp',[('v',.011,3.4),('w',.021,4.),('v',.25,4.8)])
def test_wait_acceptance_rejects_motion_after_retirement_including_after_clear(field,value,stamp):
 from ec601_recovery_f3.runner import wait_acceptance
 events,odom=_wait_trace(1);next(v for v in odom if v['t']==stamp)[field]=value
 with pytest.raises(AssertionError,match='motion during WAIT'):wait_acceptance(events,odom)


def test_wait_acceptance_retains_existing_motion_limits_and_stopping_grace():
 from ec601_recovery_f3.runner import wait_acceptance
 events,odom=_wait_trace()
 for v in odom:
  if 3.35<=v['t']<5.02:v.update(v=.01,w=.02)
 assert wait_acceptance(events,odom)['held_samples_checked']==34


@pytest.mark.parametrize('missing',['blocked','wait','hold','cancel','terminal','clearance','path','release_ack'])
def test_wait_acceptance_missing_evidence_fails_closed(missing):
 from ec601_recovery_f3.runner import wait_acceptance
 events,odom=_wait_trace();kind={'blocked':'observation_transition','wait':'policy_decision','hold':'hold_asserted','cancel':'cancel_requested','terminal':'terminal_result','clearance':'clearance_qualified','path':'path_validated','release_ack':'control_ack'}[missing]
 e=next(e for e in events if e['kind']==kind);events.remove(e);_number_wait_events(events)
 with pytest.raises(AssertionError):wait_acceptance(events,odom)


@pytest.mark.parametrize('fault',['uuid','generation','ambiguous_wait','duplicate_cancel','unresolved_earlier','rejected_release','wrong_release_owner','wrong_release_goal','occupied_clearance'])
def test_wait_acceptance_rejects_wrong_or_ambiguous_identity(fault):
 from ec601_recovery_f3.runner import wait_acceptance
 from copy import deepcopy
 events,odom=_wait_trace(1)
 terminal=next(e for e in events if e['kind']=='terminal_result' and e['stamp']==3.2)
 if fault=='uuid':terminal['actual_goal_id']='f'*32
 elif fault=='generation':terminal['generation']=99
 elif fault=='ambiguous_wait':
  e=deepcopy(next(e for e in events if e['kind']=='policy_decision'));e.update(stamp=3.11,goal_id='f'*32,generation=99);events.append(e)
 elif fault=='duplicate_cancel':events.append(deepcopy(next(e for e in events if e['kind']=='cancel_requested')))
 elif fault=='unresolved_earlier':events.remove(next(e for e in events if e['kind']=='terminal_result' and e['generation']==1))
 elif fault=='rejected_release':next(e for e in events if e['kind']=='control_ack')['ack']['accepted']=False
 elif fault=='wrong_release_owner':next(e for e in events if e['kind']=='control_sent' and e['control']['op']=='RELEASE')['control']['owner']='other'
 elif fault=='wrong_release_goal':next(e for e in events if e['kind']=='control_sent' and e['control']['op']=='RELEASE')['control']['goal_id']='f'*32
 elif fault=='occupied_clearance':next(e for e in events if e['kind']=='clearance_qualified')['evidence']['blocked_or_unknown_cells']=1
 _number_wait_events(events)
 with pytest.raises(AssertionError):wait_acceptance(events,odom)


def test_wait_acceptance_late_callback_from_old_goal_does_not_move_interval():
 from ec601_recovery_f3.runner import wait_acceptance
 from copy import deepcopy
 events,odom=_wait_trace(1);late=deepcopy(next(e for e in events if e['kind']=='terminal_result' and e['generation']==1));late['stamp']=3.25;events.append(late);_number_wait_events(events)
 result=wait_acceptance(events,odom)
 assert result['retired']['generation']==2 and result['wait_interval']['start']==pytest.approx(3.35)


@pytest.mark.parametrize('missing',['all','too_few','middle','start','end'])
def test_wait_acceptance_requires_sufficient_continuous_odometry(missing):
 from ec601_recovery_f3.runner import wait_acceptance
 events,odom=_wait_trace()
 if missing=='all':odom=[]
 elif missing=='too_few':odom=[v for v in odom if v['t'] in (3.35,5.)]
 elif missing=='middle':odom=[v for v in odom if not 3.8<=v['t']<=4.3]
 elif missing=='start':odom=[v for v in odom if v['t']>=3.8]
 elif missing=='end':odom=[v for v in odom if v['t']<=4.8]
 with pytest.raises(AssertionError,match='odometry'):wait_acceptance(events,odom)


@pytest.mark.parametrize('relative',[
 'f3b2_5b/edge-wait/report.json',
 'f3b2_3/test1-known-wait/report.json',
 'f3b2/final-b2/b2-closed-loop0/wait/report.json',
])
def test_wait_acceptance_replays_saved_trace_without_changing_historical_verdict(relative,tmp_path):
 from ec601_recovery_f3.runner import wait_acceptance
 path=Path(environ['EC601_WORKSPACE_ROOT'] + '/ros2_f2_loopback_ws/results')/relative;raw=path.read_bytes();case=json.loads(raw)
 result=wait_acceptance(case['supervisor']['events'],case['odometry'])
 assert path.read_bytes()==raw
 if relative.startswith('f3b2_5b'):
  assert case['passed'] is False
  assert result['retired']['goal_id']=='e6b3308e8dbc46d0bcd6f1a63de39e13'
  assert result['retired']['stamp']==pytest.approx(7.940176401)
  assert result['wait_interval']['start']==pytest.approx(8.090176401)
  assert result['wait_interval']['end']==pytest.approx(11.97022943)
  assert result['held_samples_checked']==65
  assert any(e['kind']=='terminal_result' and e['goal_id']=='e8b54b6a35964b56b11c7c8fcb73b292' for e in case['supervisor']['events'])
 (tmp_path/'offline-replay.json').write_text(json.dumps(dict(historical_path=str(path),historical_passed=case['passed'],corrected_wait_assertion_passed=True,**result),indent=2)+'\n')


@pytest.mark.parametrize('case_name',['baseline','reroute'])
def test_wait_acceptance_preserves_relevant_saved_b1_checks(case_name):
 from test_runtime import test_no_obstacle_real_navigation,test_original_c20_drives_real_reroute
 root=Path(environ['EC601_WORKSPACE_ROOT'] + '/ros2_f2_loopback_ws/results/f3b2/final-regression/closed-loop0')
 case=json.loads((root/case_name/'report.json').read_text());evidence={'cases':{case_name:case}}
 (test_no_obstacle_real_navigation if case_name=='baseline' else test_original_c20_drives_real_reroute)(evidence)



def test_wait_acceptance_ignores_unowned_startup_hold_and_path_validation():
 from ec601_recovery_f3.runner import wait_acceptance
 events,odom=_wait_trace()
 common=dict(episode_id='offline-episode',session='offline-session',generation=0,goal_id=None)
 events.extend([dict(common,kind='control_sent',stamp=.01,control={'op':'HOLD'}),dict(common,kind='hold_asserted',stamp=.02,reason='startup TF unavailable'),dict(common,kind='path_validated',stamp=.03,kind_of_route='original')])
 _number_wait_events(events)
 assert wait_acceptance(events,odom)['retired']['stamp']==3.2
