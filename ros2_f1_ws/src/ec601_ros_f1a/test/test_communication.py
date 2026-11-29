"""One bounded real multi-process ROS exchange, checked at its public boundaries."""
from functools import lru_cache
from pathlib import Path

from action_msgs.msg import GoalStatus


@lru_cache(maxsize=1)
def scenario():
    try:
        from ec601_ros_f1a.communication_demo import run_demo
    except ImportError as error:
        raise AssertionError("F1A communication implementation is missing") from error
    workspace = Path(__file__).resolve().parents[3]
    return run_demo(workspace / "results" / "communication", timeout=25.0)


def test_topic_communication():
    status = scenario()["status"]
    assert status["synthetic"] is True
    assert status["blockage"] == "BLOCKED"
    assert status["sequence"] >= 1
    assert 0 <= status["stamp"]["nanosec"] < 1_000_000_000
    assert status["stamp"]["sec"] > 0


def test_pose_communication_and_timestamp_pairing():
    report = scenario()
    assert report["pose"]["frame_id"] == "synthetic_map"
    assert report["pose"]["position"] == [1.25, 2.5, 0.0]
    assert report["pose"]["stamp"] == report["status"]["stamp"]
    assert report["invalid_status_ignored"] is True


def test_assistance_acknowledgment_is_not_clearance():
    ack = scenario()["assistance"]
    assert ack["synthetic"] and ack["acknowledged"]
    assert ack["obstacle_cleared"] is False
    assert scenario()["status_after_assistance"] == "BLOCKED"


def test_valid_goal_acceptance():
    assert scenario()["accepted"] == {"A": True, "B": True}


def test_feedback_uses_scripted_waypoint_indices():
    feedback = scenario()["feedback_B"]
    assert [item["index"] for item in feedback] == [0, 1, 2]
    assert all(item["frame_id"] == "synthetic_map" for item in feedback)
    assert all(item["speed"] == 0.0 for item in feedback)
    assert feedback[-1]["remaining_path_length"] == 0.0


def test_mock_goal_succeeds_after_explicit_steps():
    report = scenario()
    assert report["result_B"]["status"] == GoalStatus.STATUS_SUCCEEDED
    assert report["result_B"]["error_code"] == 0
    assert report["B_pending_before_steps"] is True
    assert report["B_pending_after_first_step"] is True


def test_accepted_cancellation_reaches_terminal_canceled():
    report = scenario()
    assert report["cancel_response_code"] == 0
    assert report["cancel_response_matches_A"] is True
    assert report["result_A"]["status"] == GoalStatus.STATUS_CANCELED


def test_cancel_acceptance_is_not_terminal_completion():
    report = scenario()
    assert report["pending_after_cancel_response"] is True
    assert report["conflict_while_canceling_accepted"] is False


def test_goal_replacement_waits_for_terminal_result():
    report = scenario()
    order = report["client_events"]
    names = [event["kind"] for event in order]
    assert names.index("cancel_requested") < names.index("cancel_accepted")
    assert names.index("cancel_accepted") < names.index("goal_A_canceled")
    assert names.index("goal_A_canceled") < names.index("goal_B_sent")
    assert names.index("goal_B_sent") < names.index("goal_B_accepted")
    assert names.index("goal_B_accepted") < names.index("goal_B_succeeded")
    events = report["server_events"]
    canceled = next(e for e in events if e["kind"] == "goal_canceled")
    started = next(e for e in events if e["kind"] == "goal_active" and e["goal_id"] == report["goal_B_id"])
    assert canceled["sequence"] < started["sequence"]


def test_conflicting_execution_is_rejected():
    report = scenario()
    assert report["conflict_accepted"] is False
    assert max(e["active_count"] for e in report["server_events"]) == 1
    assert all(e["active_count"] in (0, 1) for e in report["server_events"])


def test_invalid_and_unsupported_goals_are_rejected_with_reasons():
    rejected = scenario()["invalid_goals"]
    assert {r["case"] for r in rejected} == {"empty", "frame", "nonfinite", "quaternion", "controller", "handler"}
    assert all(not r["accepted"] and r["reason"] for r in rejected)


def test_shutdown_reaps_only_stage_owned_processes():
    report = scenario()
    assert len(report["processes"]) == 3
    assert all(p["reaped"] and p["returncode"] == 0 and not p["forced"] for p in report["processes"])
    assert report["shutdown_active_goal_aborted"] is True
    assert report["remaining_active_at_shutdown"] == 0


def test_abandoned_goal_aborts_instead_of_reporting_success():
    report = scenario()
    assert report["watchdog_result"]["status"] == GoalStatus.STATUS_ABORTED
    assert report["watchdog_result"]["error_code"] == 108
