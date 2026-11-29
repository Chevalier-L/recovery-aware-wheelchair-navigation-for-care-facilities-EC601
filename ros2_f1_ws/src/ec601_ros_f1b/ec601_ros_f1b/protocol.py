"""Small JSONL protocol shared by the ROS bridge and isolated policy worker."""
import hashlib
import json
import math
import re

MAX_LINE = 16384
STATES = {"IDLE", "NAVIGATING", "HOLDING", "CANCELING", "WAITING_FOR_ASSISTANCE", "ARRIVED", "UNRESOLVED", "ERROR_HOLD"}


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def encode(value):
    line = (json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)+"\n").encode()
    if len(line) > MAX_LINE:
        raise ValueError("IPC message exceeds 16384 bytes")
    return line


def decode(line):
    if len(line) > MAX_LINE or not line.endswith(b"\n"):
        raise ValueError("IPC message is oversized or incomplete")
    def reject_constant(value):
        raise ValueError("nonfinite JSON constant")
    value = json.loads(line, parse_constant=reject_constant)
    if not isinstance(value, dict):
        raise ValueError("IPC message must be an object")
    return value


def validate_request(value):
    keys={"schema_version","request_id","episode_id","sim_time","origin","state","op","fixture_id","request_sent","observation"}
    if set(value)!=keys or type(value["schema_version"]) is not int or value["schema_version"]!=1:
        raise ValueError("unsupported request schema")
    if not isinstance(value["request_id"],str) or not re.fullmatch(r"r[0-9]{6}",value["request_id"]):
        raise ValueError("invalid request ID")
    if not isinstance(value["episode_id"],str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",value["episode_id"]):
        raise ValueError("invalid episode ID")
    if not finite(value["sim_time"]) or value["sim_time"]<0:
        raise ValueError("invalid simulation time")
    if value["origin"] is not None and (not finite(value["origin"]) or not 0<=value["origin"]<=value["sim_time"]):
        raise ValueError("invalid blockage origin")
    if value["state"] not in STATES or value["op"] not in ("plan","decide") or type(value["request_sent"]) is not bool:
        raise ValueError("invalid request state/operation")
    if not isinstance(value["fixture_id"],str) or len(value["fixture_id"])>64:
        raise ValueError("invalid fixture reference")
    observation=value["observation"]
    if not isinstance(observation,dict) or set(observation)!={"synthetic","blockage"} or observation["synthetic"] is not True or observation["blockage"] not in ("CLEAR","BLOCKED","UNKNOWN"):
        raise ValueError("invalid public blockage observation")
    return value


def route_id(body):
    return "route-"+hashlib.sha256(json.dumps(body,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()


def validate_route(route):
    keys={"id","revision","nodes","edges","positions","distance","predicted_time","synthetic","physical_validated","critical_known"}
    if not isinstance(route,dict) or set(route)!=keys:
        raise ValueError("invalid route schema")
    if route["synthetic"] is not True or route["physical_validated"] is not False or type(route["critical_known"]) is not bool:
        raise ValueError("invalid synthetic route declarations")
    nodes=route["nodes"]
    if not isinstance(nodes,list) or not 2<=len(nodes)<=64 or not all(isinstance(n,str) and 0<len(n)<=128 for n in nodes):
        raise ValueError("invalid route nodes")
    if route["edges"] != [[a,b] for a,b in zip(nodes,nodes[1:])]:
        raise ValueError("route edge order changed")
    if len(route["positions"])!=len(nodes) or not all(isinstance(v,list) and len(v)==2 and all(finite(x) for x in v) for v in route["positions"]):
        raise ValueError("invalid synthetic route positions")
    if not all(finite(route[k]) and route[k]>0 for k in ("distance","predicted_time")):
        raise ValueError("invalid route measurements")
    if not isinstance(route["revision"],str) or not re.fullmatch(r"[0-9a-f]{64}",route["revision"]):
        raise ValueError("invalid route revision")
    if route["id"] != route_id({k:v for k,v in route.items() if k!="id"}):
        raise ValueError("route identity does not match its immutable content")
    return route


def validate_response(value, request):
    if set(value)!={"schema_version","request_id","episode_id","sim_time","status","decision","reason","data"}:
        raise ValueError("invalid response schema")
    if type(value["schema_version"]) is not int or not finite(value["sim_time"]) or any(value[k]!=request[k] for k in ("schema_version","request_id","episode_id","sim_time")):
        raise ValueError("IPC response does not match its request")
    if value["status"] not in ("ok","error") or value["decision"] not in ("PLAN","WAIT","REROUTE","REQUEST","HOLD"):
        raise ValueError("invalid policy response")
    if not isinstance(value["reason"],str) or len(value["reason"])>512 or not isinstance(value["data"],dict):
        raise ValueError("invalid response details")
    if value["status"]=="error":
        raise ValueError("worker rejected request: "+value["reason"])
    data=value["data"]
    required={"original_route","alternative_route","alternative_status","schedule","facts","provenance","connector_valid","policy_epoch","action_due_at"}
    if set(data)!=required or data["alternative_status"] not in ("admissible","unavailable","indeterminate"):
        raise ValueError("invalid route facts")
    validate_route(data["original_route"])
    if data["alternative_route"] is not None: validate_route(data["alternative_route"])
    if (data["alternative_status"]=="admissible") != (data["alternative_route"] is not None):
        raise ValueError("inconsistent alternative availability")
    schedule=data["schedule"]
    if set(schedule)!={"t_help","t_reroute"} or not all(v is None or (finite(v) and v>=0) for v in schedule.values()):
        raise ValueError("invalid original policy schedule")
    facts=data["facts"]
    required_facts={"original_time","alternative_time","alternative_status","deadline","common_detour_cap","decision_interval","speed"}
    if not isinstance(facts,dict) or set(facts)!=required_facts:
        raise ValueError("invalid policy fact schema")
    if not all(finite(facts[k]) and facts[k]>0 for k in ("original_time","deadline","speed")) or not finite(facts["common_detour_cap"]) or facts["common_detour_cap"]<0:
        raise ValueError("invalid policy time, speed or cap")
    if type(facts["decision_interval"]) is not int or facts["decision_interval"]<=0 or facts["alternative_status"]!=data["alternative_status"]:
        raise ValueError("invalid policy interval or alternative status")
    if facts["original_time"]!=data["original_route"]["predicted_time"] or not math.isclose(facts["original_time"],data["original_route"]["distance"]/facts["speed"]):
        raise ValueError("inconsistent original travel prediction")
    if facts["deadline"]<facts["original_time"]:
        raise ValueError("horizon shorter than original route")
    alternative=data["alternative_route"]
    if alternative is None:
        if facts["alternative_time"] is not None:raise ValueError("unavailable alternative has a travel prediction")
    elif facts["alternative_time"]!=alternative["predicted_time"] or not math.isclose(facts["alternative_time"],alternative["distance"]/facts["speed"]):
        raise ValueError("inconsistent alternative travel prediction")
    if type(data["connector_valid"]) is not bool or not finite(data["policy_epoch"]) or data["policy_epoch"]<0 or data["policy_epoch"]%facts["decision_interval"]:
        raise ValueError("invalid connector declaration or policy epoch")
    if data["action_due_at"] is not None and (not finite(data["action_due_at"]) or data["action_due_at"]<0):
        raise ValueError("invalid due timer")
    provenance=data["provenance"]
    if not isinstance(provenance,dict) or set(provenance)!={"selector","timer","policy","policy_sha256","recovery_sha256","routing_sha256"}:
        raise ValueError("invalid original function provenance")
    if provenance["selector"]!="wheelchair_navigation.recovery_experiment.select_observation_recovery" or provenance["timer"]!="wheelchair_navigation.recovery.fixed_delay_assistance" or provenance["policy"]!="C20_REFERENCE":
        raise ValueError("missing original C20 function provenance")
    if not all(isinstance(provenance[k],str) and re.fullmatch(r"[0-9a-f]{64}",provenance[k]) for k in ("policy_sha256","recovery_sha256","routing_sha256")):
        raise ValueError("invalid source hash")
    if request["op"]=="plan" and value["decision"]!="PLAN":
        raise ValueError("unexpected planning decision")
    if request["op"]=="decide" and value["decision"] not in ("WAIT","REROUTE","REQUEST"):
        raise ValueError("unexpected recovery decision")
    if value["decision"]=="REROUTE" and data["alternative_status"]!="admissible":
        raise ValueError("reroute has no admissible alternative")
    return value
