"""Real ROS client and bounded evidence; never substitutes a mock action server."""
from copy import deepcopy
import json
import math
from pathlib import Path
from time import monotonic
import uuid
import rclpy
from rclpy.action import ActionClient
from rclpy.duration import Duration
from rclpy.node import Node
from rclpy.parameter import Parameter
from rclpy.qos import qos_profile_sensor_data
from rclpy.time import Time
from geometry_msgs.msg import PoseStamped, PoseWithCovarianceStamped, TwistStamped, TransformStamped
from nav_msgs.msg import Odometry
from nav_msgs.srv import GetMap
from nav2_msgs.action import FollowPath
from action_msgs.msg import GoalStatusArray
from lifecycle_msgs.srv import ChangeState, GetState
from sensor_msgs.msg import LaserScan
from rosgraph_msgs.msg import Clock
from tf2_ros import Buffer, TransformListener, TransformBroadcaster, TransformException
from .fixture import START, path_points, pose_error, stationary, corridor_error, scan_matches_room

def seconds(stamp):
    return stamp.sec+stamp.nanosec/1e9

def yaw(q):
    return math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))

class Probe(Node):
    def __init__(self, monitor):
        super().__init__("ec601_f2_probe_"+uuid.uuid4().hex[:8],
                         parameter_overrides=[Parameter("use_sim_time",value=True)])
        self.monitor=monitor
        self.wall_origin=monotonic()
        self.sim=0.0
        self.initial_clock_ns=self.get_clock().now().nanoseconds
        self.clock_count=0
        self.clock_backsteps=0
        self.last_clock_wall=monotonic()
        self.last_odom_wall=0
        self.last_scan_wall=0
        self.odom=None
        self.scan=None
        self.samples={"odom":[],"commands":[],"feedback":[]}
        self.events=[]
        self.states={}
        self.rpc_clients={}
        self.active=None
        self.goal_id=None
        self.feedback_count=0
        self.status_records=[]
        self.sent_goals=0
        self.last_sample={}
        self.command_source="controller"
        self.buffer=Buffer(cache_time=Duration(seconds=10))
        self.listener=TransformListener(self.buffer,self)
        self.broadcaster=TransformBroadcaster(self)
        self.create_subscription(Clock,"/clock",self.on_clock,10)
        self.create_subscription(Odometry,"/odom",self.on_odom,10)
        self.create_subscription(TwistStamped,"/cmd_vel",self.on_command,10)
        self.create_subscription(LaserScan,"/scan",self.on_scan,qos_profile_sensor_data)
        self.initial_pub=self.create_publisher(PoseWithCovarianceStamped,"/initialpose",10)
        self.command_pub=self.create_publisher(TwistStamped,"/cmd_vel",10)
        self.create_subscription(GoalStatusArray,"/follow_path/_action/status",self.on_status,10)
        self.action=ActionClient(self,FollowPath,"/follow_path")
        self.map_client=self.create_client(GetMap,"/map_server/map")

    def event(self,kind,**data):
        if len(self.events)>=300:raise RuntimeError("bounded event capacity reached")
        self.events.append(dict(kind=kind,sim_time=self.sim,wall=monotonic()-self.wall_origin,**data))

    def sample(self,kind,data,period=.05):
        if self.sim-self.last_sample.get(kind,-math.inf)<period:return
        self.last_sample[kind]=self.sim
        if len(self.samples[kind])>=5000:raise RuntimeError("bounded telemetry capacity reached")
        self.samples[kind].append(data)

    def on_clock(self,msg):
        t=seconds(msg.clock)
        if t<self.sim:self.clock_backsteps+=1
        self.sim=t;self.clock_count+=1;self.last_clock_wall=monotonic()

    def map_pose(self):
        tf=self.buffer.lookup_transform("map","base_link",Time())
        q=tf.transform.rotation
        return (tf.transform.translation.x,tf.transform.translation.y,yaw(q))

    def on_odom(self,msg):
        self.odom=msg;self.last_odom_wall=monotonic()
        try:p=self.map_pose()
        except TransformException:return
        self.sample("odom",dict(t=seconds(msg.header.stamp),x=p[0],y=p[1],yaw=p[2],
                    odom_x=msg.pose.pose.position.x,odom_y=msg.pose.pose.position.y,
                    v=msg.twist.twist.linear.x,w=msg.twist.twist.angular.z))

    def on_command(self,msg):
        self.sample("commands",dict(t=seconds(msg.header.stamp),v=msg.twist.linear.x,
                    vy=msg.twist.linear.y,w=msg.twist.angular.z,source=self.command_source),period=0.0)

    def on_scan(self,msg):
        self.scan=msg;self.last_scan_wall=monotonic()

    def on_status(self,msg):
        entries=[dict(goal_id=bytes(v.goal_info.goal_id.uuid).hex(),status=v.status) for v in msg.status_list]
        if len(self.status_records)>=200:raise RuntimeError("bounded status capacity reached")
        self.status_records.append(dict(t=self.sim,entries=entries))

    def on_feedback(self,msg):
        self.feedback_count+=1
        f=msg.feedback.tracking_feedback
        self.sample("feedback",dict(t=seconds(f.header.stamp),path_index=f.current_path_index,
                    speed=f.speed,remaining=f.remaining_path_length,
                    position_tracking_error=f.position_tracking_error,
                    heading_tracking_error=f.heading_tracking_error),period=.1)

    def wait(self,predicate,timeout,reason):
        deadline=monotonic()+timeout
        while monotonic()<deadline:
            self.monitor()
            try:
                if predicate():return
            except TransformException as error:
                self.last_tf_wait_error=str(error)
            rclpy.spin_once(self,timeout_sec=.02)
        raise TimeoutError(reason)

    def spin_for(self,seconds_wall):
        end=monotonic()+seconds_wall
        while monotonic()<end:
            self.monitor();rclpy.spin_once(self,timeout_sec=min(.02,max(0,end-monotonic())))

    def result(self,future,timeout=3,reason="service or action timeout"):
        self.wait(future.done,timeout,reason)
        return future.result()

    def service(self,name,typ):
        key=(name,typ)
        if key not in self.rpc_clients:self.rpc_clients[key]=self.create_client(typ,name)
        return self.rpc_clients[key]

    def lifecycle(self,name,transition,timeout=5):
        client=self.service("/"+name+"/change_state",ChangeState)
        self.wait(client.service_is_ready,timeout,name+" lifecycle service unavailable")
        request=ChangeState.Request();request.transition.id=transition
        response=self.result(client.call_async(request),timeout,name+" transition timeout")
        if not response.success:raise RuntimeError(name+" lifecycle transition refused")
        expected={1:2,3:3,4:2,2:1,5:4}[transition]
        state_client=self.service("/"+name+"/get_state",GetState)
        state=self.result(state_client.call_async(GetState.Request()),timeout).current_state.id
        if state!=expected:raise RuntimeError(name+" unexpected lifecycle state "+str(state))
        self.states[name]=state
        self.event("lifecycle",node=name,transition=transition,state=state)

    def require_map(self,timeout):
        self.wait(self.map_client.service_is_ready,timeout,"map service unavailable")
        response=self.result(self.map_client.call_async(GetMap.Request()),timeout)
        m=response.map
        if not (m.info.width==200 and m.info.height==200 and abs(m.info.resolution-.05)<1e-6):
            raise RuntimeError("wrong/empty metric map")
        return dict(width=m.info.width,height=m.info.height,resolution=m.info.resolution,
                    origin=[m.info.origin.position.x,m.info.origin.position.y],
                    occupied=sum(v>=65 for v in m.data),unknown=sum(v<0 for v in m.data),
                    frame=m.header.frame_id)

    def require_transform(self,frame):
        tf=self.buffer.lookup_transform("map",frame,Time())
        age=self.sim-seconds(tf.header.stamp)
        if age>.3:raise ValueError("stale transform")
        return tf

    def scan_evidence(self):
        if self.scan is None:return None
        m=self.scan
        if m.header.frame_id!="base_scan" or self.sim-seconds(m.header.stamp)>.3:return None
        try:pose=self.map_pose()
        except TransformException:return None
        indexes=[min(len(m.ranges)-1,max(0,round((a-m.angle_min)/m.angle_increment)))
                 for a in [0,math.pi/2,math.pi,-math.pi/2]]
        angles=[m.angle_min+i*m.angle_increment for i in indexes]
        ranges=[float(m.ranges[i]) for i in indexes]
        if not scan_matches_room(pose,angles,ranges):return None
        return dict(frame=m.header.frame_id,stamp=seconds(m.header.stamp),beam_count=len(m.ranges),
                    pose=list(pose),angles=angles,ranges=ranges,
                    finite_hits=sum(math.isfinite(v) for v in m.ranges))

    def initialize(self):
        if self.active is not None:raise RuntimeError("cannot reset with a goal owned")
        request=PoseWithCovarianceStamped();request.header.frame_id="map"
        request.header.stamp=self.get_clock().now().to_msg()
        request.pose.pose.position.x=START[0];request.pose.pose.position.y=START[1]
        request.pose.pose.orientation.w=1.0
        self.initial_pub.publish(request)
        self.event("initialpose",pose=list(START))
        self.wait(lambda:self.odom is not None and pose_error(self.map_pose(),START)[0]<.03,5,"initial pose did not take effect")
        self.spin_for(.25)

    def request(self,case,frame="map",empty=False):
        request=FollowPath.Goal()
        request.controller_id="FollowPath";request.goal_checker_id="goal_checker"
        request.progress_checker_id="progress_checker";request.path_handler_id="PathHandler"
        request.path.header.frame_id=frame
        request.path.header.stamp=self.get_clock().now().to_msg()
        if not empty:
            for x,y,a in path_points(case):
                pose=PoseStamped();pose.header=deepcopy(request.path.header)
                pose.pose.position.x=x;pose.pose.position.y=y
                pose.pose.orientation.z=math.sin(a/2);pose.pose.orientation.w=math.cos(a/2)
                request.path.poses.append(pose)
        return request

    def send(self,request):
        if self.active is not None:raise RuntimeError("replacement before terminal result")
        self.wait(self.action.server_is_ready,3,"controller action unavailable")
        self.sent_goals+=1
        future=self.action.send_goal_async(request,feedback_callback=self.on_feedback)
        handle=self.result(future,3,"goal acceptance timeout")
        self.goal_id=bytes(handle.goal_id.uuid).hex()
        self.event("goal_response",accepted=handle.accepted,goal_id=self.goal_id)
        if handle.accepted:self.active=handle
        return handle

    def await_terminal(self,handle,timeout=60):
        response=self.result(handle.get_result_async(),timeout,"goal terminal timeout")
        self.event("goal_terminal",goal_id=self.goal_id,status=response.status,
                   error_code=response.result.error_code,error_msg=response.result.error_msg)
        self.active=None
        return response

    def marks(self):
        return {k:len(v) for k,v in self.samples.items()}

    def selected(self,marks):
        return {k:v[marks[k]:] for k,v in self.samples.items()}

    def stopped_samples(self,since,timeout=3):
        def stopped():
            samples=[v for v in self.samples["odom"] if v["t"]>=since]
            recent=[v for v in samples if v["t"]>=self.sim-.55]
            return stationary(recent)
        self.wait(stopped,timeout,"integrated pose or velocity did not stop")
        return [v for v in self.samples["odom"] if v["t"]>=self.sim-.55]

    def navigation(self,case,output):
        self.initialize()
        marks=self.marks();events_at=len(self.events);feedback_at=self.feedback_count
        status_at=len(self.status_records);goals_at=self.sent_goals
        start=self.sim;wall=monotonic()
        request=self.request(case)
        handle=self.send(request)
        if not handle.accepted:raise RuntimeError("valid goal rejected")
        canceled=False;cancel_accepted=False;cancel_time=None
        if case=="cancel":
            self.wait(lambda:any(abs(c["v"])>.05 for c in self.selected(marks)["commands"])
                      and any(abs(o["v"])>.05 and math.dist((o["x"],o["y"]),START[:2])>.2
                              for o in self.selected(marks)["odom"]),8,"no motion before cancellation")
            cancel_time=self.sim;self.event("cancel_requested",goal_id=self.goal_id)
            response=self.result(handle.cancel_goal_async(),3,"cancel response timeout")
            cancel_accepted=response.return_code==0 and any(bytes(v.goal_id.uuid).hex()==self.goal_id for v in response.goals_canceling)
            self.event("cancel_accepted",accepted=cancel_accepted,goal_id=self.goal_id)
            canceled=True
        terminal=self.await_terminal(handle,60)
        terminal_time=self.sim
        stopped=self.stopped_samples(terminal_time)
        final=self.map_pose()
        goal=path_points(case)[-1];position_error,heading_error=pose_error(final,goal)
        data=self.selected(marks);odom=data["odom"];commands=data["commands"]
        max_step=max((math.dist((a["x"],a["y"]),(b["x"],b["y"])) for a,b in zip(odom,odom[1:])),default=0)
        max_corridor=max((corridor_error((v["x"],v["y"]),path_points(case)) for v in odom),default=math.inf)
        linear=max((abs(v["v"]) for v in commands),default=0)
        angular=max((abs(v["w"]) for v in commands),default=0)
        zero=any(abs(v["v"])<.001 and abs(v["w"])<.001 and v["t"]>=terminal_time-.2 for v in commands)
        status_events=self.status_records[status_at:]
        active_sets=[{v["goal_id"] for v in e["entries"] if v["status"] in (1,2,3)} for e in status_events]
        max_active=max((len(v) for v in active_sets),default=0)
        replacements=self.sent_goals-goals_at-1
        unexpected_active=set().union(*active_sets)-{self.goal_id} if active_sets else set()
        max_yaw_step=max((pose_error((0,0,a["yaw"]),(0,0,b["yaw"]))[1] for a,b in zip(odom,odom[1:])),default=0)
        heading_change=abs(math.atan2(math.sin(final[2]-START[2]),math.cos(final[2]-START[2])))
        base_ok=max_active==1 and not unexpected_active and replacements==0 and max_yaw_step<.15 and linear>.05 and len(odom)>3 and self.feedback_count>feedback_at and max_step<.1 and max_corridor<=.35 and linear<=.27 and angular<=.55
        passed=base_ok and ((terminal.status==5 and cancel_accepted and zero) if canceled else
                           terminal.status==4 and terminal.result.error_code==0 and position_error<=.15 and heading_error<=math.radians(10))
        self.event("motion_stopped",pose=list(final),sample_window=stopped[-1]["t"]-stopped[0]["t"])
        record=dict(scenario=case,synthetic=True,physical_braking_validated=False,initial_pose=list(START),
                    goal_path=path_points(case),goal_id=self.goal_id,accepted=handle.accepted,
                    status=terminal.status,error_code=terminal.result.error_code,error_msg=terminal.result.error_msg,
                    final_pose=list(final),position_error=position_error,heading_error=heading_error,
                    elapsed_sim_time=terminal_time-start,wall_seconds=monotonic()-wall,
                    feedback_count=self.feedback_count-feedback_at,max_linear_command=linear,
                    max_angular_command=angular,max_pose_step=max_step,max_corridor_error=max_corridor,
                    heading_change=heading_change,cancel_accepted=cancel_accepted,cancel_time=cancel_time,
                    terminal_time=terminal_time,zero_command_seen=zero,stopped=True,
                    stop_confirmed_time=self.sim,replacement_goals=replacements,max_active_goals=max_active,
                    unexpected_active_goals=sorted(unexpected_active),max_heading_step=max_yaw_step,passed=passed,
                    action_status_events=status_events,
                    events=self.events[events_at:],telemetry=data,stopping_window=stopped)
        (output/(case+".json")).write_text(json.dumps(record,indent=2,allow_nan=False)+"\n")
        return {k:v for k,v in record.items() if k not in ("telemetry","events","goal_path","stopping_window")}

    def command_timeout(self,output):
        if self.active is not None:raise RuntimeError("watchdog fixture requires an idle controller")
        self.initialize();marks=self.marks();self.command_source="harness_one_shot"
        message=TwistStamped();message.header.stamp=self.get_clock().now().to_msg()
        message.header.frame_id="base_link";message.twist.linear.x=.12
        issued=self.sim;self.command_pub.publish(message)
        self.event("one_shot_velocity",v=.12)
        self.wait(lambda:any(v["t"]>=issued and v["v"]>.05 for v in self.selected(marks)["odom"]),2,"one-shot command did not move")
        self.wait(lambda:self.sim-issued>=1.1,2,"watchdog clock did not advance")
        stop=self.stopped_samples(issued+1.0,2)
        data=self.selected(marks)
        zero_commands=[v for v in data["commands"] if abs(v["v"])<.001 and abs(v["w"])<.001]
        first_zero=next((v["t"] for v in data["odom"] if v["t"]>=issued+.8 and abs(v["v"])<.01),None)
        passed=first_zero is not None and .8<=first_zero-issued<=1.4 and not zero_commands
        result=dict(scenario="command_timeout",passed=passed,synthetic=True,issued_at=issued,
                    first_zero_odom=first_zero,timeout_latency=None if first_zero is None else first_zero-issued,
                    explicit_zero_commands=len(zero_commands),stopped=True,telemetry=data,stopping_window=stop)
        (output/"command_timeout.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
        self.command_source="controller"
        return {k:v for k,v in result.items() if k not in ("telemetry","stopping_window")}

    def negative_goals(self):
        checks={}
        for name,empty,frame,code in [("invalid_goal",True,"map",103),("missing_tf",False,"missing_fixture_frame",102)]:
            handle=self.send(self.request("straight",frame=frame,empty=empty))
            if handle.accepted:
                terminal=self.await_terminal(handle,5)
                passed=terminal.status==6 and terminal.result.error_code==code
                self.event("negative_result",case=name,status=terminal.status,error_code=terminal.result.error_code)
            else:passed=True
            checks[name]=passed
        tf=TransformStamped();tf.header.frame_id="map";tf.child_frame_id="stale_fixture"
        tf.header.stamp=Time(nanoseconds=max(1,int((self.sim-2)*1e9))).to_msg()
        tf.transform.rotation.w=1.0;self.broadcaster.sendTransform(tf)
        self.wait(lambda:self.buffer.can_transform("map","stale_fixture",Time()),2,"stale test transform not delivered")
        try:self.require_transform("stale_fixture");checks["stale_tf"]=False
        except ValueError:checks["stale_tf"]=True;self.event("stale_tf_guard",age=self.sim-seconds(tf.header.stamp))
        return checks

    def deactivate(self):
        failures=[]
        for name in ["controller_server","loopback_simulator","map_server"]:
            try:
                if self.states.get(name)==3:self.lifecycle(name,4,timeout=1)
                if self.states.get(name)==2:self.lifecycle(name,2,timeout=1)
                if self.states.get(name)==1:
                    self.lifecycle(name,5,timeout=1)
            except Exception as error:failures.append(name+": "+str(error))
        return failures
