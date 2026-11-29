from os import environ
import sys
from pathlib import Path
import uuid
import pytest
F1=Path(environ['EC601_WORKSPACE_ROOT'] + '/ros2_f1_ws/src/ec601_ros_f1b')
sys.path.insert(0,str(F1))
from ec601_ros_f1b.policy_bridge import PolicyClient,VENV_PYTHON
from ec601_ros_f1b.protocol import validate_request
WORKER=Path(environ['EC601_WORKSPACE_ROOT'] + '/ros2_f2_loopback_ws/src/ec601_recovery_f3/ec601_recovery_f3/worker.py')

def test_original_c20_worker_uses_metric_facts_and_unchanged_parameters(tmp_path):
 assert WORKER.exists(),'isolated bridge worker is not implemented'
 with PolicyClient(uuid.uuid4().hex,'bridge-v1',tmp_path/'worker.stderr',command=[VENV_PYTHON,'-I','-B',str(WORKER)]) as client:
  plan=client.query('plan',1.,state='IDLE',blockage='CLEAR');data=plan['data']
  assert data['facts']==dict(original_time=8.4,alternative_time=16.4,alternative_status='admissible',deadline=240,common_detour_cap=60,decision_interval=10,speed=.5)
  assert data['original_route']['nodes']==['A','B','G'] and data['alternative_route']['nodes']==['A','U','V','G']
  assert data['original_route']['critical_known'] and data['alternative_route']['critical_known']
  reply=client.query('decide',1.4,origin=1.2)
  assert reply['decision']=='REROUTE' and reply['data']['policy_epoch']==0 and reply['data']['action_due_at']==0
  assert reply['data']['provenance']['selector']=='wheelchair_navigation.recovery_experiment.select_observation_recovery'
 assert client.process.poll()==0

@pytest.mark.parametrize('mode',['exit','timeout','malformed'])
def test_existing_ipc_rejects_failed_worker_and_reaps_it(tmp_path,mode):
 script=F1/'test/ipc_fault_worker.py'
 with PolicyClient(uuid.uuid4().hex,'bridge-v1',tmp_path/'fault.stderr',command=['/usr/bin/python3','-I','-B',str(script),mode],timeout=.15) as client:
  with pytest.raises((RuntimeError,TimeoutError,ValueError)):client.query('plan',1.,state='IDLE',blockage='CLEAR')
 assert client.process.poll() is not None

def test_future_truth_is_not_an_accepted_worker_request():
 request=dict(schema_version=1,request_id='r000001',episode_id='a'*32,sim_time=1.,origin=None,state='IDLE',op='plan',fixture_id='bridge-v1',request_sent=False,observation=dict(synthetic=True,blockage='CLEAR'),future_clearance=5.)
 with pytest.raises(ValueError):validate_request(request)
