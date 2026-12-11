# DiNeROS UR5e Mobile Sorting & Recharging Coordinator

![ROS 2](https://img.shields.io/badge/ROS_2-Lyrical-22314E?logo=ros&logoColor=white)
![MoveIt 2](https://img.shields.io/badge/MoveIt_2-Motion_Planning-1E40AF)
![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Containerized-2496ED?logo=docker&logoColor=white)
![DiNeROS](https://img.shields.io/badge/Petri_Nets-DiNeROS-059669)

**Deadlock-free reactive Petri-net coordination and ROS 2 service callbacks for an autonomous UR5e mobile manipulator sorting objects and self-recharging in MoveIt 2 & RViz2.**

![UR5e Autonomous Sorting and Recharging Demo](docs/images/demo.gif)

> Full end-to-end autonomous mission (~7x speed): fetches `cube_red`, delivers to the drop box, detects `battery_low < 45%` mid-cycle without interrupting delivery, docks at the yellow charging station, and completes `cube_blue` with zero deadlocks.

---

## Live Simulation Snapshots

| 1. Fetching Cube 1 (`MainA`) | 2. Autonomous Recharge (`ChargeWF`) | 3. Mission Complete (`MainB`) |
| :---: | :---: | :---: |
| ![Fetching Cube 1](docs/images/rviz_cube1_pick.png) | ![Docking & Charging](docs/images/rviz_charging.png) | ![All Cubes Delivered](docs/images/rviz_cube2_done.png) |
| `pick(cube_red): running` (`57%`) with `out:robot_busy=true` | Docked at station (`36% LOW`), `out:battery_low=true`, Cube 2 safely held | `place: OK` (`72%`), desk cleared, both cubes sorted |

### Full RViz2 + MoveIt 2 Workspace View

![Full RViz2 MoveIt2 Workspace](docs/images/rviz_full_workspace.png)

---

## Why This Project Matters

Autonomous multi-task robots frequently combine concurrent workflows (pick, place, navigate, recharge) over shared physical and scene resources. Without external coordination, **opposite lock-acquisition orders** cause silent deadlocks in real-time robotic pipelines.

This repository demonstrates how to:
- Model concurrent robot workflows cleanly as **Distributed Petri Nets in ROS 2 (DiNeROS)**.
- Diagnose and eliminate a **circular-wait resource deadlock** between fetch and delivery workflows without altering the underlying Petri net structure.
- Implement a lightweight external **`CoordinatorNode`** that fuses `robot_busy` and `battery_low` signals to serialize cycles and defer recharging safely until active manipulation finishes.

---

## System Architecture

![DiNeROS + ROS 2 Reactive Coordination Architecture](docs/images/system_architecture.png)

| Component | File | Responsibility |
|---|---|---|
| **Selector Node** | [`nets/SelectorNode.pnml`](nets/SelectorNode.pnml) | Publishes cube sorting tasks onto the `CleanUp` topic |
| **Controller Net** | [`nets/ControllerNode.pnml`](nets/ControllerNode.pnml) | Coordinates `MainA` (fetch), `MainB` (deliver), `ChargeWF` (recharge), `ReadReport` (battery), and two single-token locks (`HardwareAccess`, `SceneAccess`) |
| **Robot Callbacks** | [`my_code/callbacks.py`](my_code/callbacks.py) | Executes `drive`, `pick`, and `place` transitions via MoveIt 2 / simulator ROS 2 services (`/drive_to`, `/pick_object`, `/place_object`) |
| **Charger Net** | [`nets/ChargerNode.pnml`](nets/ChargerNode.pnml) | Manages docking and battery replenishment |
| **Reactive Coordinator** | [`my_code/coordinator.py`](my_code/coordinator.py) | Subscribes to `robot_busy` & `battery_low` and publishes `sorting_allowed` & `charge_allowed` |

---

## Petri Net Models & All Components

### All 4 DiNeROS Nodes (`SelectorNode`, `ControllerNode`, `RobotNode`, `ChargerNode`)

![Complete DiNeROS Petri Net Architecture — All 4 Nodes and Components](docs/images/petri_nets_all_nodes.png)

### `ControllerNode` Petri Net (Exact PNML Topology, Shared Locks, Signals & Ports)

![ControllerNode Petri Net](docs/images/petri_net_controller.png)

---

## Deadlock Analysis & Reactive Policy

Inside `ControllerNode`, `MainA` and `MainB` acquire the two single-token locks in **reverse order**:

| Workflow | Acquires First | Acquires Second | Releases Both |
|---|---|---|---|
| `MainA` (fetch) | `HardwareAccess` (`MainA-T0`) | `SceneAccess` (`MainA-T1`) | `MainA-T5` |
| `MainB` (deliver) | `SceneAccess` (`MainB-T0`) | `HardwareAccess` (`MainB-T1`) | `MainB-T3` |
| `ChargeWF` (charge) | `HardwareAccess` (`ChargeWF-T0`) | `SceneAccess` (`ChargeWF-T1`) | `ChargeWF-T4` |

When `sorting_allowed` stays `True` continuously, Cube 1 hands off to `MainB` while Cube 2 immediately fires `MainA-T0`: `MainA` holds `HardwareAccess` waiting for `SceneAccess`, while `MainB` holds `SceneAccess` waiting for `HardwareAccess` — freezing the robot permanently.

![Uncoordinated Deadlock vs. Coordinated Serialization](docs/images/deadlock_vs_coordination.png)

### Coordinator Logic ([`my_code/coordinator.py`](my_code/coordinator.py))

`ControllerNode` computes `robot_busy` as:

```text
(Controller-HardwareAccess == 0) OR (Controller-SceneAccess == 0) OR (MainB-PStart + MainB-P0 > 0)
```

`SortingCoordinator.on_reactive_update` enforces cycle-level mutual exclusion and battery-aware scheduling:

```python
signals = {
    'sorting_allowed': not robot_busy and not battery_low,
    'charge_allowed': not robot_busy and bool(battery_low),
}
```

- **No mid-cycle preemption:** Even when `battery_low` drops below 45% during delivery, `charge_allowed` stays `False` until `MainB` finishes and releases both locks.
- **Zero lock contention:** `MainA` and `ChargeWF` are mutually exclusive and only enabled when `robot_busy` is `False`.

---

## Verified Execution Trace

Recorded directly from a live `code:=mine` simulation run (`dineros-runviz`):

![Coordinated UR5e Cube Sorting and Recharging Trace](docs/images/execution_trace.png)

1. **0–46 s (Cube 1):** `MainA` drives to the desk and picks `cube_red`; `MainB` delivers it to the box. At ~39 s, `battery_low` becomes `True` (`42%`), while `charge_allowed` waits for `robot_busy` to clear.
2. **46–64 s (Recharge):** As `MainB-T3` completes, `robot_busy` drops to `False`, `charge_allowed` fires `ChargeWF-T0`, and the UR5e base docks and recharges above 90%.
3. **64–125 s (Cube 2):** With `battery_low == False`, `sorting_allowed` triggers `MainA` and `MainB` to fetch and deliver `cube_blue`.

---

## Repository Layout

```text
.
├── compose.yaml                 # Docker Compose environment (ROS 2 + MoveIt 2 + RViz2 + noVNC)
├── run.sh                       # Launch script & trace PDF generator (reference | mine)
├── my_code/
│   ├── callbacks.py             # RobotNode transition callbacks (drive, pick, place)
│   └── coordinator.py           # Reactive ROS 2 SortingCoordinator node
├── nets/
│   ├── SelectorNode.pnml        # Cube order publisher Petri net
│   ├── ControllerNode.pnml      # Multi-workflow resource-lock Petri net
│   ├── RobotNode.pnml           # Manipulation & navigation service Petri net
│   └── ChargerNode.pnml         # Docking & recharging Petri net
└── docs/
    └── images/
        ├── demo.gif
        ├── rviz_cube1_pick.png
        ├── rviz_charging.png
        ├── rviz_cube2_done.png
        ├── rviz_full_workspace.png
        ├── system_architecture.png
        ├── petri_nets_all_nodes.png
        ├── petri_net_controller.png
        ├── deadlock_vs_coordination.png
        └── execution_trace.png
```

---

## Quick Start

### Prerequisites
- **Docker** (Docker Desktop on macOS / Windows, or Docker Engine on Linux)
- The `dineros-student-2` container image loaded locally (`docker load -i dineros-student-2.tar.gz`; excluded from Git due to its 758 MB size)

### Run the Coordinated Robot
```bash
./run.sh mine
```

Once initialized (~20–30 s):
- **RViz 3D View (noVNC):** `http://localhost:6080/vnc.html` (click **Connect**)
- **Control Panel:** `http://localhost:8080`
- **Live Petri Net Marking:** `http://localhost:5000/?broker=ws://localhost:9001&model=/models/ControllerNode.pnml`

Press `Ctrl+C` to stop the simulation and render `run.pdf` from the recorded trace CSV, then clean up with `docker compose down`.

### macOS Apple Silicon Port Remapping
macOS Control Center (AirPlay Receiver) binds port `5000` by default. If `5000` or `9001` is occupied, remap ports via environment variables:

```bash
DINEROS_EDITOR_PORT=5001 DINEROS_MQTT_WS_PORT=9010 ./run.sh mine
```

Open the live Petri net viewer at `http://localhost:5001/?broker=ws://localhost:9010&model=/models/ControllerNode.pnml`.
