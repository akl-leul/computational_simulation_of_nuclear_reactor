# RADTHERM v2.0 — Power Plant add-on: architecture

> Educational software. A generic, simplified plant; not a replica of any real plant.

Decisions are recorded in the ADRs:

- ADR-0001: src layout and layering;
- ADR-0002: the tabulated scenario that drives the hot rod;
- ADR-0003: the Power Plant tab;
- ADR-0004: Panda3D embedding and its fallback.

The equations are in [plant_model.md](plant_model.md).

## 1. Packages

```
src/radtherm/
├── plant/             pure Python + NumPy/SciPy. Physics, integrator, runtime, scenarios, logbook.
│                      No Qt, Panda3D, PyVista or matplotlib.
├── plant3d/           Panda3D only. World, assets, navigation, interaction, tour.
│                      No Qt. Reads PlantState only; never computes physics.
├── services/
│   ├── plant_service.py   facade for the GUI and CLI: session, 3D view, tour export
│   └── plant_controls.py  re-exports commands, alarms and state types for the console
└── interface/plant/   Qt. Power Plant tab, control room (console, mimic, annunciator,
                       trends, scenarios), info card, minimap, hand-off to the rod view.
```

| Package | Contents |
|---|---|
| `plant/` | `kinetics`, `reactivity`, `decay_heat`, `core_thermal`, `rcs`, `pressurizer`, `secondary`, `control`, `protection`, `annunciator`, `hot_channel`, `model`, `runtime`, `scenarios`, `logbook`, `state`, `commands`, `config`, `water` |
| `plant3d/` | `engine`, `world`, `layout`, `assets`, `assetlib`, `meshgen`, `textures`, `sky`, `mapping`, `navigation`, `panda_input`, `interaction`, `callouts`, `info`, `tour` |

### Import rules

These rules are enforced by `tests/unit/test_architecture.py`:

- `plant/` imports none of PySide6, panda3d, pyvista, vtk, matplotlib, `plant3d`, `interface`,
  `visualization` or `services`. Its only link to the v1 core is `plant/hot_channel.py`, which
  uses the public API of `config`, `domain` and `solver`.
- From `plant/`, `plant3d/` imports only `plant.state`, `plant.commands` and `plant.config`. It
  never imports Qt or `interface`.
- `interface/` reaches the plant only through `services` (ADR-0001).

## 2. Runtime and data flow

```mermaid
flowchart LR
  ui["Qt: operator console, scenarios"] -- "Command objects" --> q[("command queue")]
  q --> rt["PlantRuntime (worker thread)"]
  rt -- "PlantState (frozen), every 20 ms step" --> bus[("StateBus: latest + trend ring")]
  bus --> view["PlantView3D → PlantWorld (Panda3D)"]
  bus --> cr["Control room: mimic, annunciator, trends, event log"]
  rt -- "1 s chunks of plant time" --> hc["hot_channel → v1 TransientSolver (own worker)"]
  hc -- "rod result" --> rt
```

- **Physics step.** Fixed at Δt = 20 ms of plant time. Plant time follows wall time × the time
  scale. If the worker falls behind, plant time slips; it never jumps.
- **State.** `PlantState` is frozen. Every view (3D world, info cards, mimic, trends) reads the
  same snapshot, so the views always agree.
- **Commands.** Commands are frozen dataclasses. Irreversible ones (reactor trip, stopping an
  RCP, loading a state) ask for confirmation in the console.
- **Hot rod.** The hot rod runs on its own worker, and its result lags by at least one step. The
  physics thread never waits for it.
- **Headless use.** `PlantRuntime.run_for` advances synchronously. The CLI
  (`radtherm plant run`), scenarios and tests use it.

## 3. 3D view

`plant3d/engine.py` owns the single `ShowBase`. It has three render targets (ADR-0004):

| Target | Used when |
|---|---|
| **mirror** | The default. Off-screen rendering; every frame is copied to RAM (`RTMCopyRam`) and shown in a `QLabel`. The buffer follows the label's size times the quality's render scale. Full screen shows the same frames in a second label in its own top-level window. |
| **embedded** | Opt-in (`RADTHERM_PLANT_EMBED=1`): a native child window of the Qt widget. Some drivers show it black. |
| **window** | Panda3D's own window: Plant → Open in separate window. |

Each frame does four things:

1. `mapping.visual_state(PlantState)` makes a `VisualState`.
2. `PlantWorld.apply` updates the scene from it: colours, particles, rotation, rods, glow,
   levels, and the control-room wall display.
3. `Navigator` turns input into a camera `Pose`.
4. `Interaction` handles picking, hover, x-ray, cutaways and callouts.

A `QTimer` drives frames only while the tab is visible.

**Draw thread.** Panda3D runs with `threading-model /Draw`, so its OpenGL context lives on its
own draw thread. On the GUI thread, the VTK views of the v1 tabs and Qt also use OpenGL. Panda's
per-frame window-message pump could run their paints inside Panda's frame and leave a foreign
context current. That produced `GL error 0x502` until Panda deactivated its renderer, and the
view froze. Tests run under the same model.

**Quality.** `plant3d/quality.py` is pure and holds the Low, Medium and High presets: MSAA,
shadows, LOD distance scale and frame interval. Its GPU probe maps the driver's renderer string to
a preset. `PlantView3D.open` falls back to fixed-function shading if simplepbr cannot start. The
tab keeps the choice and the probe result in the settings, and a quality change reopens only the
view, never the plant session.

**Assets as code.** `assetlib` generators write `.glb` files with three LODs into a cache. The
manifest is `configs/plant/assets/manifest.toml`. Generated files are never committed;
`ensure_assets` rebuilds them when their stamp is stale.

**Zones and navigation.** There are six zones: site, containment, vessel, fuel assembly,
turbine hall and control room. Orbit, fly and walk modes are pure Python and unit-tested.
"Enter fuel rod" hands the plant's hot rod to the existing PyVista rod scene.

**Tour.** `TourTimeline` and `tour_pose` are pure. They drive the camera and captions live, and
`PlantView3D.export_tour` records an MP4 at 24 fps, with frames = round(duration × fps).

## 4. Threads

| Thread | Runs |
|---|---|
| Qt main | widgets, `QTimer` → Panda3D frame |
| plant worker | `PlantRuntime` physics steps, publishing to `StateBus` |
| hot-rod worker | v1 `TransientSolver` chunks |
| scenario runner | a background `run_for` for the scenario panel |

Panda3D runs on the Qt main thread. Nothing calls Panda3D from the workers.

## 5. Optional dependency

The `[plant]` extra installs panda3d, panda3d-simplepbr, panda3d-gltf and pyqtgraph. Without it,
`plant3d_availability()` reports why the 3D world cannot run, and the tab shows an explanation.
The v1 features are unaffected.
