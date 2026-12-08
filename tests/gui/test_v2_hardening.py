"""v2.0 hardening: splash screen, plant settings, quality switch in the Power Plant tab."""

from __future__ import annotations

from pathlib import Path

from pytestqt.qtbot import QtBot

from radtherm.interface.main_window import DISCLAIMER
from radtherm.interface.settings import AppSettings
from radtherm.interface.splash import SPLASH_SIZE_PX, make_splash, splash_lines
from radtherm.services.plant_service import PLANT_DISCLAIMER
from radtherm.version import __version__


def test_splash_shows_version_and_both_disclaimers(qtbot: QtBot) -> None:
    title, v1, plant = splash_lines()
    assert title == f"RADTHERM {__version__}" and v1 == DISCLAIMER and plant == PLANT_DISCLAIMER
    splash = make_splash()
    qtbot.addWidget(splash)
    pixmap = splash.pixmap()
    assert (pixmap.width(), pixmap.height()) == SPLASH_SIZE_PX
    image = pixmap.toImage()
    colours = {image.pixel(x, y) for x in range(0, image.width(), 7) for y in range(0, 200, 7)}
    assert len(colours) > 3, "the splash has text and an icon, not a flat colour"


def test_plant_settings_round_trip(settings_file: Path) -> None:
    s = AppSettings(settings_file)
    assert s.plant_quality == "auto" and s.plant_detected_quality is None
    s.plant_quality = "high"
    s.plant_detected_quality = "medium"
    s.sync()
    again = AppSettings(settings_file)
    assert again.plant_quality == "high" and again.plant_detected_quality == "medium"
