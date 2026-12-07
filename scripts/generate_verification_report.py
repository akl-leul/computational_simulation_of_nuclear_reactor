"""Generate docs/verification_report.md and its figures (numerical verification V1–V10).

Usage::

    python scripts/generate_verification_report.py [--quick] [--out PATH] [--figures DIR]

Runs the verification suite and the sensitivity study on the ``pwr_reference`` preset, saves the
figures as PNG and writes the Markdown report. Exit code 0 if every check passes, 1 otherwise
(the report is written in both cases, failed rows marked ❌).
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from collections.abc import Sequence
from pathlib import Path

from radtherm.config import load_preset
from radtherm.io.verification_report import render_verification_report, write_verification_report
from radtherm.validation.sensitivity import sensitivity_study
from radtherm.validation.suite import run_verification_suite
from radtherm.visualization.verification_figures import (
    convergence_figure,
    friction_figure,
    overlay_figure,
    save_figure,
    sensitivity_figure,
    time_series_figure,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "docs" / "verification_report.md"
DEFAULT_FIGURES = ROOT / "docs" / "figures" / "verification"


def _parse(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--quick", action="store_true", help="coarser studies (same thresholds)")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="report path")
    parser.add_argument("--figures", type=Path, default=DEFAULT_FIGURES, help="figure directory")
    parser.add_argument("--log-level", default="ERROR", help="radtherm log level (default ERROR)")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run everything; return the process exit code (the radtherm log level is restored)."""
    args = _parse(argv)
    logger = logging.getLogger("radtherm")
    previous = logger.level
    logger.setLevel(args.log_level.upper())
    try:
        return _run(args)
    finally:
        logger.setLevel(previous)


def _run(args: argparse.Namespace) -> int:
    start = time.perf_counter()

    suite = run_verification_suite(quick=args.quick, progress=lambda m: print(f"  running {m}"))
    sweeps = sensitivity_study(load_preset("pwr_reference"))

    figs = {o.name: overlay_figure(o) for o in suite.overlays if o.name != "v10_friction_factor"}
    figs.update(
        {o.name: friction_figure(o) for o in suite.overlays if o.name == "v10_friction_factor"}
    )
    figs.update({s.name: time_series_figure(s) for s in suite.series})
    figs["v6_mesh_convergence"] = convergence_figure(
        [s for s in suite.studies if s.name.startswith("v6") and s.expected_order is not None],
        "V6 — mesh refinement",
    )
    figs["v7_time_convergence"] = convergence_figure(
        [s for s in suite.studies if s.name.startswith("v7") and "pre_asymptotic" not in s.name],
        "V7 — time-step refinement (backward Euler)",
    )
    if sweeps:
        figs["sensitivity"] = sensitivity_figure(sweeps)

    links = {}
    for key, fig in figs.items():
        path = save_figure(fig, args.figures / f"{key}.png")
        links[key] = Path(os.path.relpath(path, args.out.parent)).as_posix()

    text = render_verification_report(suite, sweeps, links, quick=args.quick)
    write_verification_report(text, args.out)

    for c in suite.checks:
        print(f"{c.check_id:5s} {'PASS' if c.passed else 'FAIL'}  {c.value:.3e} < {c.threshold:g}")
    print(f"report: {args.out}  figures: {len(links)} in {args.figures}")
    print(f"elapsed: {time.perf_counter() - start:.1f} s")
    return 0 if suite.passed else 1


if __name__ == "__main__":
    sys.exit(main())
