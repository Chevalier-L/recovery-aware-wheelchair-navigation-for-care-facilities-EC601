# Indoor Wheelchair Navigation V0.3

This EC601 prototype turns a manually authored, single-floor indoor map into a
NetworkX graph and compares three routing decisions:

1. shortest physical-distance route, which may be inaccessible;
2. shortest route after hard accessibility constraints are applied;
3. lowest generalized-cost wheelchair route for a selected mobility profile.

Matplotlib visualizes the alternatives. All maps, profiles, thresholds, and
weights in this repository are synthetic prototype assumptions. They are not
measurements of a real facility, population models, accessibility standards,
or safety guidance.

## V0.3 — explicit uncertainty and profile-sensitive routing

V0.3 preserves the V0.2 graph/routing/visualization structure and adds:

- explicit `known`, `unknown`, and `not_applicable` accessibility data states;
- a named unknown-data policy instead of silent neutral defaults;
- balanced, slope-sensitive, and door-sensitive prototype profiles;
- per-profile maximum-slope and minimum-door-width hard constraints;
- distance-scaled surface costs;
- component-level route cost explanations and uncertainty metrics;
- a larger assisted-care/nursing-home-style synthetic map;
- exactly three checked-in evaluation scenarios and repeatable reports.

The implementation flow remains intentionally small:

```text
manual JSON map -> NetworkX graph -> hard filtering -> path search
                -> route evaluation -> CLI report / Matplotlib plot
```

The original `data/indoor_map.json` remains the toy regression map. The V0.3
evaluation uses `data/assisted_care_map.json`, a hand-authored single-floor map
with an entrance, lobby, resident rooms, nurse station, dining room, activity
room, accessible bathroom, elevator lobby, stairs, doors, corridors, surfaces,
and a ramp.

## Mobility profiles

`src/wheelchair_navigation/routing.py` defines three synthetic profiles. The
values are deliberately moderate and interpretable, but are not validated user
models or real population categories.

| Profile | Max slope | Min door | Comfortable slope | Comfortable door | Slope weight | Narrow-door weight | Manual-door weight |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `balanced` | 0.060 | 0.80 m | 0.020 | 0.95 m | 100 | 4 | 3 |
| `slope_sensitive` | 0.040 | 0.80 m | 0.015 | 0.95 m | 120 | 4 | 3 |
| `door_sensitive` | 0.060 | 0.88 m | 0.020 | 0.98 m | 80 | 6 | 3 |

A known slope above `max_slope`, a known door below `min_door_width`, stairs,
an explicitly inaccessible edge, or an `untraversable` surface is a hard
constraint. Comfortable thresholds affect cost but not feasibility.

## Missing-data semantics

Map accessibility values have three conceptual states:

- **known**: a measured or authored Boolean, number, or surface category;
- **unknown**: JSON `"unknown"`, JSON `null`, or a missing always-relevant
  field such as `slope`, `surface`, or `stairs`;
- **not applicable**: JSON `"not_applicable"`, primarily for door fields on
  segments with no doorway. Omitted door fields on non-doorway edges also map
  to this state; omitted door fields on `kind: "doorway"` map to `unknown`.

Unknown is not evidence that an edge is accessible, and it is not evidence
that an edge is inaccessible. The current prototype policy is explicitly named
`allow_with_penalty`: it provisionally permits an edge with unknown data while
adding uncertainty cost and reporting the exposure separately. `reject` is
available when an application needs unknown data to be a hard constraint.
Unknown slope is never treated as zero, unknown surface is never treated as
smooth, and unknown door width is never treated as unlimited.

Each route reports unknown attribute count, unknown edge count, and distance
traveled on edges with at least one unknown accessibility attribute. See
[`docs/data_dictionary.md`](docs/data_dictionary.md) for the full map schema.

## Generalized cost

The score is dimensionless and only ranks feasible routes within this
prototype:

```text
generalized score =
    distance cost
    + slope penalty
    + surface penalty
    + door penalty
    + other penalty

distance cost = distance_weight × segment_distance
slope penalty = slope_weight × segment_distance
                × max(0, slope - comfortable_slope)
surface penalty = surface_weight × segment_distance × surface_factor
```

Default surface factors per meter are `0` for `smooth`/`easy`, `0.15` for
`low_pile_carpet`/`moderate`, `0.60` for `rough`/`difficult`, and `0.30` for
unknown surface. `untraversable` is a hard constraint. Traversable narrow and
manual doors add fixed door penalties. Under `allow_with_penalty`, unknown
slope adds a distance-scaled uncertainty penalty; unknown door/stairs values
add fixed uncertainty penalties. The report exposes every component so the
score is not confused with physical distance.

## Reproducible evaluation scenarios

`data/evaluation_scenarios.json` stores exactly three scenarios:

1. `infeasible_shortest_path`: the 10 m shortest route uses stairs; the
   accessible route is 16 m and exposes two unknown attributes.
2. `comfort_cost_tradeoff`: the 11 m accessible shortest route scores 21 due
   to surfaces and a doorway; the 17 m smooth route scores 17.
3. `profile_sensitivity`: profile-specific hard constraints cause
   slope-sensitive routing to take a 10 m narrow-door connector and
   door-sensitive routing to take an 11 m ramp connector.

Scenario 3 primarily demonstrates **profile-specific hard feasibility**, while
also exposing the soft costs on whichever route remains feasible:

- The narrow route has slopes of `0`, a `0.96 m` resident-room doorway, and a
  `0.84 m` connector doorway. `slope_sensitive` permits both widths because its
  minimum is `0.80 m`; the `0.84 m` door is below its `0.95 m` comfortable
  width, so it adds the profile's soft narrow-door penalty of `4`.
- The ramp route contains a `3 m` segment at slope `0.045` and a `0.96 m`
  resident-room doorway. `slope_sensitive` rejects the ramp because `0.045`
  exceeds its `0.040` maximum slope.
- `door_sensitive` rejects the narrow route because `0.84 m` is below its
  `0.88 m` minimum. It permits the ramp because `0.045` is below its `0.060`
  maximum. On the selected route, `0.96 m` is feasible but below that profile's
  `0.98 m` comfortable width, which explains `narrow doors=1` and the soft
  door penalty of `6`. The ramp adds another `6` from its slope weight of `80`.

Thus, the route difference is caused by hard feasibility; the reported slope
and door costs demonstrate soft preference scoring within the feasible route.

Run all scenarios with:

```bash
source .venv/bin/activate
python -m wheelchair_navigation.evaluation_cli
```

Example excerpts:

```text
infeasible_shortest_path [balanced] — Shortest route is infeasible
  shortest: entrance -> lobby -> stairs_landing -> dining_room | 10 m | violating edges=2 | violation reasons=2
  optimal: entrance -> lobby -> main_junction -> dining_entry -> dining_room | 16 m | score=18.5
  metrics: violating edges=0; violation reasons=0; unknown attributes=2; unknown edges=2; unknown distance=7 m; detour ratio=1.600

comfort_cost_tradeoff [balanced]
  accessible shortest: resident_room_a -> west_junction -> lounge_shortcut -> activity_room | 11 m | score=21
  optimal: resident_room_a -> west_junction -> main_junction -> nurse_station -> activity_room | 17 m | score=17

profile_sensitivity [slope_sensitive]
  optimal: resident_room_b -> east_junction -> narrow_connector -> nurse_station | 10 m | score=14
profile_sensitivity [door_sensitive]
  optimal: resident_room_b -> garden_junction -> ramp_connector -> nurse_station | 11 m | score=23
```

The full output separately reports violating-edge count and violation-reason
count. It also includes distance, difficult-surface distance, maximum known
slope, narrow-door count, the five cost components, total generalized score,
and unknown exposure.

## Setup in WSL Ubuntu

From `/home/junyu/ec601/wheelchair-navigation`:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
```

Activate `.venv` in every new terminal before using Python.

## Run and visualize a route

The original regression demo remains the default:

```bash
source .venv/bin/activate
python demo.py
```

Run the V0.3 synthetic map with a selected profile:

```bash
source .venv/bin/activate
wheelchair-nav \
  --map data/assisted_care_map.json \
  --start resident_room_b \
  --destination nurse_station \
  --profile door_sensitive \
  --output output/profile-route.png
```

The CLI prints route metrics and cost components and saves a plot. Add `--show`
in a WSL environment with GUI support for an interactive window.

## Run tests

```bash
source .venv/bin/activate
pytest -v
```

Tests cover normal versus accessible routing, hard exclusions, accessible
shortest versus generalized-cost optimization, profile sensitivity, maximum
slope, door width, missing-data policy, unknown exposure, distance-scaled
surfaces, cost explanations, the three stored scenarios, visualization, CLI
output, and V0.1/V0.2 interface compatibility.

## Project layout

```text
data/indoor_map.json                 Original toy regression map
data/assisted_care_map.json          Synthetic V0.3 single-floor map
data/evaluation_scenarios.json       Exactly three reproducible scenarios
docs/data_dictionary.md              Manual map fields and data states
src/wheelchair_navigation/           Graph, routing, evaluation, plot, and CLI
tests/                               Pytest regression and V0.3 coverage
output/                              Generated plots (ignored by Git)
```

## Current scope and limitations

The map is manual and static, and all routing values remain unvalidated
heuristics. V0.3 does not include SLAM, BLE/Wi-Fi positioning, mobile apps,
real-time localization, dynamic obstacles, computer vision, ROS, cloud
services, or multi-floor navigation.
