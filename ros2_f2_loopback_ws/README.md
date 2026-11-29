# EC601 ROS 2 software-in-the-loop workspaces

The F1 workspace exercises mock ROS interfaces and the original Fixed Recovery
policy through a bounded Python worker. The F2/F3 workspace contains the Nav2
Loopback motion fixture, the injected scan/protection pipeline, and the
headless recovery supervisor. The occupancy map and obstacle geometry are
synthetic. The packages use the installed ROS 2 Lyrical / Nav2 1.5.2 stack.

The release layout uses `EC601_WORKSPACE_ROOT` for repository and workspace
paths. Set it to the absolute checkout path. Build from fresh local directories
and keep the project virtual environment at the root as described in the
[main README](../README.md). Source ROS in a shell with its system Python.

```bash
export EC601_WORKSPACE_ROOT="$(pwd)"
export PYTHONDONTWRITEBYTECODE=1
source /opt/ros/lyrical/setup.bash
(
  cd "$EC601_WORKSPACE_ROOT/ros2_f1_ws"
  colcon build --executor sequential
)
cd "$EC601_WORKSPACE_ROOT/ros2_f2_loopback_ws"
colcon build --executor sequential
source install/setup.sh
```

Use an isolated ROS domain with no other clock or navigation publishers.
Choose a fresh results path for each run. These commands exercise the
headless harness and do not recreate the recorded graphical run.

```bash
ec601_run_id=$(date +%Y%m%dT%H%M%S)
timeout --signal=INT --kill-after=8s 90s /usr/bin/python3 -B -m ec601_loopback.runner \
  --case straight --output "$PWD/results/release-straight-$ec601_run_id"
timeout --signal=INT --kill-after=8s 120s /usr/bin/python3 -B -m ec601_recovery_f3.runner \
  --case reroute --output "$PWD/results/f3b1/release-reroute-$ec601_run_id"
```

Historical live acceptance tests that use archived ROS logs require the
original private evidence. Unit tests and the runtime harness are included.
All five packages build in the portable release layout. A ROS replay in this
layout remains unverified.
