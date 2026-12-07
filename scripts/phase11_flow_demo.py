"""Phase 11 flow demo: ride video, flow-step GIF, tour stills, schematic and fps table.

Usage::

    python scripts/phase11_flow_demo.py [--out DIR] [--quick]

Writes to ``artifacts/phase-11/`` by default:

- ``ride_the_flow.mp4``: one particle's ride through the channel, 1280 × 720, 30 fps, at 0.05×
  (long enough for one full transit of the reference case);
- ``flow_step.gif``: a mass-flow step transient (×0.85) seen from the side, in real time;
- ``tour_<n>_<stop>.png``: the four guided-tour stops;
- ``schematic.png``: the 2D flow schematic;
- ``fps.md``: median frame time (particle update + render) over the benchmark frames, for each
  quality level, with and without trails.

``--quick`` uses small windows and a few frames (used by the integration test). All numbers are
measured off-screen on this machine; this is a visualization of the 1D model, not CFD.
"""

from __future__ import annotations

import argparse
import logging
import math
import statistics
import sys
import time
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pyvista as pv
from numpy.typing import NDArray

from radtherm.config import load_preset
from radtherm.domain.results import SteadyResult
from radtherm.solver.steady import solve_steady
from radtherm.solver.transient import solve_transient
from radtherm.validation.suite import with_values
from radtherm.visualization.camera import CameraPreset
from radtherm.visualization.camera.guided_tour import GuidedTour
from radtherm.visualization.camera.ride_the_flow import RideTheFlow
from radtherm.visualization.flow.particles import ParticleSettings
from radtherm.visualization.flow.schematic_2d import FlowSchematic
from radtherm.visualization.flow_visualization import DEFAULT_SPEED, FRAME_DT_S, FlowAnimation
from radtherm.visualization.reactor_3d import ChannelScene
from radtherm.visualization.recording import Recorder, capture_frame
from radtherm.visualization.scene.quality import QualityLevel
from radtherm.visualization.style import save_png

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "artifacts" / "phase-11"
VIDEO_SIZE = (1280, 720)
GIF_DOWNSAMPLE = 2
"""The GIF is rendered at VIDEO_SIZE (where the on-screen text fits) and block-averaged by this."""
QUICK_SIZE = (320, 180)
BENCH_SIZE = (1280, 720)
BENCH_FRAMES = 100
BENCH_WARMUP = 5
QUICK_FRAMES = 4
GIF_SECONDS = 4.0
FLOW_STEP = {"kind": "mass_flow_step", "time_s": 1.0, "flow_factor": 0.85}
FLOW_STEP_NUMERICS = {"numerics.end_time_s": GIF_SECONDS, "numerics.time_step_s": 0.1}
QUICK_MESH = {"numerics.n_axial": 10, "numerics.n_radial_fuel": 6, "numerics.n_radial_clad": 4}


def _downsample(frame: NDArray[np.uint8], k: int) -> NDArray[np.uint8]:
    """Average k × k pixel blocks (keeps on-screen text legible in a smaller GIF)."""
    h, w = (frame.shape[0] // k) * k, (frame.shape[1] // k) * k
    blocks = frame[:h, :w].reshape(h // k, k, w // k, k, -1).astype(np.float64)
    return np.asarray(np.rint(blocks.mean(axis=(1, 3))), dtype=np.uint8)


def _ride_video(result: SteadyResult, out: Path, *, quick: bool) -> Path:
    """MP4 of one transit, riding the default particle."""
    size = QUICK_SIZE if quick else VIDEO_SIZE
    plotter = pv.Plotter(off_screen=True, window_size=list(size))
    path = out / "ride_the_flow.mp4"
    try:
        scene = ChannelScene(plotter, result, quality=QualityLevel.MEDIUM)
        scene.set_cutaway(True)
        anim = FlowAnimation(scene, ParticleSettings(), speed=DEFAULT_SPEED)
        ride = RideTheFlow(anim)
        ride.attach()
        transit = anim.snapshot.transit_time_s
        n = QUICK_FRAMES if quick else math.ceil(transit / (DEFAULT_SPEED * FRAME_DT_S))
        with Recorder(path) as rec:
            for _ in range(n):
                anim.step()
                rec.add_frame(capture_frame(plotter))
        print(f"ride: {n} frames, transit {transit:.4f} s at {DEFAULT_SPEED}× -> {path.name}")
        ride.release()
    finally:
        plotter.close()
    return path


def _flow_step_gif(out: Path, *, quick: bool) -> Path:
    """GIF of the mass-flow step transient, side view, real time."""
    changes = {**FLOW_STEP_NUMERICS, **(QUICK_MESH if quick else {})}
    case = with_values(load_preset("pwr_reference"), scenario=FLOW_STEP, **changes)
    result = solve_transient(case)
    size = QUICK_SIZE if quick else VIDEO_SIZE
    plotter = pv.Plotter(off_screen=True, window_size=list(size))
    path = out / "flow_step.gif"
    try:
        scene = ChannelScene(plotter, result, quality=QualityLevel.LOW, time_s=0.0)
        scene.set_cutaway(True)
        anim = FlowAnimation(scene, ParticleSettings(), speed=1.0, loop=False)
        scene.camera_to(CameraPreset.SIDE)
        n = QUICK_FRAMES if quick else round(GIF_SECONDS / FRAME_DT_S)
        with Recorder(path) as rec:
            for _ in range(n):
                anim.step()
                rec.add_frame(_downsample(capture_frame(plotter), GIF_DOWNSAMPLE))
        print(f"flow step: {n} frames -> {path.name}")
    finally:
        plotter.close()
    return path


def _tour(result: SteadyResult, out: Path, *, quick: bool) -> list[Path]:
    size = QUICK_SIZE if quick else VIDEO_SIZE
    plotter = pv.Plotter(off_screen=True, window_size=list(size))
    paths: list[Path] = []
    try:
        scene = ChannelScene(plotter, result, quality=QualityLevel.MEDIUM)
        scene.set_cutaway(True)
        tour = GuidedTour(scene)
        for k, stop in enumerate(tour.stops):
            tour.show(k)
            path = out / f"tour_{k}_{stop.name.replace(' ', '_')}.png"
            scene.screenshot(path)
            paths.append(path)
            print(f"tour {k}: {stop.caption}")
    finally:
        plotter.close()
    return paths


def _schematic(result: SteadyResult, out: Path) -> Path:
    schematic = FlowSchematic(result)
    schematic.draw_frame(0.0)
    return save_png(schematic.figure, out / "schematic.png")


def _benchmark(result: SteadyResult, out: Path, *, quick: bool) -> Path:
    """Median frame time (update + render) per quality level, with and without trails."""
    levels = [QualityLevel.LOW] if quick else list(QualityLevel)
    frames = QUICK_FRAMES if quick else BENCH_FRAMES
    size = QUICK_SIZE if quick else BENCH_SIZE
    settings = ParticleSettings()
    rows = []
    for level in levels:
        for trails in (False, True):
            plotter = pv.Plotter(off_screen=True, window_size=list(size))
            try:
                scene = ChannelScene(plotter, result, quality=level)
                scene.set_cutaway(True)
                scene.camera_to(CameraPreset.ISOMETRIC)
                anim = FlowAnimation(scene, settings, trails=trails)
                times = []
                for k in range(frames + BENCH_WARMUP):
                    t0 = time.perf_counter()
                    anim.step()
                    plotter.ren_win.Render()
                    if k >= BENCH_WARMUP:
                        times.append(time.perf_counter() - t0)
                median = statistics.median(times)
                rows.append(
                    f"| {level.value} | {scene.quality.value} | {'on' if trails else 'off'} | "
                    f"{median * 1e3:.2f} | {1.0 / median:.1f} |"
                )
            finally:
                plotter.close()
    path = out / "fps.md"
    path.write_text(
        "# Phase 11 — flow animation frame rate (measured off-screen)\n\n"
        f"{settings.count} particles, window {size[0]} × {size[1]}, cutaway, isometric view, "
        f"median over {frames} frames after {BENCH_WARMUP} warm-up frames "
        "(particle update + render).\n\n"
        "| Requested quality | Used | Trails | Median frame time (ms) | fps |\n"
        "|---|---|---|---|---|\n" + "\n".join(rows) + "\n",
        encoding="utf-8",
    )
    print(path.read_text(encoding="utf-8"))
    return path


def demo(out: Path, *, quick: bool = False) -> list[Path]:
    """Write every demo artifact to ``out``; return the paths."""
    out.mkdir(parents=True, exist_ok=True)
    case = load_preset("pwr_reference")
    result = solve_steady(with_values(case, **QUICK_MESH) if quick else case)
    paths = [_ride_video(result, out, quick=quick), _flow_step_gif(out, quick=quick)]
    paths += _tour(result, out, quick=quick)
    paths.append(_schematic(result, out))
    paths.append(_benchmark(result, out, quick=quick))
    return paths


def main(argv: Sequence[str] | None = None) -> int:
    """Run the demo and print the files; return the exit code."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--quick", action="store_true", help="small windows, few frames")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING)
    for path in demo(args.out, quick=args.quick):
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
