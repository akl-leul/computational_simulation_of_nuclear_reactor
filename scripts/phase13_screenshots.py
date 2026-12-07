"""Phase 13 screenshots on the native Qt platform: dark theme, error dialog, log viewer, shortcuts.

Run from the repository root (needs a desktop session, not ``QT_QPA_PLATFORM=offscreen``):

    python scripts/phase13_screenshots.py

Writes PNGs to ``artifacts/phase-13/``. Only RADTHERM's own widgets are captured
(``QWidget.grab``, never the desktop). The settings live in a temporary file, so the user's own
settings stay untouched.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from phase12_screenshots import gl_widget, grab, run, settle  # noqa: E402

from radtherm.app import create_app, create_window  # noqa: E402
from radtherm.interface.theme import Theme  # noqa: E402
from radtherm.utils.exceptions import ConvergenceError  # noqa: E402

OUT = ROOT / "artifacts" / "phase-13"


def main() -> int:
    if os.environ.get("QT_QPA_PLATFORM") in ("offscreen", "minimal"):
        print("run on the native platform (unset QT_QPA_PLATFORM)", file=sys.stderr)
        return 2
    os.environ["RADTHERM_SETTINGS_FILE"] = str(Path(tempfile.mkdtemp()) / "radtherm-gui.ini")
    OUT.mkdir(parents=True, exist_ok=True)
    import phase12_screenshots

    phase12_screenshots.OUT = OUT  # grab() writes under this folder
    app = create_app([])
    win = create_window()
    win.resize(1500, 950)
    win.show()
    settle(app)
    run(app, win, "steady")

    win.set_theme(Theme.DARK)
    for index, name in ((0, "dark_summary"), (1, "dark_plots"), (3, "dark_3d")):
        win.results.setCurrentIndex(index)
        settle(app, 2.5 if index == 3 else 1.0)
        grab(app, win, f"{name}.png", gl_widget(win))
    win.set_theme(Theme.LIGHT)
    win.results.setCurrentIndex(0)
    settle(app)

    error = ConvergenceError(
        "steady coupling did not converge", iterations=200, residual=3.2e-3, tolerance=1e-6
    )
    dialog = win.show_error(error)
    dialog.details_button.click()
    grab(app, dialog, "error_dialog.png")
    dialog.close()

    viewer = win.show_log()
    viewer.resize(1100, 600)
    grab(app, viewer, "log_viewer.png")
    viewer.close()

    shortcuts = win.show_shortcuts()
    grab(app, shortcuts, "shortcuts_dialog.png")
    shortcuts.close()

    win.close()
    settle(app)
    return 0


if __name__ == "__main__":
    sys.exit(main())
