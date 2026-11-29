"""Real isolated worker checks and comparison with the authoritative functions."""
from os import environ
import json
import subprocess
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[3]
VENV = environ['EC601_WORKSPACE_ROOT'] + '/.venv/bin/python'


def client(tmp_path, fixture="no_alternative", **kwargs):
    try:
        from ec601_ros_f1b.policy_bridge import PolicyClient
    except ImportError as error:
        raise AssertionError("F1B isolated policy bridge is not implemented") from error
    return PolicyClient("unit", fixture, ROOT/"results/f1b/unit"/tmp_path.name/"worker.stderr", **kwargs)


def direct_reference(alternative):
    code = """
import sys,json,math
from os import environ
sys.path.insert(0,environ['EC601_WORKSPACE_ROOT'] + '/src')
from wheelchair_navigation.map_graph import load_indoor_map
from wheelchair_navigation.routing import evaluate_route,shortest_accessible_path,PROTOTYPE_PROFILES
from wheelchair_navigation.recovery_experiment import select_observation_recovery,C20_REFERENCE
from wheelchair_navigation.recovery import fixed_delay_assistance
g=load_indoor_map(environ['EC601_WORKSPACE_ROOT'] + '/data/assisted_care_map.json')
p=PROTOTYPE_PROFILES['balanced']; nodes=('main_junction','nurse_station' if sys.argv[1]=='yes' else 'accessible_bathroom')
r=evaluate_route(g,nodes,p); local=g.copy();local.remove_edge(*nodes[:2])
try: a=shortest_accessible_path(local,nodes[0],nodes[-1],p)
except ValueError: a=None
s=select_observation_recovery(C20_REFERENCE,None,original_time=r.distance/.5,alternative_time=None if a is None else a.distance/.5,alternative_status='unavailable' if a is None else 'admissible')['schedule']
print(json.dumps(dict(schedule={k:None if not math.isfinite(v) else v for k,v in vars(s).items()},nodes=None if a is None else a.nodes,requests=[fixed_delay_assistance(elapsed=t,wait_threshold=s.t_help,request_sent=False) for t in (0,19,20)])))
"""
    return json.loads(subprocess.check_output([VENV,"-I","-B","-c",code,"yes" if alternative else "no"],text=True,timeout=3))


@pytest.mark.parametrize("fixture,alternative", [("no_alternative",False),("alternative",True)])
def test_worker_uses_original_schedule_and_routes(tmp_path,fixture,alternative):
    with client(tmp_path,fixture) as policy:
        reply=policy.query("plan",100,blockage="CLEAR",state="IDLE")
        reference=direct_reference(alternative)
        assert reply["data"]["schedule"] == reference["schedule"]
        actual=reply["data"]["alternative_route"]
        assert (None if actual is None else actual["nodes"]) == reference["nodes"]
        assert reply["data"]["provenance"]["selector"].endswith("select_observation_recovery")
        assert len(reply["data"]["provenance"]["policy_sha256"]) == 64
        assert reply["data"]["facts"]["deadline"] == 240


def test_c20_threshold_and_at_most_once_input(tmp_path):
    with client(tmp_path) as policy:
        policy.query("plan",100,blockage="CLEAR",state="IDLE")
        assert policy.query("decide",100,origin=100)["decision"] == "WAIT"
        assert policy.query("decide",119.999,origin=100)["decision"] == "WAIT"
        assert policy.query("decide",120,origin=100)["decision"] == "REQUEST"
        assert policy.query("decide",120,origin=100,request_sent=True)["decision"] == "WAIT"
        assert direct_reference(False)["requests"] == [False,False,True]


def test_indeterminate_alternative_is_not_fabricated(tmp_path):
    with client(tmp_path,"unknown_alternative") as policy:
        reply=policy.query("decide",100,origin=100)
        assert reply["data"]["alternative_status"] == "indeterminate"
        assert reply["data"]["alternative_route"] is None
        assert reply["decision"] == "WAIT"


def test_worker_rejects_backward_time_and_unknown_original(tmp_path):
    with client(tmp_path) as policy:
        policy.query("plan",100,blockage="CLEAR",state="IDLE")
        with pytest.raises(ValueError): policy.query("decide",99,origin=99)
    with client(tmp_path,"unknown_original") as policy:
        with pytest.raises(ValueError): policy.query("plan",100,blockage="CLEAR",state="IDLE")


@pytest.mark.parametrize("fault", ["malformed","mismatch","timeout","exit","oversize"])
def test_bad_ipc_is_bounded_and_worker_reaped(tmp_path,fault):
    import sys
    command=[sys.executable,"-I","-B",str(Path(__file__).with_name("ipc_fault_worker.py")),fault]
    policy=client(tmp_path,command=command,timeout=.3)
    pid=policy.process.pid
    try:
        with pytest.raises((ValueError,TimeoutError,RuntimeError)):
            policy.query("plan",100,blockage="CLEAR",state="IDLE")
    finally: policy.close()
    assert policy.process.poll() is not None
    assert not Path('/proc',str(pid)).exists()


def test_worker_rejects_malformed_schema_episode_and_oversize():
    from ec601_ros_f1b.policy_bridge import WORKER_SCRIPT
    request=dict(schema_version=1,request_id="r000001",episode_id="unit",sim_time=100.0,
                 origin=None,state="IDLE",op="plan",fixture_id="no_alternative",request_sent=False,
                 observation=dict(synthetic=True,blockage="CLEAR"))
    inputs=[json.dumps(request),json.dumps({**request,"request_id":"r000002","episode_id":"other"}),
            json.dumps({**request,"request_id":"r000003","schema_version":99}),"x"*17000]
    completed=subprocess.run([VENV,"-I","-B",str(WORKER_SCRIPT)],input='\n'.join(inputs)+'\n',capture_output=True,text=True,timeout=4)
    replies=[json.loads(line) for line in completed.stdout.splitlines()]
    assert len(replies)==4
    assert replies[0]["status"]=="ok"
    assert all(r["status"]=="error" for r in replies[1:])


@pytest.mark.parametrize("fault",["schema_bool","connector_type","source_hash","deadline_nan","time_inconsistent","epoch_nan"])
def test_response_fields_are_strictly_validated(tmp_path,fault):
    from copy import deepcopy
    from ec601_ros_f1b.protocol import validate_response
    with client(tmp_path) as policy:
        good=policy.query("plan",100,blockage="CLEAR",state="IDLE")
    bad=deepcopy(good)
    if fault=="schema_bool":bad["schema_version"]=True
    elif fault=="connector_type":bad["data"]["connector_valid"]="yes"
    elif fault=="source_hash":bad["data"]["provenance"]["policy_sha256"]="unverified"
    elif fault=="deadline_nan":bad["data"]["facts"]["deadline"]=float("nan")
    elif fault=="time_inconsistent":bad["data"]["facts"]["original_time"]=999
    elif fault=="epoch_nan":bad["data"]["policy_epoch"]=float("nan")
    request={k:good[k] for k in ("schema_version","request_id","episode_id","sim_time")}|dict(op="plan")
    with pytest.raises(ValueError):validate_response(bad,request)
