"""Screenshots for the README and the user manual (native Qt platform, widget grabs only).

Run from the repository root on a desktop session (not ``QT_QPA_PLATFORM=offscreen``)::

    python scripts/docs_screenshots.py

Writes ``docs/figures/gui/*.png`` (downscaled to at most :data:`MAX_WIDTH_PX` wide):
``summary``, ``plots``, ``view_3d``, ``ride_the_flow``, ``dark_plots`` and ``error_dialog``.
Only RADTHERM's own widgets are captured (``QWidget.grab``, never the desktop), and the GUI
settings live in a temporary file, so the user's own settings stay untouched.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import phase12_screenshots as shots  # noqa: E402

from radtherm.app import create_app, create_window  # noqa: E402
from radtherm.interface.theme import Theme  # noqa: E402
from radtherm.utils.exceptions import ConvergenceError  # noqa: E402

OUT = ROOT / "docs" / "figures" / "gui"
MAX_WIDTH_PX = 1280
WINDOW_SIZE = (1500, 930)


def shrink(path: Path) -> None:
    """Downscale ``path`` in place to at most MAX_WIDTH_PX wide (smooth)."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage

    image = QImage(str(path))
    if image.width() > MAX_WIDTH_PX:
        image = image.scaledToWidth(MAX_WIDTH_PX, Qt.TransformationMode.SmoothTransformation)
        image.save(str(path))


def main() -> int:
    if os.environ.get("QT_QPA_PLATFORM") in ("offscreen", "minimal"):
        print("run on the native platform (unset QT_QPA_PLATFORM)", file=sys.stderr)
        return 2
    os.environ["RADTHERM_SETTINGS_FILE"] = str(Path(tempfile.mkdtemp()) / "radtherm-gui.ini")
    OUT.mkdir(parents=True, exist_ok=True)
    shots.OUT = OUT  # grab() writes under this folder
    app = create_app([])
    win = create_window("pwr_reference")
    win.resize(*WINDOW_SIZE)
    win.show()
    shots.settle(app)
    shots.run(app, win, "steady")
    written = []

    def tab(widget: object, name: str, settle_s: float = 1.0) -> None:
        win.results.setCurrentWidget(widget)  # type: ignore[arg-type]
        shots.settle(app, settle_s)
        written.append(shots.grab(app, win, name, shots.gl_widget(win)))

    tab(win.summary, "summary.png")
    tab(win.plots, "plots.png")
    tab(win.viewer, "view_3d.png", 2.5)
    win.results.setCurrentWidget(win.flow)
    shots.settle(app, 1.0)
    win.flow.toggle_play()
    shots.settle(app, 2.0)
    win.flow.ride_button.click()
    shots.settle(app, 2.5)
    written.append(shots.grab(app, win, "ride_the_flow.png", shots.gl_widget(win)))
    win.flow.ride_button.click()
    win.set_theme(Theme.DARK)
    tab(win.plots, "dark_plots.png")
    win.set_theme(Theme.LIGHT)
    shots.settle(app)
    error = ConvergenceError(
        "steady coupling did not converge", iterations=200, residual=3.2e-3, tolerance=1e-6
    )
    dialog = win.show_error(error)
    written.append(shots.grab(app, dialog, "error_dialog.png"))
    dialog.close()
    win.close()
    shots.settle(app, 0.2)
    for path in written:
        shrink(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
