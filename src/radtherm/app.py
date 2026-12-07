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
    from PySide6.QtGui import QPalette
    from PySide6.QtWidgets import QApplication

    from radtherm.interface.main_window import MainWindow

__all__ = [
    "APP_NAME",
    "create_app",
    "create_window",
    "install_excepthook",
    "light_palette",
    "main",
]

_LOG = logging.getLogger(__name__)
APP_NAME = "RADTHERM"
ExceptHook = Callable[[type[BaseException], BaseException, TracebackType | None], object]


def create_app(argv: list[str] | None = None) -> QApplication:
    """The QApplication (reused if one exists) with the RADTHERM stylesheet and icon."""
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication, QStyleFactory

    from radtherm.interface.main_window import RESOURCES, icon_path

    existing = QApplication.instance()
    app = existing if isinstance(existing, QApplication) else QApplication(argv or sys.argv)
    app.setApplicationName(APP_NAME)
    # One light look on every OS theme: the stylesheet assumes light backgrounds, and a dark
    # system palette would otherwise give white text on light cards.
    app.setStyle(QStyleFactory.create("Fusion"))
    app.setPalette(light_palette())
    qss = RESOURCES / "app.qss"
    if qss.is_file():
        app.setStyleSheet(qss.read_text(encoding="utf-8"))
    if icon_path().is_file():
        app.setWindowIcon(QIcon(str(icon_path())))
    return app


def light_palette() -> QPalette:
    """A light Fusion palette (independent of the system dark mode)."""
    from PySide6.QtGui import QColor, QPalette

    role = QPalette.ColorRole
    palette = QPalette()
    for r, colour in (
        (role.Window, "#F5F7FA"),
        (role.WindowText, "#1B2631"),
        (role.Base, "#FFFFFF"),
        (role.AlternateBase, "#EEF2F6"),
        (role.Text, "#1B2631"),
        (role.Button, "#E3E9EF"),
        (role.ButtonText, "#1B2631"),
        (role.ToolTipBase, "#FFFFE0"),
        (role.ToolTipText, "#1B2631"),
        (role.Highlight, "#0072B2"),
        (role.HighlightedText, "#FFFFFF"),
        (role.PlaceholderText, "#6B7785"),
    ):
        palette.setColor(r, QColor(colour))
    disabled = QPalette.ColorGroup.Disabled
    for r in (role.WindowText, role.Text, role.ButtonText):
        palette.setColor(disabled, r, QColor("#8A96A3"))
    return palette


def create_window(preset: str | None = None) -> MainWindow:
    """A main window with ``preset`` (default: the reference PWR case) loaded."""
    from radtherm.interface.main_window import DEFAULT_PRESET, MainWindow

    window = MainWindow()
    window.load_preset(preset or DEFAULT_PRESET)
    return window


def install_excepthook(window: MainWindow) -> ExceptHook:
    """Log uncaught exceptions with their traceback and show the error dialog.

    Returns:
        The previous hook (to restore it).
    """
    previous = sys.excepthook

    def hook(exc_type: type[BaseException], exc: BaseException, tb: TracebackType | None) -> None:
        _LOG.critical("uncaught exception", exc_info=(exc_type, exc, tb))
        window.show_error(f"Unexpected error: {exc_type.__name__}: {exc}")

    sys.excepthook = hook
    return previous


def main() -> int:
    """Launch the desktop GUI; returns the Qt exit code."""
    configure_logging()
    app = create_app()
    window = create_window()
    install_excepthook(window)
    window.show()
    _LOG.info("RADTHERM GUI started")
    return int(app.exec())
