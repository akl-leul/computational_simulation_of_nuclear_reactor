"""GUI bootstrap (``radtherm-gui``): logging, QApplication, stylesheet, exception hook, window.

Qt is imported inside the functions, so importing this module (e.g. from the CLI) stays cheap.
:func:`create_window` and :func:`install_excepthook` are separate from :func:`main` so tests can
build the window without entering the event loop.

Owner: Leul A. Kassahun.
"""

from __future__ import annotations

import logging
import sys
from collections.abc import Callable
from types import TracebackType
from typing import TYPE_CHECKING

from radtherm.utils.logging_setup import configure_logging

if TYPE_CHECKING:
    from PySide6.QtWidgets import QApplication

    from radtherm.interface.main_window import MainWindow

__all__ = [
    "APP_NAME",
    "create_app",
    "create_window",
    "install_excepthook",
    "main",
]

_LOG = logging.getLogger(__name__)
APP_NAME = "RADTHERM"
ExceptHook = Callable[[type[BaseException], BaseException, TracebackType | None], object]


def create_app(argv: list[str] | None = None) -> QApplication:
    """The QApplication (reused if one exists) with the saved theme and the icon."""
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    from radtherm.interface.main_window import icon_path
    from radtherm.interface.settings import AppSettings
    from radtherm.interface.theme import Theme, apply_theme

    existing = QApplication.instance()
    app = existing if isinstance(existing, QApplication) else QApplication(argv or sys.argv)
    app.setApplicationName(APP_NAME)
    # One look on every OS theme: our palette and stylesheet, not the system dark/light mode.
    saved = AppSettings().theme
    apply_theme(app, Theme(saved) if saved in tuple(Theme) else Theme.LIGHT)
    if icon_path().is_file():
        app.setWindowIcon(QIcon(str(icon_path())))
    return app


def create_window(preset: str | None = None) -> MainWindow:
    """A main window restored from the settings (``preset`` overrides the last case)."""
    from radtherm.interface.main_window import MainWindow

    window = MainWindow()
    window.restore_session(preset)
    return window


def install_excepthook(window: MainWindow) -> ExceptHook:
    """Log uncaught exceptions with their traceback and show the error dialog.

    Returns:
        The previous hook (to restore it).
    """
    previous = sys.excepthook

    def hook(exc_type: type[BaseException], exc: BaseException, tb: TracebackType | None) -> None:
        _LOG.critical("uncaught exception", exc_info=(exc_type, exc, tb))
        window.show_error(exc)

    sys.excepthook = hook
    return previous


def main(argv: list[str] | None = None) -> int:
    """Launch the desktop GUI; returns the Qt exit code.

    ``--self-test[=PATH]`` runs the non-interactive self-test instead (see
    :mod:`radtherm.interface.self_test`) and returns 0 if every step passed.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    if any(a == "--self-test" or a.startswith("--self-test=") for a in args):
        return _self_test(args)
    configure_logging()
    app = create_app()
    from radtherm.interface.splash import make_splash

    splash = make_splash()
    splash.show()
    app.processEvents()
    window = create_window()
    install_excepthook(window)
    window.show()
    splash.finish(window)
    _LOG.info("RADTHERM GUI started")
    return int(app.exec())


def _self_test(args: list[str]) -> int:
    from radtherm.interface.self_test import isolate_settings, report_path_from, run_self_test

    isolate_settings()
    configure_logging()
    report = report_path_from(args)
    assert report is not None  # main() only calls this with the option present
    app = create_app([sys.argv[0], *args])
    _LOG.info("RADTHERM self-test started")
    return run_self_test(app, lambda: create_window("pwr_reference"), report)


if __name__ == "__main__":  # python -m radtherm.app
    sys.exit(main())
