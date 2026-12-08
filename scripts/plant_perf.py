"""Measure the Power Plant performance budgets (PLAN §7) and write artifacts/plant/perf.md.

Usage::

    python scripts/plant_perf.py [--size 1920x1080] [--frames 150] [--out PATH]

Measured on this machine only, with nothing else heavy running:

* 3D frame times (p50 / p95) per zone and quality, rendered to an **off-screen** buffer of the
  given size (no presentation to a screen; an embedded window adds the swap);
* scene load (``PlantView3D.open``) with cached assets, and a cold asset build into a temp dir;
* process memory (Windows working set) with the plant world open and the plant session running;
* physics worker cost at 10× (plant steps per wall frame × time per step);
* one hot-rod chunk (1 s of plant time) through the v1 solver.

The assets are built into a temporary folder: the user's cache is never touched.
"""

from __future__ import annotations

import argparse
import ctypes
import os
import platform
import statistics
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

import numpy as np

import radtherm.plant3d.assets as assets_module
from radtherm.plant.config import load_plant_config
from radtherm.plant.hot_channel import BoundarySample, HotChannelAdapter
from radtherm.plant.model import PlantModel
from radtherm.plant3d.quality import QUALITY_NAMES
from radtherm.services.plant_service import ZONES, PlantSession, PlantView3D
from radtherm.version import __version__

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "artifacts" / "plant" / "perf.md"
WARMUP_FRAMES = 20
PHYSICS_STEPS = 2000
TIME_SCALE = 10.0
WALL_FRAME_S = 1.0 / 60.0
BUDGET_FPS_LOW = 30.0
BUDGET_P95_MS = 50.0
BUDGET_RAM_GB = 2.0
BUDGET_LOAD_S = 10.0
BUDGET_PHYSICS_MS = 5.0
BUDGET_ROD_MS = 300.0


def working_set_bytes() -> int:
    """Resident memory of this process (Windows working set; ru_maxrss elsewhere)."""
    if sys.platform == "win32":

        class Counters(ctypes.Structure):
            _fields_ = [
                ("cb", ctypes.c_ulong),
                ("PageFaultCount", ctypes.c_ulong),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        c = Counters()
        c.cb = ctypes.sizeof(Counters)
        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        psapi = ctypes.windll.psapi  # type: ignore[attr-defined]
        # a HANDLE is pointer-sized: undeclared, ctypes would pass it as a 32-bit int
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
        psapi.GetProcessMemoryInfo.restype = ctypes.c_int
        if not psapi.GetProcessMemoryInfo(kernel32.GetCurrentProcess(), ctypes.byref(c), c.cb):
            raise OSError(ctypes.get_last_error(), "GetProcessMemoryInfo failed")
        return int(c.WorkingSetSize)
    import resource

    return int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) * 1024


def frame_times(view: PlantView3D, frames: int) -> tuple[float, float]:
    """(p50, p95) wall time per frame (ms), measured around ``step`` (render + readback-free)."""
    for _ in range(WARMUP_FRAMES):
        view.step()
    times = []
    for _ in range(frames):
        t0 = time.perf_counter()
        view.step()
        times.append((time.perf_counter() - t0) * 1000.0)
    return float(np.percentile(times, 50)), float(np.percentile(times, 95))


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):  # a cp1252 console cannot print "≥"
        sys.stdout.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--size", default="1920x1080")
    parser.add_argument("--frames", type=int, default=150)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    width, height = (int(v) for v in args.size.lower().split("x"))
    work = Path(tempfile.mkdtemp(prefix="radtherm-perf-"))
    assets_module.default_asset_dir = lambda: work / "cache"  # never the user's cache

    t0 = time.perf_counter()
    assets_module.ensure_assets(work / "assets")
    cold_build_s = time.perf_counter() - t0

    rss_before = working_set_bytes()
    view = PlantView3D()
    rows: list[str] = []
    loads: dict[str, float] = {}
    worst_low_p95 = 0.0
    low_fps: list[float] = []
    renderer = ""
    rss_open = 0
    for quality in QUALITY_NAMES:
        t0 = time.perf_counter()
        info = view.open("offscreen", (width, height), work_dir=work, quality=quality)
        loads[quality] = time.perf_counter() - t0
        renderer = info.renderer
        session = PlantSession(view.cfg, hot_rod=True)
        session.start()
        try:
            for zone in ZONES:
                view.set_zone(zone)
                view.update(session.latest())
                p50, p95 = frame_times(view, args.frames)
                fps = 1000.0 / p50
                rows.append(f"| {quality} | {zone} | {p50:.1f} | {p95:.1f} | {fps:.0f} |")
                if quality == "low":
                    low_fps.append(fps)
                    worst_low_p95 = max(worst_low_p95, p95)
            rss_open = max(rss_open, working_set_bytes())
        finally:
            session.stop()
        view.close()

    cfg = load_plant_config()
    model = PlantModel(cfg)
    s = model.initial_state()
    t0 = time.perf_counter()
    for _ in range(PHYSICS_STEPS):
        s = model.step(s, cfg.runtime.time_step_s)
    step_ms = (time.perf_counter() - t0) * 1000.0 / PHYSICS_STEPS
    steps_per_frame = TIME_SCALE * WALL_FRAME_S / cfg.runtime.time_step_s
    physics_ms = step_ms * steps_per_frame

    adapter = HotChannelAdapter(cfg)
    samples = [
        BoundarySample(t, 1.0, 1.0, cfg.cold_leg_temperature_K)
        for t in np.linspace(0.0, cfg.hot_channel.chunk_s, 51)
    ]
    rod_ms = []
    for _ in range(3):
        t0 = time.perf_counter()
        adapter.advance(samples)
        rod_ms.append((time.perf_counter() - t0) * 1000.0)
    rod = statistics.median(rod_ms)

    def mark(ok: bool) -> str:
        return "✅" if ok else "❌"

    min_low = min(low_fps)
    gb = rss_open / 1e9
    worst_load = max(loads.values())
    lines = [
        "# Power Plant performance (PLAN §7)",
        "",
        "> Generated by `scripts/plant_perf.py`. Measured on this machine only.",
        "",
        f"- RADTHERM {__version__}, Python {platform.python_version()}, {platform.platform()}",
        f"- GPU: {renderer}; {os.cpu_count()} logical CPUs; {date.today().isoformat()}",
        f"- Frames: {args.frames} per zone after {WARMUP_FRAMES} warm-up frames, rendered to an",
        f"  **off-screen** {width}×{height} buffer (an embedded window adds the buffer swap).",
        "",
        "## Budgets",
        "",
        "| Item | Budget | Measured | Pass |",
        "|---|---|---|---|",
        f"| fps, Low, {width}×{height} (worst zone, p50) | ≥ {BUDGET_FPS_LOW:.0f} | "
        f"{min_low:.0f} | {mark(min_low >= BUDGET_FPS_LOW)} |",
        f"| p95 frame, Low (worst zone) | ≤ {BUDGET_P95_MS:.0f} ms | {worst_low_p95:.1f} ms | "
        f"{mark(worst_low_p95 <= BUDGET_P95_MS)} |",
        "| fps, Medium | reported | see table | – |",
        "| fps, High, mid-range discrete GPU | ≥ 60 | not measurable here (integrated GPU) | – |",
        f"| RAM (plant world + session, peak working set) | ≤ {BUDGET_RAM_GB:.0f} GB | "
        f"{gb:.2f} GB (before open {rss_before / 1e9:.2f} GB) | {mark(gb <= BUDGET_RAM_GB)} |",
        f"| Scene load (`open`, cached assets; worst quality) | ≤ {BUDGET_LOAD_S:.0f} s | "
        f"{worst_load:.1f} s | {mark(worst_load <= BUDGET_LOAD_S)} |",
        f"| Physics worker at 10× (CPU per 60 Hz wall frame) | ≤ {BUDGET_PHYSICS_MS:.0f} ms | "
        f"{physics_ms:.2f} ms ({steps_per_frame:.1f} steps × {step_ms:.3f} ms) | "
        f"{mark(physics_ms <= BUDGET_PHYSICS_MS)} |",
        f"| Hot-rod chunk (1 s of plant time), median of 3 | ≤ {BUDGET_ROD_MS:.0f} ms | "
        f"{rod:.0f} ms | {mark(rod <= BUDGET_ROD_MS)} |",
        "",
        f"Cold asset build (first start, all assets and LODs): {cold_build_s:.1f} s. Scene load per"
        " quality: " + ", ".join(f"{q} {t:.1f} s" for q, t in loads.items()) + ".",
        "",
        "## Frame times per zone and quality",
        "",
        "| Quality | Zone | p50 (ms) | p95 (ms) | fps (p50) |",
        "|---|---|---|---|---|",
        *rows,
        "",
    ]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
