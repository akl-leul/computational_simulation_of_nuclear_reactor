# RADTHERM

**Development of a Computational Simulation and 2D/3D Visualization Platform for Nuclear Reactor
Thermal-Hydraulic Analysis** · version **2.0.0**

RADTHERM is a desktop application that simulates and visualizes the thermal-hydraulics of one
simplified Pressurized Water Reactor (PWR) fuel channel: UO₂ fuel, gap, Zircaloy cladding and a
single-phase 1D coolant subchannel, in steady state and in transients. Version 2.0 adds a
**Power Plant** tab: a generic, simplified 4-loop PWR in 3D that you can explore and operate,
with its hot rod driven by the same fuel-channel solver.

> ⚠️ **EDUCATIONAL USE ONLY.** RADTHERM is a teaching tool. It is **not** for licensing, safety
> qualification or operational decisions. Its results are *numerically verified* against
> analytical solutions ([verification report](docs/verification_report.md)); they are **not**
> experimentally validated. The flow animation is a visualization of the 1D model, **not CFD**.
> The Power Plant add-on is a *generic educational PWR, simplified model, not for operator
> training or safety analysis*; it replicates no real plant.

Group 3 — Department of Nuclear Engineering, Shaggar Institute of Technology.

[![Latest release](https://img.shields.io/github/v/release/akl-leul/computational_simulation_of_nuclear_reactor?label=latest%20release)](https://github.com/akl-leul/computational_simulation_of_nuclear_reactor/releases/latest)

![RADTHERM after a steady run of the reference case](docs/figures/gui/summary.png)

## Features

- **Physics:** heat generation with sine / uniform / chopped-cosine axial shapes; radial
  conduction in fuel, gap and cladding (finite volumes); coolant energy, Dittus–Boelter and
  laminar heat transfer, Colebrook friction, friction / local / elevation pressure drop.
- **Solvers:** coupled steady state (Picard) and backward-Euler transients: power step, power
  ramp, mass-flow step, inlet-temperature step.
- **Numerical verification:** checks V1–V10 against analytical solutions and conservation laws,
  mesh-refinement studies, generated [report](docs/verification_report.md).
- **GUI:** live-validated parameters and presets; Summary dashboard; 2D engineering plots;
  blueprint drawings generated from the inputs; an interactive 3D rod coloured by temperature;
  a flow animation with *Ride the Flow*; data tables; light and dark themes; keyboard
  shortcuts; run log viewer.
- **Exports:** CSV, JSON, Excel, PNG (1×/2×/4×), blueprint PDF, MP4, full results folder.
- **Command line** for batch runs.
- **Power Plant (v2.0):** lumped point kinetics, decay heat, 4 RCS loops with pumps,
  pressurizer, steam generators, turbine-generator, condenser, simplified control and protection
  (plant checks PV1–PV10); a 3D plant you can orbit, fly or walk through, with info cards,
  x-ray, cutaways and a guided tour (MP4 export); a control room with operator console,
  annunciator, mimic, trends, nine scenarios and a session log; **Enter fuel rod** opens the
  plant's hot rod in the 3D rod view.

| 2D plots | 3D view | Ride the Flow |
|---|---|---|
| ![2D plots](docs/figures/gui/plots.png) | ![3D view](docs/figures/gui/view_3d.png) | ![Ride the Flow](docs/figures/gui/ride_the_flow.png) |

## Install

### Windows (installer)

Download `RADTHERM-Setup-2.0.0.exe` from the [Releases](#releases) page and run it. You can install
for yourself only (no administrator rights) or for all users. Start **RADTHERM** from the Start
menu. The installer is not code-signed, so SmartScreen may ask you to confirm (**More info → Run
anyway**). Details: [user manual §2](docs/user_manual.md#2-installing-and-uninstalling).

### Releases

All versions, with release notes and the Windows installer, are listed on the
[GitHub Releases page](https://github.com/akl-leul/computational_simulation_of_nuclear_reactor/releases);
the newest is always at
[releases/latest](https://github.com/akl-leul/computational_simulation_of_nuclear_reactor/releases/latest).
From a terminal:

```powershell
python scripts/list_releases.py            # every release: tag, date, installer link
python scripts/list_releases.py --latest   # only the newest
```

(`gh release list` shows the same with the GitHub CLI.) A release is published automatically when
a `v*` tag is pushed (`.github/workflows/release.yml`: tests, build, installer, release notes from
the [changelog](CHANGELOG.md)). To publish an existing tag again, use **Actions → Release → Run
workflow** and enter the tag.

### From source (Windows or Linux)

Python 3.11 or newer.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install .
```

On Linux: `python3 -m venv .venv && source .venv/bin/activate && pip install .`
Optional real-water properties: `pip install ".[coolprop]"`. The Power Plant tab needs
`pip install ".[plant]"` (Panda3D, pyqtgraph); without it the tab explains what is missing.

## Quick start

**GUI:** run `radtherm-gui` (or the Start-menu shortcut). The `pwr_reference` preset is
loaded; press **Run** (`Ctrl+R`). Switch the mode to *Transient*, choose a scenario under
*Transient scenario*, and run again to see the time history; drag the time slider to move every
view. **F1** lists the keyboard shortcuts.

**Command line:**

```powershell
radtherm run --preset pwr_reference --mode steady --out results
radtherm run --config my_case.toml --mode transient --out results
radtherm plant run --scenario 05_single_rcp_trip --out results
```

(The installed Windows build calls it `radtherm-cli`.)

## Documentation

| Document | Contents |
|---|---|
| [User manual](docs/user_manual.md) | installing, every tab and menu, parameters, exports, troubleshooting |
| [Theory manual](docs/theory.md) | equations, discretization, assumptions, validity range, references |
| [Verification report](docs/verification_report.md) | numerical verification V1–V10 |
| [Architecture](docs/architecture.md) | layers, packages, data flow, threading, packaging |
| [Performance notes](docs/performance.md) | profiling results |
| [Power Plant user guide](docs/plant/user_guide.md) | the v2.0 Power Plant tab: moving around, info cards, control room, tour |
| [Plant model](docs/plant/plant_model.md) | equations P1–P12, reference values, assumptions, validity |
| [Plant verification report](docs/plant/verification_report.md) | numerical verification PV1–PV10 |
| [Plant architecture](docs/plant/architecture.md) | packages, import rules, runtime, 3D view |
| [Changelog](CHANGELOG.md) | release notes |
| [Progress log](docs/PROGRESS.md) | phase-by-phase development record |

## Development

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pre-commit install
```

Quality gates (run in CI on Windows and Linux, Python 3.11–3.13):

```bash
ruff check . && ruff format --check .
mypy src
pytest -q --cov=radtherm --cov-report=term-missing
coverage report --include="src/radtherm/physics/*,src/radtherm/solver/*" --fail-under=90
```

GUI tests need `QT_QPA_PLATFORM=offscreen` on a machine without a display. The Windows build
and installer: `python scripts/build_release.py` (see [packaging/README.md](packaging/README.md)).
Contribution rules: [CONTRIBUTING.md](CONTRIBUTING.md).

## Team

| Member | Role |
|---|---|
| Leul A. Kassahun | Project lead and software integration |
| Geleta S. Jarso | Thermal modelling |
| Imran N. Abajebal | Fluid mechanics |
| Mulisa T. Chali | Numerical methods and verification |
| Siyam S. Buzuneh | Visualization and documentation |

## License

MIT — see [LICENSE](LICENSE).
