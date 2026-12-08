"""The Power Plant tab (ADR-0003): mirror mode on the offscreen Qt platform."""

from __future__ import annotations

import pytest
from pytestqt.qtbot import QtBot

from radtherm.interface.main_window import TAB_PLANT, MainWindow
from radtherm.interface.plant import plant_tab
from radtherm.interface.plant.plant_tab import PlantTab, uses_mirror
from radtherm.interface.shortcuts import key_for
from radtherm.services.plant_service import PLANT_DISCLAIMER

FRAME_TIMEOUT_MS = 30_000


@pytest.fixture
def _panda(request: pytest.FixtureRequest) -> None:
    from tests.plant.conftest import _probe_panda

    reason = _probe_panda()
    if reason:
        pytest.skip(reason)


def test_plant_tab_is_seventh_with_ctrl_7(window: MainWindow) -> None:
    assert window.results.tabText(6) == TAB_PLANT
    assert window.results.widget(6) is window.plant
    assert key_for("tab7") == "Ctrl+7"
    window.shortcut_actions["tab7"].trigger()
    assert window.results.currentWidget() is window.plant


def test_tab_starts_in_mirror_mode_and_shows_frames(
    window: MainWindow, qtbot: QtBot, _panda: None
) -> None:
    assert uses_mirror()
    tab = window.plant
    assert tab.banner.text() == PLANT_DISCLAIMER
    window.results.setCurrentWidget(tab)
    qtbot.waitUntil(lambda: tab.mode == "mirror", timeout=FRAME_TIMEOUT_MS)
    qtbot.waitUntil(
        lambda: tab.mirror.pixmap() is not None and not tab.mirror.pixmap().isNull(),
        timeout=FRAME_TIMEOUT_MS,
    )
    assert tab.view3d.world is not None and tab.view3d.world.counts["fuel_assembly"] == 193
    assert tab.session is not None and tab.session.running
    qtbot.waitUntil(
        lambda: tab.view3d.visual is not None and tab.view3d.visual.time_s > 0.0,
        timeout=FRAME_TIMEOUT_MS,
    )  # the running plant drives the view
    qtbot.waitUntil(
        lambda: tab._frames >= plant_tab.STATS_INTERVAL_FRAMES, timeout=FRAME_TIMEOUT_MS
    )
    assert "offscreen" in tab.status.text() and "fps" in tab.status.text()
    window.results.setCurrentIndex(0)  # hidden → frames pause
    assert not tab.timer.isActive()
    window.results.setCurrentWidget(tab)
    assert tab.timer.isActive()
    tab.stop()
    assert tab.mode is None and not tab.view3d.is_open and tab.session is None


def test_tab_without_panda_explains(qtbot: QtBot, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        plant_tab, "plant3d_availability", lambda: (False, "Install radtherm[plant]")
    )
    tab = PlantTab()
    qtbot.addWidget(tab)
    tab.show()
    assert not tab.available and not tab.window_button.isEnabled()
    assert tab.message.text() == "Install radtherm[plant]"
    assert tab.start() is False and tab.mode is None


def test_failed_start_is_shown_not_raised(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, _panda: None
) -> None:
    from radtherm.utils.exceptions import PlantRuntimeError

    tab = PlantTab()
    qtbot.addWidget(tab)

    def refuse(*_a: object, **_k: object) -> None:
        raise PlantRuntimeError("driver said no")

    monkeypatch.setattr(tab.view3d, "open", refuse)
    assert tab.start("mirror") is False
    assert "driver said no" in tab.message.text()
    assert tab.mode is None
