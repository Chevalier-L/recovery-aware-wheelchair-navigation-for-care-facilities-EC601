"""Bounded launch ownership and reproducible, real Nav2 navigation checks."""
from os import environ
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
from time import monotonic
import traceback
import rclpy
from .probe import Probe

WORKSPACE=Path(environ['EC601_WORKSPACE_ROOT'] + '/ros2_f2_loopback_ws')
PACKAGE=WORKSPACE/"src/ec601_loopback"

def run_suite(output,*,case="all",domain=173):
    output=Path(output).resolve()
    if not output.is_relative_to(WORKSPACE/"results"):raise ValueError("outputs must remain inside F2 results")
    output.mkdir(parents=True,exist_ok=True)
    old={k:os.environ.get(k) for k in ["ROS_DOMAIN_ID","ROS_AUTOMATIC_DISCOVERY_RANGE","ROS_LOG_DIR","RCUTILS_COLORIZED_OUTPUT","ROS_DISTRO","TMPDIR"]}
    (output/"tmp").mkdir(exist_ok=True)
    os.environ.update(ROS_DOMAIN_ID=str(domain),ROS_AUTOMATIC_DISCOVERY_RANGE="LOCALHOST",
                      ROS_LOG_DIR=str(output/"roslogs"),RCUTILS_COLORIZED_OUTPUT="0",ROS_DISTRO="lyrical",TMPDIR=str(output/"tmp"))
    proc=None;probe=None;owned=set();identities={};peak=0;last_measure=0;overall=monotonic();launch_log=None
    report=dict(case=case,synthetic=True,map_revision=hashlib.sha256((PACKAGE/"maps/room.pgm").read_bytes()+(PACKAGE/"maps/room.yaml").read_bytes()).hexdigest(),
                config_sha256=hashlib.sha256((PACKAGE/"config/nav2.yaml").read_bytes()).hexdigest(),
                config=json.loads(json.dumps(__import__("yaml").safe_load((PACKAGE/"config/nav2.yaml").read_text()))),
                checks={},cases={},errors=[],client_module=__file__)
    def descendants(pid):
        found={pid}
        try:
            children=Path(f"/proc/{pid}/task/{pid}/children").read_text().split()
            for child in children:found.update(descendants(int(child)))
        except (FileNotFoundError,ProcessLookupError):pass
        return found
    def identity(pid):
        try:return Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[19]
        except (FileNotFoundError,ProcessLookupError):return None
    def remember():
        if proc is not None:
            for pid in descendants(proc.pid):
                token=identity(pid)
                if token is not None:owned.add(pid);identities.setdefault(pid,token)
    def still_owned(pid):
        return identities.get(pid) is not None and identity(pid)==identities[pid]
    def monitor():
        nonlocal peak,last_measure
        if monotonic()-overall>270:raise TimeoutError("complete suite wall deadline")
        if proc is not None and proc.poll() is not None:raise RuntimeError("owned launch exited before verification")
        if monotonic()-last_measure>.2:
            last_measure=monotonic()
            if proc is not None:remember()
            total=0
            for pid in owned|{os.getpid()}:
                try:total+=int(Path(f"/proc/{pid}/statm").read_text().split()[1])*os.sysconf("SC_PAGE_SIZE")
                except (FileNotFoundError,ProcessLookupError):pass
            peak=max(peak,total)
    try:
        rclpy.init(args=[])
        probe=Probe(monitor)
        # Actual interfaces are absent before launching; bounded failure is expected.
        try:probe.require_map(.3);report["checks"]["map_unavailable"]=False
        except TimeoutError:report["checks"]["map_unavailable"]=True
        try:
            probe.wait(probe.action.server_is_ready,.3,"controller action unavailable")
            report["checks"]["controller_unavailable"]=False
        except TimeoutError:report["checks"]["controller_unavailable"]=True
        probe.spin_for(.2)
        if probe.get_publishers_info_by_topic("/clock"):raise RuntimeError("domain has another clock publisher; use an unused domain")
        launch_log=(output/"launch.log").open("w")
        proc=subprocess.Popen(["/opt/ros/lyrical/bin/ros2","launch",str(PACKAGE/"launch/minimal.launch.py")],
                              stdout=launch_log,stderr=subprocess.STDOUT,env={**os.environ,"PYTHONDONTWRITEBYTECODE":"1"},
                              start_new_session=True)
        remember()
        probe.lifecycle("map_server",1);probe.lifecycle("map_server",3)
        report["map"]=probe.require_map(3)
        probe.lifecycle("loopback_simulator",1);probe.lifecycle("loopback_simulator",3)
        probe.wait(lambda:probe.sim>0,4,"Loopback clock did not start")
        # No initial pose: Loopback must not emit motion/scan data or retain a command.
        from geometry_msgs.msg import TwistStamped
        message=TwistStamped();message.header.stamp=probe.get_clock().now().to_msg();message.twist.linear.x=.1
        probe.command_source="missing_initialpose_fixture";probe.command_pub.publish(message)
        probe.spin_for(.35)
        report["checks"]["missing_initial_pose"]=probe.odom is None and probe.scan is None
        probe.command_source="controller"
        probe.initialize()
        probe.wait(lambda:probe.scan_evidence() is not None and len(probe.samples["odom"])>4,5,"map-based scan/TF/odometry readiness failed")
        report["sensor_evidence"]=probe.scan_evidence()
        report["tf_chain"]={}
        for parent,child in [("map","odom"),("odom","base_link"),("base_link","base_scan")]:
            tf=probe.buffer.lookup_transform(parent,child,__import__("rclpy.time",fromlist=["Time"]).Time())
            report["tf_chain"][parent+"->"+child]=dict(stamp=tf.header.stamp.sec+tf.header.stamp.nanosec/1e9,
                    translation=[tf.transform.translation.x,tf.transform.translation.y,tf.transform.translation.z])
        report["checks"]["sensors"]=report["sensor_evidence"]["finite_hits"]>100 and report["map"]["occupied"]==3136
        probe.lifecycle("controller_server",1);probe.lifecycle("controller_server",3)
        probe.wait(probe.action.server_is_ready,5,"real FollowPath server unavailable")
        report["startup_wall_seconds"]=monotonic()-overall
        report["clock"]=dict(initial_ns=probe.initial_clock_ns,publishers=[p.node_name for p in probe.get_publishers_info_by_topic("/clock")],backsteps=probe.clock_backsteps)
        for scenario in (["straight","turn","cancel"] if case=="all" else [case]):
            if scenario=="timeout":report["cases"]["command_timeout"]=probe.command_timeout(output)
            else:report["cases"][scenario]=probe.navigation(scenario,output)
        if case=="all":
            report["cases"]["command_timeout"]=probe.command_timeout(output)
            report["checks"].update(probe.negative_goals())
        report["clock"].update(final_time=probe.sim,messages=probe.clock_count,backsteps=probe.clock_backsteps)
        report["passed"]=all(report["checks"].values()) and all(c["passed"] for c in report["cases"].values()) and probe.clock_backsteps==0
    except Exception as error:
        report["passed"]=False
        report["errors"].append(type(error).__name__+": "+str(error))
        (output/"traceback.txt").write_text(traceback.format_exc())
    finally:
        # Preserve diagnostics even on partial startup. No global process search or kill.
        if probe is not None:
            report["lifecycle_shutdown_errors"]=probe.deactivate()
            report["events"]=probe.events
            report["lifecycle_states_after_cleanup"]=probe.states
        forced=[]
        if proc is not None:
            remember()
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.terminate()
                    try:proc.wait(timeout=2)
                    except subprocess.TimeoutExpired:proc.kill();forced.append(proc.pid);proc.wait(timeout=1)
            # Normally ros2 launch reaps every node. Quarantine any still-live owned child.
            end=monotonic()+1
            while monotonic()<end and any(still_owned(pid) for pid in owned-{proc.pid}):
                __import__("time").sleep(.02)
            for pid in sorted(owned-{proc.pid}):
                if still_owned(pid):
                    try:os.kill(pid,signal.SIGKILL);forced.append(pid)
                    except ProcessLookupError:pass
        report["cleanup"]=dict(owned_pids=sorted(owned),forced_kills=forced,
              unreaped=[pid for pid in owned if still_owned(pid)],owned_start_ticks=identities,
              launch_returncode=None if proc is None else proc.returncode)
        if probe is not None:probe.destroy_node()
        if rclpy.ok():rclpy.shutdown()
        if launch_log is not None:launch_log.close()
        for k,v in old.items():
            if v is None:os.environ.pop(k,None)
            else:os.environ[k]=v
        report["wall_seconds"]=monotonic()-overall
        report["peak_owned_process_rss_bytes"]=peak
        report["passed"]=bool(report.get("passed")) and not report["cleanup"]["unreaped"] and not forced and not report.get("lifecycle_shutdown_errors")
        (output/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    return report

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--case",choices=["all","straight","turn","cancel","timeout"],default="all")
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--domain",type=int,default=173)
    args=parser.parse_args()
    report=run_suite(args.output,case=args.case,domain=args.domain)
    print(json.dumps({k:report[k] for k in ["passed","checks","cases","errors","wall_seconds","cleanup"]},indent=2))
    raise SystemExit(0 if report["passed"] else 1)

if __name__=="__main__":main()
