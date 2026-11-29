"""Thin presentation layer over the existing loaders, planners and metrics."""

from copy import deepcopy
from dataclasses import asdict, replace
from io import BytesIO
from math import isfinite
from os import environ
from pathlib import Path
import re
from time import monotonic

import matplotlib.pyplot as plt
import networkx as nx

from wheelchair_navigation.map_graph import load_indoor_map
from wheelchair_navigation.routing import (
    PROTOTYPE_PROFILES,
    IndeterminateAccessibilityError,
    Route,
    find_accessible_route,
    find_shortest_route,
    find_wheelchair_optimal_route,
)
from wheelchair_navigation.visualization import draw_routes
from wheelchair_navigation.visualization import fixed_map_view
from wheelchair_navigation.recovery import BlockageEpisode, RecoveryOutcome, simulate_episode


PROJECT = Path(__file__).resolve().parents[2]
DATA = PROJECT / "data"
MAP_OPTIONS = (
    "Synthetic assisted-care",
    "Raw Open-RMF Clinic",
    "Clinic + synthetic overlay",
)
PLOT_LAYOUTS = {
    "synthetic": {
        "orientation": ((9, 5), "stretch"),
        "result": ((9, 5), 640),
    },
    "clinic": {
        "orientation": ((6, 6.3), 520),
        "result": ((6, 6.3), 380),
    },
}
RECOVERY_DEMOS = ("Mock Short-like observation", "Wait-first", "Assistance-first", "Immediate reroute", "Short deadline")
PAIRED_RECOVERY_DEMOS = ("A · Short-like input", "B · Long-like input", "C · Short-like input")
RECOVERY_LABELS = {
    "C20_REFERENCE": "Fixed Recovery",
    "OBSERVATION_RULE": "CARE",
    "A": "Immediate Assistance",
    "B": "Timed Assistance",
    "C": "Immediate Reroute",
}
F3_FREEZE = PROJECT.parent / "f3_reroute_demo_freeze"


def plot_layout(graph: nx.Graph, view: str) -> tuple[tuple[float, float], str | int]:
    """Cap result widths independently of the unchanged orientation layout."""
    map_type = "clinic" if graph.graph.get("dataset_type") == "external_simulation" else "synthetic"
    return PLOT_LAYOUTS[map_type][view]


def render_plot(figure: plt.Figure, width: str | int) -> None:
    """Serialize the full fixed canvas; tight cropping would change apparent zoom."""
    import streamlit as st

    image = BytesIO()
    with plt.rc_context({"savefig.bbox": None}):
        figure.savefig(image, format="png", dpi=150, bbox_inches=None)
    if isinstance(width, int):
        with st.container(horizontal=True, horizontal_alignment="center"):
            st.image(image, width=width)
    else:
        st.image(image, width=width)


def load_selected_map(name: str) -> nx.Graph:
    """Load a fresh graph; the overlay never changes the raw Clinic file."""
    if name not in MAP_OPTIONS:
        raise ValueError(f"Unknown map: {name}")
    if name == "Synthetic assisted-care":
        return load_indoor_map(DATA / "assisted_care_map.json")
    overlay = (
        DATA / "open_rmf_clinic_l1_prototype_overlay.json"
        if name == "Clinic + synthetic overlay" else None
    )
    return load_indoor_map(DATA / "open_rmf_clinic_l1.json", overlay=overlay)


def node_display_name(graph: nx.Graph, node: str) -> str:
    """Humanize supplied labels, without assigning semantics to unnamed nodes."""
    label = graph.nodes[node].get("label") or node
    if node == "L1_v418" or label == "L1_sub_waiting_sucks_6":
        return "Waypoint 418"
    if node.startswith("L1_v") and (label == node or label.startswith("junction ")):
        return f"Waypoint {node.removeprefix('L1_v')}"
    return label.removeprefix("L1_").replace("_", " ").title()


def draw_orientation_map(graph: nx.Graph) -> tuple[plt.Figure, plt.Axes]:
    """Show locations only: neutral topology, no planning or accessibility view."""
    positions = nx.get_node_attributes(graph, "pos")
    clinic = graph.graph.get("dataset_type") == "external_simulation"
    size, _ = plot_layout(graph, "orientation")
    figure, axes = plt.subplots(figsize=size)
    nx.draw_networkx_edges(graph, positions, edge_color="#aaaaaa", width=1, ax=axes)
    nx.draw_networkx_nodes(
        graph, positions, node_color="#cccccc", edgecolors="#555555", node_size=60, ax=axes,
    )
    clinic_label_offsets = {
        "L1_v393": ((-8, -18), "right"),
        "L1_v394": ((0, -20), "center"),
        "L1_v395": ((0, 14), "center"),
        "L1_v396": ((0, 14), "center"),
        "L1_v399": ((0, -20), "center"),
        "L1_v400": ((0, 18), "center"),
        "L1_v401": ((8, -10), "left"),
        "L1_v416": ((0, 18), "center"),
    }
    for node, (x, y) in positions.items():
        # Place these three synthetic labels below their markers to clear
        # neighboring names; this changes text offsets only, never geometry.
        offset = (0, -16 if node in {"lobby", "nurse_station", "elevator_lobby"} else 10)
        alignment = "center"
        if clinic:
            offset, alignment = (8, -10), "left"
            if graph.degree[node] == 1:
                neighbor = next(iter(graph[node]))
                nx_, ny = positions[neighbor]
                if abs(x - nx_) > abs(y - ny):
                    offset = (-8, 0) if x < nx_ else (8, 0)
                    alignment = "right" if x < nx_ else "left"
                else:
                    offset, alignment = (0, 10 if y > ny else -16), "center"
            if node in clinic_label_offsets:
                offset, alignment = clinic_label_offsets[node]
        axes.annotate(
            node_display_name(graph, node), xy=(x, y), xytext=offset,
            textcoords="offset points", ha=alignment, va="center", fontsize=9,
            bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.85, "pad": 1},
        )
    axes.set_title("Orientation map — locations only")
    axes.set_aspect("equal")
    axes.margins(0.18)
    axes.axis("off")
    figure.tight_layout(pad=2)
    return figure, axes


def plan_routes(graph: nx.Graph, start: str, destination: str, profile: str) -> dict:
    """Preserve the backend distinction between indeterminate and infeasible."""
    if start not in graph or destination not in graph:
        raise ValueError("Unknown start or destination; select nodes from this map.")
    if start == destination:
        raise ValueError("Start and destination must be different.")
    config = PROTOTYPE_PROFILES[profile]
    results = {}
    for name, planner in (
        ("Geometric shortest", find_shortest_route),
        ("Accessible shortest", find_accessible_route),
        ("Wheelchair-optimal", find_wheelchair_optimal_route),
    ):
        try:
            route = planner(graph, start, destination, config)
        except IndeterminateAccessibilityError as error:
            results[name] = {"status": "indeterminate", "route": None, "reason": str(error)}
        except ValueError as error:
            results[name] = {"status": "infeasible", "route": None, "reason": str(error)}
        else:
            results[name] = {"status": "available", "route": route, "reason": ""}
    return results


def overall_route_status(results: dict) -> str:
    """Summarize the wheelchair result without reclassifying geometric paths."""
    if results["Wheelchair-optimal"]["route"] is not None:
        return "feasible"
    if any(results[name]["status"] == "indeterminate" for name in (
        "Accessible shortest", "Wheelchair-optimal"
    )):
        return "indeterminate"
    return "infeasible"


def _copy_graph_for_snapshot(graph: nx.Graph) -> nx.Graph:
    """Copy mutable graph state while sharing only immutable provenance records."""
    copied = graph.__class__()
    copied.graph.update(deepcopy(graph.graph))
    for node, attributes in graph.nodes(data=True):
        copied.add_node(node, **{
            key: value if key == "attribute_provenance" else deepcopy(value)
            for key, value in attributes.items()
        })
    for source, target, attributes in graph.edges(data=True):
        copied.add_edge(source, target, **{
            key: value if key == "attribute_provenance" else deepcopy(value)
            for key, value in attributes.items()
        })
    return copied


def update_route_snapshot(
    submitted: bool,
    previous: dict | None,
    map_name: str,
    start: str,
    destination: str,
    profile: str,
    *,
    graph_loader=load_selected_map,
    planner=plan_routes,
) -> tuple[dict | None, str | None]:
    """Replace a result snapshot only after a normally completed submission."""
    if not submitted:
        return previous, None
    try:
        graph = graph_loader(map_name)
        results = planner(graph, start, destination, profile)
    except Exception as error:  # UI boundary: retain the last coherent result.
        return previous, str(error)
    return {
        "map_name": map_name,
        "start": start,
        "destination": destination,
        "profile": profile,
        "graph": _copy_graph_for_snapshot(graph),
        "display_names": {node: node_display_name(graph, node) for node in graph},
        "results": deepcopy(results),
    }, None


def inputs_changed(
    snapshot: dict | None, map_name: str, start: str, destination: str, profile: str
) -> bool:
    """Report whether the editor differs from the result currently displayed."""
    if snapshot is None:
        return False
    return (
        map_name, start, destination, profile
    ) != (
        snapshot["map_name"], snapshot["start"], snapshot["destination"], snapshot["profile"]
    )


def route_summary(name: str, result: dict, geometric_distance: float | None) -> dict:
    """Convert computed results without turning missing scores into zero."""
    route: Route | None = result["route"]
    return {
        "Route": name,
        "Status": result["status"],
        "Distance (m)": route.distance if route else None,
        "Generalized score": route.generalized_cost if route else None,
        "Detour ratio": route.distance / geometric_distance if route and geometric_distance else None,
        "Violating edges": route.violating_edge_count if route else None,
        "Violation reasons": route.violation_reason_count if route else None,
        "Wheelchair availability": route.availability_status if route else result["status"],
    }


def format_value(value: float | None, kind: str = "score") -> str:
    """Format display values only; never round the stored route measurements."""
    if value is None:
        return "—"
    if kind == "coverage":
        return f"{value * 100:.1f}%"
    precision = 3 if kind == "slope" else 2
    suffix = " m" if kind == "distance" else ""
    return f"{value:.{precision}f}{suffix}"


def route_feasibility(result: dict) -> str:
    """A geometric path can exist while being wheelchair-infeasible."""
    route = result["route"]
    if route is None:
        return result["status"]
    if route.accessibility_issues:
        return "infeasible"
    if route.availability_status == "indeterminate":
        return "indeterminate"
    return "feasible"


def display_constraint_reason(reason: str, display_names: dict[str, str]) -> str:
    """Humanize exact node tokens using submitted names, not the editor graph."""
    if not display_names:
        return reason
    tokens = "|".join(re.escape(node) for node in sorted(display_names, key=len, reverse=True))
    return re.sub(
        rf"(?<!\w)(?:{tokens})(?!\w)", lambda match: display_names[match.group()], reason
    ).replace(" -> ", " → ")


def route_views(results: dict) -> list[list[str]]:
    """Group identical waypoint sequences, preferring optimal for the first view."""
    groups: list[list[str]] = []
    for name in ("Wheelchair-optimal", "Accessible shortest", "Geometric shortest"):
        route = results[name]["route"]
        if route is None:
            continue
        for group in groups:
            if route.nodes == results[group[0]]["route"].nodes:
                group.append(name)
                break
        else:
            groups.append([name])
    return groups


def route_explanations(results: dict) -> list[str]:
    """Explain only measured route differences, not presumed user preferences."""
    messages = []
    geometric = results["Geometric shortest"]["route"]
    accessible = results["Accessible shortest"]["route"]
    optimal = results["Wheelchair-optimal"]["route"]
    if geometric:
        messages.extend(geometric.accessibility_issues)
        if geometric.accessibility_issues and accessible:
            messages.append(
                f"Geometric shortest has {geometric.violation_reason_count} hard-constraint "
                f"reason(s); accessible shortest has {accessible.violation_reason_count}."
            )
    if accessible and optimal:
        difference = optimal.distance - accessible.distance
        saving = accessible.generalized_cost - optimal.generalized_cost
        if difference > 0 and saving > 0:
            messages.append(
                f"Wheelchair-optimal is {format_value(difference, 'distance')} longer than accessible shortest "
                f"with a generalized score {format_value(saving)} lower under this prototype configuration."
            )
        elif optimal.nodes == accessible.nodes:
            messages.append("Accessible shortest and wheelchair-optimal use the same waypoint sequence.")
        if accessible.cost_breakdown and optimal.cost_breakdown:
            for component in ("slope_penalty", "surface_penalty", "door_penalty", "other_penalty"):
                reduction = getattr(accessible.cost_breakdown, component) - getattr(optimal.cost_breakdown, component)
                if reduction > 0:
                    messages.append(
                        f"The computed {component.replace('_', ' ')} is {format_value(reduction)} lower "
                        "on wheelchair-optimal than on accessible shortest."
                    )
    for group in route_views(results):
        name = group[0]
        route = results[name]["route"]
        if route and (route.unknown_attribute_count or route.availability_status == "indeterminate"):
            messages.append(
                f"{name}: {route.unknown_attribute_count} unknown edge attributes; "
                f"unknown wheelchair availability on {route.unknown_availability_edge_count} "
                f"edges and {route.unknown_availability_node_count} nodes."
            )
    return messages


def route_tradeoff_summary(results: dict) -> str | None:
    """Describe the recommendation only when both exact comparison values exist."""
    geometric = results["Geometric shortest"]["route"]
    accessible = results["Accessible shortest"]["route"]
    optimal = results["Wheelchair-optimal"]["route"]
    if not (geometric and accessible and optimal):
        return None
    if accessible.generalized_cost is None or optimal.generalized_cost is None:
        return None
    reference = "the shortest route" if accessible.nodes == geometric.nodes else "Accessible shortest"
    distance_difference = optimal.distance - accessible.distance
    score_difference = optimal.generalized_cost - accessible.generalized_cost
    if distance_difference == 0 and score_difference == 0:
        return f"{format_value(optimal.distance, 'distance')} — same distance and Model score as {reference}."
    distance_phrase = (
        f"{format_value(abs(distance_difference), 'distance')} "
        f"{'longer' if distance_difference > 0 else 'shorter'} than {reference}"
        if distance_difference else f"the same distance as {reference}"
    )
    score_phrase = (
        f"a Model score {format_value(abs(score_difference))} points "
        f"{'higher' if score_difference > 0 else 'lower'}"
        if score_difference else "the same Model score"
    )
    return f"{format_value(optimal.distance, 'distance')} — {distance_phrase}, with {score_phrase}."


def comparison_rows(results: dict) -> list[dict]:
    """Build the comparison table while keeping path and wheelchair states separate."""
    geometric = results["Geometric shortest"]["route"]
    optimal = results["Wheelchair-optimal"]["route"]
    rows = []
    for name, result in results.items():
        route = result["route"]
        relationship = result["reason"] if route is None else "Distinct geometry"
        if route is None:
            relationship = (
                "Required wheelchair availability unknown" if result["status"] == "indeterminate"
                else "No geometric path available" if name == "Geometric shortest"
                else "No path satisfies prototype constraints"
            )
        if route and name != "Geometric shortest" and geometric and route.nodes == geometric.nodes:
            relationship = "Same geometry as Geometric shortest"
        if route and name != "Wheelchair-optimal" and optimal and route.nodes == optimal.nodes:
            relationship = "Same geometry as Wheelchair-optimal"
        if name == "Wheelchair-optimal" and route:
            relationship = route_tradeoff_summary(results) or relationship
        rows.append({
            "Recommended": "★ Recommended" if name == "Wheelchair-optimal" and route else "",
            "Route": name,
            "Path status": result["status"],
            "Wheelchair feasibility": route_feasibility(result),
            "Distance": format_value(route.distance, "distance") if route else "—",
            "Model score": format_value(route.generalized_cost) if route else "—",
            "Difference / geometry": relationship,
            "Data coverage": format_value(route.data_coverage_ratio, "coverage") if route else "—",
        })
    return rows


def recovery_playback_states(outcome, *, original_route=None, speed=None) -> tuple[dict, ...]:
    """Project a completed outcome into public event-prefix frames, without decisions.

    Legacy D3 records omit route geometry. New opt-in provenance copies the actual
    committed route from the executor; it is revealed only at its recorded event.
    The caller still supplies the observable original route and speed.
    Distances along supplied graph routes use the simulator's constant-speed
    assumption and are schematic, never a measured trajectory or localization.
    """
    if isinstance(outcome, RecoveryOutcome):
        original_route, speed = outcome.route, outcome.episode.speed
        selected_route = outcome.selected_route
        events = [dict(time=e.time, kind=e.kind, state=e.state, detail=e.detail) for e in outcome.events]
        schedule = outcome.fixed_schedule
        if outcome.policy_d_result is not None and outcome.policy_d_result.evaluation is not None:
            schedule = outcome.policy_d_result.evaluation.schedule
        plan = None if schedule is None else {key: None if value == float("inf") else value
                                               for key, value in asdict(schedule).items()}
    else:
        selected_route = None
        events = [{key: e.get(key) for key in ("time", "kind", "state", "detail")} for e in outcome["events"]]
        plan = outcome.get("selected_schedule")
    if not events or events[-1]["kind"] not in ("arrival", "deadline"):
        raise ValueError("Playback requires a completed episode timeline")
    if any(not isfinite(e["time"]) or e["time"] < 0 for e in events) or any(
            a["time"] > b["time"] for a, b in zip(events, events[1:])):
        raise ValueError("Playback events must retain their recorded chronological order")
    if original_route is None or speed is None or not isfinite(speed) or speed <= 0:
        raise ValueError("Playback requires the public original_route and positive model speed")
    if not isinstance(outcome, RecoveryOutcome) and outcome.get("route_provenance") is not None:
        provenance = outcome["route_provenance"]
        if (provenance["episode_id"] != outcome["episode_id"]
                or provenance["original_nodes"] != tuple(original_route.nodes)
                or provenance["original_distance"] != original_route.distance or provenance["speed"] != speed
                or provenance["blocked_edge"] != tuple(original_route.nodes[:2])):
            raise ValueError("Route provenance does not match the replay episode")
        index = provenance["commit_event_index"]
        if index is not None and (type(index) is not int or not 0 <= index < len(events)
                or events[index]["kind"] != "reroute_started" or events[index]["time"] != provenance["commit_time"]):
            raise ValueError("Route provenance does not match the recorded commitment event")
        nodes, distance = provenance["committed_nodes"], provenance["committed_distance"]
        if nodes is not None:
            if (index is None or len(nodes) < 2 or nodes[0] != original_route.nodes[0]
                    or nodes[-1] != original_route.nodes[-1] or not isfinite(distance) or distance <= 0):
                raise ValueError("Committed route provenance is incomplete or inconsistent")
            selected_route = Route(nodes=list(nodes), distance=distance)
    baseline = original_route.distance / speed
    route, motion_start, status, requests = original_route, None, "BLOCKED", 0
    committed_nodes, selected_schedule, blockage_status = None, None, "blocked"
    frames, timeline = [], []
    states = dict(blockage="BLOCKED", waiting="WAITING", assistance_request="ASSISTANCE_REQUESTED",
                  reroute_started="REROUTING", natural_clearance="CLEARED", intervention_success="CLEARED",
                  arrival="ARRIVED", deadline="UNRESOLVED")
    for index, event in enumerate(events):
        kind, time = event["kind"], event["time"]
        status = states.get(kind, status)
        if kind == "d_decision" and event["detail"] == "wait" and requests == 0:
            status = "WAITING"
        if kind == "assistance_request":
            requests += 1
        if kind == "d_schedule":
            selected_schedule = plan
        if kind == "reroute_started":
            route, motion_start = selected_route, time
            committed_nodes = None if route is None else tuple(route.nodes)
            blockage_status = "last_observed"
        elif kind in ("natural_clearance", "intervention_success"):
            route, motion_start = original_route, time
            blockage_status = "cleared"
        distance = (0.0 if motion_start is None else None if route is None else
                    min(route.distance, max(0, time-motion_start)*speed))
        progress = (1.0 if kind == "arrival" else None if distance is None else
                    distance / route.distance)
        terminal = kind in ("arrival", "deadline")
        timeline.append(dict(event))
        frames.append(dict(event_index=index, event=dict(event), timeline=tuple(dict(e) for e in timeline), time=time,
            status=status, assistance_requests=requests, resident_delay=max(0, time-baseline) if terminal else None,
            unresolved=(kind == "deadline") if terminal else None, arrival_time=time if kind == "arrival" else None,
            origin_node=original_route.nodes[0], destination_node=original_route.nodes[-1],
            original_route_nodes=tuple(original_route.nodes), blocked_edge=tuple(original_route.nodes[:2]),
            committed_route_nodes=committed_nodes, blockage_status=blockage_status,
            selected_schedule=None if selected_schedule is None else dict(selected_schedule),
            route_nodes=None if route is None else tuple(route.nodes), motion_start=motion_start,
            route_distance=None if route is None else route.distance, model_speed=speed,
            distance_traveled=distance, progress=progress, schematic=True))
    return tuple(frames)


def playback_frame_at(frames: tuple[dict, ...], time: float) -> dict:
    """Project an event prefix at a shared time; interpolate only recorded route geometry.

    Same-time events stay in their recorded order. A time view includes all of
    them; the existing single-episode event slider can inspect each individually.
    Terminal frames remain frozen while another policy continues.
    """
    if not isfinite(time) or time < frames[0]["time"]:
        raise ValueError("Playback time must be finite and at or after blockage onset")
    frame = dict(next(frame for frame in reversed(frames) if frame["time"] <= time))
    if frame["unresolved"] is not None:
        return frame
    frame["time"] = time
    if frame["motion_start"] is not None and frame["route_nodes"] is not None:
        distance = min(frame["route_distance"], (time-frame["motion_start"])*frame["model_speed"])
        frame.update(distance_traveled=distance, progress=distance/frame["route_distance"])
    return frame


def update_recovery_clock(clock: dict, now: float, *, end_time: float, action="tick",
                          speed=None, position=None) -> dict:
    """Advance presentation time only; never invoke a simulator or inspect hidden inputs."""
    if action not in ("tick", "play", "pause", "reset", "seek", "speed") or not isfinite(now):
        raise ValueError("Invalid playback clock action or wall time")
    result = dict(clock)
    if result["playing"]:
        result["time"] = min(end_time, result["time"] + max(0, now-result["wall_time"])*result["speed"])
    result["wall_time"] = now
    if action == "play":
        result["playing"] = result["time"] < end_time
    elif action == "pause":
        result["playing"] = False
    elif action == "reset":
        result.update(time=0.0, playing=False)
    elif action == "seek":
        if position is None or not isfinite(position) or position < 0:
            raise ValueError("Playback position must be finite and nonnegative")
        result.update(time=float(position), playing=False)
    elif action == "speed":
        if speed not in (0.5, 1.0, 2.0, 4.0):
            raise ValueError("Playback speed must be 0.5, 1, 2, or 4")
        result["speed"] = speed
    if result["time"] >= end_time:
        result["playing"] = False
    return result


def playback_position(graph: nx.Graph, frame: dict) -> tuple[float, float] | None:
    """Place schematic modeled progress on supplied edges, or explicitly return unknown."""
    if frame["status"] == "ARRIVED":
        return graph.nodes[frame["destination_node"]].get("pos")
    if frame["motion_start"] is None:
        return graph.nodes[frame["origin_node"]].get("pos")
    nodes, remaining = frame["route_nodes"], frame["distance_traveled"]
    if nodes is None or remaining is None:
        return None
    for a, b in zip(nodes, nodes[1:]):
        if not graph.has_edge(a, b) or "pos" not in graph.nodes[a] or "pos" not in graph.nodes[b]:
            return None
        distance = graph.edges[a, b]["distance"]
        if remaining <= distance:
            fraction = remaining / distance
            x1, y1 = graph.nodes[a]["pos"]
            x2, y2 = graph.nodes[b]["pos"]
            return x1 + fraction*(x2-x1), y1 + fraction*(y2-y1)
        remaining -= distance
    return graph.nodes[nodes[-1]].get("pos")


def move_playback(index: int, action: str, event_count: int) -> int:
    """Move through existing frames; never regenerate or execute an episode."""
    if event_count < 1 or action not in ("previous", "next", "reset"):
        raise ValueError("Playback needs frames and a previous/next/reset action")
    return 0 if action == "reset" else max(0, min(event_count-1, index + (1 if action == "next" else -1)))


def playback_remaining_path(graph: nx.Graph, frame: dict) -> tuple | None:
    """Return only the remaining portion of the recorded graph path, schematically."""
    nodes, position = frame["route_nodes"], playback_position(graph, frame)
    if nodes is None or position is None:
        return None
    if frame["status"] == "ARRIVED":
        return (position,)
    remaining = frame["distance_traveled"]
    for index, (a, b) in enumerate(zip(nodes, nodes[1:])):
        if not graph.has_edge(a, b) or any("pos" not in graph.nodes[n] for n in nodes[index+1:]):
            return None
        distance = graph.edges[a, b]["distance"]
        if remaining <= distance:
            points = (position, *(graph.nodes[n]["pos"] for n in nodes[index+1:]))
            return tuple(p for i, p in enumerate(points) if i == 0 or p != points[i-1])
        remaining -= distance
    return (position,)


def playback_schedule_text(schedule) -> str:
    if schedule is None:
        return "No timer schedule has been recorded at this event."
    help_time, reroute_time = schedule["t_help"], schedule["t_reroute"]
    help_text = "No assistance timer" if help_time is None else f"Request assistance at {help_time:g} s if the blockage persists"
    reroute_text = "No reroute timer" if reroute_time is None else f"Reroute at {reroute_time:g} s if the blockage persists"
    return f"{help_text}. {reroute_text}."


def playback_event_explanation(frame: dict) -> dict:
    """Explain recorded events, not latent outcomes or an invented policy rationale."""
    event = frame["event"]
    kind, detail = event["kind"], event.get("detail")
    explanations = {
        "blockage": ("Blockage recorded", "The first segment of the remaining planned route is blocked. Playback starts at blockage onset; no earlier journey is modeled."),
        "resident_status": ("Blockage notification", "The resident-facing blockage notification was recorded; it is not an assistance request."),
        "waiting": ("Waiting", "Route remains blocked; the policy is waiting for clearance."),
        "assistance_request": ("Assistance requested", "An assistance request was issued while the blockage persisted."),
        "reroute_started": ("Reroute committed", "The policy committed to an admissible alternative route under the prototype accessibility model."),
        "natural_clearance": ("Passage cleared", "The blocked passage cleared; travel can resume on the original selected route."),
        "intervention_success": ("Assistance succeeded", "Successful assistance was recorded; travel can resume on the original selected route."),
        "intervention_failure": ("Assistance did not clear the passage", "The recorded attempt did not clear the passage; the prior request remains counted."),
        "arrival": ("Destination reached", "The destination was reached within the simulation deadline."),
        "deadline": ("Episode unresolved", "The episode ended without reaching the destination by the deadline."),
        "model_mismatch_fallback": ("Model fallback", "The existing model invoked a recorded fallback; subsequent events show the action actually issued."),
        "reroute_accepted": ("Alternative accepted", "An alternative was accepted; only a reroute-start event makes its route committed."),
        "reroute_rejected": ("Alternative rejected", "The recorded alternative exceeded the configured extra-detour limit."),
        "reroute_unavailable": ("Alternative unavailable", "No admissible alternative was found under the current prototype constraints."),
        "reroute_indeterminate": ("Alternative indeterminate", "Available accessibility information was insufficient to determine an alternative route."),
    }
    if kind == "d_schedule":
        title, text = "Recovery schedule recorded", playback_schedule_text(frame.get("selected_schedule"))
    elif kind == "d_decision":
        if detail == "wait":
            title, text = explanations["waiting"]
        elif detail == "reroute":
            title, text = "Recovery decision", "A reroute decision was recorded; this is not yet a committed route. Commitment is shown only at the reroute-start event."
        else:
            title, text = "Recovery decision", "A request decision was recorded; assistance is counted when it is issued." if detail == "request_assistance" else "A recovery decision was recorded."
    elif kind == "d_alternative":
        status = (detail or "").partition(";")[0]
        title, text = "Alternative-route information", {
            "admissible": "An alternative was found under the current accessibility model; this does not itself record a commitment.",
            "unavailable": explanations["reroute_unavailable"][1],
            "indeterminate": explanations["reroute_indeterminate"][1],
        }.get(status, "Alternative-route information was recorded.")
    else:
        title, text = explanations.get(kind, (kind.replace("_", " ").title(), "This event is taken directly from the recorded timeline."))
    return dict(title=title, text=text)


def load_recovery_demo(name: str) -> dict:
    """Execute one explicit deterministic fixture, returning only replay presentation data."""
    if name not in RECOVERY_DEMOS:
        raise ValueError("Unknown recovery demonstration")
    graph = load_selected_map("Synthetic assisted-care")
    profile = PROTOTYPE_PROFILES["balanced"]
    episode = BlockageEpisode("ui-recovery", ("main_junction", "nurse_station"), 100, 10, True, 240, 0.5, 30, 60)
    public_observation = None
    if name == "Mock Short-like observation":
        from wheelchair_navigation.recovery_experiment import simulate_observation_recovery
        from wheelchair_navigation.routing import evaluate_route
        public_observation = dict(episode_id=episode.identifier, observed_label="Short-like", available=True,
                                  observed_at_s=0, source="synthetic")
        outcome = simulate_observation_recovery(dict(graph=graph, profile=profile), episode, "OBSERVATION_RULE",
                                                public_observation=public_observation, include_route_provenance=True)
        frames = recovery_playback_states(outcome,
            original_route=evaluate_route(graph, episode.original_route, profile), speed=episode.speed)
        policy = "OBSERVATION_RULE"
    else:
        policy = {"Wait-first": "B", "Assistance-first": "A", "Immediate reroute": "C", "Short deadline": "B"}[name]
        if name == "Wait-first":
            episode = replace(episode, natural_duration=12)
        elif name == "Short deadline":
            episode = replace(episode, natural_duration=300, intervention_delay=300, deadline=40, wait_threshold=20)
        frames = recovery_playback_states(simulate_episode(graph, episode, policy, config=profile))
    return dict(name=name, graph=graph, frames=frames, policy=policy, public_observation=public_observation)


def draw_recovery_playback_map(graph: nx.Graph, frame: dict):
    figure, axes = draw_orientation_map(graph)
    fixed_map_view(graph, axes)
    axes.set_title("Recovery playback — schematic graph")
    positions = nx.get_node_attributes(graph, "pos")
    original = frame["original_route_nodes"]
    nx.draw_networkx_edges(graph, positions, edgelist=list(zip(original, original[1:])),
        edge_color="#7d3c98", style="dashed", width=2, ax=axes, label="Original selected route")
    committed = frame["committed_route_nodes"]
    if committed:
        nx.draw_networkx_edges(graph, positions, edgelist=list(zip(committed, committed[1:])),
            edge_color="#148f77", width=6, alpha=0.5, ax=axes, label="Committed reroute")
    remaining = playback_remaining_path(graph, frame)
    if remaining and len(remaining) > 1 and frame["motion_start"] is not None:
        xs, ys = zip(*remaining)
        axes.plot(xs, ys, color="#b85c00", linewidth=2.5, label="Remaining recorded path")
    a, b = (positions[n] for n in frame["blocked_edge"])
    blockage_color = {"blocked": "#c0392b", "cleared": "#148f77", "last_observed": "#777777"}[frame["blockage_status"]]
    axes.scatter((a[0]+b[0])/2, (a[1]+b[1])/2, marker="x", color=blockage_color, s=100,
                 label="Blockage location (" + frame["blockage_status"].replace("_", " ") + " segment)", zorder=9)
    position = playback_position(graph, frame)
    if position is not None:
        axes.scatter(*position, color="#2471a3", s=160, edgecolors="white", zorder=10, label="Schematic wheelchair")
    axes.legend(loc="lower center", bbox_to_anchor=(0.5, 0.01), bbox_transform=figure.transFigure, ncol=2, fontsize=8)
    return figure, axes


def load_paired_recovery_demo(name: str) -> dict:
    """Run each D3 comparator once against one hand-configured shared realization."""
    from wheelchair_navigation.recovery_experiment import simulate_observation_recovery
    if name not in PAIRED_RECOVERY_DEMOS:
        raise ValueError("Unknown paired recovery demonstration")
    graph = load_selected_map("Synthetic assisted-care")
    duration, label = {PAIRED_RECOVERY_DEMOS[0]: (12, "Short-like"),
                       PAIRED_RECOVERY_DEMOS[1]: (180, "Long-like"),
                       PAIRED_RECOVERY_DEMOS[2]: (180, "Short-like")}[name]
    episode = BlockageEpisode("ui-paired-recovery", ("main_junction", "nurse_station"),
                             duration, 10, True, 240, 0.5, 20, 60)
    observation = dict(episode_id=episode.identifier, observed_label=label, available=True,
                       observed_at_s=0, source="synthetic")
    case, panels = dict(graph=graph, profile=PROTOTYPE_PROFILES["balanced"]), []
    for policy in ("C20_REFERENCE", "OBSERVATION_RULE"):
        record = simulate_observation_recovery(case, episode, policy, public_observation=observation,
                                               include_route_provenance=True)
        provenance = record["route_provenance"]
        route = Route(nodes=list(provenance["original_nodes"]), distance=provenance["original_distance"])
        panels.append(dict(policy=policy, frames=recovery_playback_states(record, original_route=route,
                                                                          speed=episode.speed)))
    return dict(name=name, graph=graph, public_observation=observation, panels=tuple(panels), deadline=episode.deadline)


def render_paired_recovery() -> None:
    """Keep loading and controls outside the timed fragment; only presentation ticks."""
    import streamlit as st
    name = st.selectbox("Paired synthetic scenario", PAIRED_RECOVERY_DEMOS, key="paired_recovery_demo")
    if st.button("Load paired episode", key="load_paired_recovery", type="primary"):
        st.session_state["paired_recovery_playback"] = load_paired_recovery_demo(name)
        st.session_state["paired_recovery_clock"] = dict(time=0.0, playing=False,
            speed=st.session_state.get("paired_recovery_speed", 1.0), wall_time=monotonic())
    replay = st.session_state.get("paired_recovery_playback")
    if replay is None:
        st.info("Load one shared episode to compare the two policies.")
        return
    if name != replay["name"]:
        st.info("Scenario selection changed. Load paired episode to replace the current comparison.")
    label = replay["public_observation"]["observed_label"]
    st.caption(f"{replay['name']} loaded · {label} supplied manually · "
               "6 s original route · 38 s detour · 240 s deadline")
    with st.expander("How the two strategies choose"):
        st.markdown(
            "**Fixed Recovery** uses route feasibility. It reroutes immediately when the detour fits the "
            "deadline and adds at most 60 s. Otherwise, it sets a 20 s assistance timer.\n\n"
            "**CARE** also uses the public duration label. For a Short-like label and an eligible detour "
            "adding more than 10 s, it waits up to 20 s if the deadline allows. For this eligible detour, "
            "a Long-like label triggers an immediate reroute. When a detour is ineligible, CARE uses the label "
            "to set a feasible assistance timer. Natural clearance can preempt a timer."
        )
    end_time = max(panel["frames"][-1]["time"] for panel in replay["panels"])

    def change_clock(action, **kwargs):
        st.session_state["paired_recovery_clock"] = update_recovery_clock(
            st.session_state["paired_recovery_clock"], monotonic(), end_time=end_time, action=action, **kwargs)

    def change_speed():
        change_clock("speed", speed=st.session_state["paired_recovery_speed"])

    columns = st.columns(5)
    for column, action, label in zip(columns[:3], ("play", "pause", "reset"), ("Play", "Pause", "Reset")):
        if column.button(label, key=f"{action}_paired_recovery"):
            change_clock(action)
    event_times = sorted({frame["time"] for panel in replay["panels"] for frame in panel["frames"]})
    for column, action, label in zip(columns[3:], ("previous", "next"), ("Previous event", "Next event")):
        if column.button(label, key=f"{action}_paired_recovery"):
            current = st.session_state["paired_recovery_clock"]["time"]
            candidates = [t for t in event_times if t < current] if action == "previous" else [t for t in event_times if t > current]
            position = (max(candidates) if action == "previous" else min(candidates)) if candidates else current
            change_clock("seek", position=position)
    speeds = (0.5, 1.0, 2.0, 4.0)
    st.selectbox("Playback speed", speeds, index=speeds.index(st.session_state["paired_recovery_clock"]["speed"]),
                 format_func=lambda value: f"{value:g}×", key="paired_recovery_speed", on_change=change_speed)
    playing = st.session_state["paired_recovery_clock"]["playing"]

    @st.fragment(run_every=0.5 if playing else None)
    def show_comparison():
        clock = update_recovery_clock(st.session_state["paired_recovery_clock"], monotonic(), end_time=end_time)
        st.session_state["paired_recovery_clock"] = clock
        if playing and not clock["playing"]:
            # A full rerun re-registers this fragment with no timer after pause/end.
            st.rerun()
        st.session_state["paired_recovery_time"] = clock["time"]
        st.slider("Shared playback time (s)", 0.0, float(replay["deadline"]), step=0.5,
                  key="paired_recovery_time", on_change=lambda: change_clock(
                      "seek", position=st.session_state["paired_recovery_time"]))
        st.caption(f"Shared time: {clock['time']:g} s · {'Playing' if clock['playing'] else 'Paused'}. "
                   "Same-time events retain recorded order. Event stepping here moves between distinct timestamps; "
                   "single-episode playback supports individual-event stepping.")
        visible = [playback_frame_at(panel["frames"], clock["time"]) for panel in replay["panels"]]
        for column, panel, frame in zip(st.columns(2), replay["panels"], visible):
            with column:
                st.subheader(RECOVERY_LABELS[panel["policy"]])
                st.caption("Route facts only" if panel["policy"] == "C20_REFERENCE" else "Route facts + duration label")
                st.write("Recovery state: " + frame["status"].replace("_", " ").title())
                st.caption("Recorded plan: " + playback_schedule_text(frame["selected_schedule"]))
                explanation = playback_event_explanation(frame)
                st.write(f"Latest recorded event ({frame['event']['time']:g} s): {explanation['title']}")
                st.write(explanation["text"])
                figure, _ = draw_recovery_playback_map(replay["graph"], frame)
                try:
                    render_plot(figure, "stretch")
                finally:
                    plt.close(figure)
                if frame["route_nodes"] is None:
                    st.caption("Committed route geometry is unavailable; no in-transit position is inferred.")
                st.write(f"Assistance requests so far: {frame['assistance_requests']}")
                if frame["unresolved"] is not None:
                    st.write(f"Terminal event: {frame['event']['kind']} at {frame['event']['time']:g} s. "
                             f"Censored delay: {frame['resident_delay']:g} s; "
                             f"status: {'Unresolved' if frame['unresolved'] else 'Arrived'}.")
                else:
                    st.caption("Terminal outcome and delay: pending.")
                with st.expander("Recorded events"):
                    st.dataframe([{"Time (s)": e["time"], "Event": e["kind"], "State": e["state"]}
                                  for e in frame["timeline"]], hide_index=True)
        st.caption("All motion is schematic: recorded departure time, graph distances and constant model speed. "
                   "The cross identifies a segment, not a measured obstacle location. No pre-blockage journey is modeled.")
        if all(frame["unresolved"] is not None for frame in visible):
            st.subheader("Final paired outcomes")
            st.table([dict(Strategy=RECOVERY_LABELS[panel["policy"]], **{
                "Censored delay (s)": frame["resident_delay"], "Assistance requests": frame["assistance_requests"],
                "Status": "Unresolved" if frame["unresolved"] else "Arrived", "Terminal time (s)": frame["event"]["time"]})
                for panel, frame in zip(replay["panels"], visible)])
            st.info({
                PAIRED_RECOVERY_DEMOS[0]: "Clearance at 12 s preempted CARE’s 20 s timer. CARE completed "
                                         "the original route, arriving 20 s earlier.",
                PAIRED_RECOVERY_DEMOS[1]: "Both strategies selected the same immediate detour and arrived "
                                         "at the same time.",
                PAIRED_RECOVERY_DEMOS[2]: "The passage was still blocked at 20 s. CARE took the same detour "
                                         "as Fixed Recovery and arrived 20 s later.",
            }[replay["name"]])
    show_comparison()


def render_recovery_playback() -> None:
    import streamlit as st

    st.title("Recovery Demo")
    view = st.radio("Recovery view", ("Synchronized comparison", "Single episode", "F3 evidence"),
                    horizontal=True, key="recovery_view")
    if view == "Synchronized comparison":
        st.caption("Replay Fixed Recovery and CARE on one shared, deterministic synthetic blockage.")
        render_paired_recovery()
        return
    if "paired_recovery_clock" in st.session_state:
        st.session_state["paired_recovery_clock"]["playing"] = False
    if view == "F3 evidence":
        render_f3_evidence()
    else:
        render_single_recovery()


def render_single_recovery() -> None:
    import streamlit as st

    st.caption("Step through one recorded synthetic episode, including same-time decisions and actions.")
    name = st.selectbox("Demonstration scenario", RECOVERY_DEMOS, key="recovery_demo")
    if st.button("Load episode", key="load_recovery_playback", type="primary"):
        st.session_state["recovery_playback"] = load_recovery_demo(name)
        st.session_state["recovery_event_index"] = 0
    replay = st.session_state.get("recovery_playback")
    if replay is None:
        st.info("Select Load episode to prepare the replay.")
        return
    if replay["name"] != name:
        st.info("Scenario selection changed. Load episode to replace the current replay.")
    st.caption(f"{replay['name']} loaded · {RECOVERY_LABELS[replay['policy']]} · balanced profile")
    if replay["public_observation"] is not None:
        st.caption("Short-like is a fixed manual scenario input. CARE selects its timer from "
                   "the public label and route facts.")
    frames = replay["frames"]
    current = st.session_state.get("recovery_event_index", 0)
    previous, following, reset = st.columns(3)
    for column, action, label, key in (
        (previous, "previous", "Previous event", "previous_recovery_event"),
        (following, "next", "Next event", "next_recovery_event"),
        (reset, "reset", "Reset playback", "reset_recovery_playback")):
        if column.button(label, key=key):
            st.session_state["recovery_event_index"] = move_playback(current, action, len(frames))
    index = st.slider("Recovery event", 0, len(frames)-1, key="recovery_event_index")
    frame = frames[index]
    st.write(f"Current event: {frame['event']['kind'].replace('_', ' ')} · {frame['time']:g} s")
    explanation = playback_event_explanation(frame)
    st.subheader(explanation["title"])
    st.write(explanation["text"])
    st.caption("Recorded onset schedule: " + playback_schedule_text(frame["selected_schedule"]))
    st.write("Recovery status: " + frame["status"].replace("_", " ").title())
    elapsed, requests, delay = st.columns(3)
    elapsed.metric("Elapsed episode time", f"{frame['time']:g} s")
    requests.metric("Assistance requests so far", frame["assistance_requests"])
    delay.metric("Resident delay" + (" (censored)" if frame["unresolved"] else ""),
                 "Pending" if frame["resident_delay"] is None else f"{frame['resident_delay']:g} s")
    figure, _ = draw_recovery_playback_map(replay["graph"], frame)
    try:
        render_plot(figure, plot_layout(replay["graph"], "result")[1])
    finally:
        plt.close(figure)
    if frame["route_nodes"] is None:
        st.caption("Chosen reroute geometry is absent from this observation-policy record. "
                   "In-transit position and progress are unavailable. Recorded arrival identifies "
                   "the destination; no intermediate motion is inferred.")
    else:
        st.caption("Dashed purple shows the original route; green shows a committed reroute; orange shows its remaining path. "
                   "The cross marks the blocked segment, not a measured obstacle position; blue is schematic wheelchair progress. "
                   "Progress uses recorded departure time, edge distances and constant model speed, "
                   "not a measured trajectory or localization.")
    with st.expander("Recorded events"):
        st.dataframe([{"Time (s)": e["time"], "Event": e["kind"], "State": e["state"]}
                      for e in frame["timeline"]], hide_index=True)


def render_f3_evidence() -> None:
    import streamlit as st

    bundle = PROJECT / "media" / "f3"
    st.header("F3 software-in-the-loop recording")
    st.caption("Frozen RViz evidence from the accepted Fixed Recovery reroute on November 8, 2026.")
    st.write(
        "The simulated wheelchair held while waiting, took the replacement goal after the original "
        "goal was canceled, and reached the destination. The three times below refer to the original recording."
    )
    for column, (filename, caption) in zip(st.columns(3), (
        ("01-waiting-hold.jpg", "00:28 · Waiting / held"),
        ("02-rerouting-moving.jpg", "00:54 · Rerouting / moving"),
        ("03-arrived.jpg", "01:14.6 · Arrived / stopped"),
    )):
        image = bundle / "screenshots" / filename
        if not image.is_file():
            image = F3_FREEZE / "screenshots" / filename
        if image.is_file():
            column.image(str(image), caption=caption, width="stretch")
        else:
            column.info(f"{caption} · frozen still unavailable")

    showcase = bundle / "f3-showcase.mp4"
    local_video = Path(environ.get("EC601_F3_VIDEO") or bundle / "f3-reroute.mp4").expanduser()
    hosted_video = environ.get("EC601_F3_VIDEO_URL", "").strip()
    video = hosted_video if hosted_video.startswith("https://") else None
    if showcase.is_file():
        video = str(showcase)
    elif local_video.is_file():
        video = str(local_video)
    if video is None:
        st.info("The frozen recording could not be located. The F3 evidence summary is available below.")
    elif st.toggle("Show F3 video", key="show_f3_video"):
        st.video(str(video))

    with st.expander("Evidence and validation scope", expanded=True):
        st.markdown(
            "**F3 software-in-the-loop.** One Fixed Recovery reroute on the saved simulation map. "
            "The waiting screenshot is a phase of that reroute. CARE, standalone waiting or assistance, "
            "collision-monitor intervention and hardware operation are outside this run’s validation.\n\n"
            "**Synthetic playback and research.** The paired demo uses manually supplied labels. "
            "Research Results reports exact expectations under declared synthetic duration and caregiver "
            "models. Real perception, caregiver workload, clinical safety and physical wheelchair "
            "operation require separate validation."
        )
        st.caption("Source record · F3 Reroute Demo freeze, November 8, 2026")


def main() -> None:
    import streamlit as st

    st.set_page_config(page_title="EC601 · CARE Wheelchair Navigation", layout="wide")
    st.markdown(
        """
        <style>
        div.stButton > button { width: 100%; font-weight: 600; }
        .block-container { padding-top: 2.75rem; }
        :is(button, [role="button"], input, select):focus-visible {
            outline: 3px solid #1f77b4 !important; outline-offset: 2px;
        }
        /* Reasons come first in the DOM and on narrow screens. Only desktop
           placement is reversed; screen-reader and keyboard order stay logical. */
        @media (min-width: 641px) {
            .st-key-route_summary [data-testid="stHorizontalBlock"] {
                flex-direction: row-reverse;
            }
        }
        .st-key-route_summary [data-testid="stColumn"] { min-width: 0; }
        .st-key-route_summary img { max-width: 100%; height: auto; }
        .st-key-route_comparison [data-testid="stTable"] { overflow-x: auto; }
        .st-key-route_comparison table { min-width: 960px; }
        </style>
        """,
        unsafe_allow_html=True,
    )
    # Keep editor and replay controls when Streamlit removes widgets from a hidden view.
    persistent_controls = {
        "map", "start", "destination", "profile", "recovery_view", "recovery_demo",
        "recovery_event_index", "paired_recovery_demo", "paired_recovery_speed",
    }
    for key in st.session_state.keys():
        if key in persistent_controls or key.startswith("research_"):
            st.session_state[key] = st.session_state[key]

    with st.sidebar:
        st.markdown("**EC601 · CARE**")
        st.caption("Recovery-aware wheelchair navigation")
        page = st.radio("Page", ("Navigation", "Recovery Demo", "Research Results"), key="demo_page")
    if page != "Recovery Demo" and "paired_recovery_clock" in st.session_state:
        st.session_state["paired_recovery_clock"]["playing"] = False
    if page == "Research Results":
        from wheelchair_navigation.streamlit_research import render_research_results

        render_research_results()
    elif page == "Recovery Demo":
        render_recovery_playback()
    else:
        render_navigation()


def render_navigation() -> None:
    import streamlit as st

    st.title("Navigation")
    st.caption(
        "EC601 academic prototype — not a certified accessibility tool or validated for real "
        "facility deployment. Mobility profiles and routing parameters are prototype configurations."
    )
    st.header("Plan a Route")
    controls, orientation_column = st.columns([1, 2], gap="large")
    with controls:
        map_name = st.selectbox("Map", MAP_OPTIONS, key="map")
        editor_graph = load_selected_map(map_name)
        defaults = (
            ("resident_room_a", "activity_room") if map_name == "Synthetic assisted-care"
            else ("L1_v401", "L1_v420")
        )
        nodes = list(editor_graph.nodes)
        if st.session_state.get("editor_map") != map_name:
            st.session_state["editor_map"] = map_name
            st.session_state["start"] = defaults[0]
            st.session_state["destination"] = defaults[1]
        start = st.selectbox(
            "Start", nodes, key="start",
            format_func=lambda node: node_display_name(editor_graph, node),
        )
        destination = st.selectbox(
            "Destination", nodes, key="destination",
            format_func=lambda node: node_display_name(editor_graph, node),
        )
        profile = st.selectbox(
            "Mobility profile — prototype configuration", list(PROTOTYPE_PROFILES), key="profile",
            format_func=lambda name: name.replace("_", " ").capitalize(),
        )
        submitted = st.button("Plan Route", type="primary")
        if map_name == "Synthetic assisted-care":
            st.caption("Synthetic topology and accessibility values; not facility measurements.")
        elif map_name == "Raw Open-RMF Clinic":
            st.caption("External simulation topology only; wheelchair availability remains unknown.")
        else:
            st.caption("External simulation topology with a synthetic accessibility overlay.")
    with orientation_column:
        st.subheader("Orientation Map")
        st.caption(
            "Location reference for the inputs currently being edited. Neutral gray points are locations; "
            "neutral gray lines are topology connections. This map does not show accessibility, barriers, "
            "a planned route, or a recommendation."
        )
        orientation, _ = draw_orientation_map(editor_graph)
        try:
            _, width = plot_layout(editor_graph, "orientation")
            render_plot(orientation, width)
        finally:
            plt.close(orientation)

    previous = st.session_state.get("route_snapshot")
    snapshot, calculation_error = update_route_snapshot(
        submitted, previous, map_name, start, destination, profile
    )
    if submitted and calculation_error is None:
        st.session_state["route_snapshot"] = snapshot
    if calculation_error:
        st.error(
            "Route calculation failed for the current inputs. "
            + ("The previous calculation is still shown below. " if previous else "")
            + calculation_error
        )
    if snapshot is None:
        st.info("Choose inputs and submit Plan Route. No routes have been computed for this setup.")
        return
    changed = inputs_changed(snapshot, map_name, start, destination, profile)
    graph = snapshot["graph"]
    start = snapshot["start"]
    destination = snapshot["destination"]
    profile = snapshot["profile"]
    results = snapshot["results"]
    display_names = snapshot["display_names"]
    geometric = results["Geometric shortest"]["route"]
    optimal = results["Wheelchair-optimal"]["route"]
    views = route_views(results)
    primary_name = "Wheelchair-optimal" if optimal else "Geometric shortest" if geometric else None
    primary = results[primary_name]["route"] if primary_name else None

    status = overall_route_status(results)
    result_heading = {
        "feasible": "Recommended Route",
        "infeasible": "Why no wheelchair route is available",
        "indeterminate": "Why wheelchair routing cannot be determined",
    }[status]
    st.header(result_heading)
    if changed:
        st.warning("Inputs changed. Select Plan Route to update the result.")
    result_label = "Previous calculation" if changed else "Submitted route"
    st.markdown(
        f"**{result_label}**  \n"
        f"{snapshot['map_name']} · {display_names[start]} → "
        f"{display_names[destination]} · {profile.replace('_', ' ').title()}"
    )
    if status == "feasible":
        st.success(
            "Wheelchair-optimal is recommended. Feasible means it satisfies the current prototype "
            "configuration; it is not verified accessibility or a safety certification."
        )
    elif status == "indeterminate":
        st.info(
            "Required wheelchair evidence is missing. Indeterminate does not mean confirmed inaccessible; "
            "any geometric path below is a reference, not a wheelchair recommendation."
        )
    else:
        st.error(
            "No wheelchair route satisfies the current prototype constraints. Any geometric path below "
            "is a reference only."
        )

    if snapshot["map_name"] == "Synthetic assisted-care":
        source_label = "Synthetic"
        source_detail = "Synthetic topology and accessibility values; not facility measurements."
    elif snapshot["map_name"] == "Raw Open-RMF Clinic":
        source_label = "External topology"
        source_detail = "External simulation topology and derived geometry; not wheelchair evidence."
    else:
        source_label = "Synthetic accessibility overlay"
        source_detail = (
            "External simulation topology with synthetic_scenario annotations for technical testing; "
            "not observations, validation, or certification."
        )
    st.markdown(f"**Data source: {source_label}** — {source_detail}")

    if primary:
        for column, label, value in zip(
            st.columns(4),
            ("Distance", "Model score", "Wheelchair feasibility", "Route data coverage"),
            (format_value(primary.distance, "distance"), format_value(primary.generalized_cost),
             route_feasibility(results[primary_name]), format_value(primary.data_coverage_ratio, "coverage")),
        ):
            column.metric(label, value)
        st.caption(
            "Lower Model score is better. It is a prototype weighted score—not time, risk, safety, or energy. "
            "Route data coverage describes completeness for this displayed route, not safety, real-world "
            "validation, whole-map completeness, or certification."
        )
        if primary.unknown_attribute_count and primary.availability_status == "known":
            st.warning(
                "Some accessibility attributes on this route are unknown. Feasibility follows the prototype "
                "policy and is not verified accessibility."
            )

    def show_route(name: str, *, heading: bool = True, show_sequence: bool = True) -> None:
        route = results[name]["route"]
        group = next(group for group in views if name in group)
        if heading:
            st.subheader("Geometric reference only" if name == "Geometric shortest" and not optimal else name)
        if len(group) > 1:
            st.caption("Same geometry: " + ", ".join(group) + ". This geometry is drawn once.")
        if geometric and route:
            st.write(
                f"Map description: {'Recommended route' if name == 'Wheelchair-optimal' else 'Reference path'} "
                f"from {display_names[start]} to {display_names[destination]}; "
                "numbers match the waypoint sequence."
            )
            if show_sequence:
                st.markdown("**Waypoint sequence:** " + " → ".join(
                    f"{index}. {display_names[node]}" for index, node in enumerate(route.nodes, 1)
                ))
            size, width = plot_layout(graph, "result")
            figure, _ = draw_routes(
                graph, geometric,
                route if name == "Accessible shortest" else None,
                wheelchair_route=route if name == "Wheelchair-optimal" else None,
                profile=PROTOTYPE_PROFILES[profile], compact=True, fixed_size=size,
            )
            try:
                render_plot(figure, width)
            finally:
                plt.close(figure)
            route_style = {
                "Geometric shortest": "blue solid line",
                "Accessible shortest": "purple dash-dot line",
                "Wheelchair-optimal": "orange solid line",
            }[name]
            st.caption(
                f"Map key: numbered circles and the {route_style} show the current {name} path; "
                "red dashed edges are known hard-constraint barriers; gray dotted edges have unknown "
                "wheelchair availability; pale green/red/gray nodes mean supplied true/false/unknown node "
                "availability. The surrounding light-gray solid lines are background topology."
            )
        with st.expander(f"Waypoints: {name}"):
            st.table([
                {"#": index, "Waypoint": display_names[node], "Node ID": node}
                for index, node in enumerate(route.nodes, 1)
            ])

    explanation_messages = [
        message for message in route_explanations(results)
        if not geometric or message not in geometric.accessibility_issues
    ]
    with st.container(key="route_summary"):
        # Emit explanation first, including focusable content, rather than only
        # visually moving a map-first document on mobile.
        reasons_column, map_column = st.columns([1, 1.25], gap="large")
        with reasons_column:
            st.subheader("Why this route" if optimal else "Why no recommendation")
            tradeoff = route_tradeoff_summary(results)
            if tradeoff:
                st.markdown(f"**Route trade-off:** {tradeoff}")
            if geometric and geometric.accessibility_issues:
                prefix = "Geometric shortest is not wheelchair-feasible: " if optimal else ""
                for issue in geometric.accessibility_issues:
                    st.warning(prefix + display_constraint_reason(issue, display_names))
            if status != "feasible":
                reasons = [results[name]["reason"] for name in ("Accessible shortest", "Wheelchair-optimal")
                           if results[name]["reason"]]
                for reason in dict.fromkeys(reasons):
                    st.write(display_constraint_reason(reason, display_names))
            else:
                for message in explanation_messages:
                    # The trade-off above already gives the distance/score comparison.
                    if tradeoff and message.startswith("Wheelchair-optimal is "):
                        continue
                    st.write(display_constraint_reason(
                        message.replace("generalized score", "Model score"), display_names
                    ))
            if primary:
                st.markdown("**Waypoint sequence:** " + " → ".join(
                    f"{index}. {display_names[node]}" for index, node in enumerate(primary.nodes, 1)
                ))
        with map_column:
            if primary:
                show_route(primary_name, heading=False, show_sequence=False)

    st.header("Compare Alternatives")
    st.caption(
        "On narrow screens, scroll horizontally to view all comparison columns. Path status and wheelchair "
        "feasibility are separate: a geometric path can be available while wheelchair feasibility is "
        "indeterminate or infeasible. — means unavailable, not zero."
    )
    with st.container(key="route_comparison"):
        st.table(comparison_rows(results))

    primary_path = tuple(primary.nodes) if primary else None
    for group in views:
        route = results[group[0]]["route"]
        if tuple(route.nodes) == primary_path:
            continue
        with st.expander("Alternative geometry — " + ", ".join(group)):
            show_route(group[0], heading=False)

    if optimal and optimal.cost_breakdown:
        cost = optimal.cost_breakdown
        with st.expander("Wheelchair-optimal Model score breakdown"):
            st.table([
                {"Component": name, "Score": format_value(value, "component")}
                for name, value in (
                    ("Distance", cost.distance_cost), ("Slope", cost.slope_penalty),
                    ("Surface", cost.surface_penalty), ("Door", cost.door_penalty),
                    ("Other", cost.other_penalty), ("Total", cost.total),
                )
            ])

    st.header("Data and Limitations")
    st.markdown(f"**Data source: {source_label}**")
    st.caption(
        "Data coverage is completeness for the currently displayed route. It is not safety, evidence "
        "validity, whole-map completeness, real-world verification, or certification."
    )
    if primary:
        for column, label, value in zip(st.columns(4),
            ("Route data coverage", "Unknown attributes", "Low-confidence attributes", "Missing timestamps"),
            (format_value(primary.known_data_distance, "distance"),
             str(primary.unknown_attribute_count), str(primary.low_confidence_attribute_count),
             str(primary.no_timestamp_attribute_count)),
        ):
            if label == "Route data coverage":
                value = format_value(primary.data_coverage_ratio, "coverage")
            column.metric(label, value)
    quality_rows = []
    source_rows = []
    attribute_labels = {
        "wheelchair_accessible": "Wheelchair availability", "door_width": "Door width",
        "automatic_door": "Automatic door", "slope": "Slope", "surface": "Surface",
        "stairs": "Stairs", "distance": "Distance",
    }
    for name, result in results.items():
        route = result["route"]
        if route is None:
            continue
        quality_rows.append({
            "Route": name, "Known distance": format_value(route.known_data_distance, "distance"),
            "Unknown distance": format_value(route.unknown_data_distance, "distance"),
            "Coverage": format_value(route.data_coverage_ratio, "coverage"),
            "Unknown attributes": route.unknown_attribute_count,
            "Unknown availability edges": route.unknown_availability_edge_count,
            "Unknown availability nodes": route.unknown_availability_node_count,
            "Low-confidence attributes": route.low_confidence_attribute_count,
            "Stale attributes": route.stale_attribute_count,
            "Known attributes without timestamp": route.no_timestamp_attribute_count,
        })
        for summary in route.attribute_data_quality:
            source_rows.append({
                "Route": name, "Attribute": attribute_labels.get(summary.attribute, summary.attribute.replace("_", " ").title()),
                "Known": summary.known_count, "Unknown": summary.unknown_count,
                "Not applicable": summary.not_applicable_count,
                "Sources (edge-attribute counts)": ", ".join(f"{source}: {count}" for source, count in summary.source_counts) or "not applicable",
            })
    with st.expander("Research data-quality details"):
        st.write(
            "Unknown-data distance counts an edge's full length once if any of stairs, slope, surface, "
            "door width or door operation is unknown, or if edge wheelchair availability is explicitly unknown. "
            "Known-data distance is the remaining distance; coverage is known distance / total distance. "
            "Unknown node availability is counted separately and does not add distance. "
            "Unknown is neither accessible nor inaccessible."
        )
        st.write(
            "The 180-day stale threshold is a reporting assumption, not a safety/validity cutoff. "
            "Provenance does not select routes. Source counts below cover the five accessibility fields; "
            "availability counts are separate."
        )
        if quality_rows:
            st.table(quality_rows)
            st.table(source_rows)
        st.subheader("Constraint and routing details")
        for name, result in results.items():
            route = result["route"]
            if route:
                st.write(
                    f"{name}: {route.violating_edge_count} violating edges; "
                    f"{route.violation_reason_count} hard-constraint reasons; maximum observed slope "
                    f"{format_value(route.max_slope, 'slope')}."
                )
                for issue in route.accessibility_issues:
                    st.write(issue)
            else:
                st.write(f"{name}: {result['status']}. {result['reason']}")
        st.write(f"Graph: {graph.number_of_nodes()} nodes / {graph.number_of_edges()} edges.")
    with st.expander("Technical provenance"):
        if primary:
            st.table([
                {
                    "Display name": display_names[node], "Node ID": node,
                    "Original label": graph.nodes[node].get("label") or "—",
                }
                for node in primary.nodes
            ])
            st.write("Path edges: " + ", ".join(
                f"{source}—{target}" for source, target in zip(primary.nodes, primary.nodes[1:])
            ))
        if graph.graph.get("source_provenance"):
            st.write("Upstream topology / derived geometry provenance (not wheelchair evidence)")
            st.json(graph.graph["source_provenance"], expanded=False)
        if graph.graph.get("accessibility_overlay"):
            st.write("Synthetic accessibility overlay provenance")
            st.json(graph.graph["accessibility_overlay"], expanded=False)


if __name__ == "__main__":
    main()
