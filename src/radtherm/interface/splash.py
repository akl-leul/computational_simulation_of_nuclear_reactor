"""Start-up splash screen: name, version and the honesty labels while the window builds.

Owner: Leul A. Kassahun.
"""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QSplashScreen

from radtherm.interface.main_window import DISCLAIMER, icon_path
from radtherm.services.plant_service import PLANT_DISCLAIMER
from radtherm.version import __version__

__all__ = ["SPLASH_SIZE_PX", "make_splash", "splash_lines"]

SPLASH_SIZE_PX = (560, 300)
_ICON_PX = 96
_MARGIN_PX = 24
_BACKGROUND = "#14202b"
_TEXT = "#e8eef3"
_MUTED = "#9fb3c4"
_TITLE_PT = 26
_BODY_PT = 9


def splash_lines() -> tuple[str, str, str]:
    """Title, the v1 disclaimer and the plant disclaimer shown on the splash."""
    return f"RADTHERM {__version__}", DISCLAIMER, PLANT_DISCLAIMER


def make_splash() -> QSplashScreen:
    """A splash screen with the icon, the version and both disclaimers (not shown yet)."""
    w, h = SPLASH_SIZE_PX
    pixmap = QPixmap(w, h)
    pixmap.fill(QColor(_BACKGROUND))
    title, disclaimer, plant = splash_lines()
    painter = QPainter(pixmap)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if icon_path().is_file():
            QSvgRenderer(str(icon_path())).render(
                painter, QRectF(_MARGIN_PX, _MARGIN_PX, _ICON_PX, _ICON_PX)
            )
        left = 2 * _MARGIN_PX + _ICON_PX
        painter.setPen(QColor(_TEXT))
        painter.setFont(QFont("Segoe UI", _TITLE_PT, QFont.Weight.Bold))
        painter.drawText(
            QRectF(left, _MARGIN_PX, w - left - _MARGIN_PX, _ICON_PX),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            title,
        )
        painter.setPen(QColor(_MUTED))
        painter.setFont(QFont("Segoe UI", _BODY_PT))
        top = 2 * _MARGIN_PX + _ICON_PX
        painter.drawText(
            QRectF(_MARGIN_PX, top, w - 2 * _MARGIN_PX, h - top - _MARGIN_PX),
            Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignTop,
            f"{disclaimer}\n\n{plant}",
        )
    finally:
        painter.end()
    return QSplashScreen(pixmap)
