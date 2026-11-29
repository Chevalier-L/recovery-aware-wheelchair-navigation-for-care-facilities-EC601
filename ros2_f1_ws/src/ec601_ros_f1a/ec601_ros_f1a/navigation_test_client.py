"""Bounded subscriber/service/action client for the synthetic F1A scenario."""
from copy import deepcopy
import json
import math
from time import monotonic
from action_msgs.msg import GoalStatus
from geometry_msgs.msg import PoseStamped
from nav2_msgs.action import FollowPath
from rclpy.action import ActionClient
from rclpy.context import Context
from rclpy.executors import SingleThreadedExecutor
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile
from rclpy.signals import SignalHandlerOptions
from std_msgs.msg import String
from std_srvs.srv import Trigger
from unique_identifier_msgs.msg import UUID
import rclpy


class Probe(Node):
    def __init__(self, namespace, context):
        super().__init__("communication_probe", namespace=namespace, context=context)
        self.statuses, self.poses, self.events = {}, {}, []
        self.invalid_status = 0
        self.last_status = None
        self.create_subscription(String, "status", self.status_received, 10)
        self.create_subscription(PoseStamped, "pose", self.pose_received, 10)
        self.create_subscription(String, "navigation_events", lambda m: self.events.append(json.loads(m.data)),
            QoSProfile(depth=128, durability=DurabilityPolicy.TRANSIENT_LOCAL))
        self.invalid_publisher = self.create_publisher(String, "status", 10)
        self.action = ActionClient(self, FollowPath, "mock_follow_path")
        self.steps = self.create_client(Trigger, "advance_mock")
        self.assistance = self.create_client(Trigger, "request_assistance")

    def status_received(self, message):
        try:
            data = json.loads(message.data)
            stamp = data["stamp"]
            if (data["synthetic"] is not True or data["blockage"] not in ("BLOCKED", "CLEAR", "UNKNOWN")
                    or type(data["sequence"]) is not int or data["sequence"] < 1
                    or type(stamp["sec"]) is not int or stamp["sec"] <= 0
                    or type(stamp["nanosec"]) is not int or not 0 <= stamp["nanosec"] < 1_000_000_000):
                raise ValueError("invalid synthetic status")
            self.statuses[(stamp["sec"], stamp["nanosec"])] = data
            self.last_status = data
            if len(self.statuses) > 64:
                del self.statuses[next(iter(self.statuses))]
        except (ValueError, KeyError, TypeError):
            self.invalid_status += 1

    def pose_received(self, pose):
        point, stamp = pose.pose.position, pose.header.stamp
        if pose.header.frame_id != "synthetic_map" or stamp.sec <= 0 or not all(
                math.isfinite(v) for v in (point.x, point.y, point.z)):
            return
        self.poses[(stamp.sec, stamp.nanosec)] = dict(frame_id=pose.header.frame_id,
            stamp=dict(sec=stamp.sec, nanosec=stamp.nanosec), position=[point.x, point.y, point.z])
        if len(self.poses) > 64:
            del self.poses[next(iter(self.poses))]


def run_scenario(namespace, timeout=25.0):
    context = Context()
    rclpy.init(args=[], context=context, signal_handler_options=SignalHandlerOptions.NO)
    node = Probe(namespace, context)
    executor = SingleThreadedExecutor(context=context)
    executor.add_node(node)
    deadline = monotonic()+timeout
    events = []

    def wait(predicate, description):
        while not predicate():
            remaining = deadline-monotonic()
            if remaining <= 0:
                raise TimeoutError(description)
            executor.spin_once(timeout_sec=min(0.05, remaining))

    def result(future, description):
        wait(future.done, description)
        return future.result()

    def record(kind):
        stamp = node.get_clock().now().to_msg()
        events.append(dict(kind=kind, sequence=len(events)+1, stamp=dict(sec=stamp.sec, nanosec=stamp.nanosec)))

    def path_goal():
        goal = FollowPath.Goal()
        goal.path.header.frame_id = "synthetic_map"
        goal.path.header.stamp = node.get_clock().now().to_msg()
        for x, y in ((0.0, 0.0), (1.0, 0.0), (2.0, 1.0)):
            pose = PoseStamped()
            pose.header = deepcopy(goal.path.header)
            pose.pose.position.x, pose.pose.position.y, pose.pose.orientation.w = x, y, 1.0
            goal.path.poses.append(pose)
        return goal

    def send(goal, number, feedback=None):
        return result(node.action.send_goal_async(goal, feedback_callback=feedback,
            goal_uuid=UUID(uuid=[number]*16)), "goal response")

    def step():
        response = result(node.steps.call_async(Trigger.Request()), "scripted step response")
        if not response.success:
            raise RuntimeError(response.message)

    def feedback_record(message):
        f = message.feedback.tracking_feedback
        return dict(index=f.current_path_index, frame_id=f.header.frame_id,
                    speed=f.speed, remaining_path_length=f.remaining_path_length)

    try:
        wait(lambda: node.action.server_is_ready() and node.steps.service_is_ready()
             and node.assistance.service_is_ready(), "server discovery")
        wait(lambda: bool(node.statuses.keys() & node.poses.keys()), "paired status/pose")
        key = max(node.statuses.keys() & node.poses.keys())
        report = dict(status=deepcopy(node.statuses[key]), pose=deepcopy(node.poses[key]))
        invalid_before = node.invalid_status
        node.invalid_publisher.publish(String(data=json.dumps(dict(synthetic=False))))
        wait(lambda: node.invalid_status > invalid_before, "invalid status rejection")
        report["invalid_status_ignored"] = node.last_status["blockage"] == "BLOCKED"
        feedback_a, feedback_b = [], []
        record("goal_A_sent")
        a = send(path_goal(), 1, lambda m: feedback_a.append(feedback_record(m)))
        record("goal_A_accepted")
        ar = a.get_result_async()
        step()
        wait(lambda: bool(feedback_a), "A feedback")
        record("feedback_A_received")
        report["conflict_accepted"] = send(path_goal(), 3).accepted
        record("cancel_requested")
        cancel = result(a.cancel_goal_async(), "cancellation response")
        record("cancel_accepted")
        report.update(cancel_response_code=cancel.return_code,
            cancel_response_matches_A=[bytes(g.goal_id.uuid) for g in cancel.goals_canceling] == [bytes(a.goal_id.uuid)],
            pending_after_cancel_response=not ar.done(),
            conflict_while_canceling_accepted=send(path_goal(), 4).accepted)
        step()
        canceled = result(ar, "A terminal canceled result")
        record("goal_A_canceled")
        report["result_A"] = dict(status=canceled.status, error_code=canceled.result.error_code)
        record("goal_B_sent")
        b = send(path_goal(), 2, lambda m: feedback_b.append(feedback_record(m)))
        record("goal_B_accepted")
        br = b.get_result_async()
        report.update(accepted=dict(A=a.accepted, B=b.accepted), goal_B_id=bytes(b.goal_id.uuid).hex(),
                      B_pending_before_steps=not br.done())
        for index in range(3):
            step()
            wait(lambda: len(feedback_b) >= index+1, "B feedback")
            if index == 0:
                report["B_pending_after_first_step"] = not br.done()
        success = result(br, "B successful result")
        record("goal_B_succeeded")
        report.update(result_B=dict(status=success.status, error_code=success.result.error_code), feedback_B=feedback_b)
        report["invalid_goals"] = []
        for number, case in enumerate(("empty", "frame", "nonfinite", "quaternion", "controller", "handler"), 10):
            goal = path_goal()
            if case == "empty": goal.path.poses.clear()
            elif case == "frame": goal.path.header.frame_id = "map"
            elif case == "nonfinite": goal.path.poses[0].pose.position.x = float("nan")
            elif case == "quaternion": goal.path.poses[0].pose.orientation.w = 0.0
            elif case == "controller": goal.controller_id = "real_controller"
            elif case == "handler": goal.path_handler_id = "real_handler"
            old = len([e for e in node.events if e["kind"] == "goal_rejected"])
            handle = send(goal, number)
            wait(lambda: len([e for e in node.events if e["kind"] == "goal_rejected"]) > old, "rejection reason")
            reason = [e for e in node.events if e["kind"] == "goal_rejected"][-1]["reason"]
            report["invalid_goals"].append(dict(case=case, accepted=handle.accepted, reason=reason))
        ack = result(node.assistance.call_async(Trigger.Request()), "assistance acknowledgment")
        if not ack.success:
            raise RuntimeError(ack.message)
        report["assistance"] = json.loads(ack.message)
        report["status_after_assistance"] = node.last_status["blockage"]
        watchdog_goal = send(path_goal(), 29)
        if not watchdog_goal.accepted:
            raise RuntimeError("watchdog fixture goal rejected")
        watchdog = result(watchdog_goal.get_result_async(), "abandoned goal watchdog")
        report["watchdog_result"] = dict(status=watchdog.status, error_code=watchdog.result.error_code)
        shutdown_goal = send(path_goal(), 30)
        if not shutdown_goal.accepted:
            raise RuntimeError("shutdown fixture goal rejected")
        wait(lambda: any(e["kind"] == "goal_active" and e["goal_id"] == bytes(shutdown_goal.goal_id.uuid).hex()
                         for e in node.events), "shutdown fixture activation")
        report.update(client_events=events, server_events=deepcopy(node.events))
        return report
    finally:
        node.action.destroy()
        executor.remove_node(node)
        node.destroy_node()
        executor.shutdown(timeout_sec=1.0)
        rclpy.shutdown(context=context)


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Synthetic F1A client; servers must already be running")
    parser.add_argument("--namespace", required=True)
    args = parser.parse_args()
    print(json.dumps(run_scenario(args.namespace), indent=2))
