"""Light / dark theme for the Qt chrome (Fusion palette + stylesheet).

Plots and blueprint sheets keep their own styles (they are also the export styles); the 3D views
are dark in both themes.

Owner: Leul A. Kassahun.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QStyleFactory

__all__ = ["RESOURCES", "Theme", "apply_theme", "palette_for", "stylesheet_for"]

RESOURCES = Path(__file__).with_name("resources")


class Theme(StrEnum):
    """Application theme."""

    LIGHT = "light"
    DARK = "dark"

    @property
    def label(self) -> str:
        """Menu label."""
        return self.value.capitalize()

    def toggled(self) -> Theme:
        """The other theme."""
        return Theme.DARK if self is Theme.LIGHT else Theme.LIGHT


_COLOURS: dict[Theme, dict[QPalette.ColorRole, str]] = {
    Theme.LIGHT: {
        QPalette.ColorRole.Window: "#F5F7FA",
        QPalette.ColorRole.WindowText: "#1B2631",
        QPalette.ColorRole.Base: "#FFFFFF",
        QPalette.ColorRole.AlternateBase: "#EEF2F6",
        QPalette.ColorRole.Text: "#1B2631",
        QPalette.ColorRole.Button: "#E3E9EF",
        QPalette.ColorRole.ButtonText: "#1B2631",
        QPalette.ColorRole.ToolTipBase: "#FFFFE0",
        QPalette.ColorRole.ToolTipText: "#1B2631",
        QPalette.ColorRole.Highlight: "#0072B2",
        QPalette.ColorRole.HighlightedText: "#FFFFFF",
        QPalette.ColorRole.PlaceholderText: "#6B7785",
        QPalette.ColorRole.Link: "#0072B2",
    },
    Theme.DARK: {
        QPalette.ColorRole.Window: "#1E252D",
        QPalette.ColorRole.WindowText: "#E6EBF0",
        QPalette.ColorRole.Base: "#151B21",
        QPalette.ColorRole.AlternateBase: "#232C35",
        QPalette.ColorRole.Text: "#E6EBF0",
        QPalette.ColorRole.Button: "#2B3540",
        QPalette.ColorRole.ButtonText: "#E6EBF0",
        QPalette.ColorRole.ToolTipBase: "#2B3540",
        QPalette.ColorRole.ToolTipText: "#E6EBF0",
        QPalette.ColorRole.Highlight: "#3A8FD0",
        QPalette.ColorRole.HighlightedText: "#FFFFFF",
        QPalette.ColorRole.PlaceholderText: "#8D99A6",
        QPalette.ColorRole.Link: "#6CB4EE",
    },
}
_DISABLED = {Theme.LIGHT: "#8A96A3", Theme.DARK: "#6B7785"}
_SHEETS = {Theme.LIGHT: "app.qss", Theme.DARK: "app_dark.qss"}


def palette_for(theme: Theme) -> QPalette:
    """The Fusion palette of ``theme`` (independent of the OS dark mode)."""
    palette = QPalette()
    for role, colour in _COLOURS[theme].items():
        palette.setColor(role, QColor(colour))
    disabled = QColor(_DISABLED[theme])
    for role in (
        QPalette.ColorRole.WindowText,
        QPalette.ColorRole.Text,
        QPalette.ColorRole.ButtonText,
    ):
        palette.setColor(QPalette.ColorGroup.Disabled, role, disabled)
    return palette


def stylesheet_for(theme: Theme) -> str:
    """The stylesheet of ``theme`` ("" if the file is missing)."""
    path = RESOURCES / _SHEETS[theme]
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def apply_theme(app: QApplication, theme: Theme) -> None:
    """Fusion style, palette and stylesheet of ``theme`` (applies to open windows too)."""
    app.setStyle(QStyleFactory.create("Fusion"))
    app.setPalette(palette_for(theme))
    app.setStyleSheet(stylesheet_for(theme))
