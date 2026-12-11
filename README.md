# DiNeROS UR5e Mobile Sorting & Recharging Coordinator

Reactive Petri-net coordination and ROS 2 service callbacks for an autonomous mobile manipulator (UR5e arm on a mobile base) sorting objects while managing shared resource locks and battery recharging.

Built with **DiNeROS** (Distributed Petri Nets in ROS 2), **MoveIt 2**, `ros2_control`, and **RViz2**.

---

## Overview

A simulated mobile UR5e robot must pick two cubes from a desk, place them into a target box, and autonomously recharge at a docking station when its battery drops below **45%**.

Instead of hardcoding control flow in a monolithic script, the robot's workflows are modeled as **DiNeROS Petri nets** executed across ROS 2 nodes, while an external **`SortingCoordinator`** node observes runtime output signals and steers the nets safely without modifying the underlying net structure.

![DiNeROS + ROS 2 Reactive Coordination Architecture](docs/images/system_architecture.png)

### Nodes & Workflows

| Component | Role |
|---|---|
| `SelectorNode` ([nets/SelectorNode.pnml](nets/SelectorNode.pnml)) | Dispatches two cube sorting tasks onto the `CleanUp` topic |
| `ControllerNode` ([nets/ControllerNode.pnml](nets/ControllerNode.pnml)) | Orchestrates three workflows (`MainA`, `MainB`, `ChargeWF`) sharing two single-token locks (`HardwareAccess`, `SceneAccess`) and battery reports (`ReadReport`) |
| `RobotNode` ([nets/RobotNode.pnml](nets/RobotNode.pnml)) | Executes motion/manipulation transitions via Python callbacks (`drive`, `pick`, `place`) calling MoveIt 2 / simulator services |
| `ChargerNode` ([nets/ChargerNode.pnml](nets/ChargerNode.pnml)) | Handles docking and battery recharging |
| `SortingCoordinator` ([my_code/coordinator.py](my_code/coordinator.py)) | External ROS 2 `CoordinatorNode` reading `robot_busy` and `battery_low` and emitting `sorting_allowed` and `charge_allowed` |

---

## Deadlock Analysis & Reactive Coordination

Inside `ControllerNode`, the fetch workflow (`MainA`) and delivery workflow (`MainB`) acquire the two shared locks in **opposite orders**:

| Workflow | Step 1 | Step 2 | Releases Both |
|---|---|---|---|
| `MainA` (fetch) | Takes `HardwareAccess` (`MainA-T0`) | Takes `SceneAccess` (`MainA-T1`) | `MainA-T5` |
| `MainB` (deliver) | Takes `SceneAccess` (`MainB-T0`) | Takes `HardwareAccess` (`MainB-T1`) | `MainB-T3` |
| `ChargeWF` (charge) | Takes `HardwareAccess` (`ChargeWF-T0`) | Takes `SceneAccess` (`ChargeWF-T1`) | `ChargeWF-T4` |

If `sorting_allowed` stays `True` continuously, Cube 1 hands off from `MainA` to `MainB` while Cube 2 immediately enters `MainA-T0`. `MainA` grabs `HardwareAccess` and `MainB` grabs `SceneAccess`, producing a **circular-wait deadlock**.

![Uncoordinated Deadlock vs. Coordinated Serialization](docs/images/deadlock_vs_coordination.png)

### Coordination Policy ([`my_code/coordinator.py`](my_code/coordinator.py))

The `ControllerNode` exposes `robot_busy` whenever either lock is held or `MainB` has a queued token:

```python
(Controller-HardwareAccess == 0) OR (Controller-SceneAccess == 0) OR (MainB-PStart + MainB-P0 > 0)
```

Using both `robot_busy` and `battery_low`, `SortingCoordinator.on_reactive_update` enforces mutual exclusion across cycles and prioritizes recharging between cycles when needed:

```python
signals = {
    'sorting_allowed': not robot_busy and not battery_low,
    'charge_allowed': not robot_busy and bool(battery_low),
}
```

- While a cube is being fetched or delivered (`robot_busy == True`), both `sorting_allowed` and `charge_allowed` remain `False`.
- Even if `battery_low` becomes `True` mid-cycle, charging waits until `MainB` finishes placing the current cube and releases both locks.

### Robot Callbacks ([`my_code/callbacks.py`](my_code/callbacks.py))

When `RobotNode` fires `Drive-Drive`, `Pick-Pick`, or `Drop-Drop`, the DiNeROS engine invokes the corresponding Python callback with the transition's tokens:

- `drive(tokens)` extracts `token_data(tokens)['target']` (`desk`, `box`, `charge_station`, etc.) and calls `/drive_to`.
- `pick(tokens)` extracts `token_data(tokens)['object_id']` and calls `/pick_object`.
- `place(tokens)` calls `/place_object`.

---

## Verified Execution Trace

Below is an execution trace recorded from a full run (`./run.sh mine`) showing:
1. **0–46 s:** Cube 1 fetch (`MainA`) and delivery (`MainB`). At ~39 s `battery_low` turns `True` (42%), while `charge_allowed` stays `False` until `MainB-T3` completes.
2. **46–64 s:** `robot_busy` drops to `False` $\to$ `charge_allowed` triggers `ChargeWF` $\to$ robot docks and recharges above 90%.
3. **64–125 s:** `sorting_allowed` triggers `MainA` + `MainB` to fetch and deliver Cube 2.

![Coordinated UR5e Cube Sorting and Recharging Trace](docs/images/execution_trace.png)

---

## Repository Structure

```text
.
├── compose.yaml                 # Docker Compose setup (linux/amd64 ROS 2 + simulator)
├── run.sh                       # Launcher & trace visualizer (reference | mine)
├── my_code/
│   ├── callbacks.py             # RobotNode transition callbacks (drive, pick, place)
│   └── coordinator.py           # External ROS 2 SortingCoordinator
├── nets/
│   ├── SelectorNode.pnml        # Cube order publisher net
│   ├── ControllerNode.pnml      # Workflow & resource lock net
│   ├── RobotNode.pnml           # Robot action net
│   └── ChargerNode.pnml         # Charging net
└── docs/
    └── images/
        ├── system_architecture.png
        ├── deadlock_vs_coordination.png
        └── execution_trace.png
```

---

## Running Locally

### Prerequisites
- **Docker** (Docker Desktop on macOS/Windows)
- The course container image `dineros-student-2` loaded locally (or `dineros-student-2.tar.gz` placed in the repo root; ignored by Git due to its 758 MB size)

### Start the Coordinated Robot
```bash
./run.sh mine
```

Open in your browser once ready (~20–30 s):
- **RViz (noVNC):** `http://localhost:6080/vnc.html` (click **Connect**)
- **Control Panel:** `http://localhost:8080`
- **Live Petri Net Editor:** `http://localhost:5000/?broker=ws://localhost:9001&model=/models/ControllerNode.pnml`

Press `Ctrl+C` to stop the launch and generate `run.pdf` from the recorded trace CSV, and run `docker compose down` when finished.

### macOS Port Conflict Workaround
On macOS, Control Center (AirPlay Receiver) occupies port `5000` by default. If `5000` or `9001` is already in use on your host, remap ports via environment variables:

```bash
DINEROS_EDITOR_PORT=5001 DINEROS_MQTT_WS_PORT=9010 ./run.sh mine
```

Then open the live Petri net editor at `http://localhost:5001/?broker=ws://localhost:9010&model=/models/ControllerNode.pnml`.
