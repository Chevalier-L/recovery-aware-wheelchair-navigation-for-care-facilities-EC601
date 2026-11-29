import json
from pathlib import Path
import pytest


@pytest.fixture(scope="module")
def evidence(tmp_path_factory):
    from ec601_loopback.runner import run_suite
    output=tmp_path_factory.mktemp("navigation")
    return run_suite(output,case="all",domain=173)


def test_startup_map_time_tf_and_scan(evidence):
    assert evidence["checks"]["sensors"]
    assert evidence["checks"]["missing_initial_pose"]


def test_straight_real_follow_path(evidence):
    c=evidence["cases"]["straight"]
    assert c["passed"] and c["accepted"] and c["status"]==4
    assert c["position_error"]<=.15 and c["heading_error"]<=.174533
    assert c["feedback_count"]>2 and c["max_linear_command"]>.05


def test_turn_has_angular_commands_and_continuous_pose(evidence):
    c=evidence["cases"]["turn"]
    assert c["passed"] and c["max_angular_command"]>.1
    assert c["heading_change"]>1 and c["max_corridor_error"]<=.35
    assert c["max_pose_step"]<.10


def test_cancel_is_terminal_and_kinematically_stopped(evidence):
    c=evidence["cases"]["cancel"]
    assert c["passed"] and c["status"]==5 and c["cancel_accepted"]
    assert c["max_active_goals"]==1
    assert c["zero_command_seen"] and c["stopped"] and c["replacement_goals"]==0


def test_loopback_command_timeout(evidence):
    assert evidence["cases"]["command_timeout"]["passed"]


def test_invalid_goal_and_missing_tf(evidence):
    assert evidence["checks"]["invalid_goal"]
    assert evidence["checks"]["missing_tf"] and evidence["checks"]["stale_tf"]


def test_unavailable_controller_and_map_are_bounded(evidence):
    assert evidence["checks"]["controller_unavailable"]
    assert evidence["checks"]["map_unavailable"]


def test_owned_processes_are_reaped(evidence):
    assert evidence["passed"]
    assert evidence["lifecycle_shutdown_errors"]==[]
    assert all(v==4 for v in evidence["lifecycle_states_after_cleanup"].values())
    assert evidence["cleanup"]["unreaped"]==[]
    assert evidence["cleanup"]["forced_kills"]==[]
