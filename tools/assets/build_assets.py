"""Generate the plant 3D assets (``.glb``, 3 LODs) from code and print a budget table.

Usage::

    python tools/assets/build_assets.py [--out DIR] [--check]

``--out`` defaults to ``assets/plant/generated`` (git-ignored). ``--check`` exits 1 if any asset
exceeds its triangle budget. The app does the same build on first use (``ensure_assets``).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from radtherm.plant3d.assets import build_assets

ROOT = Path(__file__).resolve().parents[2]


def main(argv: list[str] | None = None) -> int:
    """Build the assets; return a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=ROOT / "assets" / "plant" / "generated")
    parser.add_argument("--check", action="store_true", help="fail if a budget is exceeded")
    args = parser.parse_args(argv)
    built = build_assets(args.out)
    over = 0
    print(f"{'asset':20s} {'LOD0':>14s} {'LOD1':>14s} {'LOD2':>12s}  draws")
    for b in built:
        cells = []
        for t, cap in zip(b.triangles, b.entry.budget, strict=True):
            flag = "" if t <= cap else " !"
            over += t > cap
            cells.append(f"{t}/{cap}{flag}")
        draws = "/".join(str(d) for d in b.draws)
        print(f"{b.entry.id:20s} {cells[0]:>14s} {cells[1]:>14s} {cells[2]:>12s}  {draws}")
    size = sum(b.path.stat().st_size for b in built) / 1e6
    print(f"{len(built)} assets, {size:.1f} MB, in {args.out}")
    return 1 if args.check and over else 0


if __name__ == "__main__":
    sys.exit(main())
