"""Small real ROS scenarios with public frames delivered only at their declared time."""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
from time import monotonic
from types import SimpleNamespace
import uuid
from action_msgs.msg import GoalStatus
from nav2_msgs.action import FollowPath
import rclpy
from rclpy.context import Context
from rclpy.executors import SingleThreadedExecutor
from rclpy.node import Node
from rclpy.signals import SignalHandlerOptions
from rclpy.task import Future
from rosgraph_msgs.msg import Clock
from std_msgs.msg import String
from std_srvs.srv import Trigger
from .recovery_supervisor import RecoverySupervisor

CASES=('short','alternative','persistent','deadline','stale','unavailable','worker_crash','obsolete',
       'duplicates','paused','backward','unknown_original','unknown_alternative','unknown_connector','clock_missing','action_failure','clear_after_request','assistance_failure','other_episode','clear_at_threshold','fine_clock')


class Driver(Node):
    def __init__(self,namespace):
        super().__init__('scenario_driver',namespace=namespace)
        self.clock=self.create_publisher(Clock,'clock',10)
        self.observation=self.create_publisher(String,'recovery_observation',10)
        self.steps=self.create_client(Trigger,'advance_mock')
        self.sequence=0
        self.time=100.0
        self.observed_at=100.0
        self.blockage='CLEAR'
        self.available=True
        self.clock_enabled=True
        self.episode=''

    def publish(self):
        self.sequence+=1
        frame=dict(schema_version=1,episode_id=self.episode,sequence=self.sequence,
            observed_at=self.observed_at,synthetic=True,blockage=self.blockage,
            pose=dict(available=self.available,node_id='main_junction',position=[3.0,-2.0]))
        self.observation.publish(String(data=json.dumps(frame,allow_nan=False)))
        if self.clock_enabled:
            clock=Clock();clock.clock.sec=int(self.time);clock.clock.nanosec=round((self.time-int(self.time))*1e9)
            self.clock.publish(clock)


def run_case(case,output_dir):
    if case not in CASES:raise ValueError('unknown scripted scenario')
    output_dir=Path(output_dir).resolve();output_dir.mkdir(parents=True,exist_ok=True)
    fixture={'alternative':'alternative','obsolete':'alternative','unknown_alternative':'unknown_alternative',
             'unknown_original':'unknown_original','unknown_connector':'unknown_connector'}.get(case,'no_alternative')
    namespace='/ec601_f1b_'+uuid.uuid4().hex[:10]
    overrides=dict(ROS_AUTOMATIC_DISCOVERY_RANGE='LOCALHOST',ROS_DOMAIN_ID='162',PYTHONDONTWRITEBYTECODE='1',
                   ROS_LOG_DIR=str(output_dir/'ros-logs'),ROS_HOME=str(output_dir/'ros-home'))
    previous={k:os.environ.get(k) for k in overrides};os.environ.update(overrides)
    workers=[];supervisor=None;driver=None;executor=None;report=None;began=monotonic()
    rclpy.init(args=[],signal_handler_options=SignalHandlerOptions.NO)
    try:
        for role in ('navigation','assistance'):
            log_path=output_dir/(role+'.log');stream=log_path.open('w')
            process=subprocess.Popen([sys.executable,'-B','-m','ec601_ros_f1a.communication_demo',
                '--role',role,'--namespace',namespace,'--sim-time'],stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
            workers.append((role,process,stream,log_path))
        supervisor=RecoverySupervisor(namespace,case,fixture,output_dir)
        driver=Driver(namespace);driver.episode=case
        executor=SingleThreadedExecutor();executor.add_node(supervisor);executor.add_node(driver)
        deadline=monotonic()+25
        def pump():
            driver.publish()
            executor.spin_once(timeout_sec=.01)
        def wait(predicate,description,limit=None):
            until=min(deadline,monotonic()+limit) if limit is not None else deadline
            while not predicate():
                if monotonic()>until:
                    raise TimeoutError(description+'; state='+supervisor.state+'; reason='+supervisor.reason)
                pump()
        def frame(time,blockage,*,observed_at=None,available=True):
            driver.time=time;driver.observed_at=time if observed_at is None else observed_at
            driver.blockage=blockage;driver.available=available
            driver.publish()
        def policy_decisions():return [e for e in supervisor.events if e['kind']=='policy_decision']
        def steps(count):
            for _ in range(count):
                future=driver.steps.call_async(Trigger.Request())
                wait(future.done,'scripted progress acknowledgment')
                if not future.result().success:raise RuntimeError(future.result().message)
        if case=='unknown_original':
            wait(lambda:supervisor.state=='ERROR_HOLD','unknown original route rejected')
        else:
            wait(lambda:supervisor.state=='NAVIGATING','initial navigation')
            wait(lambda:driver.steps.service_is_ready() and supervisor.assistance.service_is_ready(),
                 'mock service discovery',limit=5)
            if case=='action_failure':
                wait(lambda:supervisor.state=='ERROR_HOLD','real mock watchdog abort',limit=14)
            elif case=='clock_missing':
                driver.clock_enabled=False
                wait(lambda:supervisor.state=='ERROR_HOLD','missing clock watchdog',limit=4)
            elif case=='unavailable':
                frame(100,'UNKNOWN',available=False)
                wait(lambda:supervisor.state=='ERROR_HOLD','unavailable observations')
            else:
                if case=='other_episode':
                    driver.episode='obsolete_episode'
                    wait(lambda:any(e['kind']=='observation_ignored' for e in supervisor.events),'other episode rejection')
                    state_after_other_episode=supervisor.state
                    driver.episode=case
                if case=='worker_crash':
                    supervisor.policy.process.kill();supervisor.policy.process.wait(timeout=1)
                frame(100,'BLOCKED')
                if case=='worker_crash':
                    wait(lambda:supervisor.state=='ERROR_HOLD','worker crash hold')
                elif case in ('alternative','obsolete'):
                    wait(lambda:supervisor.state=='NAVIGATING' and supervisor.rerouted,'approved replacement')
                    if case=='obsolete':
                        feedback_type=FollowPath.Impl.FeedbackMessage
                        delivered=[]
                        driver.create_subscription(feedback_type,'mock_follow_path/_action/feedback',
                            lambda message:delivered.append(bytes(message.goal_id.uuid)),10)
                        stale_publisher=driver.create_publisher(feedback_type,'mock_follow_path/_action/feedback',10)
                        wait(lambda:stale_publisher.get_subscription_count()>=2,'stale feedback channel discovery')
                        stale=feedback_type();stale.goal_id.uuid=[1]*16
                        stale.feedback.tracking_feedback.header.frame_id='synthetic_map'
                        stale.feedback.tracking_feedback.header.stamp=supervisor.get_clock().now().to_msg()
                        stale_publisher.publish(stale)
                        wait(lambda:bytes([1]*16) in delivered,'old goal feedback delivered over ROS')
                        supervisor.log('fault_injected','fixture','old feedback UUID delivered over ROS; delayed callbacks injected at client boundary')
                        supervisor.on_feedback(1,None)
                        old=Future();old.set_result(FollowPath.Impl.GetResultService.Response(status=GoalStatus.STATUS_SUCCEEDED))
                        supervisor.on_result(1,old)
                        state_after_obsolete=supervisor.state
                    steps(5)
                    wait(lambda:supervisor.state=='ARRIVED','replacement completion')
                elif case=='unknown_connector':
                    wait(lambda:supervisor.state=='ERROR_HOLD','unknown synthetic connector')
                else:
                    wait(lambda:supervisor.state=='HOLDING' and bool(policy_decisions()),'original WAIT decision')
                    if case in ('short','other_episode','clear_at_threshold'):
                        frame(120 if case=='clear_at_threshold' else 110,'CLEAR')
                        wait(lambda:supervisor.state=='NAVIGATING','resume after public clearance')
                        steps(2)
                        wait(lambda:supervisor.state=='ARRIVED','resumed completion')
                    elif case in ('persistent','duplicates','paused','clear_after_request','assistance_failure','fine_clock'):
                        if case in ('duplicates','paused'):
                            for _ in range(12):pump()
                        requests_while_paused=int(supervisor.assistance_initiated)
                        if case=='fine_clock':
                            for value in (101,109):
                                frame(value,'BLOCKED')
                                wait(lambda:supervisor.sim_time==value and supervisor.pending is None and any(e['kind']=='policy_cycle' and e['sim_time']==value for e in supervisor.events),'within-epoch evaluation')
                                for _ in range(4):pump()
                        if case=='assistance_failure':
                            remote=next(proc for role,proc,_,_ in workers if role=='assistance')
                            remote.send_signal(signal.SIGINT);remote.wait(timeout=2)
                        frame(120,'BLOCKED')
                        if case=='assistance_failure':
                            wait(lambda:supervisor.state=='ERROR_HOLD','ambiguous assistance hold')
                        else:wait(lambda:supervisor.assistance_acknowledged,'assistance receipt')
                        if case=='duplicates':
                            frame(130,'BLOCKED')
                            wait(lambda:supervisor.sim_time==130 and supervisor.coherent(),'duplicate next cycle')
                            for _ in range(12):pump()
                        if case=='clear_after_request':
                            frame(130,'CLEAR')
                            wait(lambda:supervisor.state=='NAVIGATING','clearance after assistance',limit=2)
                            steps(2)
                            wait(lambda:supervisor.state=='ARRIVED','completion after assistance')
                    elif case=='deadline':
                        frame(340,'BLOCKED')
                        wait(lambda:supervisor.state=='UNRESOLVED','deadline')
                        frame(341,'CLEAR')
                        for _ in range(8):pump()
                    elif case=='stale':
                        frame(106,'BLOCKED',observed_at=100)
                        wait(lambda:supervisor.state=='ERROR_HOLD','stale input hold')
                    elif case=='backward':
                        frame(99,'BLOCKED')
                        wait(lambda:supervisor.state=='ERROR_HOLD','backward clock hold')
                    elif case=='unknown_alternative':pass
        report=dict(case=case,state=supervisor.state,reason=supervisor.reason,events=deepcopy(supervisor.events),
            assistance_initiated=supervisor.assistance_initiated,assistance_acknowledged=supervisor.assistance_acknowledged,
            assistance_status=supervisor.assistance_status,assistance_request_id=supervisor.assistance_id,
            obsolete_ignored=supervisor.obsolete_ignored)
        if case=='obsolete':
            report['state_after_obsolete']=state_after_obsolete
            report['obsolete_feedback_delivered_over_ros']=bytes([1]*16) in delivered
        if case=='paused':report['requests_while_paused']=requests_while_paused
        if case=='other_episode':report['state_after_other_episode']=state_after_other_episode
    finally:
        # Early route rejection may precede child imports and signal-handler
        # registration. Wait for actual ROS readiness before normal shutdown.
        if supervisor is not None and executor is not None and driver is not None:
            ready_until=monotonic()+2.0
            while (all(proc.poll() is None for _,proc,_,_ in workers)
                   and not (supervisor.action.server_is_ready() and supervisor.assistance.service_is_ready())
                   and monotonic()<ready_until):
                driver.publish();executor.spin_once(timeout_sec=.01)
        if supervisor is not None:
            if supervisor.goal is not None or supervisor.sending:
                supervisor.stop('ERROR_HOLD','stage shutdown')
                if executor is not None and driver is not None:
                    until=monotonic()+1.2
                    while supervisor.goal is not None and monotonic()<until:
                        driver.publish();executor.spin_once(timeout_sec=.01)
            supervisor.close()
            policy_record=dict(role='policy',pid=supervisor.policy.process.pid,reaped=supervisor.policy.process.poll() is not None,
                               returncode=supervisor.policy.process.returncode)
            if executor is not None:executor.remove_node(supervisor)
            supervisor.destroy_node()
        else:policy_record=None
        if driver is not None:
            if executor is not None:executor.remove_node(driver)
            driver.destroy_node()
        if executor is not None:executor.shutdown(timeout_sec=1)
        rclpy.shutdown()
        for _,process,_,_ in workers:
            if process.poll() is None:process.send_signal(signal.SIGINT)
        cleanup=[];until=monotonic()+3
        for role,process,stream,path in workers:
            forced=False
            try:process.wait(timeout=max(.01,until-monotonic()))
            except subprocess.TimeoutExpired:
                forced=True;process.kill();process.wait(timeout=1)
            stream.close();cleanup.append(dict(role=role,pid=process.pid,reaped=process.poll() is not None,
                                              returncode=process.returncode,forced=forced))
        if policy_record is not None:cleanup.append(policy_record)
        output_dir.joinpath('cleanup.json').write_text(json.dumps(cleanup,indent=2))
        for key,value in previous.items():
            if value is None:os.environ.pop(key,None)
            else:os.environ[key]=value
        if report is not None:
            server=[]
            for role,_,_,path in workers:
                if role!='navigation':continue
                for line in path.read_text().splitlines():
                    try:server.append(json.loads(line))
                    except ValueError:pass
            assistance_log=next(path for role,_,_,path in workers if role=='assistance').read_text()
            report.update(server_events=server,max_active=max((e.get('active_count',0) for e in server),default=0),
                assistance_invocations=sum('assistance_received' in line for line in assistance_log.splitlines()),
                processes=cleanup,owned_pids_still_present=[p['pid'] for p in cleanup if Path('/proc',str(p['pid'])).exists()],
                elapsed_seconds=monotonic()-began)
            report['normalized_trace']=[{k:e[k] for k in ('kind','sim_time','reason','route_id','route_revision') if k in e}|
                {k:e[k] for k in ('decision','status','error_code') if k in e} for e in report['events']
                if e['kind'] in ('navigation_command','policy_decision','navigation_result','assistance_command','assistance_ack')]
            output_dir.joinpath('report.json').write_text(json.dumps(report,indent=2,sort_keys=True))
    return report


def main():
    parser=argparse.ArgumentParser(description='F1B original C20 policy with synthetic ROS interfaces only')
    parser.add_argument('--case',choices=CASES+('all',),default='short')
    parser.add_argument('--output',default='results/f1b/manual')
    args=parser.parse_args()
    for case in CASES if args.case=='all' else (args.case,):
        report=run_case(case,Path(args.output)/case)
        print(json.dumps({k:report[k] for k in ('case','state','reason','assistance_invocations','max_active','elapsed_seconds')},sort_keys=True),flush=True)


if __name__=='__main__':main()
