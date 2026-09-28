# Indoor Wheelchair Navigation V0.2

This EC601 prototype turns a manually defined indoor map into a weighted
NetworkX graph and compares three routing decisions:

1. **Shortest route** minimizes physical distance and may be inaccessible.
2. **Wheelchair-accessible route** minimizes distance after rejecting edges
   that violate hard accessibility constraints.
3. **Wheelchair-optimal route** considers only accessible edges, then minimizes
   distance plus wheelchair-specific inconvenience penalties.

The generated Matplotlib figure makes the tradeoff visible. This is an early
prototype using a synthetic map and simplified, tunable assumptions. It is not
a real-world navigation safety system and does not claim accessibility-code
compliance.

## V0.2 — Wheelchair-Aware Route Planning

V0.1 distinguished only accessible from inaccessible edges. V0.2 also models
why one traversable route may be more practical than another.

Current edge attributes are:

- `distance`: physical distance in meters
- `wheelchair_accessible`: explicit hard availability flag
- `stairs`: hard exclusion when true
- `door_width`: hard exclusion below the configured prototype minimum
- `slope`: soft penalty above the comfortable prototype value
- `surface`: soft penalty for carpet, rough, or unknown surfaces
- `automatic_door`: soft penalty for a manual door

Optional V0.2 fields default to a flat, smooth edge with no stairs, no doorway,
and no manual-door penalty. This preserves maps created for V0.1.

### Cost model

The default configuration is centralized in
`src/wheelchair_navigation/routing.py`. Its interpretable formula is:

```text
wheelchair cost =
    distance × 1.0
    + max(0, slope - 0.02) × distance × 100
    + 4 for a traversable door narrower than 0.95 m
    + surface factor (smooth 0, low-pile carpet 2, rough 6, unknown 3)
    + 3 for a manual door
```

Edges are removed before cost optimization when they are explicitly
inaccessible, contain stairs, or have a door narrower than `0.80 m`.

All numeric thresholds and weights are **prototype assumptions**, not cited
official standards. `WheelchairRoutingConfig`, `WEIGHTS`, and
`SURFACE_FACTORS` make them easy to tune after user testing.

### Demonstrated tradeoff

The synthetic `data/indoor_map.json` produces three different choices:

```text
Shortest route (6 m):
entrance -> lobby -> stairs -> classroom

Wheelchair-accessible route (7 m, wheelchair cost 25):
entrance -> lobby -> narrow_door -> classroom

Wheelchair-optimal route (11 m, wheelchair cost 11):
entrance -> lobby -> south_hall -> elevator -> east_hall -> classroom
```

The 7 m shortcut passes the hard constraints, but its slope, rough surface,
narrow door, and manual door add soft penalties. The 11 m elevator route is
longer but receives no inconvenience penalties, so the wheelchair-aware
planner selects it.

## Setup in WSL Ubuntu

From `/home/junyu/ec601/wheelchair-navigation`:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
```

Activate `.venv` in every new terminal before using Python:

```bash
source .venv/bin/activate
```

## Run the demo

```bash
source .venv/bin/activate
python demo.py
```

The same demo is available through the installed command:

```bash
wheelchair-nav
```

Both commands print route metrics and save `output/routes.png`. The plot shows
accessible map edges, red dashed barriers, the distance-only shortest route,
the accessible shortest route, and the wheelchair-optimal route. Add `--show`
to `wheelchair-nav` in a WSL environment with GUI support for an interactive
window.

Choose other endpoints or paths with:

```bash
wheelchair-nav --map data/indoor_map.json \
  --start entrance --destination restroom --output output/restroom.png
```

## Manual map format

Each node in `data/indoor_map.json` has a unique `id`, display `label`, and
plotting coordinates `x` and `y`. A node may set `wheelchair_accessible` to
`false`; it defaults to `true`.

Each edge requires `source`, `target`, positive `distance`, and a Boolean
`wheelchair_accessible`. The remaining V0.2 attributes are optional:

```json
{
  "source": "narrow_door",
  "target": "classroom",
  "distance": 2.5,
  "wheelchair_accessible": true,
  "stairs": false,
  "slope": 0.04,
  "door_width": 0.86,
  "surface": "rough",
  "automatic_door": false
}
```

## Run tests

```bash
source .venv/bin/activate
pytest -v
```

The tests cover stair, explicit accessibility, and door-width exclusions;
optional defaults; cost calculations; different shortest and wheelchair-aware
routes; unavailable accessible routes; visualization; CLI output; and the V0.1
`Route.nodes`/`Route.distance` interface.

## Project layout

```text
demo.py                              Default V0.2 demonstration
data/indoor_map.json                 Manually defined synthetic floor map
src/wheelchair_navigation/          Graph, routing, visualization, and CLI code
tests/                              Automated pytest coverage
output/                             Generated visualizations (ignored by Git)
pyproject.toml                      Package and tool configuration
```

## Current scope and limitations

The map is manually authored and static. Costs are heuristic prototype values
that have not yet been validated through wheelchair-user testing. The planner
does not account for individual chair dimensions, user preferences, temporary
closures, congestion, or changing conditions.

V0.2 intentionally does not include SLAM, real-time localization, BLE, Wi-Fi
positioning, computer vision, mobile apps, ROS, dynamic obstacle detection,
multi-floor navigation, or a cloud backend.
