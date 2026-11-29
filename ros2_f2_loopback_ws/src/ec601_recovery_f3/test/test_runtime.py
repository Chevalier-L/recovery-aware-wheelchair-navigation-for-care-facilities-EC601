import importlib.util
import json
from pathlib import Path
import pytest

@pytest.fixture(scope='module')
def evidence(tmp_path_factory):
 assert importlib.util.find_spec('ec601_recovery_f3.runner') is not None,'real F3 execution adapter is not implemented'
 from ec601_recovery_f3.runner import run_batch
 return run_batch(tmp_path_factory.mktemp('closed-loop'))

def test_no_obstacle_real_navigation(evidence):
 c=evidence['cases']['baseline'];assert c['passed'],c.get('errors')
 assert c['arrival']['status']==4 and c['position_error']<=.15 and c['heading_error']<=.174533
 assert c['measured_motion']>.1 and c['blocked_observations']==0

def test_original_c20_drives_real_reroute(evidence):
 c=evidence['cases']['reroute'];assert c['passed'],c.get('errors')
 assert c['policy_decision']['decision']=='REROUTE' and c['policy_decision']['data']['policy_epoch']==0
 assert c['original_motion_before_obstacle']>=.04 and c['scan_changed_beams']>=3 and c['costmap_lethal']>=3
 assert c['retired']['status']==5 and c['arrival']['status']==4 and c['assistance_requests']==0
 assert c['max_y']>-.35 and c['max_corridor_error']<=.35 and c['forbidden_footprint_entries']==0
 assert c['position_error']<=.15 and c['heading_error']<=.174533

def test_real_goal_ownership_and_terminal_order(evidence):
 c=evidence['cases']['reroute'];assert c['max_active_goals']==1
 assert c['retired']['sequence']<c['replacement_sent']['sequence']<c['replacement_accepted']['sequence']
 assert c['retired']['goal_id']!=c['arrival']['goal_id']

def test_owned_supervisor_lease_fault_and_restart(evidence):
 c=evidence['cases']['lease'];assert c['passed'],c.get('errors')
 assert c['zero_latency']<=.6 and c['gate_reason']=='supervisor_lease_expired'
 assert c['restart_held'] and c['legacy_release_rejected'] and c['stale_release_rejected']

def test_owned_worker_failure_holds_without_policy_fabrication(evidence):
 c=evidence['cases']['worker'];assert c['passed'],c.get('errors')
 assert c['zero_latency']<=.6 and c['policy_decisions']==0 and c['final_state']=='FAULT_HELD'

def test_all_owned_processes_are_reaped(evidence):
 assert evidence['passed']
 for c in evidence['cases'].values():
  assert c['cleanup']['unreaped']==[] and c['cleanup']['forced_kills']==[]
