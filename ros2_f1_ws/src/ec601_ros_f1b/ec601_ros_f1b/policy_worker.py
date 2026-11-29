"""Read-only original EC601 imports under its existing venv; JSONL only on stdout."""
import contextlib
import hashlib
import inspect
import json
import math
from pathlib import Path
import sys

# Only source directories are added. No ROS/system site-packages are shared.
sys.path.insert(0,str(Path(__file__).resolve().parent))
from protocol import MAX_LINE, decode, encode, route_id, validate_request
from fixtures import FIXTURES, REPOSITORY
sys.path.insert(0,str(Path(REPOSITORY)/"src"))
with contextlib.redirect_stdout(sys.stderr):
    from wheelchair_navigation.map_graph import load_indoor_map
    from wheelchair_navigation.routing import evaluate_route, shortest_accessible_path, PROTOTYPE_PROFILES, IndeterminateAccessibilityError
    from wheelchair_navigation.recovery import fixed_delay_assistance
    from wheelchair_navigation.recovery_experiment import select_observation_recovery, C20_REFERENCE, SPEED, DEADLINE


class PolicySession:
    def __init__(self):
        self.episode=None
        self.fixture=None
        self.last_time=-1
        self.last_request=0
        self.origin=None
        self.routes=None

    def route_facts(self, fixture_id):
        spec=FIXTURES[fixture_id]
        path=Path(REPOSITORY)/"data/assisted_care_map.json"
        graph=load_indoor_map(path)
        if spec["patch"]=="alternative_unknown":
            graph.edges['main_junction','west_junction']['wheelchair_accessible']='unknown'
        elif spec["patch"]=="original_unknown":
            graph.nodes['main_junction']['wheelchair_accessible']='unknown'
        revision=hashlib.sha256(path.read_bytes()+json.dumps(spec,sort_keys=True).encode()).hexdigest()
        profile=PROTOTYPE_PROFILES['balanced']
        original=evaluate_route(graph,spec['nodes'],profile)
        if original.availability_status=='indeterminate':
            raise IndeterminateAccessibilityError('original accessibility is indeterminate')
        if original.generalized_cost is None:
            raise ValueError('original route is not admissible')
        local=graph.copy();local.remove_edge(*original.nodes[:2])
        try:
            alternative=shortest_accessible_path(local,original.nodes[0],original.nodes[-1],profile)
            status='admissible'
        except IndeterminateAccessibilityError:
            alternative,status=None,'indeterminate'
        except ValueError:
            alternative,status=None,'unavailable'
        def record(route):
            if route is None:return None
            body=dict(revision=revision,nodes=list(route.nodes),edges=[[a,b] for a,b in zip(route.nodes,route.nodes[1:])],
                positions=[list(graph.nodes[n]['pos']) for n in route.nodes],distance=route.distance,
                predicted_time=route.distance/SPEED,synthetic=True,physical_validated=False,
                critical_known=route.availability_status=='known' and route.unknown_attribute_count==0)
            return dict(id=route_id(body),**body)
        defaults=inspect.signature(select_observation_recovery).parameters
        facts=dict(original_time=original.distance/SPEED,alternative_time=None if alternative is None else alternative.distance/SPEED,
                   alternative_status=status,deadline=DEADLINE,common_detour_cap=defaults['common_detour_cap'].default,
                   decision_interval=defaults['decision_interval'].default,speed=SPEED)
        source=Path(REPOSITORY)/'src/wheelchair_navigation'
        provenance=dict(selector='wheelchair_navigation.recovery_experiment.select_observation_recovery',
            timer='wheelchair_navigation.recovery.fixed_delay_assistance',policy='C20_REFERENCE',
            policy_sha256=hashlib.sha256((source/'recovery_experiment.py').read_bytes()).hexdigest(),
            recovery_sha256=hashlib.sha256((source/'recovery.py').read_bytes()).hexdigest(),
            routing_sha256=hashlib.sha256((source/'routing.py').read_bytes()).hexdigest())
        return dict(original_route=record(original),alternative_route=record(alternative),alternative_status=status,
                    facts=facts,provenance=provenance,connector_valid=spec['connector_valid'])

    def evaluate(self, request):
        validate_request(request)
        if request['fixture_id'] not in FIXTURES:raise ValueError('unknown fixture reference')
        if self.episode is not None and (request['episode_id']!=self.episode or request['fixture_id']!=self.fixture):
            raise ValueError('episode or fixture mismatch')
        counter=int(request['request_id'][1:])
        if counter<=self.last_request or request['sim_time']<self.last_time:raise ValueError('stale request or backward time')
        if self.origin is not None and request['origin']!=self.origin:raise ValueError('blockage origin changed')
        if self.routes is None:self.routes=self.route_facts(request['fixture_id'])
        self.episode,self.fixture,self.last_time,self.last_request=request['episode_id'],request['fixture_id'],request['sim_time'],counter
        if request['origin'] is not None:self.origin=request['origin']
        facts=self.routes['facts']
        # This is the original C20 selector, not a locally recreated rule.
        selected=select_observation_recovery(C20_REFERENCE,None,**{k:facts[k] for k in (
            'original_time','alternative_time','alternative_status','deadline','common_detour_cap','decision_interval')})
        schedule=selected['schedule']
        action,reason,epoch,due='PLAN','original functions supplied route facts and C20 schedule',0.0,None
        if request['op']=='decide':
            if request['origin'] is None or request['observation']['blockage']!='BLOCKED' or request['state']!='HOLDING':
                raise ValueError('decisions require current blocked holding state and origin')
            elapsed=request['sim_time']-request['origin']
            if elapsed>=facts['deadline']:raise ValueError('episode horizon reached')
            epoch=math.floor(elapsed/facts['decision_interval'])*facts['decision_interval']
            # Generic execution of the returned schedule; the threshold is never duplicated.
            if math.isfinite(schedule.t_reroute) and epoch>=schedule.t_reroute:
                action,reason,due='REROUTE','original C20 reroute timer due',schedule.t_reroute
            elif fixed_delay_assistance(elapsed=epoch,wait_threshold=schedule.t_help,request_sent=request['request_sent']):
                action,reason,due='REQUEST','original C20 assistance timer due',schedule.t_help
            else:action,reason='WAIT','original C20 schedule has no due unexecuted action'
        data=dict(self.routes,schedule={k:None if not math.isfinite(v) else v for k,v in vars(schedule).items()},
                  policy_epoch=epoch,action_due_at=due)
        return dict(schema_version=1,request_id=request['request_id'],episode_id=request['episode_id'],sim_time=request['sim_time'],
                    status='ok',decision=action,reason=reason,data=data)


def main():
    session=PolicySession()
    for _ in range(512):
        line=sys.stdin.buffer.readline(MAX_LINE+1)
        if not line:break
        request={}
        try:
            request=decode(line)
            reply=session.evaluate(request)
        except Exception as error:
            reason=(type(error).__name__+': '+str(error))[:512]
            print(reason,file=sys.stderr,flush=True)
            reply=dict(schema_version=1,request_id=request.get('request_id','r000000'),episode_id=request.get('episode_id','invalid'),
                       sim_time=request.get('sim_time',0),status='error',decision='HOLD',reason=reason,data={})
        sys.stdout.buffer.write(encode(reply));sys.stdout.buffer.flush()
        if len(line)>MAX_LINE:break


if __name__=='__main__':main()
