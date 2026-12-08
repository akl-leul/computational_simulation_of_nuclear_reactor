"""Render every 3D zone off-screen at full power and after a trip (M6 checkpoint images).

Usage::

    python tools/plant3d/render_zones.py [--out artifacts/plant/m6] [--size 960x540]

Only off-screen buffers are read back. Writes ``<zone>_<case>.png`` and a timing table.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
import time
from pathlib import Path

from radtherm.plant.commands import ReactorTrip
from radtherm.plant.config import load_plant_config
from radtherm.plant.model import PlantModel
from radtherm.services.plant_service import ZONES, PlantView3D

ROOT = Path(__file__).resolve().parents[2]
FRAMES = 6


def main(argv: list[str] | None = None) -> int:
    """Render the zones; return a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=ROOT / "artifacts" / "plant" / "m6")
    parser.add_argument("--size", default="960x540")
    args = parser.parse_args(argv)
    w, h = (int(v) for v in args.size.split("x"))
    cfg = load_plant_config()
    model = PlantModel(cfg)
    full = model.initial_state()
    tripped = model.apply(full, ReactorTrip(reason="manual"))
    for _ in range(round(20.0 / cfg.runtime.time_step_s)):
        tripped = model.step(tripped, cfg.runtime.time_step_s)
    view = PlantView3D()
    t0 = time.perf_counter()
    view.open("offscreen", (w, h), work_dir=Path(tempfile.mkdtemp(prefix="radtherm-m6-")))
    print(f"open + world build: {time.perf_counter() - t0:.2f} s; {view.world.counts}")
    args.out.mkdir(parents=True, exist_ok=True)
    try:
        for case, state in (("full_power", full), ("tripped_20s", tripped)):
            for zone in ZONES:
                view.set_zone(zone)
                view.update(state)
                for _ in range(FRAMES):
                    view.step()
                path = view.screenshot(args.out / f"{zone}_{case}.png")
                stats = view.stats()
                print(f"{case:12s} {zone:13s} p50 {stats.p50_ms:6.1f} ms  -> {path.name}")
    finally:
        view.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
