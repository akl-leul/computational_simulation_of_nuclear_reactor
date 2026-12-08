# RADTHERM User Manual

Version 2.0.0 · Group 3, Department of Nuclear Engineering, Shaggar Institute of Technology

> ⚠️ **Educational use only.** RADTHERM is a teaching tool. It is **not** for licensing, safety
> qualification or operational decisions. Its models are *numerically verified* against
> analytical solutions ([verification report](verification_report.md)); they are **not**
> experimentally validated. The flow animation is a visualization of the 1D model, **not CFD**.

## Contents

1. [What RADTHERM is](#1-what-radtherm-is)
2. [Installing and uninstalling](#2-installing-and-uninstalling)
3. [The main window](#3-the-main-window)
4. [Parameters](#4-parameters)
5. [Running a simulation](#5-running-a-simulation)
6. [Results](#6-results)
7. [Exporting](#7-exporting)
8. [Errors, warnings and the run log](#8-errors-warnings-and-the-run-log)
9. [Settings, themes and keyboard shortcuts](#9-settings-themes-and-keyboard-shortcuts)
10. [Command line](#10-command-line)
11. [Limitations and validity range](#11-limitations-and-validity-range)
12. [Troubleshooting](#12-troubleshooting)

---

## 1. What RADTHERM is

RADTHERM computes and shows the temperatures in **one simplified PWR fuel channel**:

- a UO₂ fuel pellet, the helium gap and the Zircaloy cladding (radial heat conduction, by
  finite volumes, in every axial slice);
- a **single-phase, one-dimensional coolant subchannel** flowing upward (energy balance,
  Dittus–Boelter / laminar heat transfer, Colebrook friction, local and elevation pressure
  losses);
- steady state (Picard coupling of the solid and the coolant) and **transients** (backward
  Euler in time) for a power step, a power ramp, a mass-flow step or an inlet-temperature step.

The physics and numerics are described in the [theory manual](theory.md); the program structure
in the [architecture document](architecture.md).

It does **not** model boiling or critical heat flux, neutronics or reactor kinetics, burnup,
fuel-rod mechanics or accidents, and it does not model a full core. See
[§11](#11-limitations-and-validity-range).

## 2. Installing and uninstalling

### Windows installer

1. Run `RADTHERM-Setup-1.0.0.exe`.
2. Choose **Install for me only** (no administrator rights needed) or **Install for all users**.
3. Read the license and the educational-use notice, pick a folder and a Start-menu group, and
   optionally a desktop icon.
4. Start **RADTHERM** from the Start menu. **RADTHERM command line** opens a console in the
   install folder for `radtherm-cli.exe` ([§10](#10-command-line)).

The installer and the programs are **not code-signed**. Windows SmartScreen may show "Windows
protected your PC": choose **More info → Run anyway** if you obtained the installer from your
course or the project's release page.

**Uninstall:** Start menu → RADTHERM → **Uninstall RADTHERM**, or Windows Settings → Apps. Your
settings and run logs are kept; they are in `%LOCALAPPDATA%\RADTHERM\radtherm\` (delete that
folder to remove them as well).

### From source (Windows or Linux)

Python 3.11 or newer:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install .
radtherm-gui
```

On Linux use `python3 -m venv .venv` and `source .venv/bin/activate`. The optional extra
`pip install ".[coolprop]"` adds the CoolProp property model.

## 3. The main window

![The main window after a steady run of the reference case](figures/gui/summary.png)

- **Parameters panel** (left, `Ctrl+D` to show / hide): preset, every input grouped by topic,
  the run mode and the Run / Pause / Cancel / Reset buttons with a progress bar.
- **Result tabs** (right): Summary, 2D Plots, Blueprint, 3D View, Flow / Ride the Flow and Data
  Table. All tabs share one **time cursor** for transients.
- **Menus:** File (open / save a case, load a preset), Simulation, Export, View (tabs, theme,
  temperature unit, full screen) and Help (shortcuts, run log, About).
- **Status bar:** the last run's outcome and run ID; a note when a result has warnings.

## 4. Parameters

Start from a **preset** (`pwr_reference`, `low_flow`, `high_power`) or **File → Open case…**
(a TOML file saved with **File → Save case as…**). Every edit is validated as you type:

- an invalid field is outlined in red and its message appears under the group; **Run** is
  disabled until all fields are valid;
- an amber **warning** line means the case can run but is near the edge of the model (for
  example an outlet temperature close to saturation).

The editor ranges below are deliberately wide; the physical checks are stricter (for example
r_ci must exceed R_f, the pitch must exceed the rod diameter, the coolant must stay below
saturation, and **ṁ = 0 is rejected**: the model needs a forced flow).

<!-- BEGIN GENERATED: parameters -->
| Group | Parameter | Unit | `pwr_reference` | Editor range / choices |
|---|---|---|---|---|
| Geometry | Fuel pellet radius R_f | mm | 4.096 | 0 … 50 |
| Geometry | Clad inner radius r_ci | mm | 4.18 | 0 … 50 |
| Geometry | Clad outer radius r_co | mm | 4.75 | 0 … 50 |
| Geometry | Rod pitch p | mm | 12.6 | 0 … 100 |
| Geometry | Heated length L | m | 3.66 | 0 … 20 |
| Geometry | Wall roughness ε | µm | 1.5 | 0 … 1000 |
| Materials | Fuel (UO₂): conductivity k | W/(m·K) | 3 | 0 … 500 |
| Materials | Fuel (UO₂): density ρ | kg/m³ | 10400 | 0 … 30000 |
| Materials | Fuel (UO₂): specific heat c_p | J/(kg·K) | 300 | 0 … 5000 |
| Materials | Cladding: conductivity k | W/(m·K) | 17 | 0 … 500 |
| Materials | Cladding: density ρ | kg/m³ | 6550 | 0 … 30000 |
| Materials | Cladding: specific heat c_p | J/(kg·K) | 330 | 0 … 5000 |
| Materials | Gap conductance h_gap | W/(m²·K) | 5700 | 0 … 1000000 |
| Coolant | System pressure P | MPa | 15.5 | 0 … 22.064 |
| Coolant | Inlet temperature T_in | °C | 292 | 0.01 … 400 |
| Coolant | Mass flow ṁ | kg/s | 0.3 | 0 … 100 |
| Coolant | Property model | — | constant properties | constant properties, CoolProp (if installed) |
| Coolant | Coolant density ρ | kg/m³ | 726 | 0 … 2000 |
| Coolant | Coolant specific heat c_p | J/(kg·K) | 5500 | 0 … 50000 |
| Coolant | Coolant conductivity k | W/(m·K) | 0.56 | 0 … 10 |
| Coolant | Coolant viscosity μ | Pa·s | 0.00009 | 0 … 1 |
| Coolant | Inlet loss K_in | — | 0.5 | 0 … 100 |
| Coolant | Outlet loss K_out | — | 1 | 0 … 100 |
| Coolant | Spacer-grid loss K_grid | — | 0 | 0 … 100 |
| Coolant | Spacer-grid count | — | 0 | 0 … 50 |
| Heat generation | Average linear heat rate q' | kW/m | 17.8 | 0 … 200 |
| Heat generation | Axial power shape | — | sine | sine, uniform, chopped cosine |
| Heat generation | Extrapolation length (optional) | m | — | 0 … 10 |
| Numerics | Radial nodes, fuel | — | 30 | 3 … 500 |
| Numerics | Radial nodes, cladding | — | 8 | 2 … 200 |
| Numerics | Axial cells | — | 50 | 2 … 2000 |
| Numerics | Picard tolerance | K | 0.000001 | 0 … 100 |
| Numerics | Picard max iterations | — | 100 | 1 … 10000 |
| Numerics | Under-relaxation | — | 1 | 0 … 1 |
| Numerics | Time step Δt | s | 0.1 | 0 … 10000 |
| Numerics | End time | s | 100 | 0 … 1000000 |
| Numerics | Output interval (optional) | s | — | 0 … 1000000 |
| Transient scenario | Scenario | — | none (steady only) | none (steady only), power step, power ramp, mass-flow step, inlet-temperature step |
| Transient scenario (power_step) | Step time | s | 10 | 0 … 1000000 |
| Transient scenario (power_step) | Power factor | × | 1.1 | 0 … 10 |
| Transient scenario (power_ramp) | Ramp start | s | 10 | 0 … 1000000 |
| Transient scenario (power_ramp) | Ramp end | s | 40 | 0 … 1000000 |
| Transient scenario (power_ramp) | Final power factor | × | 0.7 | 0 … 10 |
| Transient scenario (mass_flow_step) | Step time | s | 10 | 0 … 1000000 |
| Transient scenario (mass_flow_step) | Flow factor | × | 0.85 | 0 … 10 |
| Transient scenario (inlet_temperature_step) | Step time | s | 10 | 0 … 1000000 |
| Transient scenario (inlet_temperature_step) | New inlet temperature | °C | 297 | 0.01 … 400 |
<!-- END GENERATED: parameters -->

The numerics defaults (30 fuel and 8 cladding radial nodes, 50 axial cells) are mesh-converged
for the reference case (verification check V6).

## 5. Running a simulation

1. Choose the **mode**: *Steady state* or *Transient*. A transient needs a scenario (Parameters →
   Transient scenario) and starts from the steady state of the same case.
2. Press **Run** (`Ctrl+R`). The run happens in the background; the window stays responsive.
3. During a transient: **Pause / Resume** (`Ctrl+P`) and **Cancel** (`Ctrl+.`). A cancelled
   transient keeps the part computed so far.
4. **Reset** (`Ctrl+Shift+R`) puts the panel back to the loaded preset or case.

For transients, the **time slider** under the tabs moves every view to the chosen time.

## 6. Results

| Tab | What it shows |
|---|---|
| **Summary** | Key numbers (power, flow, T_in / T_out, maximum fuel and cladding temperatures, Re, pressure drop, energy-balance error), the correlations used, the warnings and an animated channel schematic. |
| **2D Plots** | Axial temperatures, radial profile at a chosen z, r–z temperature map, heat generation and wall heat flux, pressure profile and ΔP terms, velocity and Reynolds number, and (transients) the time histories. Matplotlib toolbar for zoom / pan / save. |
| **Blueprint** | Engineering drawings generated from the current parameters: radial cross-section, longitudinal section (with a live coolant-temperature overlay), subchannel geometry, assembly lattice plan; three themes. |
| **3D View** | The fuel rod and its coolant channel coloured by temperature (*thermal*, *realistic* or *glow*), with cutaway, exploded view, slice, assembly context (visual only), camera presets and quality levels. |
| **Flow / Ride the Flow** | Tracer particles moving with the computed velocity, optional trails, velocity glyphs and near-wall / pressure bands; **Ride the Flow** follows one particle with a HUD of local values; fly-through and a guided tour. This is a visualization of the 1D model, **not CFD**. |
| **Data Table** | The numbers behind the plots (axial, radial, history tables), sortable, at the cursor time. |

![2D plots](figures/gui/plots.png)

![The 3D view](figures/gui/view_3d.png)

![Ride the Flow](figures/gui/ride_the_flow.png)

**Temperature unit:** View → Temperature unit switches between °C and K everywhere (the data
stay in kelvin).

## 7. Exporting

| Menu entry | Output |
|---|---|
| Export → Results as CSV… | one CSV per table in a folder |
| Export → Results as JSON… | the run summary, the case and the mesh (steady runs: also the convergence data) |
| Export → Results as Excel… | one workbook, one sheet per table |
| Export → PNG of the current view → 1× / 2× / 4× | the current plot, drawing or 3D view |
| Export → Blueprints (PDF)… | the blueprint drawings as PDF |
| Export → Flow view as MP4… | a video of the Flow tab (one particle transit, or the whole transient) |
| Export → Full results folder… (`Ctrl+E`) | everything above except the MP4, in `<case>_<run id>/` |

Exporting the full results folder of a **long transient** can take 15–20 s (mostly the Excel
workbook); the window does not respond during that time. See [§12](#12-troubleshooting).

## 8. Errors, warnings and the run log

- **Error dialogs** explain what went wrong in plain words, list the details and suggest what to
  try (for example lowering the under-relaxation factor when the solver did not converge).
  **Show details** reveals the technical traceback; **Open log folder** opens the logs.
- **Result warnings** (for example "cladding wall temperature ≥ T_sat: subcooled boiling
  possible, which the single-phase model does not represent") appear on the Summary tab and
  briefly in the status bar. They mark results outside what the model represents.
- **Help → Run log** (`Ctrl+L`) lists the log records of the last run (or all runs), filtered by
  level and text. Every run has a **run ID** (shown in the status bar and the exports) that tags
  its log lines.

![An error dialog](figures/gui/error_dialog.png)

Logs: `%LOCALAPPDATA%\RADTHERM\radtherm\Logs\radtherm.log` on Windows (rotating, 5 backups);
on Linux `~/.local/state/radtherm/log/` (the platformdirs convention).

## 9. Settings, themes and keyboard shortcuts

RADTHERM remembers the window layout, the theme, the temperature unit, the last export folder and
the last preset or case file, in `%LOCALAPPDATA%\RADTHERM\radtherm\radtherm-gui.ini` (Windows).
Delete the file to start fresh.

**Themes:** View → Theme → Light / Dark (`Ctrl+Shift+T`). The theme covers the window; plots and
drawings keep their own colours so they print well.

![The dark theme](figures/gui/dark_plots.png)

**Keyboard shortcuts** (Help → Keyboard shortcuts or `F1`):

<!-- BEGIN GENERATED: shortcuts -->
| Keys | Action |
|---|---|
| `Ctrl+R` | Run the simulation |
| `Ctrl+P` | Pause / resume a transient |
| `Ctrl+.` | Cancel the run |
| `Ctrl+Shift+R` | Reset to the loaded case |
| `Ctrl+O` | Open a case file |
| `Ctrl+S` | Save the case as… |
| `Ctrl+E` | Export the full results folder |
| `Ctrl+1` | Result tab 1 |
| `Ctrl+2` | Result tab 2 |
| `Ctrl+3` | Result tab 3 |
| `Ctrl+4` | Result tab 4 |
| `Ctrl+5` | Result tab 5 |
| `Ctrl+6` | Result tab 6 |
| `Ctrl+7` | Result tab 7 |
| `Ctrl+L` | Run-log viewer |
| `Ctrl+D` | Show / hide the Parameters panel |
| `Ctrl+Shift+T` | Toggle light / dark theme |
| `F1` | This list of shortcuts |
| `F11` | Full screen |
| `Ctrl+Q` | Quit |
| `Space` | Play / pause the flow animation (Flow tab focused) |
<!-- END GENERATED: shortcuts -->

## 10. Command line

The installer adds `radtherm-cli.exe` (from source: `radtherm`). It runs a case without the GUI
and writes CSV / JSON results:

```powershell
radtherm-cli run --preset pwr_reference --mode steady --out results
radtherm-cli run --config my_case.toml --mode transient --out results --snapshots
radtherm-cli --version
```

`--log-level DEBUG` prints the solver iterations. The exit code is 0 on success and non-zero
on an invalid case or a solver failure.

## 11. Limitations and validity range

- **Single-phase coolant only.** Cases whose coolant would reach saturation are rejected;
  a wall temperature above saturation is reported as a warning (subcooled boiling is not
  modelled). No critical heat flux, no departure from nucleate boiling.
- **One channel**, fixed geometry, constant (or CoolProp) coolant properties, constant solid
  properties, constant gap conductance.
- No neutronics, kinetics or burnup: the power shape and the transients are prescribed.
- Turbulent heat transfer uses Dittus–Boelter; laminar and transition regimes use the documented
  blends ([theory manual](theory.md)). Results outside the correlations' ranges are flagged.
- Numerical verification only: see the [verification report](verification_report.md).

## 12. Troubleshooting

| Symptom | What to do |
|---|---|
| The 3D View or Flow tab says "interactive 3D unavailable: static rendering" | The computer has no usable OpenGL 3.2 driver (common in virtual machines and remote desktops). The views still render, without mouse interaction. Update the graphics driver or run on a physical machine. |
| The window does not respond for a while after **Export → Full results folder** | Expected for long transients (the Excel workbook). Wait, or export CSV only. |
| "Invalid parameters" when opening a case file | The dialog lists every problem; fix them in the panel or the TOML file. |
| "The solver did not converge" | Lower the under-relaxation factor (Numerics), raise the iteration limit, or move away from very high power / very low flow. |
| SmartScreen or antivirus warns about the installer | The programs are unsigned; see [§2](#2-installing-and-uninstalling). |
| Something else | Open **Help → Run log**, or the log folder, and send `radtherm.log` with the run ID to your instructor or the project team. |
