# ADR-0004: Panda3D for the plant world, embedded in the Qt window

- **Status:** Accepted after the M1 spike (2026-12-07; `artifacts/plant/m1_spike.md`)
- **Date:** 2026-12-07

## Context

The plant world needs:

- a site-to-rod scene with instancing (193 assemblies, 264 rods each), LODs, PBR materials,
  shadows and first-person navigation;
- a frame rate that is acceptable on an integrated GPU.

PyVista / VTK (used by the v1 rod scene) is a scientific visualization toolkit. It is not built
for walkable game-like worlds, instancing at this scale or real-time navigation.

## Decision

- Use **Panda3D** (with `panda3d-simplepbr` and `panda3d-gltf`) for the plant world, in the
  `[plant]` extra.
- The renderer lives in `radtherm.plant3d`, which never imports Qt.
- The Qt side (`interface/plant/plant_view.py`) embeds it:
  - it opens a Panda3D window parented to a native child widget (`WindowProperties.setParentWindow(int(widget.winId()))`);
  - a `QTimer` drives Panda3D's task manager at about 60 Hz;
  - Qt does not draw into that widget.
- **Fallback:** if embedding fails on a machine, the plant world opens in a separate Panda3D
  window that reads the same state bus.
- **Off-screen:** tests and screenshots use Panda3D's off-screen buffer (`window-type offscreen`).
- PyVista keeps the v1 rod views. Level 5 ("Enter fuel rod") hands off to it. No widget ever
  hosts two engines.

## Consequences

- Two OpenGL engines run in one process, but never in the same widget. The M1 spike tests both
  together.
- The frozen build must bundle Panda3D's plugins (`libpandagl`, `p3headlessgl` where
  available), the simplepbr shaders and the generated assets.

## Spike results (M1, Intel Iris Xe, Windows 11)

- Embedding in the real main window works on the first try, next to the v1 VTK views; five
  VTK ⇄ Panda3D tab switches ran without error. The separate-window fallback works too.
- **Windows DLL conflict found and fixed.** Panda3D wheels ship `MSVCP140.dll` 14.0, which crashes
  Qt 6 if it loads first. `plant3d/runtime_dlls.py` loads the newer runtime (PySide6's) first.
  The frozen build must keep the newer copy (M10).
- **On-screen views are never read back.** OpenGL leaves the pixels of a covered window
  undefined; on this machine such a read returned other screen content. Every image (tests,
  reports, the Qt mirror, the tour MP4) comes from an off-screen buffer.
- Re-entrancy: an embedded window pumps Windows messages during its frame, which can fire the Qt
  frame timer again. `Engine.step` ignores nested calls.
- On Qt's `offscreen` platform (tests, CI) the tab uses **mirror** mode: an off-screen buffer
  copied into a `QLabel` each frame.
