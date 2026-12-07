"""Phase 08 gallery: every 2D engineering figure as PNG (default ``artifacts/phase-08/``).

Usage::

    python scripts/phase08_plot_gallery.py [--out DIR] [--coarse]

Steady reference case (all six steady figures in °C, plus the axial plot in K) and two
transients (power step ×1.2 and flow step −15 %): history, and radial / axial / r–z map at t = 0
and at the end time. ``--coarse`` uses a small mesh and a short transient (for tests).
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

from matplotlib.figure import Figure

from radtherm.config import RadthermCase, load_preset
from radtherm.solver.steady import solve_steady
from radtherm.solver.transient import solve_transient
from radtherm.validation.suite import with_values
from radtherm.visualization.engineering_plots import (
    axial_temperature_figure,
    flow_summary_figure,
    heat_generation_figure,
    pressure_figure,
    radial_profile_figure,
    transient_history_figure,
)
from radtherm.visualization.style import TemperatureUnit, save_png
from radtherm.visualization.temperature_map import rz_temperature_map

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "artifacts" / "phase-08"

SCENARIOS: dict[str, dict[str, object]] = {
    "power_step": {"kind": "power_step", "time_s": 5.0, "power_factor": 1.2},
    "flow_step": {"kind": "mass_flow_step", "time_s": 5.0, "flow_factor": 0.85},
}
FULL_END_S = 60.0
COARSE_END_S = 8.0
COARSE_MESH = {"numerics.n_axial": 12, "numerics.n_radial_fuel": 8, "numerics.n_radial_clad": 4}


def _case(coarse: bool) -> RadthermCase:
    base = load_preset("pwr_reference")
    return with_values(base, **COARSE_MESH) if coarse else base


def gallery(out: Path, *, coarse: bool = False) -> list[Path]:
    """Build and save every gallery figure; return the written paths."""
    case = _case(coarse)
    steady = solve_steady(case)
    figures: dict[str, Figure] = {
        "steady_radial": radial_profile_figure(steady),
        "steady_axial": axial_temperature_figure(steady),
        "steady_axial_K": axial_temperature_figure(steady, unit=TemperatureUnit.KELVIN),
        "steady_heat_generation": heat_generation_figure(steady),
        "steady_pressure": pressure_figure(steady),
        "steady_flow": flow_summary_figure(steady),
        "steady_map": rz_temperature_map(steady),
    }
    end = COARSE_END_S if coarse else FULL_END_S
    for name, scenario in SCENARIOS.items():
        res = solve_transient(with_values(case, scenario=scenario, **{"numerics.end_time_s": end}))
        figures[f"transient_{name}_history"] = transient_history_figure(res)
        for t in (0.0, end):
            tag = f"t{t:g}s"
            figures[f"transient_{name}_radial_{tag}"] = radial_profile_figure(res, time_s=t)
            figures[f"transient_{name}_axial_{tag}"] = axial_temperature_figure(res, time_s=t)
            figures[f"transient_{name}_map_{tag}"] = rz_temperature_map(res, time_s=t)
    return [save_png(fig, out / f"{name}.png") for name, fig in figures.items()]


def main(argv: Sequence[str] | None = None) -> int:
    """Write the gallery and print the files; return the exit code."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--coarse", action="store_true", help="small mesh, short transients")
    args = parser.parse_args(argv)
    logger = logging.getLogger("radtherm")
    previous = logger.level
    logger.setLevel(logging.ERROR)
    try:
        paths = gallery(args.out, coarse=args.coarse)
    finally:
        logger.setLevel(previous)
    for p in paths:
        print(p)
    print(f"{len(paths)} figures in {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
