"""Command-line report for the checked-in V0.3 evaluation scenarios."""

from __future__ import annotations

import argparse
from pathlib import Path

from .evaluation import evaluate_scenario, format_evaluation, load_scenarios
from .map_graph import MapFormatError, load_indoor_map
from .provenance import DEFAULT_STALE_AFTER_DAYS


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run V0.3 routing scenarios")
    parser.add_argument(
        "--map", type=Path, default=Path("data/assisted_care_map.json")
    )
    parser.add_argument(
        "--scenarios", type=Path, default=Path("data/evaluation_scenarios.json")
    )
    parser.add_argument(
        "--stale-after-days",
        type=int,
        default=DEFAULT_STALE_AFTER_DAYS,
        help="Report known attributes older than this many days as stale",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        graph = load_indoor_map(args.map)
        scenarios = load_scenarios(args.scenarios)
        reports = [
            format_evaluation(evaluation)
            for scenario in scenarios
            for evaluation in evaluate_scenario(
                graph, scenario, stale_after_days=args.stale_after_days
            )
        ]
    except (OSError, KeyError, TypeError, ValueError, MapFormatError) as exc:
        print(f"Error: {exc}")
        return 1

    print("\n\n".join(reports))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
