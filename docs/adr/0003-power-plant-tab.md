# ADR-0003: a seventh "Power Plant" tab and `Ctrl+7`

- **Status:** Accepted (v2.0 Power Plant add-on, GO 2026-12-07)
- **Date:** 2026-12-07

## Context

The v1 main window has six tabs (Summary, 2D Plots, Blueprint, 3D View, Flow / Ride the Flow,
Data Table), switched with `Ctrl+1…6` from the shortcut table in `interface/shortcuts.py`. The
Power Plant add-on needs its own workspace: the 3D plant, the operator console, the annunciator
and the trends.

## Decision

- Add a seventh tab, **"Power Plant"**, after Data Table. It holds `interface/plant/plant_view.py`.
- Add `Ctrl+7` to the shortcut table, which drives the menus and the F1 dialog.
- Add a **Plant** menu.
- `MainWindow.closeEvent` stops the plant runtime.
- Without the `[plant]` extra (Panda3D not installed), the tab shows an explanation instead of
  the 3D view. The v1 features are unaffected.

## Consequences

Two existing tests change, and only in these points:

- `tests/gui/test_main_window.py`: the expected tab-name list gains "Power Plant";
- the shortcut test: the tab range `Ctrl+1…6` becomes `Ctrl+1…7`.

Everything else in v1 stays as it is.
