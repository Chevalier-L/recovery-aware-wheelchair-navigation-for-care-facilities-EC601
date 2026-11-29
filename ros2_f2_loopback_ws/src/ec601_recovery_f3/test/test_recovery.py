"""F3-B2 deterministic contracts; no navigation stack or accelerated Loopback."""
from os import environ
import importlib
import math
from pathlib import Path
import uuid
import pytest

def state_module():
 spec=importlib.util.find_spec('ec601_recovery_f3.recovery_state')
 assert spec is not None,'F3-B2 outcome/assistance contracts are missing'
 return importlib.import_module('ec601_recovery_f3.recovery_state')

def test_blockage_and_deadline_origin_are_explicit_and_immutable():
 m=state_module();w=m.RecoveryWindow();assert w.origin is None
 w.blocked(12.5);w.blocked(13.);assert w.origin==12.5 and w.deadline==252.5
 assert w.choose(252.5,request_due=True)=='WAIT'
 assert w.choose(252.5001,clear_ready=True,request_due=True)=='DEADLINE'

@pytest.mark.parametrize('elapsed,arrived',[(239.99,True),(240.,True),(240.001,False)])
def test_inclusive_qualified_completion_boundary(elapsed,arrived):
 m=state_module();w=m.RecoveryWindow();w.blocked(10.)
 assert w.complete(10.+elapsed,qualified=True)==arrived
 if arrived:assert w.terminal=='ARRIVED'
 else:assert w.expire(10.+elapsed) and w.terminal=='UNRESOLVED'

def test_clear_tie_precedes_uncommitted_request_but_cannot_rewrite_history():
 m=state_module();w=m.RecoveryWindow();w.blocked(10.)
 assert w.choose(30.,clear_ready=True,request_due=True)=='CLEAR'
 h=m.AssistanceHistory('episode');r=h.initiate(30.)
 assert h.initiate(30.01)==r and h.count==1
 # Delayed CLEAR can allow resume; it cannot erase the legitimate earlier request.
 assert w.choose(30.1,clear_ready=True)=='CLEAR' and h.count==1

def test_terminal_deadline_cannot_be_reopened_or_arrival_overwritten():
 m=state_module();w=m.RecoveryWindow();w.blocked(1.);assert w.expire(241.01)
 assert not w.complete(241.,qualified=True) and w.choose(242.,clear_ready=True)=='TERMINAL'
 a=m.RecoveryWindow();a.blocked(1.);assert a.complete(20.,qualified=True)
 assert not a.expire(242.) and a.terminal=='ARRIVED'

def test_unqualified_result_is_not_arrival_and_pending_is_not_deadline_unresolved():
 m=state_module();w=m.RecoveryWindow();w.blocked(10.)
 assert not w.complete(20.,qualified=False)
 assert w.metrics(8.4,0)['unresolved'] is None
 assert w.complete(30.,qualified=True)
 metrics=w.metrics(8.4,1);assert metrics['censored_delay']==pytest.approx(11.6)
 assert metrics['individual_cost']==pytest.approx(41.6)

def test_assistance_correlates_deduplicates_and_does_not_mean_clear():
 m=state_module();h=m.AssistanceHistory(uuid.uuid4().hex);r=h.initiate(21.)
 ack={**r,'status':'ACKNOWLEDGED','stamp':21.1}
 assert not h.apply({**ack,'request_id':'wrong'})
 assert h.apply(ack) and not h.apply(ack)
 assert h.status=='ACKNOWLEDGED' and h.cleared_at is None and h.completed_at is None
 assert h.apply({**ack,'status':'COMPLETED','stamp':22.})
 assert h.status=='COMPLETED' and h.cleared_at is None
 assert not h.apply({**ack,'stamp':23.})
 assert not h.apply({**r,'status':'COMPLETED','stamp':24.},terminal=True)
 assert h.count==1 and h.initiate(25.)==r

def test_assistance_registry_replay_survives_local_endpoint_restart(tmp_path):
 m=state_module();h=m.AssistanceHistory('public-episode');r=h.initiate(21.)
 registry=m.AssistanceRegistry(tmp_path/'ledger.json')
 a=registry.receive(r,21.1);b=registry.receive(r,21.2)
 assert a['request_id']==b['request_id']==r['request_id'] and registry.logical_requests==1
 restored=m.AssistanceRegistry(tmp_path/'ledger.json');restored.receive(r,22.)
 assert restored.logical_requests==1
 complete={**r,'status':'COMPLETED','stamp':23.}
 restored.complete(complete,23.);restored.complete(complete,23.1)
 assert restored.completions==1
 with pytest.raises(ValueError):restored.receive({**r,'initiated_at':20.},24.)

def test_continuation_uses_measured_route_suffix_without_backtracking():
 from ec601_recovery_f3 import paths
 assert hasattr(paths,'continuation'),'measured-pose route suffix is missing'
 catalog=paths.densify([(-2.7,-2.),(.2,-2.),(1.5,-2.)])
 result=paths.continuation((-.2,-1.98,0.),catalog)
 assert result[0][:2]==(-.2,-1.98) and result[-1][:2]==(1.5,-2.)
 assert min(p[0] for p in result)>=-.200001
 assert paths.validate_path(result,paths.load_map())['valid']
 with pytest.raises(ValueError):paths.continuation((-.2,-1.,0.),catalog)

def test_restricted_fixture_is_explicit_and_original_geometry_unchanged(tmp_path):
 from ec601_recovery_f3 import paths
 assert hasattr(paths,'fixture_path'),'explicit restricted fixture lookup is missing'
 original=paths.load_fixture();restricted=paths.load_fixture('bridge-restricted-v1')
 assert original['nodes']==restricted['nodes']
 assert original['bridge']['original_nodes']==restricted['bridge']['original_nodes']
 assert any(e['wheelchair_accessible'] is False for e in restricted['edges'])
 import sys
 sys.path.insert(0,environ['EC601_WORKSPACE_ROOT'] + '/ros2_f1_ws/src/ec601_ros_f1b')
 from ec601_ros_f1b.policy_bridge import PolicyClient,VENV_PYTHON
 worker=paths.PACKAGE/'ec601_recovery_f3/worker.py'
 with PolicyClient(uuid.uuid4().hex,'bridge-restricted-v1',tmp_path/'worker.stderr',command=[VENV_PYTHON,'-I','-B',str(worker)]) as c:
  p=c.query('plan',2.,state='IDLE',blockage='CLEAR');assert p['data']['alternative_route'] is None
  assert p['data']['facts']['alternative_status']=='unavailable'
  for elapsed,expected in [(0.,'WAIT'),(9.99,'WAIT'),(10.,'WAIT'),(19.99,'WAIT'),(20.,'REQUEST')]:
   r=c.query('decide',3.+elapsed,origin=3.);assert r['decision']==expected
  assert r['data']['policy_epoch']==20 and r['data']['action_due_at']==20
  r=c.query('decide',33.,origin=3.,request_sent=True);assert r['decision']=='WAIT'
