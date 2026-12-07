"""Phase 13 profiling pass: cProfile of the main user-facing tasks.

Usage::

    python scripts/profile_hotspots.py [--out DIR]

For each task, writes ``<task>.txt`` to ``artifacts/phase-13/profile/`` by default. Each file holds
the wall time and the top 25 functions by cumulative time and by total time. The tasks are: the
steady solve, a 100 s transient, the results-folder export, a 3D scene build, a blueprint redraw
and flow-animation frames (off-screen). Timings are
measured on this machine and are indicative only.
"""

from __future__ import annotations

import argparse
import cProfile
import io
import pstats
import sys
import tempfile
import time
from collections.abc import Callable, Sequence
from pathlib import Path

import pyvista as pv

from radtherm.services.export_service import ExportService
from radtherm.services.parameters import case_values, validate
from radtherm.services.presets import PresetService
from radtherm.services.simulation_service import SimulationService
from radtherm.services.types import RadthermCase, SteadyResult, TransientResult
from radtherm.visualization.blueprint import THEMES
from radtherm.visualization.blueprint.sheets import longitudinal_section_sheet
from radtherm.visualization.flow.particles import ParticleSettings
from radtherm.visualization.flow_visualization import FlowAnimation
from radtherm.visualization.reactor_3d import ChannelScene

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "artifacts" / "phase-13" / "profile"
TOP_N = 25
FLOW_FRAMES = 50
WINDOW_SIZE = (1280, 720)
TRANSIENT_100S = {
    "scenario.kind": "power_step",
    "power_step:scenario.time_s": 10.0,
    "power_step:scenario.power_factor": 1.1,
    "numerics.end_time_s": 100.0,
}


def profile(name: str, task: Callable[[], object], out: Path) -> float:
    """Run ``task`` under cProfile, write ``<name>.txt`` and return the wall time in seconds."""
    profiler = cProfile.Profile()
    t0 = time.perf_counter()
    profiler.enable()
    task()
    profiler.disable()
    wall_s = time.perf_counter() - t0
    buffer = io.StringIO()
    buffer.write(f"# {name}: wall time {wall_s:.3f} s (under cProfile)\n\n")
    for key in ("cumulative", "tottime"):
        buffer.write(f"## top {TOP_N} by {key}\n")
        pstats.Stats(profiler, stream=buffer).strip_dirs().sort_stats(key).print_stats(TOP_N)
    (out / f"{name}.txt").write_text(buffer.getvalue(), encoding="utf-8")
    print(f"{name:<20} {wall_s:8.3f} s")
    return wall_s


def transient_case(base: RadthermCase) -> RadthermCase:
    """The reference case with a 100 s power step, built through the GUI's validation path."""
    case = validate(case_values(base) | TRANSIENT_100S, base).case
    if case is None:
        raise SystemExit("the 100 s transient case did not validate")
    return case


def flow_frames(result: SteadyResult) -> None:
    """Build an off-screen scene and render FLOW_FRAMES animation frames."""
    plotter = pv.Plotter(off_screen=True, window_size=list(WINDOW_SIZE))
    try:
        scene = ChannelScene(plotter, result)
        anim = FlowAnimation(scene, ParticleSettings())
        for _ in range(FLOW_FRAMES):
            anim.step()
            plotter.ren_win.Render()
    finally:
        plotter.close()


def scene_build(result: SteadyResult) -> None:
    """Build and render one 3D channel scene off-screen."""
    plotter = pv.Plotter(off_screen=True, window_size=list(WINDOW_SIZE))
    try:
        ChannelScene(plotter, result)
        plotter.ren_win.Render()
    finally:
        plotter.close()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)
    out: Path = args.out
    out.mkdir(parents=True, exist_ok=True)

    service = SimulationService()
    base = PresetService().load("pwr_reference")
    steady: list[SteadyResult] = []
    transient: list[TransientResult] = []

    def run_steady() -> None:
        result = service.run(base, "steady")
        assert isinstance(result, SteadyResult)
        steady.append(result)

    def run_transient() -> None:
        result = service.run(transient_case(base), "transient")
        assert isinstance(result, TransientResult)
        transient.append(result)

    profile("steady_solve", run_steady, out)
    profile("transient_100s", run_transient, out)
    with tempfile.TemporaryDirectory() as tmp:
        profile("results_export", lambda: ExportService().results_folder(transient[0], tmp), out)
    profile("scene_build_3d", lambda: scene_build(steady[0]), out)
    profile(
        "blueprint_redraw",
        lambda: longitudinal_section_sheet(
            base, theme=next(iter(THEMES.values())), result=steady[0], overlay=True
        ),
        out,
    )
    profile("flow_frames", lambda: flow_frames(steady[0]), out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
