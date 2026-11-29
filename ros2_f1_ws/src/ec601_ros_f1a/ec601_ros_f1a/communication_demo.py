"""Own exactly three local workers, run one bounded client, and reap workers."""
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
from time import monotonic
import uuid


def worker(role, namespace, simulated_clock=False):
    import rclpy
    from rclpy.context import Context
    from rclpy.executors import SingleThreadedExecutor
    from rclpy.signals import SignalHandlerOptions
    from .mock_sensor import MockSensor
    from .mock_navigation_server import MockNavigation
    from .mock_assistance_service import MockAssistance
    stopping = False
    def stop(signum, frame):
        nonlocal stopping
        stopping = True
    previous = {s: signal.signal(s, stop) for s in (signal.SIGINT, signal.SIGTERM)}
    # Workers use the default context because their node constructors do so.
    rclpy.init(args=["--ros-args", "-r", f"/clock:={namespace}/clock"] if simulated_clock else [], signal_handler_options=SignalHandlerOptions.NO)
    node = {"sensor": MockSensor, "navigation": MockNavigation, "assistance": MockAssistance}[role](namespace)
    if simulated_clock:
        from rclpy.parameter import Parameter
        node.set_parameters([Parameter("use_sim_time", value=True)])
    executor = SingleThreadedExecutor()
    executor.add_node(node)
    try:
        while not stopping:
            executor.spin_once(timeout_sec=0.1)
    finally:
        if isinstance(node, MockNavigation):
            node.close()
        active = getattr(node, "active_count", 0)
        executor.remove_node(node)
        node.destroy_node()
        executor.shutdown(timeout_sec=1.0)
        rclpy.shutdown()
        for s, handler in previous.items(): signal.signal(s, handler)
        print(json.dumps(dict(synthetic=True, kind="worker_stopped", role=role, active_count=active)), flush=True)


def run_demo(result_dir=None, timeout=25.0):
    from .navigation_test_client import run_scenario
    if not 0 < timeout <= 25.0:
        raise ValueError("F1A scenario timeout must be between 0 and 25 seconds")
    result_dir = Path(result_dir or "results/communication").resolve()
    result_dir.mkdir(parents=True, exist_ok=True)
    namespace = "/ec601_f1a_" + uuid.uuid4().hex[:10]
    overrides = dict(ROS_AUTOMATIC_DISCOVERY_RANGE="LOCALHOST", ROS_DOMAIN_ID="161",
        PYTHONDONTWRITEBYTECODE="1", ROS_LOG_DIR=str(result_dir/"ros-logs"), ROS_HOME=str(result_dir/"ros-home"))
    previous = {k: os.environ.get(k) for k in overrides}
    os.environ.update(overrides)
    workers, report = [], None
    began = monotonic()
    try:
        for role in ("sensor", "navigation", "assistance"):
            log_path = result_dir/(role+".log")
            stream = log_path.open("w")
            process = subprocess.Popen([sys.executable, "-B", "-m", "ec601_ros_f1a.communication_demo", "--role", role,
                "--namespace", namespace], stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
            workers.append((role, process, stream, log_path))
        report = run_scenario(namespace, timeout)
    finally:
        for _, process, _, _ in workers:
            if process.poll() is None: process.send_signal(signal.SIGINT)
        cleanup_deadline = monotonic()+3.0
        cleanup = []
        for role, process, stream, log_path in workers:
            forced = False
            try:
                process.wait(timeout=max(0.01, cleanup_deadline-monotonic()))
            except subprocess.TimeoutExpired:
                forced = True
                process.kill()
                process.wait(timeout=1.0)
            stream.close()
            cleanup.append(dict(role=role, pid=process.pid, reaped=process.poll() is not None,
                                returncode=process.returncode, forced=forced))
        for key, value in previous.items():
            if value is None: os.environ.pop(key, None)
            else: os.environ[key] = value
        if report is not None:
            navigation = next(path for role, _, _, path in workers if role == "navigation")
            logged = []
            for line in navigation.read_text().splitlines():
                try: logged.append(json.loads(line))
                except ValueError: pass
            stopped = [e for e in logged if e.get("kind") == "worker_stopped"]
            report.update(processes=cleanup, namespace=namespace, elapsed_seconds=monotonic()-began,
                shutdown_active_goal_aborted=any(e.get("kind") == "goal_aborted" for e in logged),
                remaining_active_at_shutdown=stopped[-1]["active_count"] if stopped else None)
            (result_dir/"report.json").write_text(json.dumps(report, indent=2))
        (result_dir/"process-cleanup.json").write_text(json.dumps(cleanup, indent=2))
    return report


def main():
    parser = argparse.ArgumentParser(description="F1A synthetic communication only")
    parser.add_argument("--role", choices=("sensor", "navigation", "assistance"))
    parser.add_argument("--namespace", default="/ec601_f1a_manual")
    parser.add_argument("--sim-time", action="store_true")
    parser.add_argument("--output", default="results/communication")
    args = parser.parse_args()
    if args.role:
        worker(args.role, args.namespace, args.sim_time)
    else:
        report = run_demo(args.output)
        print(json.dumps(dict(synthetic=True, result="scenario finished", elapsed_seconds=report["elapsed_seconds"],
                              events=[e["kind"] for e in report["client_events"]], processes=report["processes"]), indent=2))


if __name__ == "__main__":
    main()
