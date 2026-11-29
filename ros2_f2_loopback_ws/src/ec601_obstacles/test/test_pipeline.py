import pytest
from ec601_obstacles.runner import run_suite

@pytest.fixture(scope='module')
def evidence(tmp_path_factory):
 return run_suite(tmp_path_factory.mktemp('pipeline'),domain=174)

def test_unobstructed_real_navigation(evidence):
 c=evidence['cases']['baseline'];assert c['passed'] and c['status']==4 and c['raw_modified_agree']

def test_geometry_in_actual_scans(evidence):
 c=evidence['cases']['obstacle'];assert c['geometry_sample']['changed_beams']>=3 and c['max_geometry_error']<2e-5
 beam=c['geometry_sample']['forward_beam'];assert abs(beam['modified']-beam['expected_front_distance'])<2e-5

def test_actual_costmap_marking_and_static_walls(evidence):
 c=evidence['cases']['obstacle'];assert c['marked']['lethal']>=5 and c['marked']['static_lethal']>5 and 0<=c['mark_latency']<=1

def test_finite_clearing_and_no_auto_resume(evidence):
 c=evidence['cases']['obstacle'];assert c['cleared']['lethal']==0 and c['clear_latency']<=1 and c['no_auto_resume']
 assert c['observation']['status']=='BLOCKED' and c['clear_observation']['status']=='CLEAR'

def test_independent_protection_and_stopping(evidence):
 c=evidence['cases']['obstacle'];assert c['stop_decision']['reason']=='collision_monitor_stop'
 assert c['zero_odometry']['v']==0 and c['activation_to_zero_odom']<=.5 and c['residual_after_activation_m']<=.1
 assert evidence['command_graph']['protected_publishers']==['collision_monitor']

def test_sensor_loss_unknown_and_hold(evidence):
 c=evidence['cases']['sensor_loss'];assert c['passed'] and c['unknown']['status']=='UNKNOWN' and c['gate']['hold']

def test_real_tf_loss_unknown_and_hold(evidence):
 c=evidence['cases']['tf_loss'];assert c['passed'] and c['unknown']['status']=='UNKNOWN' and c['gate']['hold']

def test_command_loss_watchdog_and_process_loss_gap(evidence):
 c=evidence['cases']['controller_loss'];assert c['passed'] and c['gate']['reason'].startswith('command:')
 c=evidence['cases']['protection_loss'];assert c['passed'] and not c['explicit_zero_after_loss']
 assert .8<=c['zero_odometry']['t']-c['last_nonzero_protected']['t']<=1.4

def test_repeatability_and_click_validation(evidence):
 assert len(evidence['cases']['repeated']['cycles'])==2 and evidence['cases']['click_validation']['passed']

def test_owned_shutdown_and_suite_verdict(evidence):
 assert evidence['passed'],evidence['errors']
 assert evidence['cleanup']['forced_kills']==[] and evidence['cleanup']['unreaped']==[] and evidence['lifecycle_shutdown_errors']==[]
 assert set(evidence['states'].values())=={4}
