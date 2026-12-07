"""Phase 12 screenshots on the native Qt platform (real interactive 3D).

Run from the repository root (needs a desktop session, not ``QT_QPA_PLATFORM=offscreen``):

    python scripts/phase12_screenshots.py

Writes one PNG per tab (steady and transient), Ride the Flow with its HUD panel, and the About
dialog to ``artifacts/phase-12/``. Only RADTHERM's own widgets are captured (``QWidget.grab``,
never the desktop); the OpenGL 3D view is painted in from the plotter's own rendered frame.
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
from PySide6.QtCore import QPoint, QRect
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication, QWidget

from radtherm.app import create_app, create_window
from radtherm.interface.main_window import MainWindow
from radtherm.visualization.recording import capture_frame

OUT = Path(__file__).resolve().parents[1] / "artifacts" / "phase-12"
SETTLE_S = 1.0
RUN_TIMEOUT_S = 120.0
TRANSIENT = {
    "scenario.kind": "mass_flow_step",
    "mass_flow_step:scenario.time_s": 5.0,
    "mass_flow_step:scenario.flow_factor": 0.8,
    "numerics.time_step_s": 0.1,
    "numerics.end_time_s": 30.0,
}


def settle(app: QApplication, seconds: float = SETTLE_S) -> None:
    """Process events for ``seconds`` (lets timers, layouts and renders finish)."""
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        app.processEvents()
        time.sleep(0.01)


def grab(app: QApplication, widget: QWidget, name: str, gl: QWidget | None = None) -> Path:
    """Grab ``widget`` (and paint the 3D frame of ``gl``'s plotter over its area)."""
    settle(app)
    pixmap = widget.grab()
    if gl is not None and gl.isVisible():
        frame = np.ascontiguousarray(capture_frame(gl))
        h, w = frame.shape[:2]
        image = QImage(frame.data, w, h, 3 * w, QImage.Format.Format_RGB888)
        top_left = gl.mapTo(widget, QPoint(0, 0))
        painter = QPainter(pixmap)
        painter.drawImage(QRect(top_left, gl.size()), image)
        painter.end()
    path = OUT / name
    pixmap.save(str(path))
    print(f"wrote {path.relative_to(OUT.parents[1])} ({pixmap.width()}x{pixmap.height()})")
    return path


def gl_widget(win: MainWindow) -> QWidget | None:
    """The interactive 3D widget of the current tab, if any."""
    current = win.results.currentWidget()
    for tab in (win.viewer, win.flow):
        if current is tab and tab.host.interactive:
            return tab.host.widget  # type: ignore[no-any-return]
    return None


def run(app: QApplication, win: MainWindow, mode: str) -> None:
    """Start a run and wait for its result."""
    win.time_cursor.set_result(None)
    assert win.start_run(mode) is not None  # type: ignore[arg-type]
    end = time.perf_counter() + RUN_TIMEOUT_S
    while win.time_cursor.result is None:
        if time.perf_counter() > end:
            raise TimeoutError(f"{mode} run did not finish")
        app.processEvents()
    settle(app)


def tabs(app: QApplication, win: MainWindow, prefix: str) -> None:
    """One screenshot per result tab."""
    for index in range(win.results.count()):
        win.results.setCurrentIndex(index)
        slug = win.results.tabText(index).lower().split(" /")[0].replace(" ", "_")
        settle(app, 2.5 if win.results.currentWidget() in (win.viewer, win.flow) else SETTLE_S)
        grab(app, win, f"{prefix}_{index + 1}_{slug}.png", gl_widget(win))


def main() -> int:
    if os.environ.get("QT_QPA_PLATFORM") in ("offscreen", "minimal"):
        print("run on the native platform (unset QT_QPA_PLATFORM)", file=sys.stderr)
        return 2
    OUT.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault(
        "RADTHERM_SETTINGS_FILE", str(Path(tempfile.mkdtemp()) / "radtherm-gui.ini")
    )  # deterministic start, and the user's own settings stay untouched
    app = create_app([])
    win = create_window()
    win.show()
    settle(app)
    grab(app, win, "00_start.png")

    run(app, win, "steady")
    tabs(app, win, "steady")

    win.results.setCurrentWidget(win.flow)
    win.flow.toggle_play()
    settle(app, 2.0)
    win.flow.ride_button.click()
    settle(app, 2.0)
    grab(app, win, "steady_ride_the_flow.png", gl_widget(win))
    win.flow.ride_button.click()
    win.flow.toggle_play()

    for key, value in TRANSIENT.items():
        win.panel.set_value(key, value)
    win.panel.validate_now()
    win.controls.set_mode("transient")
    run(app, win, "transient")
    win.time_cursor.set_time(15.0)
    tabs(app, win, "transient")

    about = win.show_about()
    settle(app)
    grab(app, about, "about.png")
    about.close()
    win.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
