"""Headless command-line interface: ``radtherm`` / ``python -m radtherm``.

Phase 00 provides ``--version`` and a placeholder ``run`` sub-command; the simulation itself is
wired in Phase 05 (``radtherm run --config X --mode steady --out results/``).
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from radtherm.version import __version__

__all__ = ["EXIT_NOT_IMPLEMENTED", "EXIT_OK", "build_parser", "main"]

EXIT_OK = 0
EXIT_NOT_IMPLEMENTED = 2

DISCLAIMER = "Educational tool: not for licensing, safety qualification or operational decisions."


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level argument parser."""
    parser = argparse.ArgumentParser(
        prog="radtherm",
        description="RADTHERM: PWR fuel-channel thermal-hydraulics (educational).",
        epilog=DISCLAIMER,
    )
    parser.add_argument("--version", action="version", version=f"radtherm {__version__}")
    sub = parser.add_subparsers(dest="command")

    run = sub.add_parser("run", help="Run a simulation (available from Phase 05).")
    run.add_argument("--config", help="Path to a TOML case/preset file.")
    run.add_argument("--mode", choices=["steady", "transient"], default="steady")
    run.add_argument("--out", help="Output directory for results.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point; returns a process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "run":
        print(
            "radtherm run: not implemented until Phase 05 (coupled steady-state solver).",
            file=sys.stderr,
        )
        return EXIT_NOT_IMPLEMENTED

    parser.print_help()
    return EXIT_OK
