"""Phase 09 blueprint gallery: the four sheets in every theme (default ``artifacts/phase-09/``).

Usage::

    python scripts/phase09_blueprints.py [--out DIR] [--formats pdf svg png]

For each theme (blueprint, paper, dark) it writes ``sheets_<theme>.pdf`` (four pages) and
``sheets_<theme>_<k>.svg`` / ``.png`` (300 dpi), plus the longitudinal sheet with the live
coolant overlay (``overlay_<theme>_1.*``). The reference case and its steady result are used
(T_out on sheet 2 comes from the result). The issue date is fixed, so the output is
reproducible.
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from radtherm.config import load_preset
from radtherm.solver.steady import solve_steady
from radtherm.visualization.blueprint import THEMES, all_sheets, export_sheets
from radtherm.visualization.blueprint.sheets import EXPORT_FORMATS, longitudinal_section_sheet

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "artifacts" / "phase-09"
ISSUED = date(2026, 12, 7)
OVERLAY_FLOW_PHASE = 0.0


def gallery(out: Path, *, formats: Sequence[str] = EXPORT_FORMATS) -> list[Path]:
    """Write every sheet in every theme; return the written paths."""
    case = load_preset("pwr_reference")
    result = solve_steady(case)
    written: list[Path] = []
    for name, theme in THEMES.items():
        sheets = all_sheets(case, theme=theme, result=result, issued=ISSUED)
        written += export_sheets(sheets, out, stem=f"sheets_{name}", formats=formats)
        overlay = longitudinal_section_sheet(
            case,
            theme=theme,
            result=result,
            overlay=True,
            flow_phase=OVERLAY_FLOW_PHASE,
            issued=ISSUED,
        )
        written += export_sheets([overlay], out, stem=f"overlay_{name}", formats=formats)
    return written


def main(argv: Sequence[str] | None = None) -> int:
    """Write the gallery and print the files; return the exit code."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument(
        "--formats", nargs="+", choices=EXPORT_FORMATS, default=list(EXPORT_FORMATS)
    )
    args = parser.parse_args(argv)
    logger = logging.getLogger("radtherm")
    previous = logger.level
    logger.setLevel(logging.ERROR)
    try:
        paths = gallery(args.out, formats=args.formats)
    finally:
        logger.setLevel(previous)
    for p in paths:
        print(p)
    print(f"{len(paths)} files in {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
