"""Phase 10 render gallery: every 3D view at every quality level (default ``artifacts/phase-10/``).

Usage::

    python scripts/phase10_render_gallery.py [--out DIR] [--quick]

For the reference case's steady result it writes ``<view>_<quality>.png`` for each view in
:data:`VIEWS` and each quality level (HIGH, MEDIUM, LOW). ``--quick`` renders LOW only, at a
small window size (used by the integration test). The quality actually used is printed: GPU
detection may lower a level, and then the file name still carries the requested level.
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

import pyvista as pv

from radtherm.config import load_preset
from radtherm.solver.steady import solve_steady
from radtherm.visualization.camera import CameraPreset
from radtherm.visualization.reactor_3d import ChannelScene, ColorMode
from radtherm.visualization.scene.quality import QualityLevel

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "artifacts" / "phase-10"
WINDOW_SIZE = (1600, 1200)
QUICK_WINDOW_SIZE = (320, 240)
SLICE_FRACTION = 0.5
"""The top view's slice sits at this fraction of the heated length."""


def _set(
    scene: ChannelScene,
    *,
    mode: ColorMode = ColorMode.THERMAL,
    cutaway: bool = False,
    exploded: bool = False,
    assembly: bool = False,
    blueprint: bool = False,
    slice_fraction: float | None = None,
    camera: CameraPreset = CameraPreset.ISOMETRIC,
) -> None:
    """Put ``scene`` in one gallery state (each view sets every toggle)."""
    scene.mode = mode
    scene.cutaway = cutaway
    scene.exploded = exploded
    scene.assembly = assembly
    scene.set_blueprint(blueprint)  # rebuilds once with all the toggles above
    length = scene.case.geometry.heated_length_m
    scene.set_slice(None if slice_fraction is None else slice_fraction * length)
    scene.camera_to(camera)


VIEWS: dict[str, Callable[[ChannelScene], None]] = {
    "thermal_isometric": lambda s: _set(s),
    "thermal_cutaway": lambda s: _set(s, cutaway=True),
    "realistic_cutaway": lambda s: _set(s, mode=ColorMode.REALISTIC, cutaway=True),
    "glow_cutaway": lambda s: _set(s, mode=ColorMode.GLOW, cutaway=True),
    "gap_close_up": lambda s: _set(s, cutaway=True, camera=CameraPreset.GAP_CLOSE_UP),
    "exploded": lambda s: _set(s, exploded=True),
    "top_section": lambda s: _set(s, slice_fraction=SLICE_FRACTION, camera=CameraPreset.TOP),
    "side_elevation": lambda s: _set(s, cutaway=True, camera=CameraPreset.SIDE),
    "assembly_context": lambda s: _set(s, assembly=True, camera=CameraPreset.ASSEMBLY),
    "blueprint_3d": lambda s: _set(s, blueprint=True, cutaway=True),
}
"""Gallery views, in render order."""


def gallery(out: Path, *, quick: bool = False) -> list[Path]:
    """Render every view at every quality level (LOW only when ``quick``); return the paths."""
    out.mkdir(parents=True, exist_ok=True)
    result = solve_steady(load_preset("pwr_reference"))
    levels = [QualityLevel.LOW] if quick else list(QualityLevel)
    window = QUICK_WINDOW_SIZE if quick else WINDOW_SIZE
    written: list[Path] = []
    for level in levels:
        plotter = pv.Plotter(off_screen=True, window_size=list(window))
        try:
            scene = ChannelScene(plotter, result, quality=level)
            print(f"requested {level.value}: using {scene.quality.value}")
            for name, show in VIEWS.items():
                show(scene)
                path = out / f"{name}_{level.value}.png"
                scene.screenshot(path)
                written.append(path)
        finally:
            plotter.close()
    return written


def main(argv: Sequence[str] | None = None) -> int:
    """Render the gallery and print the files; return the exit code."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--quick", action="store_true", help="LOW only, small window")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING)
    for path in gallery(args.out, quick=args.quick):
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
