"""Lyrical FollowPath mock: explicit waypoint steps, never robot motion."""
from copy import deepcopy
import json
import math
from time import monotonic
from nav2_msgs.action import FollowPath
from rclpy.action import ActionServer, CancelResponse, GoalResponse
from rclpy.node import Node
from rclpy.clock import Clock, ClockType
from rclpy.qos import DurabilityPolicy, QoSProfile
from std_msgs.msg import String
from std_srvs.srv import Trigger


class MockNavigation(Node):
    def __init__(self, namespace):
        super().__init__("mock_navigation", namespace=namespace)
        self.goal = None
        self.index = -1
        self.sequence = 0
        self.started = 0.0
        self.events = self.create_publisher(String, "navigation_events",
            QoSProfile(depth=128, durability=DurabilityPolicy.TRANSIENT_LOCAL))
        # Lyrical supports terminal methods with explicit result objects. No
        # execute task is needed: a Trigger advances exactly one scripted step.
        self.action = ActionServer(self, FollowPath, "mock_follow_path",
            goal_callback=self.accept_goal, handle_accepted_callback=self.start_goal,
            cancel_callback=self.accept_cancel, result_timeout=5)
        self.steps = self.create_service(Trigger, "advance_mock", self.advance)
        self.watchdog = self.create_timer(0.1, self.check_timeout, clock=Clock(clock_type=ClockType.STEADY_TIME))

    @property
    def active_count(self):
        return int(self.goal is not None)

    def record(self, kind, **fields):
        self.sequence += 1
        stamp = self.get_clock().now().to_msg()
        event = dict(synthetic=True, sequence=self.sequence, kind=kind,
                     active_count=self.active_count, stamp=dict(sec=stamp.sec, nanosec=stamp.nanosec), **fields)
        self.events.publish(String(data=json.dumps(event)))
        print(json.dumps(event), flush=True)

    def invalid_reason(self, request):
        for field, supported in (("controller_id", "synthetic_controller"),
                ("goal_checker_id", "synthetic_goal_checker"),
                ("progress_checker_id", "synthetic_progress_checker"),
                ("path_handler_id", "synthetic_path_handler")):
            if getattr(request, field) not in ("", supported):
                return "unsupported " + field
        path = request.path
        if path.header.frame_id != "synthetic_map":
            return "path must use synthetic_map"
        if not 2 <= len(path.poses) <= 64:
            return "path requires 2 to 64 scripted poses"
        if path.header.stamp.sec <= 0:
            return "path requires a positive ROS timestamp"
        for pose in path.poses:
            if pose.header.frame_id != path.header.frame_id or pose.header.stamp != path.header.stamp:
                return "pose header must match path header"
            point, q = pose.pose.position, pose.pose.orientation
            values = (point.x, point.y, point.z, q.x, q.y, q.z, q.w)
            if not all(math.isfinite(v) for v in values):
                return "nonfinite pose"
            if point.z != 0.0 or abs(sum(v*v for v in (q.x, q.y, q.z, q.w))-1.0) > 1e-6:
                return "requires planar pose and normalized quaternion"
        return ""

    def accept_goal(self, request):
        reason = "another goal is active or canceling" if self.goal is not None else self.invalid_reason(request)
        if reason:
            self.record("goal_rejected", reason=reason)
            return GoalResponse.REJECT
        return GoalResponse.ACCEPT

    def start_goal(self, handle):
        self.goal, self.index, self.started = handle, -1, monotonic()
        handle.executing()
        self.record("goal_active", goal_id=bytes(handle.goal_id.uuid).hex())

    def accept_cancel(self, handle):
        if handle != self.goal:
            return CancelResponse.REJECT
        self.record("cancel_accepted", goal_id=bytes(handle.goal_id.uuid).hex())
        return CancelResponse.ACCEPT

    def finish(self, state, message, error_code=FollowPath.Result.NONE):
        handle = self.goal
        result = FollowPath.Result()
        result.error_code = error_code
        result.error_msg = "SYNTHETIC: " + message
        goal_id = bytes(handle.goal_id.uuid).hex()
        if state == "canceled":
            handle.canceled(result)
        elif state == "succeeded":
            handle.succeed(result)
        else:
            handle.abort(result)
        self.goal = None
        self.record("goal_" + state, goal_id=goal_id, error_code=error_code)

    def advance(self, request, response):
        if self.goal is None:
            response.success, response.message = False, "SYNTHETIC: no active goal"
            return response
        if self.goal.is_cancel_requested:
            self.finish("canceled", "explicit cancellation completion")
        else:
            self.index += 1
            path = self.goal.request.path.poses
            feedback = FollowPath.Feedback()
            tracking = feedback.tracking_feedback
            tracking.header.frame_id = "synthetic_map"
            tracking.header.stamp = self.get_clock().now().to_msg()
            tracking.current_path_index = self.index
            tracking.robot_pose = deepcopy(path[self.index])
            tracking.robot_pose.header.stamp = tracking.header.stamp
            point = lambda pose: (pose.pose.position.x, pose.pose.position.y)
            tracking.distance_to_goal = math.dist(point(path[self.index]), point(path[-1]))
            tracking.remaining_path_length = float(sum(math.dist(point(a), point(b))
                for a, b in zip(path[self.index:], path[self.index+1:])))
            tracking.speed = 0.0
            self.goal.publish_feedback(feedback)
            self.record("scripted_step", index=self.index)
            if self.index == len(path)-1:
                self.finish("succeeded", "all explicit scripted steps received")
        response.success = True
        response.message = json.dumps(dict(synthetic=True, active_count=self.active_count))
        return response

    def check_timeout(self):
        if self.goal is not None and monotonic()-self.started >= 10.0:
            if self.goal.is_cancel_requested:
                self.finish("canceled", "10-second watchdog")
            else:
                self.finish("aborted", "10-second watchdog", FollowPath.Result.TIMEOUT)

    def close(self):
        if self.goal is not None:
            if self.goal.is_cancel_requested:
                self.finish("canceled", "worker shutdown")
            else:
                self.finish("aborted", "worker shutdown", FollowPath.Result.UNKNOWN)
        self.action.destroy()
