"""M1 spike of the Power Plant add-on: Panda3D embedded in the RADTHERM window, next to VTK.

Run from the repository root on a desktop session (not ``QT_QPA_PLATFORM=offscreen``):

    python scripts/plant_spike.py

What it checks, on the real main window (settings in a temporary file):

1. the v1 3D View tab (VTK / pyvistaqt) renders;
2. the Power Plant tab embeds Panda3D in a native child widget (falls back to mirror mode if not),
   with simplepbr, shadows, a generated .glb and 1 000 instanced rods; frame times are measured;
3. switching back and forth between the VTK tab and the Panda3D tab (two GL engines, one process);
4. an off-screen Panda3D buffer at the same size, for comparison;
5. the separate-window fallback opens and renders.

Writes ``artifacts/plant/m1_spike.md`` and PNGs rendered by Panda3D itself (its own buffer, never
the desktop).
"""

from __future__ import annotations

import os
import platform
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "artifacts" / "plant"
FRAMES = 300
SIZE = (1280, 720)


def _pump(app: object, seconds: float) -> None:
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        app.processEvents()  # type: ignore[attr-defined]
        time.sleep(0.005)


def _frames(app: object, tab: object, n: int) -> tuple[float, float]:
    tab.view3d._engine.reset_stats()  # type: ignore[attr-defined]
    tab.timer.stop()  # type: ignore[attr-defined]
    for _ in range(n + 1):
        tab._tick()  # type: ignore[attr-defined]
        app.processEvents()  # type: ignore[attr-defined]
    stats = tab.view3d.stats()  # type: ignore[attr-defined]
    tab.timer.start()  # type: ignore[attr-defined]
    return stats.p50_ms, stats.p95_ms


def main() -> int:
    if os.environ.get("QT_QPA_PLATFORM") in ("offscreen", "minimal"):
        print("run on the native platform (unset QT_QPA_PLATFORM)", file=sys.stderr)
        return 2
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    os.environ["RADTHERM_SETTINGS_FILE"] = str(Path(tempfile.mkdtemp()) / "radtherm-gui.ini")
    OUT.mkdir(parents=True, exist_ok=True)
    from radtherm.app import create_app, create_window
    from radtherm.services.plant_service import PlantView3D

    lines = ["# M1 spike — Panda3D in the RADTHERM window", ""]
    lines.append(
        f"Measured {time.strftime('%Y-%m-%d %H:%M')} on {platform.platform()}, "
        f"Python {platform.python_version()}."
    )
    app = create_app([])
    win = create_window()
    win.resize(SIZE[0] + 420, SIZE[1] + 220)
    win.show()
    _pump(app, 1.0)
    win.start_run("steady")
    _pump(app, 3.0)

    rows: list[tuple[str, str]] = []
    win.results.setCurrentWidget(win.viewer)
    _pump(app, 3.0)
    rows.append(("v1 3D View (VTK) interactive", str(bool(win.viewer.host.interactive))))

    tab = win.plant
    t0 = time.perf_counter()
    win.results.setCurrentWidget(tab)
    while tab.mode is None and time.perf_counter() - t0 < 60:
        _pump(app, 0.05)
    rows.append(("Power Plant tab mode", str(tab.mode)))
    rows.append(("Embedding failure (if any)", tab.failure or "none"))
    rows.append(("Time to first 3D frame (scene build incl.)", f"{time.perf_counter() - t0:.2f} s"))
    info = tab.view3d.info
    if info is None:
        print("3D view did not open:", tab.failure, file=sys.stderr)
        return 1
    rows += [
        ("Renderer", info.renderer),
        ("OpenGL", info.gl_version),
        ("3D view size", f"{info.size[0]} × {info.size[1]} px"),
        ("simplepbr / shadows", f"{info.pbr} / {info.shadows}"),
        ("Instanced rods", str(tab.view3d.instances)),
    ]
    _pump(app, 1.0)
    from radtherm.plant3d.engine import get_engine

    pwin = get_engine().base.win
    rows.append(
        (
            "Embedded Panda3D window valid / active / parent handle set",
            f"{pwin.isValid()} / {pwin.isActive()} / "
            f"{pwin.getProperties().getParentWindow() is not None}",
        )
    )
    p50, p95 = _frames(app, tab, FRAMES)
    rows.append(
        (
            f"Embedded frame time, {FRAMES} frames",
            f"p50 {p50:.1f} ms ({1000 / p50:.0f} fps), p95 {p95:.1f} ms",
        )
    )

    switches = 0
    for _ in range(5):
        win.results.setCurrentWidget(win.viewer)
        _pump(app, 0.5)
        win.results.setCurrentWidget(tab)
        _pump(app, 0.5)
        switches += 1
    p50b, p95b = _frames(app, tab, 120)
    rows.append(("VTK ⇄ Panda3D tab switches without error", str(switches)))
    rows.append(("Frame time after the switches", f"p50 {p50b:.1f} ms, p95 {p95b:.1f} ms"))

    tab.stop()
    off = PlantView3D()
    off.open("offscreen", info.size)
    for _ in range(FRAMES + 1):
        off.step()
    stats = off.stats()
    assert stats is not None
    rows.append(
        (
            f"Off-screen frame time, same size, {FRAMES} frames",
            f"p50 {stats.p50_ms:.1f} ms, p95 {stats.p95_ms:.1f} ms",
        )
    )
    off.screenshot(OUT / "m1_spike_offscreen.png")
    off.close()

    ok = tab.start("window")
    for _ in range(30):
        tab._tick()
        _pump(app, 0.01)
    rows.append(("Separate-window fallback opens and renders", str(ok and tab.mode == "window")))
    tab.stop()

    lines += ["", "| Check | Result |", "|---|---|"]
    lines += [f"| {a} | {b} |" for a, b in rows]
    lines += [
        "",
        "Frame times are wall time per frame driven back-to-back (no vsync, no 16 ms timer wait),",
        "with the M1 placeholder scene (ground, containment and tower lathes, turbine hall box,",
        "1 000 instanced rods, one shadow-casting sun, simplepbr, 4× MSAA). They are not the",
        "M10 performance budget measurements, which use the full plant scene.",
        "",
        "Image: `m1_spike_offscreen.png` (Panda3D's off-screen buffer). On-screen views are never",
        "read back: OpenGL leaves covered pixels undefined, and on Windows such a read returned",
        "other screen content in a first attempt (those images were deleted). So this report",
        "shows that the embedded and separate-window views open and run frames without errors,",
        "but it has **no image of them**. Visual confirmation needs a person looking at the tab.",
    ]
    (OUT / "m1_spike.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    win.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
