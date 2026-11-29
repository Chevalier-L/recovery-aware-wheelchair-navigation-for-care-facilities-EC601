"""Venv-only public fixture adapter; never imports ROS or scenario schedules."""
from os import environ
import hashlib
import inspect
import json
from pathlib import Path
import sys

F1=Path(environ['EC601_WORKSPACE_ROOT'] + '/ros2_f1_ws/src/ec601_ros_f1b/ec601_ros_f1b')
sys.path.insert(0,str(F1))
import policy_worker as legacy
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import fixture_path
for fixture_id in ['bridge-v1','bridge-restricted-v1']:
 legacy.FIXTURES[fixture_id]={'nodes':('A','B','G'),'patch':None,'connector_valid':True}

class BridgeSession(legacy.PolicySession):
 def route_facts(self,fixture_id):
  fixture_file=fixture_path(fixture_id)
  fixture=json.loads(fixture_file.read_text());graph=legacy.load_indoor_map(fixture_file);profile=legacy.PROTOTYPE_PROFILES['balanced']
  original=legacy.evaluate_route(graph,fixture['bridge']['original_nodes'],profile)
  if original.availability_status=='indeterminate':raise legacy.IndeterminateAccessibilityError('unknown original accessibility')
  if original.generalized_cost is None:raise ValueError('original route inaccessible')
  local=graph.copy();local.remove_edge(*original.nodes[:2])
  try:alternative=legacy.shortest_accessible_path(local,original.nodes[0],original.nodes[-1],profile);status='admissible'
  except legacy.IndeterminateAccessibilityError:alternative=None;status='indeterminate'
  except ValueError:alternative=None;status='unavailable'
  revision=hashlib.sha256(fixture_file.read_bytes()).hexdigest()
  def route(value):
   if value is None:return None
   body=dict(revision=revision,nodes=list(value.nodes),edges=[[a,b] for a,b in zip(value.nodes,value.nodes[1:])],positions=[list(graph.nodes[n]['pos']) for n in value.nodes],distance=value.distance,predicted_time=value.distance/legacy.SPEED,synthetic=True,physical_validated=False,critical_known=value.availability_status=='known' and value.unknown_attribute_count==0)
   return dict(id=legacy.route_id(body),**body)
  defaults=inspect.signature(legacy.select_observation_recovery).parameters
  facts=dict(original_time=original.distance/legacy.SPEED,alternative_time=alternative.distance/legacy.SPEED if alternative else None,alternative_status=status,deadline=legacy.DEADLINE,common_detour_cap=defaults['common_detour_cap'].default,decision_interval=defaults['decision_interval'].default,speed=legacy.SPEED)
  source=Path(legacy.REPOSITORY)/'src/wheelchair_navigation'
  provenance=dict(selector='wheelchair_navigation.recovery_experiment.select_observation_recovery',timer='wheelchair_navigation.recovery.fixed_delay_assistance',policy='C20_REFERENCE',**{k:hashlib.sha256((source/name).read_bytes()).hexdigest() for k,name in [('policy_sha256','recovery_experiment.py'),('recovery_sha256','recovery.py'),('routing_sha256','routing.py')]})
  return dict(original_route=route(original),alternative_route=route(alternative),alternative_status=status,facts=facts,provenance=provenance,connector_valid=True)

def main():
 session=BridgeSession()
 for _ in range(512):
  line=sys.stdin.buffer.readline(legacy.MAX_LINE+1)
  if not line:break
  request={}
  try:request=legacy.decode(line);reply=session.evaluate(request)
  except Exception as error:
   reply=dict(schema_version=1,request_id=request.get('request_id','r000000'),episode_id=request.get('episode_id','invalid'),sim_time=request.get('sim_time',0),status='error',decision='HOLD',reason=(type(error).__name__+': '+str(error))[:512],data={})
  sys.stdout.buffer.write(legacy.encode(reply));sys.stdout.buffer.flush()
  if len(line)>legacy.MAX_LINE:break
if __name__=='__main__':main()
