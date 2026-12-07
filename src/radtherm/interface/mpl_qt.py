"""Typed wrappers around matplotlib's Qt backend (its functions are untyped).

The ``type: ignore[no-untyped-call]`` comments are the targeted third-party ignores CLAUDE.md
allows; keeping them here means the widgets themselves stay fully typed.

Owner: Siyam S. Buzuneh.
"""

from __future__ import annotations

from matplotlib.backends.backend_qt import NavigationToolbar2QT
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PySide6.QtWidgets import QWidget

__all__ = ["FigureCanvasQTAgg", "NavigationToolbar2QT", "make_canvas", "make_toolbar", "redraw"]


def make_canvas(figure: Figure) -> FigureCanvasQTAgg:
    """A Qt canvas for ``figure``."""
    return FigureCanvasQTAgg(figure)  # type: ignore[no-untyped-call]


def make_toolbar(canvas: FigureCanvasQTAgg, parent: QWidget) -> NavigationToolbar2QT:
    """The standard navigation toolbar (zoom, pan, save) for ``canvas``."""
    return NavigationToolbar2QT(canvas, parent)  # type: ignore[no-untyped-call]


def redraw(canvas: FigureCanvasQTAgg) -> None:
    """Schedule a redraw."""
    canvas.draw_idle()  # type: ignore[no-untyped-call]
