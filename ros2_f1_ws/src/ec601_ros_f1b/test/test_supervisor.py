"""Real ROS scenarios; policy decisions must originate in the EC601 worker."""
from functools import lru_cache
from pathlib import Path
import pytest

ROOT=Path(__file__).resolve().parents[3]

@lru_cache(maxsize=None)
def scenario(name):
    try:
        from ec601_ros_f1b.scenarios import run_case
    except ImportError as error:
        raise AssertionError("F1B ROS supervisor is not implemented") from error
    return run_case(name,ROOT/"results/f1b"/name)


def decisions(report): return [e["decision"] for e in report["events"] if e["kind"]=="policy_decision"]
def commands(report): return [e for e in report["events"] if e["kind"]=="navigation_command"]


def test_short_blockage_waits_and_resumes_after_clearance():
    r=scenario("short")
    assert r["state"]=="ARRIVED"
    assert "WAIT" in decisions(r) and "REQUEST" not in decisions(r)
    assert len(commands(r))==2
    assert r["assistance_initiated"] is False


def test_alternative_cancels_before_original_policy_reroutes():
    r=scenario("alternative")
    assert r["state"]=="ARRIVED" and decisions(r)==["REROUTE"]
    assert r["max_active"]==1
    original,replacement=commands(r)
    assert replacement["route_id"]!=original["route_id"]
    decision=next(e for e in r["events"] if e["kind"]=="policy_decision")
    assert decision["route_id"]==replacement["route_id"]
    assert decision["route_revision"]==replacement["route_revision"]
    assert replacement["nodes"]==['main_junction','west_junction','lounge_shortcut','activity_room','nurse_station']
    canceled=next(e for e in r["events"] if e["kind"]=="navigation_result" and e["status"]==5)
    assert canceled["event_sequence"] < replacement["event_sequence"]


def test_persistent_blockage_requests_once_without_resuming():
    r=scenario("persistent")
    assert r["state"]=="WAITING_FOR_ASSISTANCE"
    assert decisions(r)==["WAIT","REQUEST"]
    assert r["assistance_initiated"] and r["assistance_acknowledged"]
    assert len(commands(r))==1 and r["assistance_invocations"]==1


def test_deadline_is_terminal_and_prevents_new_commitments():
    r=scenario("deadline")
    assert r["state"]=="UNRESOLVED" and r["reason"]=="deadline"
    assert not any(e["sim_time"]>=340 for e in commands(r))


@pytest.mark.parametrize("name",["stale","unavailable","backward","unknown_original","unknown_connector","clock_missing"])
def test_invalid_inputs_hold_conservatively(name):
    r=scenario(name)
    assert r["state"]=="ERROR_HOLD"
    assert len(commands(r))<=1
    if name=="unknown_connector":assert decisions(r)==["REROUTE"]
    if name=="unknown_original":assert all(p["returncode"]==0 for p in r["processes"] if p["role"]!="policy")


def test_indeterminate_alternative_is_wait_not_a_route():
    r=scenario("unknown_alternative")
    assert r["state"]=="HOLDING" and decisions(r)==["WAIT"]
    assert len(commands(r))==1


def test_worker_crash_holds_without_fabricating_decisions():
    r=scenario("worker_crash")
    assert r["state"]=="ERROR_HOLD"
    assert decisions(r)==[] and len(commands(r))==1


def test_obsolete_feedback_and_result_cannot_finish_replacement():
    r=scenario("obsolete")
    assert r["state"]=="ARRIVED"
    assert r["obsolete_ignored"]>=2
    assert r["obsolete_feedback_delivered_over_ros"] is True
    assert r["state_after_obsolete"]=="NAVIGATING"


def test_duplicate_frames_do_not_duplicate_requests_or_routes():
    r=scenario("duplicates")
    assert r["assistance_invocations"]==1
    assert r["state"]=="WAITING_FOR_ASSISTANCE"
    assert len(commands(r))==1
    assert decisions(r).count("REQUEST")==1


def test_paused_clock_does_not_advance_policy_time():
    r=scenario("paused")
    assert r["requests_while_paused"]==0
    assert r["assistance_invocations"]==1


def test_real_navigation_failure_enters_error_hold():
    r=scenario("action_failure")
    assert r["state"]=="ERROR_HOLD"
    assert any(e["kind"]=="navigation_result" and e["status"]==6 for e in r["events"])


def test_replay_has_same_policy_command_and_outcome_trace():
    first=scenario("short")
    from ec601_ros_f1b.scenarios import run_case
    second=run_case("short",ROOT/"results/f1b/short-replay")
    assert first["normalized_trace"]==second["normalized_trace"]


def test_all_stage_owned_processes_are_reaped():
    r=scenario("alternative")
    assert all(p["reaped"] for p in r["processes"])
    assert r["owned_pids_still_present"]==[]


def test_observed_clearance_after_assistance_can_resume():
    r=scenario("clear_after_request")
    assert r["state"]=="ARRIVED"
    assert r["assistance_invocations"]==1
    assert len(commands(r))==2


def test_assistance_transport_failure_is_not_retried():
    r=scenario("assistance_failure")
    assert r["state"]=="ERROR_HOLD"
    assert r["assistance_initiated"] and not r["assistance_acknowledged"]
    assert r["assistance_status"]=="ambiguous"
    assert sum(e["kind"]=="assistance_command" for e in r["events"])==1


def test_other_episode_cannot_change_current_navigation():
    r=scenario("other_episode")
    assert r["state_after_other_episode"]=="NAVIGATING"
    assert r["state"]=="ARRIVED"


def test_clearance_at_request_threshold_precedes_policy_action():
    r=scenario("clear_at_threshold")
    assert r["state"]=="ARRIVED" and not r["assistance_initiated"]
    assert "REQUEST" not in decisions(r)


def test_policy_is_queried_on_its_declared_decision_grid():
    r=scenario("fine_clock")
    assert decisions(r)==["WAIT","REQUEST"]
