# RADTHERM

**Development of a Computational Simulation and 2D/3D Visualization Platform for Nuclear Reactor
Thermal-Hydraulic Analysis.**

RADTHERM is a Python desktop application that simulates and visualizes the thermal-hydraulic
behaviour of a single, simplified Pressurized Water Reactor (PWR) fuel channel: UO₂ fuel, gap,
Zircaloy cladding and a single-phase 1D coolant subchannel.

> ⚠️ **EDUCATIONAL USE ONLY.** RADTHERM is a teaching tool. It is **not** for licensing, safety
> qualification or operational decisions. Its results are *numerically verified* against
> analytical solutions; they are **not** experimentally validated.

Group project — Department of Nuclear Engineering, Shaggar Institute of Technology (Group 3).

## Status

Pre-alpha. Development proceeds in gated phases; see [docs/PROGRESS.md](docs/PROGRESS.md).

## Development setup

Requires Python 3.11 or newer (3.13 recommended locally).

**Windows (PowerShell)**

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
pre-commit install
```

**Linux (bash)**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e ".[dev]"
pre-commit install
```

Optional real-water properties: `pip install -e ".[coolprop]"`.

## Quality gates

```bash
ruff check . && ruff format --check .
mypy src
pytest -q --cov=radtherm --cov-report=term-missing
```

## Usage

```bash
python -m radtherm --version
```

The simulation CLI (`radtherm run ...`) arrives in Phase 5 and the GUI (`radtherm-gui`) in Phase 12.

## License

MIT — see [LICENSE](LICENSE).
