"""Render a turntable gallery of every plant asset off-screen (Panda3D + simplepbr).

Usage::

    python tools/assets/gallery.py [--out artifacts/plant/m5] [--size 320]

Writes ``<id>_turntable.png`` (8 views around the asset, LOD0), ``<id>_lods.png`` (LOD0 / 1 / 2
side by side, same view) and ``gallery.png`` (one tile per asset). Only off-screen buffers are
read back; no on-screen window is opened.
"""

from __future__ import annotations

import argparse
import math
import sys
import tempfile
from pathlib import Path

import numpy as np

from radtherm.plant3d.assets import build_assets
from radtherm.plant3d.engine import get_engine

ROOT = Path(__file__).resolve().parents[2]
VIEWS = 8
ELEVATION_DEG = 22.0
FRAMES_TO_SETTLE = 3


def _frame(engine: object, node: object, size: int, heading_deg: float) -> np.ndarray:
    """Point the camera at ``node`` from ``heading_deg`` and render one off-screen frame."""
    base = engine.base  # type: ignore[attr-defined]
    lo, hi = node.getTightBounds()  # type: ignore[attr-defined]
    centre = (lo + hi) * 0.5
    radius = max((hi - lo).length() * 0.5, 0.01)
    fov = base.camLens.getFov()[0]
    dist = radius / math.sin(math.radians(fov / 2.0)) * 1.05
    h, e = math.radians(heading_deg), math.radians(ELEVATION_DEG)
    base.cam.setPos(
        centre.x + dist * math.cos(e) * math.sin(h),
        centre.y - dist * math.cos(e) * math.cos(h),
        centre.z + dist * math.sin(e),
    )
    base.cam.lookAt(centre)
    base.camLens.setNearFar(dist / 200.0, dist * 4.0)
    for _ in range(FRAMES_TO_SETTLE):
        engine.step()  # type: ignore[attr-defined]
    return engine.frame_rgb()  # type: ignore[attr-defined,no-any-return]


def main(argv: list[str] | None = None) -> int:
    """Render the gallery; return a process exit code."""
    import imageio.v3 as iio
    from panda3d.core import AmbientLight, DirectionalLight, Filename

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=ROOT / "artifacts" / "plant" / "m5")
    parser.add_argument("--size", type=int, default=320)
    args = parser.parse_args(argv)
    work = Path(tempfile.mkdtemp(prefix="radtherm-assets-"))
    built = build_assets(work)
    engine = get_engine()
    engine.open("offscreen", (args.size, args.size), pbr=True, shadows=False)
    base = engine.base
    base.setBackgroundColor(0.78, 0.82, 0.86, 1.0)
    sun = DirectionalLight("sun")
    sun.setColor((3.2, 3.1, 2.9, 1.0))
    sun_np = base.render.attachNewNode(sun)
    sun_np.setHpr(30.0, -50.0, 0.0)
    base.render.setLight(sun_np)
    amb = AmbientLight("ambient")
    amb.setColor((0.35, 0.37, 0.40, 1.0))
    base.render.setLight(base.render.attachNewNode(amb))
    args.out.mkdir(parents=True, exist_ok=True)
    tiles = []
    try:
        for b in built:
            model = base.loader.loadModel(Filename.fromOsSpecific(str(b.path)), noCache=True)
            groups = [model.find(f"**/lod{i}") for i in range(3)]
            for g in groups[1:]:
                g.hide()
            model.reparentTo(base.render)
            views = [_frame(engine, groups[0], args.size, 360.0 * k / VIEWS) for k in range(VIEWS)]
            sheet = np.vstack([np.hstack(views[:4]), np.hstack(views[4:])])
            iio.imwrite(args.out / f"{b.entry.id}_turntable.png", sheet)
            lods = []
            for i, g in enumerate(groups):
                for j, other in enumerate(groups):
                    other.show() if j == i else other.hide()
                lods.append(_frame(engine, groups[0] if i == 0 else g, args.size, 35.0))
            iio.imwrite(args.out / f"{b.entry.id}_lods.png", np.hstack(lods))
            tiles.append(views[1])
            model.removeNode()
            print(f"{b.entry.id}: {b.triangles}")
    finally:
        engine.close()
    cols = 6
    blank = np.full_like(tiles[0], 255)
    while len(tiles) % cols:
        tiles.append(blank)
    rows = [np.hstack(tiles[r * cols : (r + 1) * cols]) for r in range(len(tiles) // cols)]
    iio.imwrite(args.out / "gallery.png", np.vstack(rows))
    print(f"gallery written to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
