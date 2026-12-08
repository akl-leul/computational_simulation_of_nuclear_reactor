# RADTHERM v2.0 — Power Plant tab: user guide

> **Educational software.** This is a generic, simplified 4-loop PWR. It is not any real plant,
> and it is not for licensing, safety or operational decisions. The 3D scene and the flow
> particles show the lumped model; they are not CFD.

## 1. Installing

The Power Plant tab needs the `[plant]` extra, which includes Panda3D and pyqtgraph:

```powershell
pip install "radtherm[plant]"
```

The Windows installer already includes it. Without the extra, the tab explains what is missing,
and every v1 feature still works.

## 2. Opening the plant

Open the **Power Plant** tab. The 3D engine starts the first time you open it.

- **Open in separate window** moves the 3D view into its own window.
- By default the 3D view is drawn off-screen and shown as an image in the tab ("mirror" mode),
  which works on every graphics driver. Set `RADTHERM_PLANT_EMBED=1` to try drawing directly
  into the tab instead.
- **Full screen** shows the 3D view across the whole screen, with the disclaimer and an
  **Exit full screen** button at the top. Mouse and keyboard navigation work as in the tab.
  Leave with **Esc**, **F11**, the button, or by closing the window. Full screen is available
  in mirror mode only.
- The tab scrolls: the control-room pages (Console, Alarms, Scenarios, Trends) get a scroll bar
  when the window is too small for them.
- **Quality** sets the render quality: shadows, anti-aliasing, detail distance and frame rate.

  | Setting | Behaviour |
  |---|---|
  | **Auto** (default) | Picks Low, Medium or High from the graphics card the first time the view opens. |
  | Low, Medium, High | Fixed. Low is for slow integrated graphics. |

  Your choice is remembered. Changing it restarts only the 3D view; the plant keeps running. If
  the card cannot run the PBR shaders, the view falls back to simple shading by itself.
- Every 3D frame carries the disclaimer in its top-left corner, and so do screenshots and tour
  videos.

## 3. Moving around

| Mode | Controls |
|---|---|
| **Orbit** | Left-drag to rotate, right-drag or WASD to pan, mouse wheel to zoom |
| **Fly** | Drag to look, WASD to move, Q/E for down/up, Shift to go faster |
| **Walk** | WASD, mouse look, Space to jump, C to crouch, Shift to run; you collide with walls and equipment |

You can also move around with:

- **Teleport:** site overview, main gate (walk), containment interior, containment floor (walk),
  reactor vessel, fuel assembly, turbine hall, main control room, control room floor (walk).
- **Breadcrumbs:** click any level of the path site → containment → vessel → fuel assembly.
- **Up one level** (Backspace).
- **Minimap:** click it to jump.
- **Enter fuel rod:** opens the plant's hot rod in the v1 rod view, with its T(r, z) field. Use
  **Back to plant** there to return to the same camera.

## 4. Exploring equipment

- **Hover** over equipment to highlight it. **Click** to open its **info card**: the live
  values, a short sparkline history, and a description.
  - Values marked *illustrative* are teaching values, not plant data.
  - **Focus** flies the camera to the part.
  - **Cutaway** opens its shell, for parts that have one.
  - **Show in mimic** highlights the part on the 2D mimic diagram.
- **X-ray** makes these shells translucent: the containment, turbine hall, vessel, pressurizer
  and steam generators.
- **Labels** shows callouts for the parts in the current zone.
- **Highlight system** tints one system: core, primary, secondary, electrical or building.

## 5. Operating the plant (control room panel)

| Tab | What you can do |
|---|---|
| **Console** | Control rods: automatic (T_avg program) or manual bank moves. Turbine load setpoint. Automatic pressure control, or manual heaters and spray. Start or stop each RCP. **REACTOR TRIP**, Reset trip, Turbine trip, Latch turbine. Pause, step and time scale. |
| **Alarms** | The annunciator. New alarms flash. **Acknowledge** makes them steady. **Reset** clears an alarm whose condition has cleared. The first trip alarm is marked first-out. |
| **Mimic** | A 2D flow diagram coloured by temperature. Click a component to select it in 3D. |
| **Trends** | Power, temperatures, pressure, levels and flows over the recent history. |
| **Scenarios** | Pick a bundled scenario. **Run headless** runs it; **Run and save CSV…** also saves the result. The checks are listed as pass or fail. |
| **Event log** | Commands, trips and alarms, with plant time. |

Irreversible actions ask you to confirm first: a reactor trip, stopping an RCP, or loading a
state. **Save session log (CSV)…** writes `session_trends.csv` and `session_events.csv`.

### Things to try

- Stop one RCP at full power. The loop flow coasts down, and a low-flow reactor trip follows
  within a few seconds.
- Trip the turbine. The reactor trips, and steam dump carries the decay heat to the condenser.
- Lower the load to 50 %. With automatic rods, T_avg follows its program.
- Trip the reactor and watch the decay heat: about 6 % just after the trip, falling over
  minutes.

## 6. Guided tour

**Tour** flies through seven stops: the site, the containment, the reactor vessel, a fuel
assembly, the pressurizer, steam generator 1 and the turbine. Each stop has a caption with live values.

**Export tour video…** renders the tour to an MP4 at 24 fps. This takes a few minutes. The
video shows one fixed plant state, the state at export time.

## 7. Headless use (CLI)

```powershell
radtherm plant run --scenario 05_single_rcp_trip --out results
```

`--scenario` takes a bundled scenario stem (`01_steady_100` … `09_startup_hot_standby`) or the
path of a TOML file. `--hot-rod` also runs the fuel-channel solver. An unknown scenario prints
the bundled names and exits with a non-zero code.

## 8. Limits

The model leaves out several things on purpose. It has no boiling in the RCS, no LOCA, no xenon,
no boron and no spatial neutronics. The trip setpoints are illustrative. See
[plant_model.md](plant_model.md) §1 for the full scope.
