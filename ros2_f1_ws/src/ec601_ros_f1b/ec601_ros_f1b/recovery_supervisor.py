"""ROS execution coordinator; recovery choices come only from the EC601 worker."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
import math
from pathlib import Path
from time import monotonic
from action_msgs.msg import GoalStatus
from geometry_msgs.msg import PoseStamped
from nav2_msgs.action import FollowPath
from rclpy.action import ActionClient
from rclpy.clock import Clock as RclClock, ClockType
from rclpy.node import Node
from rclpy.parameter import Parameter
from rclpy.qos import DurabilityPolicy, QoSProfile
from rosgraph_msgs.msg import Clock
from std_msgs.msg import String
from std_srvs.srv import Trigger
from unique_identifier_msgs.msg import UUID
from .fixtures import FIXTURES
from .policy_bridge import PolicyClient
from .protocol import MAX_LINE, finite, validate_route


class RecoverySupervisor(Node):
    def __init__(self, namespace, episode_id, fixture_id, output_dir):
        super().__init__('recovery_supervisor', namespace=namespace,
            cli_args=['--ros-args','-r',f'/clock:={namespace}/clock'],
            use_global_arguments=False,
            parameter_overrides=[Parameter('use_sim_time',value=True)])
        self.episode_id,self.fixture_id=episode_id,fixture_id
        self.output_dir=Path(output_dir);self.output_dir.mkdir(parents=True,exist_ok=True)
        self.state,self.reason='IDLE','awaiting coherent synthetic inputs'
        self.events=[];self.sim_time=None;self.origin=None
        self.clock_wall=self.observation_wall=monotonic();self.frame_wait=None
        self.observation=None;self.last_sequence=0;self.consumed=None
        self.routes=None;self.horizon=None;self.pending=None;self.decided=None;self.queued=None;self.last_cycle=None
        self.goal=None;self.goal_token=None;self.goal_route=None;self.goal_counter=0
        self.sending=False;self.send_wall=0;self.cancel_sent=False;self.cancel_wall=0
        self.stop_target=None;self.stop_reason=None;self.rerouted=False
        self.assistance_initiated=False;self.assistance_acknowledged=False;self.assistance_status='not_requested'
        self.assistance_id=None;self.assistance_future=None;self.assistance_wall=0
        self.server_wait=None;self.closed=False;self.obsolete_ignored=0
        self.policy=PolicyClient(episode_id,fixture_id,self.output_dir/'policy.stderr')
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='f1b-policy')
        qos=QoSProfile(depth=256,durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.event_publisher=self.create_publisher(String,'recovery_events',qos)
        self.create_subscription(Clock,'clock',self.on_clock,10)
        self.create_subscription(String,'recovery_observation',self.on_observation,10)
        self.action=ActionClient(self,FollowPath,'mock_follow_path')
        self.steps=self.create_client(Trigger,'advance_mock')
        self.assistance=self.create_client(Trigger,'request_assistance')
        self.timer=self.create_timer(.02,self.tick,clock=RclClock(clock_type=ClockType.STEADY_TIME))

    def log(self,kind,source,reason,**fields):
        if len(self.events)>=1024:
            if self.state not in ('ARRIVED','UNRESOLVED','ERROR_HOLD'):
                self.stop('ERROR_HOLD','event log capacity reached')
            return
        route=self.goal_route
        event=dict(episode_id=self.episode_id,event_sequence=len(self.events)+1,sim_time=self.sim_time,
            synthetic=True,source=source,state=self.state,kind=kind,reason=reason,
            route_id=route['id'] if route else None,route_revision=route['revision'] if route else None,
            goal_id=self.token_id(self.goal_token) if self.goal_token else None)
        event.update(fields);self.events.append(event)
        self.event_publisher.publish(String(data=json.dumps(event,sort_keys=True,allow_nan=False)))

    @staticmethod
    def token_id(token):return bytes([token]*16).hex()

    def transition(self,state,reason):
        self.state,self.reason=state,reason
        self.log('state','supervisor',reason)

    def on_clock(self,message):
        value=message.clock.sec+message.clock.nanosec/1e9
        if not finite(value) or value<=0:
            self.stop('ERROR_HOLD','invalid clock');return
        if self.sim_time is not None and value<self.sim_time:
            self.stop('ERROR_HOLD','backward clock jump');return
        changed=self.sim_time!=value
        self.sim_time=value;self.clock_wall=monotonic()
        if changed:self.log('clock','clock','controlled simulation timestamp')
        if self.origin is not None and self.horizon is not None and value-self.origin>=self.horizon:
            self.stop('UNRESOLVED','deadline');return
        self.consume_observation()
        self.track_frame_wait()

    def on_observation(self,message):
        try:
            if len(message.data.encode())>MAX_LINE:raise ValueError('oversized observation')
            value=json.loads(message.data)
            if not isinstance(value,dict):raise ValueError('observation must be an object')
            if value.get('episode_id')!=self.episode_id:
                self.log('observation_ignored','ros_observation','other episode');return
            keys={'schema_version','episode_id','sequence','observed_at','synthetic','blockage','pose'}
            if set(value)!=keys or value['schema_version']!=1 or value['synthetic'] is not True:
                raise ValueError('invalid observation schema')
            if type(value['sequence']) is not int or value['sequence']<=self.last_sequence:
                self.log('observation_ignored','ros_observation','stale sequence');return
            if not finite(value['observed_at']) or value['observed_at']<=0 or value['blockage'] not in ('BLOCKED','CLEAR','UNKNOWN'):
                raise ValueError('invalid observation stamp or blockage')
            pose=value['pose']
            if not isinstance(pose,dict) or set(pose)!={'available','node_id','position'} or type(pose['available']) is not bool:
                raise ValueError('invalid pose status')
            if pose['available'] and (not isinstance(pose['node_id'],str) or not isinstance(pose['position'],list)
                    or len(pose['position'])!=2 or not all(finite(v) for v in pose['position'])):
                raise ValueError('invalid pose information')
            self.observation=value;self.last_sequence=value['sequence'];self.observation_wall=monotonic()
            self.consume_observation();self.track_frame_wait()
        except (ValueError,TypeError,KeyError) as error:
            self.stop('ERROR_HOLD','invalid observation: '+str(error))

    def tag(self):
        if not self.observation:return None
        pose=self.observation['pose']
        return (self.sim_time,self.observation['observed_at'],self.observation['blockage'],pose['available'],
                pose['node_id'],tuple(pose['position']) if isinstance(pose['position'],list) else None)

    def coherent(self):
        return self.sim_time is not None and self.observation is not None and self.observation['observed_at']==self.sim_time

    def track_frame_wait(self):
        if self.coherent():self.frame_wait=None
        elif self.frame_wait is None:self.frame_wait=monotonic()

    def consume_observation(self):
        if not self.coherent() or self.tag()==self.consumed:return
        self.consumed=self.tag()
        if self.state in ('ARRIVED','UNRESOLVED','ERROR_HOLD'):return
        self.log('observation','ros_observation','coherent public synthetic frame',blockage=self.observation['blockage'])
        if self.observation['blockage']=='UNKNOWN' or not self.observation['pose']['available']:
            self.stop('ERROR_HOLD','sensor or localization unavailable');return
        if self.observation['blockage']=='BLOCKED':
            if self.origin is None:self.origin=self.sim_time
            if not self.rerouted and (self.goal is not None or self.sending or not self.assistance_initiated):
                self.stop('HOLDING','blockage detected')

    def stop(self,target,reason):
        if self.state in ('ARRIVED','UNRESOLVED','ERROR_HOLD') and self.goal is None and not self.sending:return
        priorities={None:0,'HOLDING':1,'ERROR_HOLD':2,'UNRESOLVED':3}
        if priorities[target]>=priorities[self.stop_target]:
            self.stop_target,self.stop_reason=target,reason
        self.queued=None
        if self.goal is not None or self.sending:
            if self.state!='CANCELING':self.transition('CANCELING',self.stop_reason)
            if self.goal is not None and not self.cancel_sent:
                self.cancel_sent=True;self.cancel_wall=monotonic()
                token=self.goal_token
                self.log('cancel_command','ros_command',self.stop_reason)
                self.goal.cancel_goal_async().add_done_callback(lambda future:self.on_cancel(token,future))
        else:
            self.transition(self.stop_target,self.stop_reason)
            self.stop_target=None

    def on_cancel(self,token,future):
        if token!=self.goal_token:
            self.log('obsolete_cancel','ros_observation','old goal');return
        try:
            response=future.result()
            accepted=response.return_code==0 and any(bytes(g.goal_id.uuid).hex()==self.token_id(token) for g in response.goals_canceling)
            self.log('cancel_ack','ros_observation','acceptance is not terminal completion',accepted=accepted)
            if not accepted:
                self.stop_target,self.stop_reason='ERROR_HOLD','cancellation not accepted; awaiting actual terminal result'
            elif self.steps.service_is_ready():
                self.log('cancel_step_command','ros_command','F1A explicit cancellation completion step')
                self.steps.call_async(Trigger.Request())
        except Exception as error:
            self.stop_target,self.stop_reason='ERROR_HOLD','ambiguous cancellation: '+str(error)

    def on_feedback(self,token,message):
        if token!=self.goal_token or self.state!='NAVIGATING':
            self.obsolete_ignored+=1;self.log('obsolete_feedback','ros_observation','feedback cannot change current execution');return
        tracking=message.feedback.tracking_feedback
        if tracking.current_path_index>=len(self.goal_route['nodes']) or tracking.header.frame_id!='synthetic_map':
            self.stop('ERROR_HOLD','invalid synthetic feedback');return
        self.log('navigation_feedback','ros_observation','scripted feedback, not measured motion',path_index=tracking.current_path_index)

    def on_result(self,token,future):
        if token!=self.goal_token:
            self.obsolete_ignored+=1;self.log('obsolete_result','ros_observation','obsolete goal cannot terminate episode');return
        try:response=future.result()
        except Exception as error:
            self.stop('ERROR_HOLD','navigation result failure: '+str(error));return
        self.log('navigation_result','ros_observation','actual mock action terminal result',status=response.status,error_code=response.result.error_code)
        self.goal=None;self.sending=False;self.cancel_sent=False;self.goal_token=None
        if self.stop_target is not None:
            state,reason=self.stop_target,self.stop_reason;self.stop_target=None;self.transition(state,reason)
        elif response.status==GoalStatus.STATUS_SUCCEEDED and response.result.error_code==0 and self.can_execute():
            self.transition('ARRIVED','active mock goal succeeded')
        else:self.transition('ERROR_HOLD','navigation action failed or result lacks fresh inputs')

    def can_execute(self):
        return (self.coherent() and self.observation['pose']['available'] and self.observation['blockage']!='UNKNOWN'
            and monotonic()-self.clock_wall<2 and monotonic()-self.observation_wall<2
            and self.get_clock().now().nanoseconds==round(self.sim_time*1e9)
            and (self.origin is None or self.horizon is None or self.sim_time-self.origin<self.horizon)
            and self.state not in ('ARRIVED','UNRESOLVED','ERROR_HOLD','CANCELING'))

    def send_goal(self,route,reason):
        if self.goal is not None or self.sending or not self.can_execute():return False
        try:
            validate_route(route)
            pose=self.observation['pose']
            if not route['critical_known'] or (self.origin is not None and not self.routes['connector_valid']):
                raise ValueError('execution-critical route or synthetic connector unknown')
            if pose['node_id']!=route['nodes'][0] or any(abs(a-b)>1e-6 for a,b in zip(pose['position'],route['positions'][0])):
                raise ValueError('held-pose connector is not validated')
        except ValueError as error:
            self.stop('ERROR_HOLD',str(error));return False
        if not self.action.server_is_ready():
            if self.server_wait is None:self.server_wait=monotonic()
            elif monotonic()-self.server_wait>5:self.stop('ERROR_HOLD','navigation server unavailable')
            return False
        self.server_wait=None
        request=FollowPath.Goal();request.path.header.frame_id='synthetic_map'
        request.path.header.stamp=self.get_clock().now().to_msg()
        for x,y in route['positions']:
            pose=PoseStamped();pose.header=deepcopy(request.path.header)
            pose.pose.position.x=float(x);pose.pose.position.y=float(y);pose.pose.orientation.w=1.0
            request.path.poses.append(pose)
        self.goal_counter+=1;self.goal_token=self.goal_counter;self.goal_route=deepcopy(route)
        self.sending=True;self.send_wall=monotonic();self.cancel_sent=False
        token=self.goal_token
        self.log('navigation_command','ros_command',reason,nodes=route['nodes'])
        future=self.action.send_goal_async(request,goal_uuid=UUID(uuid=[token]*16),
            feedback_callback=lambda message:self.on_feedback(token,message))
        future.add_done_callback(lambda result:self.on_accepted(token,result))
        return True

    def on_accepted(self,token,future):
        if token!=self.goal_token:return
        self.sending=False
        try:handle=future.result()
        except Exception as error:
            self.goal_token=None;self.stop('ERROR_HOLD','goal send failed: '+str(error));return
        self.log('navigation_ack','ros_observation','actual goal acceptance response',accepted=handle.accepted)
        if not handle.accepted:
            self.goal_token=None;self.stop('ERROR_HOLD','navigation goal rejected');return
        self.goal=handle
        handle.get_result_async().add_done_callback(lambda result:self.on_result(token,result))
        if self.stop_target is not None:self.stop(self.stop_target,self.stop_reason)
        else:self.transition('NAVIGATING','mock goal accepted')

    def decision_key(self):
        # Cadence is supplied by the original selector's declared defaults.
        epoch=math.floor((self.sim_time-self.origin)/self.routes['facts']['decision_interval'])
        pose=self.observation['pose']
        return (epoch,self.observation['blockage'],pose['available'],pose['node_id'],tuple(pose['position']))

    def request_policy(self,op):
        tag=self.tag()
        self.log('policy_request','ipc_command','public inputs only',request_id=f'r{self.policy.counter+1:06d}',operation=op)
        future=self.pool.submit(self.policy.query,op,self.sim_time,origin=self.origin,state=self.state,
            blockage=self.observation['blockage'],request_sent=self.assistance_initiated)
        self.pending=(future,tag,op)

    def consume_policy(self):
        if self.pending is None or not self.pending[0].done():return
        future,tag,op=self.pending;self.pending=None
        try:reply=future.result()
        except Exception as error:
            self.log('worker_failure','ipc_observation',str(error));self.stop('ERROR_HOLD','policy worker failure');return
        if tag!=self.tag() or self.stop_target in ('ERROR_HOLD','UNRESOLVED') or self.state in ('ERROR_HOLD','UNRESOLVED','ARRIVED'):
            self.log('policy_response_ignored','ipc_observation','input context changed');return
        data=reply['data']
        if self.routes is not None and any(data[k]!=self.routes[k] for k in ('original_route','alternative_route','facts','connector_valid')):
            self.stop('ERROR_HOLD','immutable route facts changed');return
        self.routes=data;self.horizon=data['facts']['deadline']
        if op=='plan':
            self.log('policy_plan','ipc_observation',reply['reason'],provenance=data['provenance']);return
        self.decided=self.decision_key()
        selected=data['alternative_route'] if reply['decision']=='REROUTE' else data['original_route']
        self.log('policy_decision','policy',reply['reason'],decision=reply['decision'],request_id=reply['request_id'],
                 route_id=selected['id'],route_revision=selected['revision'],
                 schedule=data['schedule'],provenance=data['provenance'],alternative_status=data['alternative_status'],action_due_at=data['action_due_at'])
        if reply['decision']!='WAIT':self.queued=(reply['decision'],data,tag)

    def request_assistance(self):
        if self.assistance_initiated or not self.can_execute():return
        self.assistance_initiated=True;self.assistance_id=self.episode_id+'_help_1';self.assistance_wall=monotonic()
        self.log('assistance_command','ros_command','one initiation; no automatic retry',request_id=self.assistance_id)
        if not self.assistance.service_is_ready():
            self.assistance_status='ambiguous';self.stop('ERROR_HOLD','assistance service unavailable; no retry');return
        self.assistance_status='requested';self.transition('WAITING_FOR_ASSISTANCE','assistance initiated')
        self.assistance_future=self.assistance.call_async(Trigger.Request())
        self.assistance_future.add_done_callback(self.on_assistance)

    def on_assistance(self,future):
        try:
            response=future.result();ack=json.loads(response.message)
            if not response.success or ack!={'synthetic':True,'acknowledged':True,'obstacle_cleared':False}:
                raise ValueError('invalid assistance acknowledgment')
            self.assistance_acknowledged=True;self.assistance_status='acknowledged'
            self.log('assistance_ack','ros_observation','receipt does not imply clearance',request_id=self.assistance_id,acknowledgment=ack)
        except Exception as error:
            self.assistance_status='ambiguous';self.log('assistance_ambiguous','ros_observation',str(error),request_id=self.assistance_id)
            self.stop('ERROR_HOLD','ambiguous assistance acknowledgment; no retry')

    def tick(self):
        if self.closed or self.state in ('ARRIVED','UNRESOLVED','ERROR_HOLD'):return
        now=monotonic()
        if now-self.clock_wall>2 or now-self.observation_wall>2:
            self.stop('ERROR_HOLD','clock or observation wall watchdog');return
        if self.policy.process.poll() is not None:
            self.log('worker_failure','ipc_observation','worker exited unexpectedly')
            self.stop('ERROR_HOLD','policy worker failure');return
        if self.sending and now-self.send_wall>1:self.stop('ERROR_HOLD','goal acknowledgment watchdog')
        if self.state=='CANCELING' and self.cancel_sent and now-self.cancel_wall>1:
            self.transition('ERROR_HOLD','terminal cancellation not confirmed; execution quarantined');return
        if self.assistance_future is not None and not self.assistance_future.done() and now-self.assistance_wall>1:
            self.assistance_status='ambiguous';self.stop('ERROR_HOLD','assistance response watchdog; no retry');return
        self.consume_policy()
        if self.state in ('ARRIVED','UNRESOLVED','ERROR_HOLD','CANCELING'):return
        if not self.coherent():
            self.track_frame_wait()
            if self.frame_wait is not None and now-self.frame_wait>.2:self.stop('ERROR_HOLD','stale or missing coherent observation')
            return
        if not self.can_execute():return
        if self.routes is None:
            if self.pending is None:self.request_policy('plan')
            return
        if self.queued is not None:
            action,data,tag=self.queued
            if tag!=self.tag():self.queued=None;self.decided=None
            elif self.state=='HOLDING':
                if action=='REQUEST':self.queued=None;self.request_assistance()
                elif self.send_goal(data['alternative_route'],'worker selected REROUTE'):
                    self.queued=None;self.rerouted=True
            return
        if self.goal is not None or self.sending:return
        if self.observation['blockage']=='CLEAR':
            if self.state in ('IDLE','HOLDING','WAITING_FOR_ASSISTANCE'):
                self.send_goal(self.routes['original_route'],'initial navigation' if self.origin is None else 'observed clearance; resume approved suffix')
        elif self.state=='HOLDING' and not self.assistance_initiated and not self.rerouted:
            if self.last_cycle!=self.tag():
                self.last_cycle=self.tag()
                self.log('policy_cycle','supervisor','coherent blocked frame evaluated')
            if self.decided!=self.decision_key() and self.pending is None:self.request_policy('decide')

    def close(self):
        if self.closed:return
        self.closed=True
        self.pool.shutdown(wait=True,cancel_futures=True)
        self.policy.close()
        self.action.destroy()
        self.output_dir.joinpath('events.jsonl').write_text(''.join(json.dumps(e,sort_keys=True,allow_nan=False)+'\n' for e in self.events))
