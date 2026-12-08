"""Headless command-line interface: ``radtherm`` / ``python -m radtherm``.

``radtherm run --config case.toml --mode steady|transient --out results/`` (or ``--preset NAME``)
solves a case and writes CSV/JSON results.

``radtherm plant list`` lists the bundled plant scenarios; ``radtherm plant run --scenario NAME
--out DIR [--hot-rod]`` runs one headless and writes trends, events and check outcomes as CSV.
"""

from __future__ import annotations

import argparse
import io
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

from radtherm.domain.results import SteadyResult, TransientResult
from radtherm.utils.exceptions import RadthermError
from radtherm.utils.units import kelvin_to_celsius
from radtherm.version import __version__

__all__ = [
    "EXIT_CHECKS_FAILED",
    "EXIT_ERROR",
    "EXIT_NOT_IMPLEMENTED",
    "EXIT_OK",
    "build_parser",
    "main",
]

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_NOT_IMPLEMENTED = 2
EXIT_CHECKS_FAILED = 3

DISCLAIMER = "Educational tool: not for licensing, safety qualification or operational decisions."

_LOG = logging.getLogger("radtherm.cli")


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level argument parser."""
    parser = argparse.ArgumentParser(
        prog="radtherm",
        description="RADTHERM: PWR fuel-channel thermal-hydraulics (educational).",
        epilog=DISCLAIMER,
    )
    parser.add_argument("--version", action="version", version=f"radtherm {__version__}")
    sub = parser.add_subparsers(dest="command")

    run = sub.add_parser("run", help="Run a simulation and write CSV/JSON results.")
    source = run.add_mutually_exclusive_group(required=True)
    source.add_argument("--config", type=Path, help="Path to a TOML case file.")
    source.add_argument("--preset", help="Name of a bundled preset (e.g. pwr_reference).")
    run.add_argument("--mode", choices=["steady", "transient"], default="steady")
    run.add_argument("--out", type=Path, default=Path("results"), help="Output directory.")
    run.add_argument("--log-level", default=None, help="Console log level (e.g. DEBUG).")
    run.add_argument(
        "--snapshots",
        action="store_true",
        help="Transient only: also write the axial snapshots (transient_axial.csv).",
    )

    plant = sub.add_parser("plant", help="Power Plant add-on: run scenarios headless.")
    plant_sub = plant.add_subparsers(dest="plant_command")
    plant_sub.add_parser("list", help="List the bundled plant scenarios.")
    prun = plant_sub.add_parser("run", help="Run a plant scenario and write CSV results.")
    prun.add_argument(
        "--scenario", required=True, help="Bundled scenario name or a TOML scenario path."
    )
    prun.add_argument("--out", type=Path, default=Path("results"), help="Output directory.")
    prun.add_argument("--plant-config", type=Path, default=None, help="Plant TOML (optional).")
    prun.add_argument(
        "--hot-rod", action="store_true", help="Also run the hot-rod fuel-channel solver."
    )
    prun.add_argument("--log-level", default=None, help="Console log level (e.g. DEBUG).")
    return parser


def _print_summary(result: SteadyResult | TransientResult) -> None:
    s = result.summary
    if isinstance(result, SteadyResult):
        head = (
            f"Run {s.run_id}: steady state converged in {result.convergence.iterations} iterations"
        )
    else:
        state = "completed" if result.completed else "CANCELLED"
        head = (
            f"Run {s.run_id}: transient {result.case.scenario.kind} {state} at "
            f"t = {result.times_s[-1]:.4g} s ({result.n_steps} steps; values at the final time, "
            "maxima over the run)"
        )
    lines = [
        head,
        f"  Power                 {s.power_W / 1e3:10.3f} kW",
        f"  Mass flow             {s.mass_flow_kg_s:10.4f} kg/s",
        f"  T_in / T_out          {kelvin_to_celsius(s.inlet_temperature_K):10.2f} / "
        f"{kelvin_to_celsius(s.outlet_temperature_K):.2f} °C",
        f"  Max fuel temperature  {kelvin_to_celsius(s.max_fuel_temperature_K):10.2f} °C",
        f"  Avg fuel temperature  {kelvin_to_celsius(s.avg_fuel_temperature_K):10.2f} °C",
        f"  Max clad temperature  {kelvin_to_celsius(s.max_clad_temperature_K):10.2f} °C",
        f"  Re (avg)              {s.reynolds_avg:10.4g}",
        f"  Pressure drop         {s.pressure_drop_total_Pa / 1e3:10.3f} kPa",
        f"  Energy-balance error  {s.energy_balance_rel_error:10.2e}",
    ]
    lines += [f"  WARNING: {w}" for w in s.warnings]
    print("\n".join(lines))


def _run(args: argparse.Namespace) -> int:
    from radtherm.services.simulation_service import SimulationService
    from radtherm.utils.logging_setup import configure_logging

    run_id = configure_logging(level=args.log_level)
    service = SimulationService()
    try:
        case = service.load(config=args.config, preset=args.preset)
        result: SteadyResult | TransientResult
        if args.mode == "transient":
            result = service.run_transient(case, run_id=run_id)
            files = service.export_transient(result, args.out, snapshots=args.snapshots)
        else:
            result = service.run_steady(case, run_id=run_id)
            files = service.export_steady(result, args.out)
    except RadthermError as exc:
        _LOG.error("run failed", exc_info=True)
        print(f"radtherm: error: {exc}", file=sys.stderr)
        return EXIT_ERROR
    _print_summary(result)
    print(f"Wrote {len(files)} files to {args.out}")
    print(DISCLAIMER)
    return EXIT_OK


def _plant(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from radtherm.services import plant_service

    if args.plant_command == "list":
        try:
            scenarios = plant_service.list_plant_scenarios()
        except RadthermError as exc:
            print(f"radtherm: error: {exc}", file=sys.stderr)
            return EXIT_ERROR
        for stem, name in scenarios:
            print(f"{stem:32s} {name}")
        print(plant_service.PLANT_DISCLAIMER)
        return EXIT_OK
    if args.plant_command != "run":
        parser.print_help()
        return EXIT_OK

    from radtherm.utils.logging_setup import configure_logging

    configure_logging(level=args.log_level)
    try:
        result, files = plant_service.run_plant_scenario(
            args.scenario, args.out, hot_rod=args.hot_rod, config=args.plant_config
        )
    except RadthermError as exc:
        _LOG.debug("plant scenario failed", exc_info=True)
        print(f"radtherm: error: {exc}", file=sys.stderr)
        for problem in getattr(exc, "problems", ()):
            print(f"  - {problem}", file=sys.stderr)
        return EXIT_ERROR
    sc = result.scenario
    print(f"Scenario {sc.name}: {result.times_s[-1]:.4g} s simulated")
    for c in result.checks:
        mark = "PASS" if c.passed else "FAIL"
        print(f"  [{mark}] {c.check.description} (observed {c.observed})")
    print(f"Wrote {len(files)} files to {args.out}")
    print(plant_service.PLANT_DISCLAIMER)
    return EXIT_OK if result.passed else EXIT_CHECKS_FAILED


def _tolerant_output() -> None:
    """Never crash on a character the console / pipe encoding lacks (e.g. "≥" on cp1252)."""
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="replace")


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point; returns a process exit code."""
    _tolerant_output()
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "run":
        return _run(args)
    if args.command == "plant":
        return _plant(args, parser)
    parser.print_help()
    return EXIT_OK
