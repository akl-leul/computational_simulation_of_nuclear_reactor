# ADR-0004: Panda3D for the plant world, embedded in the Qt window

- **Status:** Proposed. Accepted or revised after the M1 spike (`artifacts/plant/m1_spike.md`).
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
