"""Read-only views over the frozen EC601 results."""

from pathlib import Path

import pandas as pd
import streamlit as st


RESULTS = Path(__file__).resolve().parents[2] / "results"
EXACT = RESULTS / "final_evaluation_exact" / "artifacts"
FREEZE = RESULTS / "final_scientific_freeze"
PERCEPTION = RESULTS / "observation_phase_1_2_exact"
OUTCOME_COLUMNS = {
    "policy": "Strategy",
    "expected_delay_s": "Delay (s)",
    "expected_requests": "Requests / episode",
    "unresolved_probability": "Unresolved (%)",
    "observations": "Observations / episode",
}
POLICY_NOTES = {
    "Always Wait": "Waits for natural clearance.",
    "Always Reroute": "Takes an eligible detour immediately, or waits for natural clearance.",
    "Always Request": "Issues one request at blockage onset.",
    "Fixed Recovery": "Reroutes immediately if eligible, or sets a 20 s assistance timer.",
    "Prior-only Recovery": "Optimizes timers using the duration prior without a label.",
    "CARE": "Selects timers from route facts and a duration-label lookup rule.",
    "Bayesian Recovery": "Updates the duration prior with the label, then optimizes timers.",
    "Category Oracle": "Receives the true synthetic duration category as privileged information.",
}


@st.cache_data(show_spinner=False)
def read_frozen_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path)


def show_table(rows: pd.DataFrame, columns: dict[str, str]) -> None:
    table = rows[list(columns)].rename(columns=columns)
    numeric = {}
    two_decimals = ("Delay (s)", "Median (µs)", "P95 (µs)", "Weighted score", "Reference score")
    for name in table.select_dtypes(include="number"):
        precision = 2 if name in two_decimals else 3
        if name.endswith("(%)"):
            table[name] = table[name] * 100
        if name in ("Rank", "Calls", "Request at (s)", "Reroute at (s)"):
            precision = 0
        numeric[name] = st.column_config.NumberColumn(format=f"%.{precision}f")
    st.dataframe(table, hide_index=True, width="stretch", column_config=numeric)


def show_frozen_figure(path: Path, caption: str) -> None:
    with st.expander("Frozen figure"):
        if path.is_file():
            st.image(str(path), caption=caption, width=960)
        else:
            st.info(f"Frozen figure unavailable · {path.relative_to(RESULTS)}")


def exact_group(group: str, accuracy: int) -> pd.DataFrame:
    rows = read_frozen_csv(EXACT / "metrics.csv")
    return rows[(rows["group"] == group) & (rows["accuracy_pct"] == accuracy)]


def reference_outcomes(accuracy: int, key: str) -> pd.DataFrame:
    cases = exact_group("frozen_reference", accuracy)
    average = "Six reference routes · equal-weight mean"
    routes = cases.set_index("case_id")["route"].to_dict()
    case = st.selectbox("Reference scope", (average, *routes), key=key,
                        format_func=lambda value: routes.get(value, value))
    if case == average:
        overall = read_frozen_csv(EXACT / "overall.csv")
        return overall[overall["accuracy_pct"] == accuracy]
    return cases[cases["case_id"] == case]


def render_comparison(accuracy: int) -> None:
    rows = reference_outcomes(accuracy, "research_comparison_case")
    by_policy = rows.set_index("policy")
    care, fixed = by_policy.loc["CARE"], by_policy.loc["Fixed Recovery"]
    for column, (field, name, scale, unit, precision) in zip(st.columns(3), (
        ("expected_delay_s", "CARE delay", 1, "s", 2),
        ("expected_requests", "CARE requests / episode", 1, "", 3),
        ("unresolved_probability", "CARE unresolved", 100, "%", 3),
    )):
        delta_unit = "pp" if unit == "%" else unit
        delta = (care[field] - fixed[field]) * scale
        column.metric(name, f"{care[field] * scale:.{precision}f} {unit}".strip(),
                      f"{delta:+.{precision}f} {delta_unit}".strip(),
                      delta_color="off" if abs(delta) < 1e-9 else "inverse")
    st.caption("Deltas compare CARE with Fixed Recovery in the selected scope.")
    columns = {**OUTCOME_COLUMNS, "normalized_delay": "Delay ÷ original time"}
    if "worst_route_unresolved_probability" in rows:
        columns["worst_route_unresolved_probability"] = "Worst-route unresolved (%)"
    show_table(rows, columns)
    st.caption("Delay is censored at the deadline. Read delay alongside unresolved probability. "
               "Category Oracle is a privileged reference.")
    show_frozen_figure(EXACT / "figure_1_overall_metrics.png",
                       "The six-route average at both saved accuracy settings.")
    with st.expander("Strategy definitions"):
        for name, description in POLICY_NOTES.items():
            st.markdown(f"**{name}** · {description}")


def render_environment(accuracy: int) -> None:
    group = st.radio("Environment data", ("Route conditions", "Detour scan"), horizontal=True,
                     key="research_environment_group")
    group_id = "environment" if group == "Route conditions" else "detour_scan"
    rows = exact_group(group_id, accuracy)
    routes = rows.set_index("case_id")["route"].to_dict()
    if group_id == "environment":
        st.caption("20 conditions cover route length, extra detour time and deadline, including matched recovery slack.")
        care = rows[rows["policy"] == "CARE"].set_index("case_id")
        fixed = rows[rows["policy"] == "Fixed Recovery"].set_index("case_id")
        columns = st.columns(4)
        for column, (field, label) in zip(columns, (
            ("expected_delay_s", "Lower delay"),
            ("expected_requests", "Fewer requests"),
            ("unresolved_probability", "Lower unresolved"),
        )):
            count = int((care[field] < fixed[field] - 1e-9).sum())
            column.metric(label, f"{count} / {len(care)}")
        columns[-1].metric("On 4D frontier", f"{int(care['pareto_4d'].eq(True).sum())} / {len(care)}")
        st.caption("Counts compare CARE with Fixed Recovery. The frontier compares all seven ordinary strategies.")
    else:
        st.caption("The 120 s original trip and 240 s deadline are fixed. Compare +10/+11 s for "
                   "CARE’s Short-like timer switch and +60/+61 s for the detour eligibility boundary.")
    case = st.selectbox("Condition", tuple(routes), format_func=routes.__getitem__,
                        key=f"research_{group_id}_case")
    selected = rows[rows["case_id"] == case]
    facts = selected.iloc[0]
    alternative = "Eligible detour" if facts["reroute_feasible"] else "Detour ineligible"
    st.caption(f"{alternative} · original {facts['original_s']:g} s · added detour {facts['extra_detour_s']:g} s "
               f"· deadline {facts['deadline_s']:g} s · recovery slack {facts['recovery_slack_s']:g} s")
    show_table(selected, {**OUTCOME_COLUMNS, "normalized_delay": "Delay ÷ original time"})
    with st.expander("Conditional recovery timers"):
        schedule = read_frozen_csv(EXACT / "schedules.csv")
        schedule = schedule[(schedule["group"] == group_id) & (schedule["case_id"] == case) &
                            (schedule["accuracy_pct"] == accuracy) &
                            (schedule["policy"].isin(("Fixed Recovery", "CARE", "Bayesian Recovery")))].copy()
        schedule["information"] = schedule["information"].fillna("Route facts only")
        show_table(schedule, {"policy": "Strategy", "information": "Information",
                              "help_at_s": "Request at (s)", "reroute_at_s": "Reroute at (s)"})
        st.caption("A blank timer is disabled. Clearance or assistance can preempt a scheduled action.")
    figure, caption = (
        ("figure_2_environment_sensitivity.png", "Frozen factorial grid at 70% accuracy. The selector above uses the active accuracy.")
        if group_id == "environment" else
        ("figure_3_detour_scan.png", "Frozen detour sweep and CARE timer switches.")
    )
    show_frozen_figure(EXACT / figure, caption)


def render_caregiver(accuracy: int) -> None:
    st.caption("The over-cap detour and 240 s deadline are fixed. The nine response conditions keep "
               "each strategy’s nominal timers and vary the modeled caregiver response.")
    success_col, time_col = st.columns(2)
    success = success_col.selectbox("Assistance success", (0.7, 0.9, 1.0), index=1,
                                    format_func=lambda value: f"{value:.0%}", key="research_caregiver_success")
    scale = time_col.selectbox("Response-time multiplier", (0.5, 1.0, 1.5), index=1,
                              format_func=lambda value: f"{value:g}×", key="research_caregiver_scale")
    rows = read_frozen_csv(FREEZE / "caregiver" / "metrics.csv")
    selected = rows[(rows["accuracy_pct"] == accuracy) & (rows["success_probability"] == success) &
                    (rows["response_scale"] == scale)]
    show_table(selected, OUTCOME_COLUMNS)
    st.caption("1× and 90% assistance success are nominal. Request counts describe modeled actions per episode. "
               "The Category Oracle keeps its nominal timers in this sweep.")
    show_frozen_figure(FREEZE / "caregiver" / "caregiver_sensitivity.png",
                       "CARE minus Fixed Recovery across the nine response conditions.")


def render_perception(accuracy: int) -> None:
    cases = {"B": "Over-cap detour", "D": "Low-cost detour", "F": "Tight reroute window"}
    case = st.selectbox("Perception scenario", tuple(cases), format_func=cases.__getitem__,
                        key="research_perception_case")
    perception_columns = {
        "policy": "Strategy", "expected_delay": "Delay (s)", "expected_requests": "Requests / episode",
        "unresolved_probability": "Unresolved (%)", "net_J_gain_vs_C20": "Net gain vs Fixed Recovery (J)",
    }
    names = {"C20_REFERENCE": "Fixed Recovery", "OBSERVATION_RULE": "CARE"}
    st.subheader("Error direction at the same accuracy")
    st.caption("All three label channels have 70% per-class accuracy and equal label frequencies. "
               "They differ in which incorrect label is more likely.")
    direction = read_frozen_csv(PERCEPTION / "phase1_aggregate.csv")
    direction = direction[(direction["context"] == case) & (direction["row_kind"] == "level")].copy()
    direction["policy"] = direction["policy"].map(names)
    direction["channel"] = direction["channel"].map({
        "no_observation": "No label", "Q_symmetric": "Symmetric", "Q_plus": "Directional (+)",
        "Q_minus": "Directional (−)",
    })
    show_table(direction, {"channel": "Channel", **perception_columns})

    st.subheader("Overlap between duration classes")
    overlap = read_frozen_csv(PERCEPTION / "phase2_overlap.csv")
    overlap = overlap[(overlap["context"] == case) & (overlap["row_kind"] == "level") &
                      (overlap["accuracy"] == accuracy / 100)].copy()
    if overlap.empty:
        st.info("The frozen overlap comparison covers the over-cap detour and tight reroute window.")
    else:
        overlap["policy"] = overlap["policy"].map(names)
        overlap["duration_condition"] = overlap["duration_condition"].map(
            {"original": "Original classes", "overlap": "Short/Medium overlap"})
        st.caption(f"The {accuracy}% comparison preserves the overall clearance-time distribution "
                   "while adding overlap between the Short and Medium classes.")
        show_table(overlap, {"duration_condition": "Duration model", **perception_columns})
    st.caption("Net gain uses the frozen reference score and charges one unit per observation attempt. "
               "Accuracy and duration classes are synthetic model inputs.")
    show_frozen_figure(FREEZE / "perception" / "perception_limits.png",
                       "Selected frozen error-direction and overlap comparisons.")


def render_pareto_and_weights(accuracy: int) -> None:
    rows = reference_outcomes(accuracy, "research_pareto_case").copy()
    st.subheader("Pareto frontier")
    dims = st.radio("Objectives", (3, 4), index=1, horizontal=True, key="research_pareto_dims",
                    format_func=lambda count: "Execution outcomes" if count == 3 else "Outcomes + observation use")
    st.caption("A strategy is dominated if another is no worse in every selected objective and better in at least one. "
               "The frontier uses the seven ordinary strategies. Exact ties stay on the frontier if undominated.")
    rows["frontier"] = rows[f"pareto_{dims}d"].map({True: "On frontier", False: "Dominated"})
    rows.loc[rows["privileged"], "frontier"] = "Privileged reference"
    rows["dominators"] = rows[f"dominated_by_{dims}d"].fillna("").str.replace(" | ", ", ", regex=False)
    columns = OUTCOME_COLUMNS if dims == 4 else {key: value for key, value in OUTCOME_COLUMNS.items()
                                                if key != "observations"}
    show_table(rows, {**columns, "frontier": "Frontier", "dominators": "Dominated by"})

    st.subheader("Fixed-strategy weight sensitivity")
    st.markdown(r"$J = E[\mathrm{delay}] + w_r E[\mathrm{requests}] + w_u P(\mathrm{unresolved})"
                r" + w_o E[\mathrm{observations}]$")
    st.caption("Adjust the preferences applied to the saved outcomes. Timers, outcomes and Pareto membership "
               "stay fixed. Defaults reproduce the saved reference score including observation cost.")
    request_col, unresolved_col, observation_col = st.columns(3)
    request = request_col.slider("Per request", 0, 120, 30, step=5, key="research_request_weight")
    unresolved = unresolved_col.slider("Per unit unresolved probability", 0, 1000, 240, step=10,
                                       key="research_unresolved_weight")
    observation = observation_col.slider("Per observation", 0, 30, 1, key="research_observation_weight")
    rows["score"] = (rows["expected_delay_s"] + request * rows["expected_requests"] +
                     unresolved * rows["unresolved_probability"] + observation * rows["observations"])
    ordinary = ~rows["privileged"]
    rows["rank"] = rows.loc[ordinary, "score"].round(10).rank(method="min")
    show_table(rows.sort_values("rank", kind="stable"),
               {"rank": "Rank", **OUTCOME_COLUMNS, "score": "Weighted score",
                "reference_j_with_observation": "Reference score"})
    st.caption("Lower score ranks higher. The privileged reference is shown without a rank.")


def render_timing() -> None:
    rows = read_frozen_csv(FREEZE / "timing" / "summary.csv")
    rows["case_id"] = rows["case_id"].map({"acceptable_reroute": "Eligible detour",
                                          "over_limit_reroute": "Over-cap detour"})
    show_table(rows, {"case_id": "Route", "policy": "Strategy", "median_us": "Median (µs)",
                      "p95_us": "P95 (µs)", "draws": "Calls"})
    st.caption("Saved benchmark on one host. Each row summarizes 31 warm single-decision calls with "
               "available route facts and a Short-like label under the 70% model. Bayesian Recovery includes "
               "uncached schedule optimization. Sensing, route search, messaging, ROS and motion are outside the timed call.")


def render_research_results() -> None:
    st.title("Research Results")
    st.caption("Frozen exact expectations for single-blockage recovery under declared synthetic models.")
    views = {
        "Strategy comparison": render_comparison, "Environment": render_environment,
        "Caregiver response": render_caregiver, "Perception": render_perception,
        "Pareto & weights": render_pareto_and_weights, "Decision timing": render_timing,
    }
    view = st.radio("Result view", tuple(views), horizontal=True, key="research_view")
    try:
        if view == "Decision timing":
            render_timing()
        else:
            accuracy = st.radio("Modeled label accuracy", (70, 90), horizontal=True, key="research_accuracy",
                                format_func=lambda value: f"{value}%")
            views[view](accuracy)
    except FileNotFoundError as error:
        st.error(f"Frozen result unavailable · {Path(error.filename).relative_to(RESULTS)}")
    with st.expander("Sources and interpretation"):
        st.markdown(
            "- **Eight-strategy comparison and environment** · `results/final_evaluation_exact/artifacts/`\n"
            "- **Caregiver and timing** · `results/final_scientific_freeze/`\n"
            "- **Perception** · `results/observation_phase_1_2_exact/`\n\n"
            "Exact expectations have no sampling error bars. Clearance durations, label channels, and "
            "caregiver responses are modeled. The results describe the declared scenarios and do not "
            "establish real-world sensing accuracy, staffing impacts, or physical wheelchair safety."
        )
